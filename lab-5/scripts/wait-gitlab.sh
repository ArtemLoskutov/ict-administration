#!/usr/bin/env bash
set -Eeuo pipefail

URL="https://gitlab.test/-/health"
echo "Waiting for GitLab health endpoint..."
for attempt in $(seq 1 120); do
  code=$(curl -ksS -o /dev/null -w '%{http_code}' "$URL" || true)
  if [[ "$code" == "200" ]]; then
    echo "GitLab is ready."
    exit 0
  fi
  printf '.'
  sleep 5
done
echo "GitLab did not become ready. Inspect: docker compose logs --tail=200 gitlab" >&2
exit 1
