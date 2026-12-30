#!/usr/bin/env python3
"""
Ingest Admitad YML/XML product feeds into IntentForge's local Tantivy indexer
so /shopping and /search return real merchant offers with verified prices.

Supports two feed sources:
  1. Direct XML/YML feed URLs via --feed-url or ADMITAD_FEED_URLS (comma-separated)
  2. Auto-discovery via Admitad Publisher OAuth2 API using ADMITAD_CLIENT_ID,
     ADMITAD_CLIENT_SECRET, and ADMITAD_PID (e.g. PID2640124).

Usage:
  python scripts/ingest_admitad_feed.py --max-products 10000
  python scripts/ingest_admitad_feed.py --feed-url "https://export.admitad.com/..."
"""

import argparse
import base64
import gzip
import io
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


def load_dotenv(path=".env"):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def fetch_admitad_token(client_id: str, client_secret: str) -> str:
    creds = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    body = urllib.parse.urlencode(
        {"grant_type": "client_credentials", "client_id": client_id, "scope": "websites advcampaigns_for_website"}
    ).encode()
    req = urllib.request.Request(
        "https://api.admitad.com/token/",
        data=body,
        headers={
            "Authorization": f"Basic {creds}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
        return data["access_token"]


def discover_feed_urls(client_id: str, client_secret: str, pid: str) -> list[str]:
    token = fetch_admitad_token(client_id, client_secret)
    w_req = urllib.request.Request(
        "https://api.admitad.com/websites/?limit=50",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(w_req, timeout=20) as resp:
        websites = json.loads(resp.read().decode()).get("results", [])

    website_ids = [w["id"] for w in websites if w.get("status") == "active" and w.get("id")]
    if not website_ids:
        fallback = re.sub(r"^PID", "", pid.strip(), flags=re.IGNORECASE)
        if fallback:
            website_ids = [fallback]

    feeds = []
    for wid in website_ids:
        url = f"https://api.admitad.com/advcampaigns/website/{wid}/?limit=200&connection_status=active"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
        for camp in data.get("results", []):
            for link in camp.get("products_xml_link") or []:
                if isinstance(link, str) and link.startswith("http"):
                    feeds.append(link)
            if isinstance(camp.get("products_xml_link"), str) and camp["products_xml_link"].startswith("http"):
                feeds.append(camp["products_xml_link"])
    return list(dict.fromkeys(feeds))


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
    with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.loads(resp.read().decode())
        return int(res.get("indexed", len(batch)))


def stream_yml_feed(feed_url: str, max_products: int, indexer_url: str) -> int:
    req = urllib.request.Request(feed_url, headers={"User-Agent": "IntentForge-FeedIngester/1.0"})
    now_ts = int(time.time())
    ingested = 0
    batch = []

    with urllib.request.urlopen(req, timeout=60) as resp:
        raw_stream = resp
        if feed_url.lower().endswith(".gz") or resp.headers.get("Content-Encoding", "").lower() == "gzip":
            raw_stream = gzip.GzipFile(fileobj=io.BytesIO(resp.read()))

        context = ET.iterparse(raw_stream, events=("end",))
        for _event, elem in context:
            if elem.tag.lower() != "offer":
                continue
            if ingested >= max_products:
                elem.clear()
                break
            if elem.attrib.get("available", "true").lower() == "false":
                elem.clear()
                continue

            url = (elem.findtext("url") or "").strip()
            name = (elem.findtext("name") or elem.findtext("model") or "").strip()
            price_raw = (elem.findtext("price") or "").strip().replace(",", "")
            currency = (elem.findtext("currencyId") or "INR").strip().upper()
            vendor = (elem.findtext("vendor") or "").strip()
            desc = (elem.findtext("description") or "").strip()

            if not url or not name or not price_raw:
                elem.clear()
                continue
            try:
                price = float(price_raw)
            except ValueError:
                elem.clear()
                continue
            if price <= 0 or price > 10_000_000:
                elem.clear()
                continue

            title = f"{vendor} {name}".strip() if vendor and vendor.lower() not in name.lower() else name
            content = f"{title}. {desc} Price: {currency} {price:.2f}".strip()[:1200]
            batch.append(
                {
                    "url": url,
                    "title": title[:300],
                    "content": content,
                    "timestamp": now_ts,
                    "authority": 0.72,
                    "quality": 0.92,
                    "price": price,
                    "currency": currency,
                }
            )
            elem.clear()

            if len(batch) >= 100:
                take = batch[: max_products - ingested]
                ingested += flush_batch(indexer_url, take)
                batch.clear()
                if ingested % 500 == 0:
                    print(f"  ingested {ingested}/{max_products}...")

    if batch and ingested < max_products:
        take = batch[: max_products - ingested]
        ingested += flush_batch(indexer_url, take)

    return ingested


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--indexer-url", default="http://localhost:6000")
    parser.add_argument("--feed-url", action="append", default=[])
    parser.add_argument("--max-products", type=int, default=10000)
    args = parser.parse_args()

    feeds = [u.strip() for u in args.feed_url if u.strip()]
    if not feeds:
        env_urls = os.environ.get("ADMITAD_FEED_URLS", "")
        feeds = [u.strip() for u in env_urls.split(",") if u.strip()]

    if not feeds:
        cid = os.environ.get("ADMITAD_CLIENT_ID", "").strip()
        csec = os.environ.get("ADMITAD_CLIENT_SECRET", "").strip()
        pid = os.environ.get("ADMITAD_PID", "").strip()
        if cid and csec and pid:
            print(f"Discovering Admitad XML feeds for {pid}...")
            feeds = discover_feed_urls(cid, csec, pid)

    if not feeds:
        print("No Admitad feed URLs configured. Set ADMITAD_FEED_URLS or ADMITAD_CLIENT_ID/ADMITAD_CLIENT_SECRET/ADMITAD_PID.")
        return

    total = 0
    for feed in feeds:
        if total >= args.max_products:
            break
        print(f"Streaming Admitad feed: {feed}")
        total += stream_yml_feed(feed, args.max_products - total, args.indexer_url)

    print(f"Admitad feed ingest complete: {total} products ingested into {args.indexer_url}.")


if __name__ == "__main__":
    main()
