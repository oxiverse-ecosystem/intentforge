#!/bin/sh
set -u

targets="${WATCH_TARGETS:-${WATCH_TARGET:-if-dev-cloudflared}}"
url="${WATCH_URL:-https://api.oxiverse.com/health}"
fails=0
echo "watchdog started for $targets -> $url"

while true; do
  code=$(wget -q -O /dev/null -S --timeout=10 -U "Mozilla/5.0" "$url" 2>&1 | grep -m1 "HTTP/" | awk '{print $2}')
  [ -z "$code" ] && code=000
  if [ "$code" = "200" ]; then
    fails=0
  else
    fails=$((fails + 1))
    echo "probe failed ($code), streak=$fails"
  fi
  if [ "$fails" -ge 3 ]; then
    echo "restarting $targets after 3 failed probes"
    for t in $targets; do
      docker restart "$t" || true
      sleep 2
    done
    fails=0
    sleep 90
  fi
  sleep 30
done
