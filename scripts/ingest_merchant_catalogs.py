#!/usr/bin/env python3
"""
Ingest real, INR-priced product offers from publicly reachable merchant
catalogs into IntentForge's local Tantivy indexer so /shopping and /search/fast
can surface product blocks and product-level results instead of only category
pages.

Sources (all fetched through the running gateway container, which shares the
gluetun VPN network namespace):
  1. Shopify storefront catalogs (`/products.json`) for Indian D2C brands
     (boAt, Noise). Public product JSON with variants/prices in INR.
     When `/products.json` is bot-challenged (403/429), fall back to the
     merchant's public collection pages (`/collections/<handle>`), whose
     embedded `collectionData` JSON carries per-product handle/title/price
     (in paise) /availability, so priced product rows are still produced.
  2. Nike India product feed (`api.nike.com/product_feed/threads/v2`) filtered
     to `marketplace(IN)`, `language(en-GB)` and active productInfo, returning
     real INR currentPrice offers and storefront URLs.
  3. Flipkart search-result pages (`__INITIAL_STATE__` JSON), parsing embedded
     product widgets for real INR selling prices/titles/product URLs. Used for
     targeted catalog queries (e.g. "nike shoes", "earbuds").

Usage:
  python scripts/ingest_merchant_catalogs.py --dry-run
  python scripts/ingest_merchant_catalogs.py
  python scripts/ingest_merchant_catalogs.py --only shopify,nike,flipkart
"""

import argparse
import html as html_lib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request


UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Cloudflare fronts Shopify storefronts and responds to a plain `curl -A <UA>`
# with a managed challenge (`cf-mitigated: challenge`, HTTP 403, 12 KB JS
# interstitial) that lists `critical-ch: Sec-CH-UA-*` / `accept-ch`.  A real
# browser navigation carries those client hints, Accept, Accept-Language and
# Sec-Fetch-* headers; sending the same set gets the requested JSON/HTML
# (verified: gonoise collection HTML, gonoise + boAt products.json all 200).
BROWSER_HEADERS = [
    ("accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
    ("accept-language", "en-US,en;q=0.9"),
    ("priority", "u=0, i"),
    ("sec-ch-ua", '"Chromium";v="131", "Not_A Brand";v="24", "Google Chrome";v="131"'),
    ("sec-ch-ua-mobile", "?0"),
    ("sec-ch-ua-platform", '"Windows"'),
    ("sec-fetch-dest", "document"),
    ("sec-fetch-mode", "navigate"),
    ("sec-fetch-site", "none"),
    ("sec-fetch-user", "?1"),
    ("upgrade-insecure-requests", "1"),
]
DEFAULT_INDEXER = os.environ.get("INDEXER_URL", "http://localhost:6000")

SHOPIFY_MERCHANTS = [
    {"host": "www.boat-lifestyle.com", "name": "boAt", "authority": 0.86},
    {
        "host": "www.gonoise.com",
        "name": "Noise",
        "authority": 0.84,
        # Fallback when /products.json is bot-challenged: public collection
        # pages embedding `collectionData` JSON with live per-product prices.
        "collections": [
            "earbuds-under-1000",
            "earbuds-under-1500",
            "earbuds-under-2000",
            "anc-earbuds",
            "gaming-earbuds",
        ],
    },
]

NIKE_FEED_URL = (
    "https://api.nike.com/product_feed/threads/v2/"
    "?filter=marketplace(IN)&filter=language(en-GB)"
    "&filter=channelId(d9a5bc42-4b9c-4976-858a-f159cf99c647)"
    "&filter=productInfo.merchProduct.status(ACTIVE)"
    "&anchor={anchor}&count=100"
)
NIKE_SEO_BASE = "https://www.nike.com/in/t/"

FLIPKART_QUERIES = [
    "nike shoes",
    "earbuds",
    "boat earbuds",
    "noise earbuds",
]


def fetch_via_gateway(url: str, container: str, timeout: int = 75) -> bytes:
    cmd = [
        "docker", "exec", container, "curl", "-s", "--compressed",
        "-L", "-m", str(timeout), "-A", UA,
    ]
    for key, value in BROWSER_HEADERS:
        cmd.extend(["-H", f"{key}: {value}"])
    cmd.append(url)
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        sys.stderr.write(f"fetch failed ({proc.returncode}) {url}: "
                         f"{proc.stderr[:200]!r}\n")
    return proc.stdout


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<script\b[^>]*>.*?</script>", " ", raw, flags=re.I | re.S)
    text = re.sub(r"<style\b[^>]*>.*?</style>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def make_doc(url, title, content, price, currency, authority, quality, now_ts):
    return {
        "url": url[:2000],
        "title": title[:300],
        "content": content[:1600],
        "timestamp": now_ts,
        "authority": authority,
        "quality": quality,
        "price": round(float(price), 2),
        "currency": currency.upper(),
    }


def parse_shopify_products(data: dict, host: str, merchant: str, authority: float,
                           now_ts: int) -> list[dict]:
    docs = []
    for prod in data.get("products") or []:
        title = (prod.get("title") or "").strip()
        handle = (prod.get("handle") or "").strip()
        if not title or not handle:
            continue
        variants = prod.get("variants") or []
        priced = []
        for v in variants:
            try:
                p = float(str(v.get("price", "")).replace(",", ""))
            except (TypeError, ValueError):
                continue
            if p > 0:
                priced.append((p, v))
        if not priced:
            continue
        available = [(p, v) for p, v in priced if v.get("available", True)]
        if not available:
            continue
        price = min(p for p, _ in available)
        ptype = (prod.get("product_type") or "").strip()
        tags = prod.get("tags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        vendor = (prod.get("vendor") or merchant).strip()
        desc = clean_text(prod.get("body_html") or "")
        content = " ".join(
            part for part in [
                title,
                f"Brand: {vendor}.",
                f"Category: {ptype}." if ptype else "",
                ("Tags: " + ", ".join(tags[:16]) + ".") if tags else "",
                desc[:700],
                f"Price: INR {price:.2f} (in stock).",
                f"Buy online in India from {merchant}.",
            ] if part
        )
        url = f"https://{host}/products/{handle}"
        docs.append(make_doc(url, title, content, price, "INR", authority, 0.93, now_ts))
    return docs


def parse_shopify_collection_html(raw: bytes, host: str, merchant: str,
                                  authority: float, now_ts: int) -> list[dict]:
    """Extract priced in-stock products from a Shopify collection page's
    embedded `collectionData` JSON (script[data-type="collectionData"]).

    `productData.price` / `variants[].price` are in the store's smallest
    currency unit (paise for INR), so values are divided by 100.
    """
    text = raw.decode("utf-8", errors="replace")
    m = re.search(
        r'<script[^>]*data-type="collectionData"[^>]*>(.*?)</script>',
        text, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except Exception as exc:
        sys.stderr.write(f"collectionData parse failed {host}: {exc}\n")
        return []
    docs = []
    for entry in data.get("products") or []:
        pd = entry.get("productData") or {}
        title = (pd.get("title") or "").strip()
        handle = (pd.get("handle") or "").strip()
        if not title or not handle:
            continue
        if not pd.get("available", False):
            continue
        priced = []
        for v in pd.get("variants") or []:
            try:
                p = float(v.get("price")) / 100.0
            except (TypeError, ValueError):
                continue
            if p > 0 and v.get("available", True):
                priced.append(p)
        if not priced:
            try:
                fallback = float(pd.get("price")) / 100.0
            except (TypeError, ValueError):
                continue
            if fallback <= 0:
                continue
            priced = [fallback]
        price = min(priced)
        ptype = (pd.get("type") or "").strip()
        tags = pd.get("tags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        vendor = (pd.get("vendor") or merchant).strip()
        desc = clean_text(pd.get("description") or "")
        content = " ".join(
            part for part in [
                title,
                f"Brand: {vendor}.",
                f"Category: {ptype}." if ptype else "",
                ("Tags: " + ", ".join(tags[:16]) + ".") if tags else "",
                desc[:700],
                f"Price: INR {price:.2f} (in stock).",
                f"Buy online in India from {merchant}.",
            ] if part
        )
        url = f"https://{host}/products/{handle}"
        docs.append(make_doc(url, title, content, price, "INR", authority, 0.93, now_ts))
    return docs


def ingest_shopify_collections(merchant: dict, container: str,
                               now_ts: int) -> list[dict]:
    host = merchant["host"]
    docs = []
    seen = set()
    for handle in merchant.get("collections") or []:
        url = f"https://{host}/collections/{handle}"
        raw = fetch_via_gateway(url, container)
        if not raw:
            continue
        page_docs = parse_shopify_collection_html(
            raw, host, merchant["name"], merchant["authority"], now_ts)
        fresh = [d for d in page_docs if d["url"] not in seen]
        seen.update(d["url"] for d in fresh)
        docs.extend(fresh)
        print(f"  shopify collection {host}/{handle}: {len(fresh)} priced products")
    return docs


def ingest_shopify(container: str, now_ts: int, max_pages: int = 12) -> list[dict]:
    docs = []
    for m in SHOPIFY_MERCHANTS:
        host = m["host"]
        before = len(docs)
        for page in range(1, max_pages + 1):
            url = f"https://{host}/products.json?limit=250&page={page}"
            raw = fetch_via_gateway(url, container)
            if not raw:
                break
            try:
                data = json.loads(raw)
            except Exception as exc:
                sys.stderr.write(f"shopify json parse failed {host} p{page}: {exc}\n")
                break
            products = data.get("products") or []
            if not products:
                break
            docs.extend(parse_shopify_products(
                data, host, m["name"], m["authority"], now_ts))
            print(f"  shopify {host} page {page}: {len(products)} products")
            if len(products) < 250:
                break
        if len(docs) == before and m.get("collections"):
            print(f"  shopify {host}: products.json unavailable; using collection pages")
            docs.extend(ingest_shopify_collections(m, container, now_ts))
    return docs


def parse_nike_feed(data: dict, now_ts: int) -> list[dict]:
    docs = []
    for thread in data.get("objects") or []:
        seo = ((thread.get("publishedContent") or {}).get("properties") or {}).get("seo") or {}
        slug = seo.get("slug") or ""
        for pi in thread.get("productInfo") or []:
            mp = pi.get("merchPrice") or {}
            product = pi.get("merchProduct") or {}
            pc = pi.get("productContent") or {}
            style = (product.get("styleColor") or "").strip()
            price = mp.get("currentPrice") or mp.get("fullPrice") or mp.get("msrp")
            currency = (mp.get("currency") or "INR").upper()
            full_title = (pc.get("fullTitle") or pc.get("title") or "").strip()
            title = (pc.get("title") or full_title).strip()
            if not full_title or not price or price <= 0:
                continue
            try:
                price = float(price)
            except (TypeError, ValueError):
                continue
            if style and slug:
                url = f"{NIKE_SEO_BASE}{slug}/{style}"
            elif slug:
                url = f"{NIKE_SEO_BASE}{slug}"
            else:
                continue
            color = (pc.get("colorDescription") or "").strip()
            ptype = (product.get("productType") or "").strip()
            subtitle = (pc.get("subtitle") or "").strip()
            content = " ".join(part for part in [
                full_title,
                title,
                subtitle,
                f"Color: {color}." if color else "",
                f"Product type: {ptype}." if ptype else "",
                "Nike India official store.",
                f"Price: INR {price:.2f}.",
                "Buy Nike shoes and footwear online in India.",
            ] if part)
            docs.append(make_doc(url, full_title, content, price, currency, 0.9, 0.95, now_ts))
    return docs


def ingest_nike(container: str, now_ts: int) -> list[dict]:
    docs = []
    for anchor in range(0, 100, 100):
        raw = fetch_via_gateway(NIKE_FEED_URL.format(anchor=anchor), container)
        if not raw:
            break
        try:
            data = json.loads(raw)
        except Exception as exc:
            sys.stderr.write(f"nike feed parse failed: {exc}\n")
            break
        page_docs = parse_nike_feed(data, now_ts)
        docs.extend(page_docs)
        print(f"  nike feed anchor {anchor}: {len(page_docs)} offers")
        total = ((data.get("pages") or {}).get("totalResources") or 0)
        if anchor + 100 >= total:
            break
    return docs


def parse_flipkart_search(raw_html: bytes, query: str, now_ts: int) -> list[dict]:
    text = raw_html.decode("utf-8", errors="replace")
    marker = re.search(r"window\.__INITIAL_STATE__\s*=\s*", text)
    if not marker:
        return []
    try:
        state, _ = json.JSONDecoder().raw_decode(
            text[marker.end():].replace("undefined", "null"))
    except Exception as exc:
        sys.stderr.write(f"flipkart state parse failed ({query}): {exc}\n")
        return []

    docs = []
    seen = set()

    def walk(node):
        if isinstance(node, dict):
            pi = node.get("productInfo")
            if isinstance(pi, dict) and isinstance(pi.get("value"), dict):
                emit(pi["value"])
            for v in node.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(node, list):
            for x in node:
                if isinstance(x, (dict, list)):
                    walk(x)

    def emit(value):
        titles = value.get("titles") or {}
        title = (titles.get("title") or "").strip()
        if not title:
            super_title = (titles.get("superTitle") or "").strip()
            base_title = (titles.get("newTitle") or "").strip()
            title = f"{super_title} {base_title}".strip()
        base_url = (value.get("baseUrl") or "").strip()
        if not title or not base_url:
            return
        pricing = value.get("pricing") or {}
        prices = pricing.get("prices") or []
        price = None
        currency = "INR"
        for pr in prices:
            if str(pr.get("priceType", "")).upper() == "FSP" or \
                    str(pr.get("name", "")).lower() == "selling price":
                price = pr.get("decimalValue") or pr.get("value")
                currency = (pr.get("currency") or "INR").upper()
                break
        if price is None and prices:
            price = prices[0].get("decimalValue") or prices[0].get("value")
            currency = (prices[0].get("currency") or "INR").upper()
        try:
            price = float(price)
        except (TypeError, ValueError):
            return
        if price <= 0 or price > 10_000_000:
            return
        url = "https://www.flipkart.com" + base_url if base_url.startswith("/") else base_url
        if url in seen:
            return
        seen.add(url)
        analytics = value.get("analyticsData") or {}
        cat = analytics.get("vertical") or analytics.get("subCategory") or ""
        sub = analytics.get("subCategory") or ""
        content = " ".join(part for part in [
            title,
            f"Brand: NIKE." if "nike" in title.lower() else "",
            f"Category: {cat}." if cat else "",
            f"Subcategory: {sub}." if sub else "",
            f"Search query: {query}.",
            f"Price: INR {price:.2f} on Flipkart.",
            "Buy online in India.",
        ] if part)
        docs.append(make_doc(url, title, content, price, currency, 0.76, 0.9, now_ts))

    walk(state)
    return docs


def ingest_flipkart(container: str, now_ts: int) -> list[dict]:
    docs = []
    seen = set()
    for query in FLIPKART_QUERIES:
        url = "https://www.flipkart.com/search?q=" + urllib.request.quote(query)
        raw = fetch_via_gateway(url, container)
        if not raw:
            continue
        page_docs = parse_flipkart_search(raw, query, now_ts)
        fresh = []
        for d in page_docs:
            if d["url"] in seen:
                continue
            seen.add(d["url"])
            fresh.append(d)
        docs.extend(fresh)
        print(f"  flipkart '{query}': {len(fresh)} offers")
    return docs


def flush_batch(indexer_url: str, batch: list[dict]) -> int:
    if not batch:
        return 0
    payload = json.dumps({"documents": batch}).encode("utf-8")
    req = urllib.request.Request(
        f"{indexer_url.rstrip('/')}/ingest_batch",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        res = json.loads(resp.read().decode())
        return int(res.get("indexed", len(batch)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="shopify,nike,flipkart")
    parser.add_argument("--container", default="if-dev-gateway")
    parser.add_argument("--indexer-url", default=DEFAULT_INDEXER)
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    sources = [s.strip() for s in args.only.split(",") if s.strip()]
    now_ts = int(time.time())
    docs = []
    if "shopify" in sources:
        print("[shopify] boAt / Noise public products.json catalogs")
        docs.extend(ingest_shopify(args.container, now_ts))
    if "nike" in sources:
        print("[nike] Nike India product feed (active offers)")
        docs.extend(ingest_nike(args.container, now_ts))
    if "flipkart" in sources:
        print("[flipkart] Flipkart search result product widgets")
        docs.extend(ingest_flipkart(args.container, now_ts))

    # Dedupe by URL, preferring higher authority doc if duplicates.
    by_url = {}
    for d in docs:
        prev = by_url.get(d["url"])
        if prev is None or d["authority"] > prev["authority"]:
            by_url[d["url"]] = d
    docs = list(by_url.values())
    print(f"[done] collected {len(docs)} unique priced documents")

    if args.dry_run:
        for d in docs[:5]:
            print(json.dumps({k: d[k] for k in ("url", "title", "price", "currency", "authority")}))
        return

    ingested = 0
    for i in range(0, len(docs), args.batch_size):
        batch = docs[i:i + args.batch_size]
        n = flush_batch(args.indexer_url, batch)
        ingested += n
        print(f"  ingested {ingested}/{len(docs)}")
    print(f"[done] ingested {ingested} documents into {args.indexer_url}")


if __name__ == "__main__":
    main()
