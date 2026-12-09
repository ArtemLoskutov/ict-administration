#!/usr/bin/env bash
set -Eeuo pipefail

if [[ ! -f .env ]]; then
  echo "Copy .env.example to .env and fill the required values first."
  exit 1
fi

docker compose config -q
docker compose pull n8n github-mcp filesystem-mcp
docker compose up -d n8n github-mcp filesystem-mcp

echo
docker compose ps
echo
echo "Core stack is up. Start monitoring later with: bash scripts/start-monitoring.sh"
