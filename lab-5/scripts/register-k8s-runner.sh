#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
TOKEN="${1:-}"
if [[ -z "$TOKEN" ]]; then
  echo "Usage: $0 <project-runner-authentication-token>" >&2
  exit 1
fi

kubectl config use-context kind-lab6 >/dev/null
kubectl apply -f k8s/runner-rbac.yaml

KUBE_TOKEN="$(kubectl -n gitlab-runner create token gitlab-runner --duration=24h)"
CONTROL_PLANE_IP="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' lab6-control-plane)"
NGINX_IP="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' lab6-nginx)"

if [[ -z "$CONTROL_PLANE_IP" || -z "$NGINX_IP" ]]; then
  echo "Could not detect kind control-plane or nginx container IP." >&2
  exit 1
fi

kubectl config view --minify --raw -o jsonpath='{.clusters[0].cluster.certificate-authority-data}' \
  | base64 -d > runners/k8s-ca.crt
chmod 600 runners/k8s-ca.crt

cat > runners/k8s-config.toml <<TOML
concurrent = 4
check_interval = 3

[[runners]]
  name = "lab6-dynamic-kubernetes"
  url = "https://gitlab.test"
  token = "${TOKEN}"
  tls-ca-file = "/etc/gitlab-runner/certs/lab6.crt"
  executor = "kubernetes"
  clone_url = "https://gitlab.test"

  [runners.kubernetes]
    host = "https://${CONTROL_PLANE_IP}:6443"
    bearer_token = "${KUBE_TOKEN}"
    ca_file = "/etc/gitlab-runner/k8s-ca.crt"
    namespace = "gitlab-runner"
    image = "python:3.12-alpine"
    privileged = false
    poll_timeout = 600
    cleanup_grace_period_seconds = 10
    cpu_request = "100m"
    cpu_limit = "1000m"
    memory_request = "128Mi"
    memory_limit = "1Gi"

    [[runners.kubernetes.host_aliases]]
      ip = "${NGINX_IP}"
      hostnames = ["gitlab.test"]
TOML
chmod 600 runners/k8s-config.toml

docker compose --profile k8s-runner up -d k8s-runner
echo "Kubernetes Runner config created. Token lifetime: 24 hours."
echo "Check it with: docker compose logs -f k8s-runner"
echo "Observe job pods with: kubectl get pods -n gitlab-runner -w"
