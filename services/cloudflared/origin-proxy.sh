#!/bin/sh
set -eu

# Primary path: direct container-to-container to the gateway via the
# `gluetun` service DNS name (both composes name the service `gluetun`;
# dev container is if-dev-gluetun, prod is if-gluetun — Docker DNS answers
# all of these on the shared bridge network). socat re-resolves the name
# on every connection, so a gateway restart self-heals.
#
# Why not the host-published port? The previous target
# (host.docker.internal:4000, i.e. the host port published on the gluetun
# container) is dead in practice: with gluetun owning the network
# namespace and VPN (tun0) routing, the Docker Desktop port-publish
# return path is dropped, so connections hang/reset. Presented to
# cloudflared as origin EOF -> public 502. Verified 2026-12-08:
# wget http://gluetun:4000/health -> OK, via host port -> no response.
target=""
for cand in gluetun if-dev-gluetun if-gluetun; do
  if getent ahostsv4 "$cand" >/dev/null 2>&1; then
    target="$cand"
    break
  fi
done

if [ -z "$target" ]; then
  # Fallback: host-published gateway port via the host gateway address.
  host=$(getent ahostsv4 host.docker.internal 2>/dev/null | awk 'NR==1 {print $1}' || true)
  if [ -z "$host" ]; then
    host=$(ip route 2>/dev/null | awk '/default/ {print $3; exit}' || true)
  fi
  if [ -z "$host" ]; then
    host=$(getent hosts host.docker.internal 2>/dev/null | awk 'NR==1 {print $1}' || true)
  fi
  [ -n "$host" ] || host=127.0.0.1
  case "$host" in
    *:*) host="[$host]" ;;
  esac
  target="$host"
fi

echo "origin proxy listening on :4000 -> $target:4000"
exec socat TCP6-LISTEN:4000,fork,reuseaddr,ipv6only=0 TCP:"$target":4000
