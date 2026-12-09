#!/usr/bin/env python3

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
LOG_FILE = ROOT_DIR / "logs.json"
ES_URL = os.getenv("ES_URL", "http://localhost:9200").rstrip("/")
WRITE_ALIAS = "app-logs-write"

def main() -> int:
    try:
        with LOG_FILE.open("r", encoding="utf-8") as file:
            records = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        print(f"Cannot read {LOG_FILE}: {error}", file=sys.stderr)
        return 1

    if not isinstance(records, list) or not records:
        print("logs.json must contain a non-empty JSON array", file=sys.stderr)
        return 1

    bulk_lines = []
    for record in records:
        if not isinstance(record, dict):
            print("Every log entry must be a JSON object", file=sys.stderr)
            return 1
        bulk_lines.append(json.dumps({"index": {"_index": WRITE_ALIAS}}, ensure_ascii=False))
        bulk_lines.append(json.dumps(record, ensure_ascii=False))

    payload = ("\n".join(bulk_lines) + "\n").encode("utf-8")
    request = urllib.request.Request(
        f"{ES_URL}/_bulk?refresh=wait_for",
        data=payload,
        headers={"Content-Type": "application/x-ndjson"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        print(f"Bulk API returned HTTP {error.code}:\n{body}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError) as error:
        print(f"Cannot reach Elasticsearch at {ES_URL}: {error}", file=sys.stderr)
        return 1

    errors = result.get("errors", False)
    items = result.get("items", [])
    successful = sum(1 for item in items if item.get("index", {}).get("status", 500) < 300)
    failed = len(items) - successful

    print(f"Sent: {len(records)}; indexed: {successful}; failed: {failed}")
    if errors:
        for item in items:
            details = item.get("index", {})
            if details.get("error"):
                print(json.dumps(details, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    print(f"Write target: alias '{WRITE_ALIAS}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
