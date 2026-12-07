import asyncio
import json
import logging
import random
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode


# --- OpenTelemetry setup: FastAPI creates a server span for every request. ---
resource = Resource.create({"service.name": "observability-demo"})
tracer_provider = TracerProvider(resource=resource)
traces_endpoint = "http://jaeger:4318/v1/traces"
tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=traces_endpoint, timeout=5)))
trace.set_tracer_provider(tracer_provider)
tracer = trace.get_tracer("observability-demo")


# --- JSON logging. trace_id is read from the active OpenTelemetry span. ---
LOG_DIR = Path("/var/log/demo")
LOG_DIR.mkdir(parents=True, exist_ok=True)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        span_context = trace.get_current_span().get_span_context()
        trace_id = f"{span_context.trace_id:032x}" if span_context.is_valid else None
        span_id = f"{span_context.span_id:016x}" if span_context.is_valid else None
        data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": trace_id,
            "span_id": span_id,
        }
        event = getattr(record, "event", None)
        if event:
            data["event"] = event
        return json.dumps(data, ensure_ascii=False)


logger = logging.getLogger("demo-service")
logger.setLevel(logging.INFO)
logger.handlers.clear()
logger.propagate = False
formatter = JsonFormatter()
console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)
file_handler = logging.FileHandler(LOG_DIR / "app.jsonl", encoding="utf-8")
file_handler.setFormatter(formatter)
logger.addHandler(console_handler)
logger.addHandler(file_handler)


# --- Prometheus RED metrics. /metrics and /health are intentionally excluded. ---
REQUESTS = Counter(
    "http_requests_total",
    "Total HTTP requests handled by the demo service",
    ["method", "path", "status"],
)
DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0, 5.0, 10.0),
)

app = FastAPI(title="Observability Demo", version="1.0.0")


@app.middleware("http")
async def collect_http_metrics(request: Request, call_next):
    path = request.url.path
    if path in {"/metrics", "/health"}:
        return await call_next(request)

    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        elapsed = time.perf_counter() - start
        REQUESTS.labels(request.method, path, str(status_code)).inc()
        DURATION.labels(request.method, path).observe(elapsed)


@app.get("/", response_class=HTMLResponse)
async def index():
    return (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/api/error")
async def create_error():
    span = trace.get_current_span()
    span.set_attribute("demo.scenario", "error")
    span.set_status(Status(StatusCode.ERROR, "Synthetic error triggered by lab button"))
    logger.error("Synthetic HTTP 500 error", extra={"event": "synthetic_error"})
    return JSONResponse(
        status_code=500,
        content={"status": "error", "message": "Это тестовая ошибка HTTP 500"},
    )


@app.post("/api/slow")
async def create_delay():
    delay = random.uniform(1.5, 2.5)
    with tracer.start_as_current_span("slow-dependency") as span:
        span.set_attribute("demo.scenario", "slow")
        span.set_attribute("demo.delay_seconds", round(delay, 3))
        logger.warning(
            f"Synthetic slow operation started; delay={delay:.2f}s",
            extra={"event": "slow_operation"},
        )
        await asyncio.sleep(delay)
    logger.info("Synthetic slow operation completed", extra={"event": "slow_completed"})
    return {"status": "ok", "delay_seconds": round(delay, 2)}


@app.get("/api/ping")
async def ping():
    # This tiny endpoint is used by /api/load to generate internal traffic.
    return {"status": "ok"}


@app.post("/api/load")
async def create_load():
    request_count = 80
    limits = httpx.Limits(max_connections=100, max_keepalive_connections=30)
    async with httpx.AsyncClient(timeout=20.0, limits=limits) as client:
        results = await asyncio.gather(
            *(
                client.get("http://127.0.0.1:8000/api/ping")
                for _ in range(request_count)
            ),
            return_exceptions=True,
        )

    successful = sum(
        1 for result in results if isinstance(result, httpx.Response) and result.status_code == 200
    )
    failed = request_count - successful
    logger.info(
        f"Load scenario completed: {successful}/{request_count} internal requests succeeded",
        extra={"event": "load_test"},
    )
    return {"status": "ok", "requests_sent": request_count, "successful": successful, "failed": failed}


# Adds an automatic root HTTP span to every incoming FastAPI request.
FastAPIInstrumentor.instrument_app(app, excluded_urls="/metrics,/health")


@app.on_event("shutdown")
def shutdown_tracing():
    tracer_provider.shutdown()
