#!/usr/bin/env bash
set -Eeuo pipefail

docker compose --profile monitoring pull prometheus grafana
docker compose --profile monitoring up -d prometheus grafana

echo
docker compose ps
