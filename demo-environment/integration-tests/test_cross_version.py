"""Cross-Version API Integration Tests (Legacy V1 vs. Modern V2).

Communicates over HTTP with both independently running services:
  - Legacy Orders API V1 (default: http://127.0.0.1:8001)
  - Modern Orders API V2 (default: http://127.0.0.1:8002)

Verifies that both services expose equivalent logical e-commerce order data
while confirming their intentional breaking structural and OpenAPI differences.
"""

import os
import socket
import threading
from typing import Any, Dict, List, Optional, Tuple

import httpx
import pytest

V1_BASE_URL = os.getenv("V1_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
V2_BASE_URL = os.getenv("V2_BASE_URL", "http://127.0.0.1:8002").rstrip("/")
HTTP_TIMEOUT_SECONDS = float(os.getenv("INTEGRATION_HTTP_TIMEOUT", "5.0"))


class ServiceUnavailableError(RuntimeError):
    """Raised when a target API service cannot be reached, times out, or fails HTTP checks."""


def report_check(label: str, passed: bool, details: str = "") -> None:
    """Print a standardized, readable compatibility check status line."""
    tag = "[PASS]" if passed else "[FAIL]"
    suffix = f" -- {details}" if details else ""
    print(f"{tag} {label}{suffix}")


def fetch_json(
    client: httpx.Client,
    service_name: str,
    base_url: str,
    path: str,
    timeout: Optional[float] = None,
) -> Any:
    """Perform an HTTP GET request and parse JSON while handling connection/timeout errors."""
    url = f"{base_url.rstrip('/')}{path}"
    try:
        response = client.get(url, timeout=timeout or HTTP_TIMEOUT_SECONDS)
    except httpx.TimeoutException as exc:
        raise ServiceUnavailableError(
            f"{service_name} timed out after {timeout or HTTP_TIMEOUT_SECONDS}s calling {url}: {exc}"
        ) from exc
    except httpx.ConnectError as exc:
        raise ServiceUnavailableError(
            f"{service_name} is unavailable at {url} (connection failed: {exc}). "
            f"Ensure {service_name} is running."
        ) from exc
    except httpx.RequestError as exc:
        raise ServiceUnavailableError(
            f"{service_name} request error calling {url}: {exc}"
        ) from exc

    if response.status_code != 200:
        raise ServiceUnavailableError(
            f"{service_name} returned HTTP {response.status_code} for {url}: {response.text}"
        )

    try:
        return response.json()
    except ValueError as exc:
        raise ServiceUnavailableError(
            f"{service_name} returned invalid JSON for {url}: {exc}"
        ) from exc


def fetch_or_fail(client: httpx.Client, service_name: str, base_url: str, path: str) -> Any:
    """Wrapper around fetch_json that turns connectivity errors into clear pytest failures."""
    try:
        return fetch_json(client, service_name, base_url, path)
    except ServiceUnavailableError as exc:
        report_check(f"{service_name} GET {path}", False, str(exc))
        pytest.fail(str(exc), pytrace=False)


def resolve_schema(openapi_doc: Dict[str, Any], node: Dict[str, Any]) -> Dict[str, Any]:
    """Resolve local OpenAPI $ref pointers against components.schemas."""
    visited = set()
    current = node
    while isinstance(current, dict) and "$ref" in current:
        ref = current["$ref"]
        if ref in visited or not ref.startswith("#/components/schemas/"):
            break
        visited.add(ref)
        schema_name = ref.split("/")[-1]
        current = openapi_doc.get("components", {}).get("schemas", {}).get(schema_name, {})
    return current


def get_response_item_schema(
    openapi_doc: Dict[str, Any],
    collection_path: str,
) -> Dict[str, Any]:
    """Extract the resolved item schema for a GET 200 array response from an OpenAPI document."""
    operation = openapi_doc["paths"][collection_path]["get"]
    raw_schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    resolved = resolve_schema(openapi_doc, raw_schema)
    if resolved.get("type") == "array" and "items" in resolved:
        return resolve_schema(openapi_doc, resolved["items"])
    return resolved


def get_request_body_schema(
    openapi_doc: Dict[str, Any],
    collection_path: str,
) -> Dict[str, Any]:
    """Extract the resolved POST requestBody schema from an OpenAPI document."""
    operation = openapi_doc["paths"][collection_path]["post"]
    raw_schema = operation["requestBody"]["content"]["application/json"]["schema"]
    return resolve_schema(openapi_doc, raw_schema)


@pytest.fixture(scope="module")
def http_client() -> httpx.Client:
    """Shared HTTPX client for real HTTP calls to running V1 and V2 services."""
    with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
        yield client


def test_health_endpoints_live(http_client: httpx.Client) -> None:
    """Verify both running V1 and V2 services respond cleanly on /health."""
    v1_health = fetch_or_fail(http_client, "Legacy V1", V1_BASE_URL, "/health")
    v2_health = fetch_or_fail(http_client, "Modern V2", V2_BASE_URL, "/health")

    assert v1_health["status"] == "healthy"
    assert v1_health["service"] == "legacy-orders-api-v1"
    assert v1_health["version"] == "1.0.0"
    assert v1_health["orders_count"] >= 5
    report_check("V1 /health check", True, f"service={v1_health['service']}, orders={v1_health['orders_count']}")

    assert v2_health["status"] == "healthy"
    assert v2_health["service"] == "modern-orders-api-v2"
    assert v2_health["version"] == "2.0.0"
    assert v2_health["orders_count"] >= 5
    report_check("V2 /health check", True, f"service={v2_health['service']}, orders={v2_health['orders_count']}")

    assert v1_health["orders_count"] == v2_health["orders_count"]
    report_check("Health order count parity", True, f"count={v1_health['orders_count']}")


def test_all_orders_logical_equivalence_and_field_mappings(http_client: httpx.Client) -> None:
    """Retrieve all orders from V1 and V2 and verify logical business data equivalence."""
    v1_orders: List[Dict[str, Any]] = fetch_or_fail(http_client, "Legacy V1", V1_BASE_URL, "/api/v1/orders")
    v2_orders: List[Dict[str, Any]] = fetch_or_fail(http_client, "Modern V2", V2_BASE_URL, "/api/v2/orders")

    assert isinstance(v1_orders, list) and len(v1_orders) >= 5
    assert isinstance(v2_orders, list) and len(v2_orders) >= 5
    assert len(v1_orders) == len(v2_orders)
    report_check("Order collection length parity", True, f"V1={len(v1_orders)}, V2={len(v2_orders)}")

    v1_by_id = {item["order_id"]: item for item in v1_orders}
    v2_by_id = {item["id"]: item for item in v2_orders}
    assert set(v1_by_id.keys()) == set(v2_by_id.keys())

    for order_id in sorted(v1_by_id):
        v1_order = v1_by_id[order_id]
        v2_order = v2_by_id[order_id]

        # Required cross-version field mappings
        assert v1_order["order_id"] == v2_order["id"]
        assert v1_order["customer_name"] == v2_order["customer"]["name"]
        assert v1_order["total"] == v2_order["amount"]
        assert v1_order["status"] == v2_order["order_status"]

    report_check(
        "All-orders field mappings verified",
        True,
        f"Validated {len(v1_by_id)} orders: order_id=id, customer_name=customer.name, total=amount, status=order_status",
    )


def test_order_101_individual_equivalence(http_client: httpx.Client) -> None:
    """Retrieve order 101 individually from both services and confirm logical equivalence."""
    v1_order = fetch_or_fail(http_client, "Legacy V1", V1_BASE_URL, "/api/v1/orders/101")
    v2_order = fetch_or_fail(http_client, "Modern V2", V2_BASE_URL, "/api/v2/orders/101")

    assert v1_order["order_id"] == v2_order["id"] == 101
    assert v1_order["customer_name"] == v2_order["customer"]["name"]
    assert v1_order["total"] == v2_order["amount"]
    assert v1_order["status"] == v2_order["order_status"]

    report_check(
        "Order 101 individual equivalence",
        True,
        f"customer='{v1_order['customer_name']}', amount={v1_order['total']}, status='{v1_order['status']}'",
    )


def test_response_structures_are_genuinely_different(http_client: httpx.Client) -> None:
    """Verify V1 and V2 responses have genuinely incompatible JSON shapes."""
    v1_order = fetch_or_fail(http_client, "Legacy V1", V1_BASE_URL, "/api/v1/orders/101")
    v2_order = fetch_or_fail(http_client, "Modern V2", V2_BASE_URL, "/api/v2/orders/101")

    v1_keys = set(v1_order.keys())
    v2_keys = set(v2_order.keys())

    assert v1_keys == {"order_id", "customer_name", "total", "status"}
    assert v2_keys == {"id", "customer", "amount", "order_status"}
    assert v1_keys.isdisjoint(v2_keys), "Expected zero overlapping top-level keys between V1 and V2 responses"

    assert isinstance(v1_order["customer_name"], str)
    assert isinstance(v2_order["customer"], dict)
    assert set(v2_order["customer"].keys()) == {"name"}
    assert isinstance(v2_order["customer"]["name"], str)

    report_check(
        "Response structural divergence verified",
        True,
        f"V1 keys={sorted(v1_keys)} vs V2 keys={sorted(v2_keys)} (nested customer.name)",
    )


def test_openapi_documents_and_breaking_changes(http_client: httpx.Client) -> None:
    """Fetch both /openapi.json specs and verify expected paths, schemas, and breaking changes."""
    v1_openapi = fetch_or_fail(http_client, "Legacy V1", V1_BASE_URL, "/openapi.json")
    v2_openapi = fetch_or_fail(http_client, "Modern V2", V2_BASE_URL, "/openapi.json")

    v1_paths = set(v1_openapi.get("paths", {}).keys())
    v2_paths = set(v2_openapi.get("paths", {}).keys())

    # 1. Endpoint prefix breaking change: /api/v1/orders vs /api/v2/orders
    assert "/api/v1/orders" in v1_paths
    assert "/api/v1/orders/{order_id}" in v1_paths
    assert "/api/v2/orders" not in v1_paths

    assert "/api/v2/orders" in v2_paths
    assert "/api/v2/orders/{order_id}" in v2_paths
    assert "/api/v1/orders" not in v2_paths
    report_check(
        "Breaking change #1: endpoint prefix",
        True,
        "/api/v1/orders -> /api/v2/orders",
    )

    # Inspect GET response schemas and POST request schemas
    v1_resp_schema = get_response_item_schema(v1_openapi, "/api/v1/orders")
    v2_resp_schema = get_response_item_schema(v2_openapi, "/api/v2/orders")

    v1_resp_props = v1_resp_schema.get("properties", {})
    v2_resp_props = v2_resp_schema.get("properties", {})

    # 2. order_id vs id
    assert "order_id" in v1_resp_props and "id" not in v1_resp_props
    assert "id" in v2_resp_props and "order_id" not in v2_resp_props
    report_check("Breaking change #2: identifier field", True, "order_id -> id")

    # 3. customer_name vs nested customer.name
    assert v1_resp_props["customer_name"].get("type") == "string"
    assert "customer" not in v1_resp_props
    v2_customer_schema = resolve_schema(v2_openapi, v2_resp_props["customer"])
    assert v2_customer_schema.get("type") == "object"
    assert "name" in v2_customer_schema.get("properties", {})
    assert v2_customer_schema["properties"]["name"].get("type") == "string"
    assert "customer_name" not in v2_resp_props
    report_check("Breaking change #3: nested customer object", True, "customer_name (string) -> customer.name (object.string)")

    # 4. total vs amount
    assert "total" in v1_resp_props and "amount" not in v1_resp_props
    assert "amount" in v2_resp_props and "total" not in v2_resp_props
    report_check("Breaking change #4: monetary field", True, "total -> amount")

    # 5. status vs order_status
    assert "status" in v1_resp_props and "order_status" not in v1_resp_props
    assert "order_status" in v2_resp_props and "status" not in v2_resp_props
    report_check("Breaking change #5: lifecycle field", True, "status -> order_status")

    # Also verify POST request body schemas reflect the same breaking contract shift
    v1_req_props = get_request_body_schema(v1_openapi, "/api/v1/orders").get("properties", {})
    v2_req_props = get_request_body_schema(v2_openapi, "/api/v2/orders").get("properties", {})
    assert set(v1_req_props.keys()) == {"customer_name", "total", "status"}
    assert set(v2_req_props.keys()) == {"customer", "amount", "order_status"}
    report_check("OpenAPI POST request schemas breaking delta verified", True, "V1 flat request vs V2 nested request")


def test_unavailable_service_and_timeout_handled_gracefully() -> None:
    """Verify fetch_json gracefully handles connection refused and request timeouts."""
    # Find an ephemeral closed local port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        closed_port = sock.getsockname()[1]

    with httpx.Client() as client:
        with pytest.raises(ServiceUnavailableError) as conn_exc:
            fetch_json(client, "Unreachable Service", f"http://127.0.0.1:{closed_port}", "/health", timeout=4.0)
        msg = str(conn_exc.value).lower()
        assert "unavailable" in msg or "timed out" in msg
    report_check("Unavailable service handling", True, f"Raised ServiceUnavailableError cleanly on closed port {closed_port}")

    # Spin up a silent TCP socket that accepts a connection without sending an HTTP response
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.bind(("127.0.0.1", 0))
    server_sock.listen(1)
    silent_port = server_sock.getsockname()[1]
    stop_event = threading.Event()

    def accept_and_stall() -> None:
        server_sock.settimeout(1.0)
        try:
            conn, _ = server_sock.accept()
            stop_event.wait(timeout=2.0)
            conn.close()
        except OSError:
            pass

    thread = threading.Thread(target=accept_and_stall, daemon=True)
    thread.start()
    try:
        with httpx.Client() as client:
            with pytest.raises(ServiceUnavailableError) as timeout_exc:
                fetch_json(client, "Slow Service", f"http://127.0.0.1:{silent_port}", "/health", timeout=0.15)
            assert "timed out" in str(timeout_exc.value).lower()
    finally:
        stop_event.set()
        server_sock.close()
        thread.join(timeout=2.0)

    report_check("Connection timeout handling", True, f"Raised ServiceUnavailableError cleanly on 0.15s timeout")
