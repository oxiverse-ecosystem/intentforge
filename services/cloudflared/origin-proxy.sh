#!/bin/sh
set -eu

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

echo "origin proxy listening on :4000 -> $host:4000"
exec socat TCP6-LISTEN:4000,fork,reuseaddr,ipv6only=0 TCP:"$host":4000
