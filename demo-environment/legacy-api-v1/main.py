"""Legacy E-Commerce Orders API (V1).

Independently runnable FastAPI service representing a legacy e-commerce
orders backend running on port 8001, backed by static canonical JSON data.
"""

from enum import Enum
import json
import logging
from pathlib import Path
from typing import Dict, List

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

logger = logging.getLogger("legacy-orders-api-v1")

SHARED_ORDERS_PATH = Path(__file__).resolve().parent.parent / "shared" / "orders.json"


class OrderStatus(str, Enum):
    """Allowed lifecycle statuses for legacy V1 orders."""

    PENDING = "pending"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class OrderCreateRequest(BaseModel):
    """Request payload schema for creating a new legacy V1 order."""

    customer_name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description="Full name of the customer placing the order.",
        examples=["Kiran Rao"],
    )
    total: int = Field(
        ...,
        gt=0,
        description="Order total amount as a positive integer.",
        examples=[1850],
    )
    status: OrderStatus = Field(
        default=OrderStatus.PENDING,
        description="Initial status of the order.",
        examples=["pending"],
    )

    @field_validator("customer_name")
    @classmethod
    def validate_customer_name_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("customer_name must not be empty or whitespace.")
        return cleaned

    @field_validator("total", mode="before")
    @classmethod
    def reject_boolean_total(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("total must be an integer, not a boolean.")
        return value


class OrderResponse(BaseModel):
    """Legacy V1 order representation."""

    model_config = ConfigDict(use_enum_values=True)

    order_id: int = Field(
        ...,
        gt=0,
        description="Unique numeric identifier for the order.",
        examples=[101],
    )
    customer_name: str = Field(
        ...,
        description="Full name of the customer.",
        examples=["Rahul Sharma"],
    )
    total: int = Field(
        ...,
        gt=0,
        description="Total order amount.",
        examples=[2500],
    )
    status: OrderStatus = Field(
        ...,
        description="Current order fulfillment status.",
        examples=["delivered"],
    )


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str = Field(..., examples=["healthy"])
    service: str = Field(..., examples=["legacy-orders-api-v1"])
    version: str = Field(..., examples=["1.0.0"])
    orders_count: int = Field(..., ge=0, examples=[6])


def load_seed_orders(data_path: Path = SHARED_ORDERS_PATH) -> Dict[int, OrderResponse]:
    """Safely loads and validates canonical seed orders from the shared JSON file."""
    if not data_path.exists():
        logger.warning("Shared seed file not found at %s; starting with empty store.", data_path)
        return {}

    try:
        raw_text = data_path.read_text(encoding="utf-8")
        raw_items = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Failed to load shared orders JSON from '{data_path}': {exc}") from exc

    if not isinstance(raw_items, list):
        raise ValueError(f"Expected a JSON list in '{data_path}', got {type(raw_items).__name__}.")

    orders: Dict[int, OrderResponse] = {}
    for entry in raw_items:
        validated = OrderResponse.model_validate(entry)
        orders[validated.order_id] = validated
    return orders


orders_store: Dict[int, OrderResponse] = load_seed_orders()


def reset_orders() -> None:
    """Resets the in-memory order store back to the canonical seed dataset."""
    orders_store.clear()
    orders_store.update(load_seed_orders())


app = FastAPI(
    title="Legacy Orders API V1",
    description=(
        "Legacy e-commerce Orders backend (V1) for the APIBridge AI compatibility demo. "
        "Provides order listing, lookup, creation, and health endpoints using static JSON seed data."
    ),
    version="1.0.0",
)


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Check Legacy Orders API V1 health",
    description="Returns service health metadata and the current number of stored orders.",
)
def health_check() -> HealthResponse:
    """Return service health status and store count."""
    return HealthResponse(
        status="healthy",
        service="legacy-orders-api-v1",
        version="1.0.0",
        orders_count=len(orders_store),
    )


@app.get(
    "/api/v1/orders",
    response_model=List[OrderResponse],
    tags=["Orders V1"],
    summary="List all orders",
    description="Returns all available legacy V1 orders sorted by order_id.",
)
def list_orders() -> List[OrderResponse]:
    """Return all available orders in the in-memory store."""
    return [orders_store[order_id] for order_id in sorted(orders_store)]


@app.get(
    "/api/v1/orders/{order_id}",
    response_model=OrderResponse,
    tags=["Orders V1"],
    summary="Get an order by ID",
    description="Retrieves a single legacy V1 order by its numeric order_id, or returns HTTP 404 if not found.",
)
def get_order(order_id: int) -> OrderResponse:
    """Return a particular order by order_id or raise HTTP 404."""
    order = orders_store.get(order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order with ID {order_id} was not found.",
        )
    return order


@app.post(
    "/api/v1/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Orders V1"],
    summary="Create a new order",
    description=(
        "Validates an incoming legacy V1 order payload, assigns the next sequential order_id, "
        "stores it in memory, and returns the created order with HTTP 201."
    ),
)
def create_order(payload: OrderCreateRequest) -> OrderResponse:
    """Validate and store a new order, returning HTTP 201."""
    next_order_id = max(orders_store.keys(), default=100) + 1
    new_order = OrderResponse(
        order_id=next_order_id,
        customer_name=payload.customer_name,
        total=payload.total,
        status=payload.status,
    )
    orders_store[next_order_id] = new_order
    return new_order


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8001, reload=True)
