#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

command -v docker >/dev/null || { echo "docker is required" >&2; exit 1; }
command -v kind >/dev/null || { echo "kind is required" >&2; exit 1; }
command -v kubectl >/dev/null || { echo "kubectl is required" >&2; exit 1; }

# kind reuses this Docker network. A fixed subnet makes the local access rule predictable.
if ! docker network inspect kind >/dev/null 2>&1; then
  docker network create --driver bridge --subnet 172.29.0.0/16 kind >/dev/null
fi

if ! kind get clusters | grep -qx lab6; then
  kind create cluster --name lab6 --config k8s/kind-config.yaml --image kindest/node:v1.35.0 --wait 180s
else
  echo "kind cluster lab6 already exists; keeping it."
fi

kubectl config use-context kind-lab6 >/dev/null

GATEWAY="$(docker network inspect kind --format '{{(index .IPAM.Config 0).Gateway}}')"
if [[ -z "$GATEWAY" ]]; then
  echo "Could not detect the kind Docker network gateway." >&2
  exit 1
fi
sed "s/__KIND_GATEWAY__/${GATEWAY}/g" nginx/default.conf.template > nginx/default.conf

mkdir -p nginx/certs runners
if [[ ! -f nginx/certs/lab6.crt || ! -f nginx/certs/lab6.key ]]; then
  openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
    -keyout nginx/certs/lab6.key \
    -out nginx/certs/lab6.crt \
    -subj "/CN=gitlab.test" \
    -addext "subjectAltName=DNS:gitlab.test,IP:127.0.0.1"
  chmod 600 nginx/certs/lab6.key
fi

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example. Change the demo passwords before starting."
fi

printf '\nkind network gateway: %s\n' "$GATEWAY"
printf 'nginx access rule rendered into nginx/default.conf\n'
printf 'Hosts file entries required:\n'
printf '127.0.0.1 gitlab.test auth.test\n'
printf '\nPreparation complete. Next run: docker compose config -q\n'
