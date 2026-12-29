#!/usr/bin/env python3
"""
Bootstrap IntentForge's local index with real Schema.org Product/Offer records
streamed from Web Data Commons (Common Crawl structured data subsets).

Usage:
  python scripts/bootstrap_wdc_products.py --max-products 5000 --parts 1
"""

import argparse
import gzip
import json
import re
import urllib.request
from collections import defaultdict

WDC_BASE = "https://data.dws.informatik.uni-mannheim.de/structureddata/2024-12/quads/classspecific/Product"
WDC_CRAWL_EPOCH = 1733011200  # 2024-12-01T00:00:00Z (honest observed_at for WDC 2024-12)
DEFAULT_CURRENCIES = {"USD", "INR", "GBP", "EUR", "CAD", "AUD"}

LITERAL_RE = re.compile(r'^"((?:[^"\\]|\\.)*)"(?:@[a-zA-Z0-9-]+|\^\^<[^>]+>)?$')
URI_RE = re.compile(r"^<([^>]+)>$")


def unescape_nquad(s: str) -> str:
    return (
        s.replace(r"\"", '"')
        .replace(r"\\", "\\")
        .replace(r"\n", " ")
        .replace(r"\r", " ")
        .replace(r"\t", " ")
        .strip()
    )


def parse_nquad_line(line: str):
    """Parse `<subj> <pred> <obj_or_lit> <graph> .` without external deps."""
    line = line.strip()
    if not line or line.startswith("#") or not line.endswith("."):
        return None
    line = line[:-1].rstrip()

    # Graph URI is always the last <...> token
    g_start = line.rfind("<")
    if g_start <= 0 or not line.endswith(">"):
        return None
    graph = line[g_start + 1 : -1]
    rest = line[:g_start].rstrip()

    # Subject (URI or blank node)
    sp1 = rest.find(" ")
    if sp1 <= 0:
        return None
    subj = rest[:sp1]
    rest = rest[sp1 + 1 :].lstrip()

    # Predicate (<URI>)
    sp2 = rest.find(" ")
    if sp2 <= 0:
        return None
    pred_tok = rest[:sp2]
    m_pred = URI_RE.match(pred_tok)
    if not m_pred:
        return None
    pred = m_pred.group(1)
    obj = rest[sp2 + 1 :].strip()
    return subj, pred, obj, graph


def extract_literal(obj: str) -> str | None:
    m = LITERAL_RE.match(obj)
    if not m:
        return None
    return unescape_nquad(m.group(1))


def parse_price(raw: str) -> float | None:
    cleaned = re.sub(r"[^\d.]", "", raw.replace(",", ""))
    if not cleaned:
        return None
    # Reject >2 decimal places (e.g. 5.5991 unit-rate noise)
    if "." in cleaned and len(cleaned.split(".", 1)[1]) > 2:
        return None
    try:
        val = float(cleaned)
        if 1.0 <= val <= 10_000_000.0:
            return round(val, 2)
    except ValueError:
        pass
    return None


def is_clean_english_title(title: str) -> bool:
    if len(title) < 4 or len(title) > 180:
        return False
    ascii_chars = sum(1 for c in title if ord(c) < 128)
    return (ascii_chars / len(title)) >= 0.85


def flush_batch(indexer_url: str, docs: list[dict]) -> int:
    if not docs:
        return 0
    payload = json.dumps({"documents": docs, "replace_existing": True}).encode("utf-8")
    req = urllib.request.Request(
        f"{indexer_url.rstrip('/')}/ingest_batch",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status // 100 != 2:
            raise RuntimeError(f"ingest_batch failed: HTTP {resp.status}")
    return len(docs)


def stream_wdc_part(part_idx: int, max_products: int, indexer_url: str, allowed_currencies: set[str]) -> int:
    url = f"{WDC_BASE}/part_{part_idx}.gz"
    print(f"Streaming {url} (target: {max_products} products)...")

    # Group properties per source URL (graph), tracking Offer vs non-Offer subjects
    # so DeliveryChargeSpecification / UnitPriceSpecification prices are excluded.
    pages = defaultdict(lambda: {
        "names": [], "descs": [],
        "offer_subjs": set(), "excluded_subjs": set(),
        "prices": [], "currencies": [],
    })
    ingested = 0
    batch: list[dict] = []

    req = urllib.request.Request(url, headers={"User-Agent": "IntentForge-Bootstrap/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        with gzip.GzipFile(fileobj=resp) as gz:
            for raw_line in gz:
                line = raw_line.decode("utf-8", errors="replace")
                parsed = parse_nquad_line(line)
                if not parsed:
                    continue
                subj, pred, obj, graph = parsed
                if not graph.startswith("http"):
                    continue

                p_lower = pred.lower()
                if p_lower == "http://www.w3.org/1999/02/22-rdf-syntax-ns#type":
                    m_obj = URI_RE.match(obj)
                    if m_obj:
                        t_lower = m_obj.group(1).lower()
                        if t_lower.endswith("/offer") or t_lower.endswith("/aggregateoffer"):
                            pages[graph]["offer_subjs"].add(subj)
                        elif "deliverychargespecification" in t_lower or "unitpricespecification" in t_lower:
                            pages[graph]["excluded_subjs"].add(subj)
                elif p_lower.endswith("/name"):
                    val = extract_literal(obj)
                    if val:
                        pages[graph]["names"].append(val)
                elif p_lower.endswith("/description"):
                    val = extract_literal(obj)
                    if val:
                        pages[graph]["descs"].append(val)
                elif p_lower.endswith("/price") or p_lower.endswith("/lowprice"):
                    val = extract_literal(obj)
                    if val:
                        p = parse_price(val)
                        if p is not None:
                            pages[graph]["prices"].append((subj, p))
                elif p_lower.endswith("/pricecurrency"):
                    val = extract_literal(obj)
                    if val and 2 <= len(val.strip()) <= 5:
                        pages[graph]["currencies"].append((subj, val.strip().upper()))

                # Bound memory by periodically draining complete entries
                if len(pages) >= 5000:
                    ingested, batch = drain_pages(pages, batch, indexer_url, ingested, max_products, allowed_currencies)
                    pages.clear()
                    if ingested >= max_products:
                        break

    if ingested < max_products and pages:
        ingested, batch = drain_pages(pages, batch, indexer_url, ingested, max_products, allowed_currencies)

    if batch and ingested < max_products:
        take = batch[: max_products - ingested]
        ingested += flush_batch(indexer_url, take)

    print(f"Finished part_{part_idx}.gz: ingested {ingested} products.")
    return ingested


def drain_pages(pages, batch, indexer_url, ingested, max_products, allowed_currencies):
    for page_url, data in pages.items():
        if ingested + len(batch) >= max_products:
            break
        if not data["names"] or not data["prices"]:
            continue
        title = data["names"][0]
        if not is_clean_english_title(title):
            continue

        offer_subjs = data["offer_subjs"]
        excluded_subjs = data["excluded_subjs"]
        # Prefer prices from explicit Offer/AggregateOffer subjects; skip excluded spec subjects
        valid_prices = [
            (s, p) for (s, p) in data["prices"]
            if s not in excluded_subjs and (not offer_subjs or s in offer_subjs)
        ]
        if not valid_prices:
            continue
        price_subj, price = valid_prices[0]

        valid_currencies = [
            c for (s, c) in data["currencies"]
            if s == price_subj or (s not in excluded_subjs and (not offer_subjs or s in offer_subjs))
        ]
        currency = valid_currencies[0] if valid_currencies else "USD"
        if allowed_currencies and currency not in allowed_currencies:
            continue

        desc = data["descs"][0] if data["descs"] else title
        content = f"{title}. {desc} Price: {currency} {price:.2f}".strip()
        if len(content) > 1200:
            content = content[:1200]
        batch.append(
            {
                "url": page_url,
                "title": title,
                "content": content,
                "timestamp": WDC_CRAWL_EPOCH,
                "authority": 0.65,
                "quality": 0.9,
                "price": price,
                "currency": currency,
            }
        )
        if len(batch) >= 100:
            ingested += flush_batch(indexer_url, batch)
            batch.clear()
            if ingested % 500 == 0:
                print(f"  ingested {ingested}/{max_products}...")
    return ingested, batch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--indexer-url", default="http://localhost:6000")
    parser.add_argument("--max-products", type=int, default=3000)
    parser.add_argument("--parts", type=int, default=1)
    parser.add_argument("--currencies", default=",".join(sorted(DEFAULT_CURRENCIES)))
    args = parser.parse_args()

    allowed_currencies = {c.strip().upper() for c in args.currencies.split(",") if c.strip()}
    total = 0
    for idx in range(args.parts):
        if total >= args.max_products:
            break
        total += stream_wdc_part(idx, args.max_products - total, args.indexer_url, allowed_currencies)
    print(f"Bootstrap complete: {total} products ingested into {args.indexer_url}.")


if __name__ == "__main__":
    main()
