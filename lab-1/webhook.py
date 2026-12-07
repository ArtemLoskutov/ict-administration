import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

app = FastAPI(title="Alertmanager Webhook Receiver")
LOG_DIR = Path("/var/log/demo")
LOG_DIR.mkdir(parents=True, exist_ok=True)
ALERT_FILE = LOG_DIR / "alertmanager.jsonl"
recent_alerts = []


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/alerts")
async def receive_alert(request: Request):
    payload = await request.json()
    record = {
        "received_at": datetime.now(timezone.utc).isoformat(),
        "status": payload.get("status"),
        "receiver": payload.get("receiver"),
        "alerts": payload.get("alerts", []),
    }
    recent_alerts.insert(0, record)
    del recent_alerts[30:]
    with ALERT_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")
    logging.info("Alertmanager webhook received: %s", record["status"])
    return {"received": True, "alerts": len(record["alerts"])}


@app.get("/", response_class=HTMLResponse)
async def index():
    rows = []
    for event in recent_alerts:
        names = [a.get("labels", {}).get("alertname", "unknown") for a in event.get("alerts", [])]
        rows.append(
            "<tr><td>" + event["received_at"] + "</td><td>" + str(event["status"]) +
            "</td><td>" + ", ".join(names) + "</td></tr>"
        )
    body = "".join(rows) or "<tr><td colspan='3'>Уведомлений пока нет</td></tr>"
    return HTMLResponse(
        "<!doctype html><html lang='ru'><meta charset='utf-8'><title>Webhook receiver</title>"
        "<style>body{font:16px Arial;margin:40px;background:#101827;color:#e5e7eb}"
        "table{border-collapse:collapse;width:100%}td,th{padding:12px;border:1px solid #374151;text-align:left}"
        "th{background:#1f2937}a{color:#60a5fa}</style><h1>Alertmanager webhook</h1>"
        "<p>Локальный получатель уведомлений. Обнови страницу после firing.</p>"
        "<table><tr><th>Время</th><th>Статус</th><th>Алерты</th></tr>" + body + "</table></html>"
    )
