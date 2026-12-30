#!/usr/bin/env python3
"""Sync approved vCommission v2 campaigns into services/gateway/data/commerce/affiliate_programs.json.

Reads VCOMMISSION_API_KEY from environment (or .env), queries
https://api.vcommission.com/v2/publisher/campaigns, and upserts per-merchant
entries (id="vcommission_<id>", priority=105) so they rank above Sovrn (100)
and below Cuelinks (110).
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROGRAMS_PATH = ROOT / "services" / "gateway" / "data" / "commerce" / "affiliate_programs.json"
ENV_PATH = ROOT / ".env"


def load_api_key() -> str:
    key = os.environ.get("VCOMMISSION_API_KEY", "").strip()
    if key:
        return key
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("VCOMMISSION_API_KEY="):
                return line.split("=", 1)[1].strip()
    return ""


def normalize_host(preview_url: str) -> str:
    if not preview_url:
        return ""
    u = urllib.parse.urlparse(preview_url.strip())
    host = (u.hostname or "").lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return host


def main() -> int:
    api_key = load_api_key()
    if not api_key:
        print("VCOMMISSION_API_KEY not found in env or .env", file=sys.stderr)
        return 1

    url = f"https://api.vcommission.com/v2/publisher/campaigns?apiKey={urllib.parse.quote(api_key)}&limit=100"
    req = urllib.request.Request(url, headers={"User-Agent": "intentforge-sync/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    if not payload.get("success"):
        print(f"API error: {payload}", file=sys.stderr)
        return 1

    campaigns = payload.get("data", {}).get("campaigns", [])
    data = json.loads(PROGRAMS_PATH.read_text(encoding="utf-8"))
    existing = [p for p in data.get("programs", []) if not str(p.get("id", "")).startswith("vcommission_")]

    added = []
    seen_hosts = set()
    for c in campaigns:
        cid = c.get("id")
        host = normalize_host(c.get("preview_url", ""))
        title = (c.get("title") or host).strip()
        if not cid or not host or "." not in host or host in seen_hosts:
            continue
        seen_hosts.add(host)
        slug = re.sub(r"[^a-z0-9]+", "_", host).strip("_")
        added.append({
            "id": f"vcommission_{cid}_{slug}",
            "name": f"vCommission ({title})",
            "network": "vCommission",
            "host_suffix": host,
            "kind": "wrap",
            "enabled": True,
            "priority": 105,
            "template": f"https://track.vcommission.com/click?campaign_id={cid}&pub_id={{key}}&url={{url}}",
            "params": {
                "p1": "{subid}"
            },
            "key_env": "VCOMMISSION_AFF_ID",
            "param_env": {},
            "disclosed": True,
        })

    # Keep higher-priority Cuelinks (110) first, then vCommission (105), then rest.
    all_programs = existing + added
    all_programs.sort(key=lambda p: p.get("priority", 0), reverse=True)
    data["programs"] = all_programs
    PROGRAMS_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"Synced {len(added)} vCommission merchant programs into {PROGRAMS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
