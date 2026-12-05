"""Automated test suite for Legacy Orders API V1."""

from fastapi.testclient import TestClient
import pytest

from main import app, reset_orders

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_seed_data():
    """Ensure sample orders are reset before and after each test."""
    reset_orders()
    yield
    reset_orders()


def test_health_endpoint():
    """Verify GET /health returns healthy service metadata and seed count."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "legacy-orders-api-v1"
    assert data["version"] == "1.0.0"
    assert data["orders_count"] >= 5


def test_list_orders_success():
    """Verify GET /api/v1/orders returns all seeded orders with legacy schema fields."""
    response = client.get("/api/v1/orders")
    assert response.status_code == 200
    orders = response.json()
    assert isinstance(orders, list)
    assert len(orders) >= 5

    first = orders[0]
    assert set(first.keys()) == {"order_id", "customer_name", "total", "status"}
    assert first["order_id"] == 101
    assert first["customer_name"] == "Rahul Sharma"
    assert first["total"] == 2500
    assert first["status"] == "delivered"


def test_get_single_order_success():
    """Verify GET /api/v1/orders/{order_id} returns the requested order."""
    response = client.get("/api/v1/orders/102")
    assert response.status_code == 200
    data = response.json()
    assert data == {
        "order_id": 102,
        "customer_name": "Ananya Iyer",
        "total": 1499,
        "status": "shipped",
    }


def test_get_nonexistent_order_returns_404():
    """Verify GET /api/v1/orders/{order_id} returns HTTP 404 when order does not exist."""
    response = client.get("/api/v1/orders/9999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_create_order_success():
    """Verify POST /api/v1/orders creates an order, assigns an ID, and returns HTTP 201."""
    payload = {
        "customer_name": "Kiran Rao",
        "total": 1850,
        "status": "processing",
    }
    create_response = client.post("/api/v1/orders", json=payload)
    assert create_response.status_code == 201

    created = create_response.json()
    assert set(created.keys()) == {"order_id", "customer_name", "total", "status"}
    assert created["order_id"] == 107
    assert created["customer_name"] == "Kiran Rao"
    assert created["total"] == 1850
    assert created["status"] == "processing"

    # Confirm the newly created order is retrievable
    fetch_response = client.get(f"/api/v1/orders/{created['order_id']}")
    assert fetch_response.status_code == 200
    assert fetch_response.json() == created


def test_create_order_isolation_after_reset():
    """Verify orders created in a previous test do not leak across tests."""
    response = client.get("/api/v1/orders/107")
    assert response.status_code == 404


@pytest.mark.parametrize(
    "invalid_payload",
    [
        {},
        {"customer_name": "Missing Total"},
        {"total": 500},
        {"customer_name": "   ", "total": 500, "status": "pending"},
        {"customer_name": "Negative Total", "total": -100, "status": "pending"},
        {"customer_name": "Zero Total", "total": 0, "status": "pending"},
        {"customer_name": "Bool Total", "total": True, "status": "pending"},
        {"customer_name": "Bad Status", "total": 1200, "status": "unknown_state"},
    ],
)
def test_create_order_invalid_payload_returns_422(invalid_payload):
    """Verify invalid POST /api/v1/orders payloads return HTTP 422."""
    response = client.post("/api/v1/orders", json=invalid_payload)
    assert response.status_code == 422

