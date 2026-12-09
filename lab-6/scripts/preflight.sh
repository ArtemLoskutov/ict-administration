#!/usr/bin/env bash
set -Eeuo pipefail

echo "Checking local environment..."

for command in docker curl openssl python3; do
  if ! command -v "$command" >/dev/null 2>&1; then
    echo "Missing command: $command"
    exit 1
  fi
done

docker compose version
docker info >/dev/null

if [[ ! -f .env ]]; then
  echo "Missing .env. Run: cp .env.example .env"
  exit 1
fi

if ! grep -q '^N8N_ENCRYPTION_KEY=.' .env; then
  echo "N8N_ENCRYPTION_KEY is not set in .env"
  exit 1
fi

if ! grep -q '^GITHUB_TOKEN=github_pat_' .env; then
  echo "GITHUB_TOKEN is not set to a fine-grained PAT in .env"
  exit 1
fi

if grep -q 'REPLACE' .env; then
  echo "Replace all placeholder values in .env before starting."
  exit 1
fi

mkdir -p data/reports

echo
echo "RAM:"
free -h || true

echo
echo "Disk:"
df -h .

echo
echo "Preflight passed."
