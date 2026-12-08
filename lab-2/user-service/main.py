import json
import os
from datetime import datetime, timezone
from uuid import uuid4

from aiokafka import AIOKafkaProducer
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import Counter, make_asgi_app
from pydantic import BaseModel

KAFKA_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "orders")

ITEMS = {
    "nanosatellite": {
        "id": "nanosatellite",
        "name": "Наноспутник «Орбита-7»",
    },
    "coconut": {
        "id": "coconut",
        "name": "Кокос",
    },
    "space-tesla": {
        "id": "space-tesla",
        "name": "Космическая Tesla Roadster",
    },
}

orders_published = Counter("user_orders_published_total", "Orders sent to Kafka")
orders_failed = Counter("user_orders_failed_total", "Failed order sends")

app = FastAPI(title="User Service")
app.mount("/metrics", make_asgi_app())
app.mount("/images", StaticFiles(directory="images"), name="images")
producer = None
recent_orders = []


class OrderRequest(BaseModel):
    items: list[str]


@app.on_event("startup")
async def startup():
    global producer
    producer = AIOKafkaProducer(bootstrap_servers=KAFKA_SERVERS, acks="all")
    await producer.start()
    print(f"Connected to Kafka at {KAFKA_SERVERS}")


@app.on_event("shutdown")
async def shutdown():
    if producer:
        await producer.stop()


@app.get("/")
async def index():
    return FileResponse("index.html")


@app.get("/health")
async def health():
    return {"status": "ok" if producer else "not_ready"}


@app.get("/api/orders")
async def get_orders():
    return list(reversed(recent_orders))


@app.post("/api/orders")
async def create_order(request: OrderRequest):
    if producer is None:
        raise HTTPException(status_code=503, detail="Kafka producer is not ready")

    if not request.items or len(request.items) > len(ITEMS):
        raise HTTPException(status_code=400, detail="Choose from one to three products")
    if len(request.items) != len(set(request.items)):
        raise HTTPException(status_code=400, detail="Duplicate products are not allowed")
    if any(item_id not in ITEMS for item_id in request.items):
        raise HTTPException(status_code=400, detail="Unknown product")

    order = {
        "order_id": f"ORD-{uuid4().hex[:8].upper()}",
        "items": [ITEMS[item_id] for item_id in request.items],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        message = await producer.send_and_wait(
            KAFKA_TOPIC,
            json.dumps(order, ensure_ascii=False).encode("utf-8"),
            key=order["order_id"].encode("utf-8"),
        )
        result = {
            "order": order,
            "topic": message.topic,
            "partition": message.partition,
            "offset": message.offset,
        }
        recent_orders.append(result)
        del recent_orders[:-30]
        orders_published.inc()
        print(f"Sent {order['order_id']} to partition={message.partition}, offset={message.offset}")
        return result
    except Exception as error:
        orders_failed.inc()
        print(f"Could not send order: {error}")
        raise HTTPException(status_code=503, detail="Could not send order to Kafka")
