"""
Beauty Studio HTTP API (Лабораторна робота №9)
Контейнеризована версія застосунку з ЛР-8 (DynamoDB у LocalStack)
з підтримкою ідентифікатора екземпляра та /health перевірки.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
import os
import socket
import uuid

import boto3
from botocore.exceptions import ClientError
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

HOSTNAME = socket.gethostname()
INSTANCE_ID = os.getenv("INSTANCE_ID", HOSTNAME)
TABLE_NAME = os.getenv("TABLE_NAME", "BeautyServices")
AWS_ENDPOINT_URL = os.getenv("AWS_ENDPOINT_URL", "http://localhost:4566")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")


def get_dynamodb_resource():
    """Створює клієнт DynamoDB для роботи з LocalStack або AWS."""
    return boto3.resource(
        "dynamodb",
        endpoint_url=AWS_ENDPOINT_URL,
        region_name=AWS_REGION,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "test"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "test"),
    )


def convert_decimals(obj):
    """Перетворює Decimal з DynamoDB на int або float для JSON-відповіді."""
    if isinstance(obj, list):
        return [convert_decimals(item) for item in obj]
    if isinstance(obj, dict):
        return {k: convert_decimals(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    return obj


def ensure_table_exists():
    """Автоматично створює таблицю BeautyServices у LocalStack, якщо її ще немає."""
    dynamodb = get_dynamodb_resource()
    client = dynamodb.meta.client
    existing_tables = client.list_tables().get("TableNames", [])
    if TABLE_NAME in existing_tables:
        return

    try:
        dynamodb.create_table(
            TableName=TABLE_NAME,
            AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ResourceInUseException":
            raise


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        ensure_table_exists()
    except Exception as exc:
        # Не блокуємо старт контейнера, якщо LocalStack ще ініціалізується
        print(f"[{INSTANCE_ID}] Попередження під час ініціалізації таблиці: {exc}")
    yield


app = FastAPI(title="Beauty Studio API (Lab 9)", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_instance_header(request: Request, call_next):
    """Додає заголовок X-Instance-Id до кожної відповіді."""
    response = await call_next(request)
    response.headers["X-Instance-Id"] = INSTANCE_ID
    return response


class ServiceCreate(BaseModel):
    id: str | None = None
    name: str = Field(..., min_length=1)
    price: float = 0
    duration_minutes: int = 30
    master: str = "Черговий майстер"
    description: str = ""


@app.get("/")
def root():
    return {
        "message": "Beauty Studio API (Lab 9)",
        "instance_id": INSTANCE_ID,
        "hostname": HOSTNAME,
    }


@app.get("/health")
def health_check():
    """Перевіряє працездатність екземпляра та зв'язок із DynamoDB у LocalStack."""
    try:
        dynamodb = get_dynamodb_resource()
        dynamodb.meta.client.list_tables()
        return {
            "status": "healthy",
            "service": "Beauty Studio API",
            "instance_id": INSTANCE_ID,
            "hostname": HOSTNAME,
            "dynamodb": "connected",
            "table": TABLE_NAME,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "service": "Beauty Studio API",
                "instance_id": INSTANCE_ID,
                "hostname": HOSTNAME,
                "dynamodb": "disconnected",
                "error": str(exc),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )


@app.get("/services")
def list_services():
    ensure_table_exists()
    table = get_dynamodb_resource().Table(TABLE_NAME)
    items = convert_decimals(table.scan().get("Items", []))
    return {
        "instance_id": INSTANCE_ID,
        "count": len(items),
        "items": items,
    }


@app.get("/services/{service_id}")
def get_service(service_id: str):
    ensure_table_exists()
    table = get_dynamodb_resource().Table(TABLE_NAME)
    item = table.get_item(Key={"id": service_id}).get("Item")
    if not item:
        raise HTTPException(
            status_code=404, detail=f"Service with ID '{service_id}' not found"
        )
    result = convert_decimals(item)
    result["instance_id"] = INSTANCE_ID
    return result


@app.post("/services", status_code=201)
def create_service(payload: ServiceCreate):
    ensure_table_exists()
    table = get_dynamodb_resource().Table(TABLE_NAME)
    new_id = payload.id or str(uuid.uuid4())[:8]
    new_item = {
        "id": str(new_id),
        "name": payload.name,
        "price": Decimal(str(payload.price)),
        "duration_minutes": payload.duration_minutes,
        "master": payload.master,
        "description": payload.description,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    table.put_item(Item=new_item)
    return {
        "message": "Service successfully created",
        "instance_id": INSTANCE_ID,
        "service": convert_decimals(new_item),
    }


@app.delete("/services/{service_id}")
def delete_service(service_id: str):
    ensure_table_exists()
    table = get_dynamodb_resource().Table(TABLE_NAME)
    existing = table.get_item(Key={"id": service_id}).get("Item")
    if not existing:
        raise HTTPException(
            status_code=404, detail=f"Service with ID '{service_id}' not found"
        )
    table.delete_item(Key={"id": service_id})
    return {
        "message": f"Service with ID '{service_id}' successfully deleted",
        "deleted_id": service_id,
        "instance_id": INSTANCE_ID,
    }
