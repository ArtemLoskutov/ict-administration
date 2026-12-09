#!/usr/bin/env bash
set -Eeuo pipefail

ES_URL="${ES_URL:-http://localhost:9200}"

echo 'Waiting up to 90 seconds for ILM rollover...'
rolled=0
for _ in $(seq 1 45); do
  if curl -fsS "$ES_URL/_cat/indices/app-logs-*?h=index" 2>/dev/null | grep -q 'app-logs-000002'; then
    echo 'Rollover detected.'
    rolled=1
    break
  fi
  sleep 2
done
if [ "$rolled" -ne 1 ]; then
  echo 'Rollover was not detected. Check document count and ILM state.' >&2
fi

echo
echo 'Indices:'
curl -fsS "$ES_URL/_cat/indices/app-logs-*?v"
echo
echo 'Write alias:'
curl -fsS "$ES_URL/_cat/aliases/app-logs-write?v"
echo
echo 'ILM status of the first index:'
curl -fsS "$ES_URL/app-logs-000001/_ilm/explain?pretty"
echo

if [ "$rolled" -ne 1 ]; then
  exit 1
fi
