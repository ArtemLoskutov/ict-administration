import os
from typing import Any

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from psycopg.rows import dict_row
import time

POSTGRES_DB = os.getenv("POSTGRES_DB", "replication_lab")
APP_USER = os.getenv("APP_USER", "app_user")
APP_PASSWORD = os.getenv("APP_PASSWORD", "app_demo_password")
WRITE_DB_HOST = os.getenv("WRITE_DB_HOST", "primary")
READ_DB_HOST = os.getenv("READ_DB_HOST", "replica")
LOAD_ROWS = int(os.getenv("LOAD_ROWS", "2000"))

ITEMS = {
    "nanosatellite": "Наноспутник «Орбита-7»",
    "coconut": "Кокос",
    "space-tesla": "Космическая Tesla Roadster",
}


def make_dsn(host: str) -> str:
    return (
        f"host={host} port=5432 dbname={POSTGRES_DB} "
        f"user={APP_USER} password={APP_PASSWORD} connect_timeout=3"
    )


WRITE_DSN = make_dsn(WRITE_DB_HOST)
READ_DSN = make_dsn(READ_DB_HOST)

app = FastAPI(title="PostgreSQL Replication Lab")


class RecordRequest(BaseModel):
    items: list[str] = Field(min_length=1, max_length=3)


class LoadRequest(BaseModel):
    count: int = Field(default=LOAD_ROWS, ge=1, le=1000000)


def get_records() -> list[dict[str, Any]]:
    with psycopg.connect(READ_DSN, row_factory=dict_row) as connection:
        rows = connection.execute(
            "SELECT id, message, created_at FROM records ORDER BY id DESC LIMIT 100"
        ).fetchall()
        return rows


def write_record(message: str) -> dict[str, Any]:
    with psycopg.connect(WRITE_DSN, row_factory=dict_row) as connection:
        row = connection.execute(
            "INSERT INTO records (message) VALUES (%s) "
            "RETURNING id, message, created_at",
            (message,),
        ).fetchone()
        return row

def node_status(host: str) -> dict[str, Any]:
    try:
        with psycopg.connect(make_dsn(host), row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT pg_is_in_recovery() AS is_replica, "
                "current_database() AS database_name, "
                "(SELECT count(*) FROM records) AS record_count"
            ).fetchone()
            return {
                "host": host,
                "available": True,
                "role": "standby" if row["is_replica"] else "primary",
                "database": row["database_name"],
                "record_count": row["record_count"],
            }
    except psycopg.Error as error:
        return {"host": host, "available": False, "error": str(error).splitlines()[0]}


@app.get("/")
def index():
    return FileResponse("index.html")


@app.get("/api/status")
def status():
    return {
        "write_target": node_status(WRITE_DB_HOST),
        "read_target": node_status(READ_DB_HOST),
        "load_rows": LOAD_ROWS,
    }


@app.get("/api/records")
def list_records():
    try:
        records = get_records()
        return {"source": READ_DB_HOST, "count": len(records), "records": records}
    except psycopg.Error as error:
        raise HTTPException(status_code=503, detail="Replica is unavailable") from error


@app.post("/api/records")
def create_record(request: RecordRequest):
    if len(request.items) != len(set(request.items)):
        raise HTTPException(status_code=400, detail="Один товар нельзя выбрать дважды")
    if any(item_id not in ITEMS for item_id in request.items):
        raise HTTPException(status_code=400, detail="Неизвестный товар")

    message = "Будет доставлено: " + ", ".join(ITEMS[item_id] for item_id in request.items)
    try:
        record = write_record(message)
        return {"message": "Запись создана в Primary", "record": record}
    except psycopg.Error as error:
        raise HTTPException(status_code=503, detail="Primary is unavailable for writes") from error


@app.post("/api/load")
def create_load(request: LoadRequest):
    BATCH_SIZE = 500
    BATCH_PAUSE = 0.05
    try:
        inserted = 0
        with psycopg.connect(WRITE_DSN) as connection:
            for start in range(1, request.count + 1, BATCH_SIZE):
                end = min(start + BATCH_SIZE - 1, request.count)

                connection.execute(
                    "INSERT INTO records (message) "
                    "SELECT 'Нагрузочная запись #' || number "
                    "FROM generate_series(%s::integer, %s::integer) AS series(number)",
                    (start, end),
                )

                connection.commit()

                inserted += end - start + 1

                if end < request.count:
                    time.sleep(BATCH_PAUSE)

        return {
            "message": "Пакет записей отправлен в Primary",
            "inserted": inserted,
            "write_target": WRITE_DB_HOST,
        }

    except psycopg.Error as error:
        print(
            f"LOAD ERROR: {type(error).__name__}: {error}",
            flush=True
        )
        raise HTTPException(
            status_code=503,
            detail=f"Load failed: {type(error).__name__}: {error}"
        ) from error

