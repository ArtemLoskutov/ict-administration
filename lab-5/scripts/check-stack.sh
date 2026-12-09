#!/usr/bin/env bash
set -Eeuo pipefail

check() {
  local label="$1" url="$2" expected="$3"
  local code
  code=$(curl -ksS -o /dev/null -w '%{http_code}' "$url" || true)
  printf '%-24s %-8s %s\n' "$label" "$code" "$url"
  [[ "$code" == "$expected" ]] || return 1
}

check "GitLab" "https://gitlab.test/users/sign_in" "200"
check "Registry" "https://gitlab.test:5050/v2/" "401"
check "Keycloak" "http://auth.test:8080/realms/lab6/.well-known/openid-configuration" "200"
check "Grafana" "http://localhost:3000/api/health" "200"
check "Prometheus" "http://localhost:9090/-/ready" "200"

echo "Basic endpoint checks passed. A 401 from the registry /v2/ endpoint is expected before docker login."
