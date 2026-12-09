#!/usr/bin/env bash
set -Eeuo pipefail

fail() { echo "ERROR: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || fail "Missing command: $1"; }

need docker
need kind
need kubectl
need openssl
need curl
need git

docker info >/dev/null 2>&1 || fail "Docker Engine is not running or current user cannot access it."
docker compose version >/dev/null 2>&1 || fail "Docker Compose plugin is missing."

mem_kb=$(awk '/MemTotal/ {print $2}' /proc/meminfo)
mem_gb=$((mem_kb / 1024 / 1024))
free_kb=$(df -Pk . | awk 'NR==2 {print $4}')
free_gb=$((free_kb / 1024 / 1024))

echo "Docker: $(docker --version)"
echo "Compose: $(docker compose version --short)"
echo "kind: $(kind version | head -n1)"
echo "kubectl: $(kubectl version --client -o yaml | awk '/gitVersion:/ {print $2; exit}')"
echo "RAM: ${mem_gb} GiB"
echo "Free disk in current filesystem: ${free_gb} GiB"

if (( mem_gb < 12 )); then
  echo "WARNING: this complete stack is memory-heavy. 16 GiB RAM is recommended; with less than 12 GiB, start GitLab first and add services gradually." >&2
fi
if (( free_gb < 35 )); then
  echo "WARNING: GitLab image and persistent data can consume substantial disk space; 35 GiB free is recommended." >&2
fi

echo "Preflight passed."
