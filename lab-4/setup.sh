#!/usr/bin/env bash
set -Eeuo pipefail

ES_URL="${ES_URL:-http://localhost:9200}"

printf 'Waiting for Elasticsearch at %s' "$ES_URL"
ready=0
for _ in $(seq 1 60); do
  if curl -fsS "$ES_URL" >/dev/null 2>&1; then
    ready=1
    break
  fi
  printf '.'
  sleep 2
done
printf '\n'
if [ "$ready" -ne 1 ]; then
  echo 'Elasticsearch did not become available. Check: docker compose logs elasticsearch' >&2
  exit 1
fi

echo '[1/4] Creating ILM policy...'
curl -fsS -X PUT "$ES_URL/_ilm/policy/app-logs-policy" \
  -H 'Content-Type: application/json' \
  --data-binary @- <<'JSON'
{
  "policy": {
    "phases": {
      "hot": {
        "actions": {
          "rollover": {
            "max_docs": 10
          }
        }
      },
      "delete": {
        "min_age": "1d",
        "actions": {
          "delete": {}
        }
      }
    }
  }
}
JSON
printf '\n'

echo '[2/4] Creating index template...'
curl -fsS -X PUT "$ES_URL/_index_template/app-logs-template" \
  -H 'Content-Type: application/json' \
  --data-binary @- <<'JSON'
{
  "index_patterns": ["app-logs-*"],
  "priority": 200,
  "template": {
    "settings": {
      "number_of_shards": 1,
      "number_of_replicas": 1,
      "refresh_interval": "1s",
      "index.lifecycle.name": "app-logs-policy",
      "index.lifecycle.rollover_alias": "app-logs-write"
    },
    "mappings": {
      "properties": {
        "timestamp": { "type": "date" },
        "level": { "type": "keyword" },
        "service": { "type": "keyword" },
        "message": { "type": "text" },
        "trace_id": { "type": "keyword" }
      }
    }
  }
}
JSON
printf '\n'

echo '[3/4] Setting a short ILM polling interval (10 seconds)...'
curl -fsS -X PUT "$ES_URL/_cluster/settings" \
  -H 'Content-Type: application/json' \
  -d '{"persistent":{"indices.lifecycle.poll_interval":"10s"}}'
printf '\n'

echo '[4/4] Bootstrapping the first write index and alias...'
if curl -fsS "$ES_URL/_alias/app-logs-write" >/dev/null 2>&1; then
  echo 'Alias app-logs-write already exists; keeping the current write index.'
else
  curl -fsS -X PUT "$ES_URL/app-logs-000001" \
    -H 'Content-Type: application/json' \
    -d '{"aliases":{"app-logs-write":{"is_write_index":true}}}'
  printf '\n'
fi

echo
echo 'Elasticsearch setup completed.'
echo 'Next: python3 load-logs.py'
