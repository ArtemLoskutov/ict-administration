#!/usr/bin/env bash
set -Eeuo pipefail

read -r -p "GitHub owner: " OWNER
read -r -p "Repository: " REPO
read -r -p "Release version (e.g. v1.0.0): " VERSION
read -r -p "Requested by [devops-student]: " REQUESTED_BY
REQUESTED_BY="${REQUESTED_BY:-devops-student}"

PAYLOAD="$(python3 -c 'import json,sys; print(json.dumps({"owner":sys.argv[1],"repo":sys.argv[2],"release_version":sys.argv[3],"requested_by":sys.argv[4],"release_notes":"Local lab release review"}))' "$OWNER" "$REPO" "$VERSION" "$REQUESTED_BY")"

curl -i -X POST "http://localhost:5678/webhook/release-review" \
  -H "Content-Type: application/json" \
  -d "$PAYLOAD"
