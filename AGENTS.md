# IntentForge Agent Operations Guide

## 1. Keeping Containers & Upstream Search Engines Healthy
- **Pull `searxng/searxng:latest` regularly:** Search engines (DuckDuckGo, Brave, Startpage) frequently change HTML parsers, tokens, and anti-bot checks. An outdated `searxng` image will silently return `0` results (`202` challenges or timeouts) on `if-dev-searxng`, forcing all traffic onto `if-dev-searxng2` (`duckduckgo-onion` over Tor, which biases toward US/EU exit IPs).
- **Rebuild & recreate local services after merges:** Merging PRs into `master` does not update running containers automatically. After merging changes to `crawler`, `indexer`, `intent-engine`, `searxng2`, or `tor`/`tor2`, pull upstream images and rebuild/recreate local services:
  ```powershell
  docker compose -f services/docker-compose.dev.yml --env-file .env pull --ignore-buildable
  docker compose -f services/docker-compose.dev.yml --env-file .env build crawler indexer intent-engine searxng2 tor tor2 cloudflared-origin geolite2-updater
  docker compose -f services/docker-compose.dev.yml --env-file .env up -d --force-recreate --no-deps crawler indexer intent-engine tor tor2 cloudflared-origin searxng searxng2
  ```

## 2. Zero-Downtime Gateway Deploys
- `if-dev-gateway-proxy` (`nginx:alpine` on `:4000`) fronts `gateway` (`:4010`) and standby `gateway-green` (`:4011`).
- Deploy `gateway` changes without dropping live traffic (avoids Cloudflare 520s):
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts/deploy_gateway.ps1
  ```

## 3. Rotating ProtonVPN (`gluetun`) Without Breaking Dependents
- Multiple services share `network_mode: "service:gluetun"`. Recreating `if-dev-gluetun` orphans dependent containers (notably `if-dev-gateway-proxy`).
- Prefer rotating OpenVPN in-place via `gluetun`'s control API instead of recreating the container:
  ```powershell
  '{"status":"stopped"}' | docker exec -i if-dev-gateway curl -s -X PUT -H "Content-Type: application/json" --data-binary "@-" http://127.0.0.1:8000/v1/openvpn/status
  Start-Sleep -Seconds 2
  '{"status":"running"}' | docker exec -i if-dev-gateway curl -s -X PUT -H "Content-Type: application/json" --data-binary "@-" http://127.0.0.1:8000/v1/openvpn/status
  ```
- If `if-dev-gluetun` is ever recreated, recreate `gateway-proxy` (`docker compose -f services/docker-compose.dev.yml --env-file .env up -d --force-recreate gateway-proxy`).

## 4. Affiliate & Commerce Configuration
- Affiliate networks and per-merchant programs live in `services/gateway/data/commerce/` (`affiliate.json`, `affiliate_programs.json`, `networks.json`, `non_merchant_hosts.json`).
- Keep all API keys and publisher IDs in `.env` (gitignored); document variable names only in `.env.example`.
- Use `scripts/sync_vcommission_programs.py` to refresh approved vCommission v2 campaigns and `scripts/ingest_admitad_feed.py` to ingest Admitad YML/XML product feeds into `indexer`.
