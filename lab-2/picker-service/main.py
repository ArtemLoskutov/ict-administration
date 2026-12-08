import asyncio
import json
import os
from collections import deque
from socket import gethostname

from aiokafka import AIOKafkaConsumer, TopicPartition
from fastapi import FastAPI
from fastapi.responses import FileResponse
from prometheus_client import Counter, Histogram, make_asgi_app

KAFKA_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "orders")
GROUP_ID = os.getenv("KAFKA_GROUP_ID", "pickers")
INSTANCE = os.getenv("INSTANCE_NAME", gethostname())
PROCESSING_DELAY = float(os.getenv("PROCESSING_DELAY_SECONDS", "2.5"))

orders_processed = Counter(
    "picker_orders_processed_total", "Orders processed", ["instance"]
)
processing_errors = Counter(
    "picker_processing_errors_total", "Processing errors", ["instance"]
)
processing_time = Histogram(
    "picker_processing_seconds", "Order processing time", ["instance"]
)

app = FastAPI(title="Picker Service")
app.mount("/metrics", make_asgi_app())
consumer = None
consumer_task = None
recent_orders = deque(maxlen=30)
state = {
    "status": "starting",
    "current_order": None,
    "processed_count": 0,
    "last_error": None,
}


async def consume_orders():
    global consumer
    consumer = AIOKafkaConsumer(
        KAFKA_TOPIC,
        bootstrap_servers=KAFKA_SERVERS,
        group_id=GROUP_ID,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=lambda value: json.loads(value.decode("utf-8")),
    )

    try:
        await consumer.start()
        state["status"] = "running"
        print(f"{INSTANCE} joined consumer group {GROUP_ID}")

        while True:
            message = await consumer.getone()
            order = message.value
            state["current_order"] = order["order_id"]
            print(f"{INSTANCE} received {order['order_id']}: partition={message.partition}, offset={message.offset}")

            with processing_time.labels(instance=INSTANCE).time():
                await asyncio.sleep(PROCESSING_DELAY)
                partition = TopicPartition(message.topic, message.partition)
                await consumer.commit({partition: message.offset + 1})

            orders_processed.labels(instance=INSTANCE).inc()
            recent_orders.appendleft({
                "order_id": order["order_id"],
                "items": order["items"],
                "partition": message.partition,
                "offset": message.offset,
                "instance": INSTANCE,
            })
            state["processed_count"] += 1
            state["current_order"] = None
            state["last_error"] = None
            print(f"{INSTANCE} completed {order['order_id']}")

    except asyncio.CancelledError:
        raise
    except Exception as error:
        state["status"] = "error"
        state["last_error"] = str(error)
        processing_errors.labels(instance=INSTANCE).inc()
        print(f"{INSTANCE} error: {error}")
    finally:
        if consumer is not None:
            await consumer.stop()
            consumer = None
        if state["status"] != "error":
            state["status"] = "stopped"
        state["current_order"] = None


@app.on_event("startup")
async def startup():
    global consumer_task
    consumer_task = asyncio.create_task(consume_orders())


@app.on_event("shutdown")
async def shutdown():
    if consumer_task:
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass


@app.get("/")
async def index():
    return FileResponse("index.html")


@app.get("/health")
async def health():
    return {"status": state["status"], "instance": INSTANCE}


@app.get("/api/status")
async def status():
    partitions = []
    if consumer:
        partitions = sorted(
            item.partition for item in consumer.assignment()
        )
    return {
        "instance": INSTANCE,
        "group_id": GROUP_ID,
        "status": state["status"],
        "assigned_partitions": [{"partition": number} for number in partitions],
        "current_order": state["current_order"],
        "processed_count": state["processed_count"],
        "last_error": state["last_error"],
        "recent_orders": list(recent_orders),
    }
