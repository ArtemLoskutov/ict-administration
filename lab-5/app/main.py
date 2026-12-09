from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Space Delivery Service", version="1.0.0")

ITEMS = {
    "coconut": "Кокос",
    "tesla": "Космическая Tesla Roadster",
    "satellite": "Наноспутник «Орбита-7»",
}
DELIVERIES: list[dict] = []


class DeliveryRequest(BaseModel):
    item: str = Field(min_length=1)
    destination: str = Field(min_length=2, max_length=80)


@app.get("/")
def index():
    return {
        "service": "space-delivery",
        "message": "Сервис космической доставки работает",
        "available_items": ITEMS,
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/deliveries", status_code=201)
def create_delivery(request: DeliveryRequest):
    if request.item not in ITEMS:
        raise HTTPException(status_code=400, detail="Unknown delivery item")

    delivery = {
        "id": len(DELIVERIES) + 1,
        "item": request.item,
        "item_name": ITEMS[request.item],
        "destination": request.destination,
        "status": "accepted",
    }
    DELIVERIES.append(delivery)
    return delivery


@app.get("/deliveries")
def list_deliveries():
    return {"count": len(DELIVERIES), "deliveries": DELIVERIES}
