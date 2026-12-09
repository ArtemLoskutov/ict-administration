#!/usr/bin/env bash
set -Eeuo pipefail
docker compose down
echo "Containers stopped. Named volumes were preserved."
