# Exposing IntentForge with a Cloudflare Tunnel

`cloudflared` runs as an **opt-in Docker Compose service** (`profile: tunnel`). It shares the gluetun network namespace, so tunnel traffic egresses through the VPN and the origin URL is `http://localhost:4000` — not `http://gateway:4000` (service-name DNS does not resolve inside a shared netns).

Official docs used: [Set up Cloudflare Tunnel](https://developers.cloudflare.com/tunnel/get-started/) and [Tunnel run parameters](https://developers.cloudflare.com/tunnel/reference/run-parameters/) (`TUNNEL_TOKEN` is the supported environment variable for `tunnel run`).

## 1. Create the tunnel and get a token

1. Log in to the [Cloudflare dashboard](https://dash.cloudflare.com/) → **Networking** → **Tunnels** → **Create a tunnel**.
2. Name it (for example `intentforge-dev`).
3. Under **Setup Environment**, choose **Docker**. The install command shown contains the tunnel token — copy the token value.
4. Leave the tunnel page open until the connector reports **Healthy**.

A domain managed by Cloudflare is required for a public hostname.

## 2. Put the token in `.env`

In the repo root `.env` (git-ignored), add or replace:

```
TUNNEL_TOKEN=<paste the token from step 1>
```

Never commit this value — it authorizes a connector to your tunnel. To rotate it later, regenerate the token in the dashboard, update `.env`, and recreate the container.

## 3. Add the public hostname route

In the tunnel's **Routes** tab → **Add route** → **Published application**:

- **Hostname:** your chosen subdomain, e.g. `search.example.com`
- **Service URL:** `http://localhost:4000` ← important, see the netns note above
- (optional) **Origin Server Name:** leave blank for plain HTTP origin

Cloudflare creates the proxied CNAME automatically for a hostname on a zone in your account. If you use a different zone, add a CNAME to `<TUNNEL_ID>.cfargotunnel.com` yourself.

## 4. Start the connector

Run from the `services/` directory (relative `../.env` paths depend on it):

```bash
# Dev
cd services
docker compose -f docker-compose.dev.yml --profile tunnel up -d cloudflared
docker logs -f if-dev-cloudflared

# Prod equivalent
docker compose -f docker-compose.prod.yml --profile tunnel up -d cloudflared
docker logs -f if-cloudflared
```

A healthy connector logs `Registered tunnel connection`; the dashboard also flips the tunnel to **Healthy**.

Verify from outside your network:

```bash
curl https://search.example.com/health    # expect OK
curl 'https://search.example.com/search/fast?q=test&limit=3'
```

## 5. Protect it before inviting testers

The search endpoints are public by design. `/goals`, `/shopping` and `/commerce/extract` require the `x-api-key` header and must stay behind Cloudflare Access or an API gateway if you expose them.

For a small set of real testers, add a Cloudflare **Access application** for the hostname with an email/PIN policy (Zero Trust → Access → Applications). That keeps the gateway auth model unchanged while limiting who can reach it. Cloudflare also applies WAF and DDoS protection in front of the origin.

## Tunnel networking

`cloudflared` runs on the normal Docker bridge network, **not** in gluetun's network namespace. Gluetun rotates the VPN periodically, and that briefly blocked the tunnel's QUIC/UDP (and later TCP) connections, producing 502/530/1033 until the connector was restarted.

The dashboard route stays `http://localhost:4000`. Because cloudflared is now on the bridge, a `cloudflared-origin` sidecar shares cloudflared's network namespace and listens on `localhost:4000`, forwarding to the gateway's published host port. For a remotely-managed tunnel the route's Service URL is configured in the dashboard, not a local config file[5], so this sidecar avoids asking you to change the dashboard entry.

## Automatic recovery

Error 1033 means Cloudflare cannot find a healthy `cloudflared` instance for the hostname; Cloudflare recommends checking whether the tunnel is Active/Healthy/Down/Degraded and reviewing connector logs and firewall rules.[1][4] One connector normally makes four connections for high availability, and replicas are Cloudflare's recommended failover mechanism.[2] This stack intentionally does **not** run replicas; instead it uses a local watchdog:

- `cloudflared-watchdog` (same `tunnel` profile) polls `https://api.oxiverse.com/health` every 30s.
- Three consecutive non-200 responses trigger `docker restart <cloudflared container>`, followed by a 90s cooldown.
- It mounts `/var/run/docker.sock` so it can issue the restart; only enable the profile on a host you control.

Limit: the watchdog lives inside Docker, so it cannot recover from Docker Desktop itself being stopped. In that case start Docker; the stack's restart policies bring the containers back. A second connector on another host would cover host-level failure, but replicas were explicitly not wanted here.

## Troubleshooting

- `cloudflared` already forces `--protocol http2`; Cloudflare documents `protocol`, `retries` and `grace-period` as run parameters, and warns that retry backoff is already exponential.[3]
- **502 at the hostname:** the route Service URL must be `http://localhost:4000`; `http://gateway:4000` will not resolve in the shared netns. Confirm the gateway itself responds with `curl -s http://localhost:4000/health` from the `gluetun` container.
- **`TUNNEL_TOKEN` not applied:** compose reads `../.env` via `env_file` because it is invoked from `services/`; check with `docker exec if-dev-cloudflared printenv TUNNEL_TOKEN` (prints the value — avoid pasting it anywhere).
- **Recreating `gluetun` orphans netns sharers:** after changing gluetun, force-recreate `cloudflared` and other `network_mode: service:gluetun` containers, then re-check `docker exec <c> readlink /proc/self/ns/net`.
- **Stop exposing:** `docker compose -f docker-compose.dev.yml --profile tunnel stop cloudflared` (or remove the `tunnel` profile start). No other service is affected; the stack does not start cloudflared by default.

## Sources

[1] https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1033
[2] https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-availability
[3] https://developers.cloudflare.com/tunnel/reference/run-parameters
[4] https://developers.cloudflare.com/tunnel/troubleshooting
[5] https://developers.cloudflare.com/tunnel/troubleshooting/https-origins
