#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
TOKEN="${1:-}"
if [[ -z "$TOKEN" ]]; then
  echo "Usage: $0 <project-runner-authentication-token>" >&2
  exit 1
fi

# Runner tags are configured in the GitLab UI when the project runner is created.
docker compose exec -T static-runner gitlab-runner register \
  --non-interactive \
  --url "https://gitlab.test" \
  --tls-ca-file "/etc/gitlab-runner/certs/lab6.crt" \
  --token "$TOKEN" \
  --name "lab6-static-docker" \
  --executor "docker" \
  --docker-image "alpine:3.22" \
  --docker-privileged \
  --docker-network-mode "kind" \
  --docker-volumes "/cache" \
  --clone-url "https://gitlab.test"

docker compose restart static-runner
echo "Static Docker Runner registered. Check Project > Settings > CI/CD > Runners."
