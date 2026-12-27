#!/bin/sh
set -eu

# Localhost access to services that live inside gluetun's network namespace.
#
# Why this exists: those services bind inside gluetun's netns, and Docker
# Desktop's Windows-side forwarders for ports published by the `gluetun`
# container go stale — the socket still accepts, then closes with an empty
# reply, and the request never reaches the VM (gluetun's INPUT counters do
# not move). Verified 2026-12-09: from the VM host netns
# `curl 127.0.0.1:4000/health` -> 200, from Windows -> empty reply, while a
# freshly published bridge port works fine. So: run this container on the
# normal bridge network (a published port that Docker Desktop creates fresh)
# and socat the traffic container-to-container to gluetun.
#
# TARGET_HOST is a Docker DNS name, re-resolved on every connection, so a
# gateway/gluetun restart self-heals without recreating this container.
#
# MAPS is a comma-separated list of LISTEN_PORT:TARGET_PORT pairs. Add more
# entries (and the matching `ports:` mapping in docker-compose.dev.yml) to
# expose extra VPN-netns services, e.g. "4001:4000,8089:8080".
MAPS="${MAPS:-4001:4000}"
TARGET_HOST="${TARGET_HOST:-gluetun}"

pids=""
for map in $(printf '%s' "$MAPS" | tr ',' ' '); do
  listen_port="${map%%:*}"
  target_port="${map##*:}"
  [ -n "$listen_port" ] && [ -n "$target_port" ] || {
    echo "malformed MAPS entry: $map" >&2
    exit 1
  }
  echo "port-forward listening on :$listen_port -> $TARGET_HOST:$target_port"
  socat "TCP-LISTEN:$listen_port,fork,reuseaddr" "TCP:$TARGET_HOST:$target_port" &
  pids="$pids $!"
done

# socat children forked per connection are reaped by socat itself; on TERM/INT
# take the listeners down so `docker stop` is clean.
trap 'kill $pids 2>/dev/null || true' TERM INT
wait
