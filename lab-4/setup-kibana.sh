#!/usr/bin/env bash
set -Eeuo pipefail

KIBANA_URL="${KIBANA_URL:-http://localhost:5601}"

printf 'Waiting for Kibana at %s' "$KIBANA_URL"
ready=0
for _ in $(seq 1 60); do
  if curl -fsS "$KIBANA_URL/api/status" >/dev/null 2>&1; then
    ready=1
    break
  fi
  printf '.'
  sleep 2
done
printf '\n'
if [ "$ready" -ne 1 ]; then
  echo 'Kibana did not become available. Check: docker compose logs kibana' >&2
  exit 1
fi

if curl -fsS "$KIBANA_URL/api/data_views" | grep -Fq 'app-logs-*'; then
  echo 'Data view app-logs-* already exists.'
else
  echo 'Creating Kibana data view...'
  curl -fsS -X POST "$KIBANA_URL/api/data_views/data_view" \
    -H 'kbn-xsrf: true' \
    -H 'Content-Type: application/json' \
    --data-binary @- <<'JSON'
{
  "data_view": {
    "name": "Application logs",
    "title": "app-logs-*",
    "timeFieldName": "timestamp"
  }
}
JSON
  printf '\n'
fi

echo 'Open Kibana > Discover and select the "Application logs" data view.'
