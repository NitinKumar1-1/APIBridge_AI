"""Modern E-Commerce Orders API (V2).

Independently runnable FastAPI service representing the modernized version of the
e-commerce Orders backend running on port 8002. Intentionally introduces breaking
contract changes relative to Legacy Orders API V1 while sharing equivalent seed data.
"""

from enum import Enum
import json
import logging
from pathlib import Path
from typing import Dict, List

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

logger = logging.getLogger("modern-orders-api-v2")

SHARED_ORDERS_PATH = Path(__file__).resolve().parent.parent / "shared" / "orders.json"


class OrderStatus(str, Enum):
    """Allowed lifecycle statuses for modern V2 orders."""

    PENDING = "pending"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class CustomerInfo(BaseModel):
    """Nested customer object introduced in V2 (breaking change from V1 customer_name)."""

    name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description="Full name of the customer placing the order.",
        examples=["Rahul Sharma"],
    )

    @field_validator("name")
    @classmethod
    def validate_name_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("customer.name must not be empty or whitespace.")
        return cleaned


class OrderCreateRequest(BaseModel):
    """Request payload schema for creating a new modern V2 order."""

    customer: CustomerInfo = Field(
        ...,
        description="Nested customer details object.",
        examples=[{"name": "Kiran Rao"}],
    )
    amount: int = Field(
        ...,
        gt=0,
        description="Order amount as a positive integer (replaces V1 'total').",
        examples=[1850],
    )
    order_status: OrderStatus = Field(
        default=OrderStatus.PENDING,
        description="Initial order lifecycle status (replaces V1 'status').",
        examples=["pending"],
    )

    @field_validator("amount", mode="before")
    @classmethod
    def reject_boolean_amount(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("amount must be an integer, not a boolean.")
        return value


class OrderResponse(BaseModel):
    """Modern V2 order representation with intentional schema breaking changes vs V1."""

    model_config = ConfigDict(use_enum_values=True)

    id: int = Field(
        ...,
        gt=0,
        description="Unique numeric order identifier (replaces V1 'order_id').",
        examples=[101],
    )
    customer: CustomerInfo = Field(
        ...,
        description="Nested customer object containing customer details (replaces V1 'customer_name').",
    )
    amount: int = Field(
        ...,
        gt=0,
        description="Total order amount (replaces V1 'total').",
        examples=[2500],
    )
    order_status: OrderStatus = Field(
        ...,
        description="Current order fulfillment status (replaces V1 'status').",
        examples=["delivered"],
    )


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str = Field(..., examples=["healthy"])
    service: str = Field(..., examples=["modern-orders-api-v2"])
    version: str = Field(..., examples=["2.0.0"])
    orders_count: int = Field(..., ge=0, examples=[6])


def load_seed_orders(data_path: Path = SHARED_ORDERS_PATH) -> Dict[int, OrderResponse]:
    """Safely loads canonical seed orders from shared JSON and maps them to V2 schema."""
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
        if not isinstance(entry, dict):
            raise ValueError("Each seed order entry must be a JSON object.")
        mapped = OrderResponse(
            id=entry["order_id"],
            customer=CustomerInfo(name=entry["customer_name"]),
            amount=entry["total"],
            order_status=entry["status"],
        )
        orders[mapped.id] = mapped
    return orders


orders_store: Dict[int, OrderResponse] = load_seed_orders()


def reset_orders() -> None:
    """Resets the in-memory V2 order store back to the canonical seed dataset."""
    orders_store.clear()
    orders_store.update(load_seed_orders())


app = FastAPI(
    title="Modern Orders API V2",
    description=(
        "Modernized e-commerce Orders backend (V2) for the APIBridge AI compatibility demo. "
        "Introduces intentional breaking contract changes vs V1: '/api/v2/orders' path prefix, "
        "'id' instead of 'order_id', nested 'customer.name' instead of 'customer_name', "
        "'amount' instead of 'total', and 'order_status' instead of 'status'."
    ),
    version="2.0.0",
)


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Check Modern Orders API V2 health",
    description="Returns service health metadata and the current number of stored V2 orders.",
)
def health_check() -> HealthResponse:
    """Return service health status and store count."""
    return HealthResponse(
        status="healthy",
        service="modern-orders-api-v2",
        version="2.0.0",
        orders_count=len(orders_store),
    )


@app.get(
    "/api/v2/orders",
    response_model=List[OrderResponse],
    tags=["Orders V2"],
    summary="List all V2 orders",
    description="Returns all available orders formatted with the Modern V2 response schema, sorted by id.",
)
def list_orders() -> List[OrderResponse]:
    """Return all available orders in the V2 in-memory store."""
    return [orders_store[order_id] for order_id in sorted(orders_store)]


@app.get(
    "/api/v2/orders/{order_id}",
    response_model=OrderResponse,
    tags=["Orders V2"],
    summary="Get a V2 order by ID",
    description="Retrieves a single modern V2 order by its numeric id, or returns HTTP 404 if not found.",
)
def get_order(order_id: int) -> OrderResponse:
    """Return a particular V2 order by ID or raise HTTP 404."""
    order = orders_store.get(order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order with ID {order_id} was not found.",
        )
    return order


@app.post(
    "/api/v2/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Orders V2"],
    summary="Create a new V2 order",
    description=(
        "Validates an incoming V2 order payload (requiring nested customer.name and amount), "
        "assigns the next sequential id, stores it in memory, and returns the created order with HTTP 201."
    ),
)
def create_order(payload: OrderCreateRequest) -> OrderResponse:
    """Validate and store a new V2 order, returning HTTP 201."""
    next_id = max(orders_store.keys(), default=100) + 1
    new_order = OrderResponse(
        id=next_id,
        customer=payload.customer,
        amount=payload.amount,
        order_status=payload.order_status,
    )
    orders_store[next_id] = new_order
    return new_order


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8002, reload=True)
