"""Automated test suite for Modern Orders API V2."""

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
    """Verify GET /health returns healthy V2 service metadata and seed count."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "modern-orders-api-v2"
    assert data["version"] == "2.0.0"
    assert data["orders_count"] >= 5


def test_list_orders_v2_schema_and_data_consistency():
    """Verify GET /api/v2/orders returns all equivalent orders using V2 schema."""
    response = client.get("/api/v2/orders")
    assert response.status_code == 200
    orders = response.json()
    assert isinstance(orders, list)
    assert len(orders) >= 5

    first = orders[0]
    assert set(first.keys()) == {"id", "customer", "amount", "order_status"}
    assert isinstance(first["customer"], dict)
    assert set(first["customer"].keys()) == {"name"}
    assert first == {
        "id": 101,
        "customer": {"name": "Rahul Sharma"},
        "amount": 2500,
        "order_status": "delivered",
    }
    # Ensure legacy V1 fields are absent
    for legacy_key in ("order_id", "customer_name", "total", "status"):
        assert legacy_key not in first


def test_get_single_order_success():
    """Verify GET /api/v2/orders/{order_id} returns the requested V2 order."""
    response = client.get("/api/v2/orders/102")
    assert response.status_code == 200
    assert response.json() == {
        "id": 102,
        "customer": {"name": "Ananya Iyer"},
        "amount": 1499,
        "order_status": "shipped",
    }


def test_get_nonexistent_order_returns_404():
    """Verify GET /api/v2/orders/{order_id} returns HTTP 404 when order does not exist."""
    response = client.get("/api/v2/orders/9999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_create_order_success():
    """Verify POST /api/v2/orders creates a V2 order, assigns an ID, and returns HTTP 201."""
    payload = {
        "customer": {"name": "Kiran Rao"},
        "amount": 1850,
        "order_status": "processing",
    }
    create_response = client.post("/api/v2/orders", json=payload)
    assert create_response.status_code == 201

    created = create_response.json()
    assert set(created.keys()) == {"id", "customer", "amount", "order_status"}
    assert created["id"] == 107
    assert created["customer"] == {"name": "Kiran Rao"}
    assert created["amount"] == 1850
    assert created["order_status"] == "processing"

    # Confirm the newly created order is retrievable
    fetch_response = client.get(f"/api/v2/orders/{created['id']}")
    assert fetch_response.status_code == 200
    assert fetch_response.json() == created


def test_create_order_isolation_after_reset():
    """Verify orders created in a previous test do not leak across tests."""
    response = client.get("/api/v2/orders/107")
    assert response.status_code == 404


@pytest.mark.parametrize(
    "invalid_payload",
    [
        {},
        {"customer_name": "Legacy Client", "total": 2500, "status": "pending"},  # legacy V1 payload fails on V2
        {"customer": {"name": "Missing Amount"}},
        {"amount": 500},
        {"customer": {"name": "   "}, "amount": 500, "order_status": "pending"},
        {"customer": {"name": "Negative Amount"}, "amount": -100, "order_status": "pending"},
        {"customer": {"name": "Zero Amount"}, "amount": 0, "order_status": "pending"},
        {"customer": {"name": "Bool Amount"}, "amount": True, "order_status": "pending"},
        {"customer": {"name": "Bad Status"}, "amount": 1200, "order_status": "unknown_state"},
    ],
)
def test_create_order_invalid_payload_returns_422(invalid_payload):
    """Verify invalid or legacy V1 payloads sent to POST /api/v2/orders return HTTP 422."""
    response = client.post("/api/v2/orders", json=invalid_payload)
    assert response.status_code == 422

