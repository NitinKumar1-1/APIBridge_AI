"""Isolated Unit Tests for Stage 5: OpenAPI Discovery & Live Comparison Endpoints.

Uses httpx.MockTransport to simulate upstream API services without requiring live ports.
Real end-to-end tests against running V1/V2 services live in demo-environment/integration-tests/.
"""

import json
from typing import Any, Dict

from fastapi.testclient import TestClient
import httpx
import pytest

from discovery import (
    DiscoveryTimeoutError,
    InvalidOpenAPIDocumentError,
    InvalidTargetURLError,
    OpenAPIDiscoveryService,
    ServiceUnavailableError,
    UnsafeRedirectError,
    UpstreamHTTPError,
    validate_and_build_openapi_url,
)
import main

client = TestClient(main.app)

MOCK_V1_OPENAPI: Dict[str, Any] = {
    "openapi": "3.1.0",
    "info": {"title": "Legacy Orders API V1", "version": "1.0.0"},
    "paths": {
        "/health": {"get": {"responses": {"200": {"description": "OK"}}}},
        "/api/v1/orders": {
            "get": {"responses": {"200": {"description": "List orders"}}},
            "post": {
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["customer_name", "total"],
                                "properties": {
                                    "customer_name": {"type": "string"},
                                    "total": {"type": "integer"},
                                    "status": {"type": "string"},
                                },
                            }
                        }
                    },
                },
                "responses": {"201": {"description": "Created"}},
            },
        },
        "/api/v1/orders/{order_id}": {
            "get": {"responses": {"200": {"description": "Get order"}}},
        },
    },
}

MOCK_V2_OPENAPI: Dict[str, Any] = {
    "openapi": "3.1.0",
    "info": {"title": "Modern Orders API V2", "version": "2.0.0"},
    "paths": {
        "/health": {"get": {"responses": {"200": {"description": "OK"}}}},
        "/api/v2/orders": {
            "get": {"responses": {"200": {"description": "List orders"}}},
            "post": {
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["customer", "amount"],
                                "properties": {
                                    "customer": {
                                        "type": "object",
                                        "required": ["name"],
                                        "properties": {"name": {"type": "string"}},
                                    },
                                    "amount": {"type": "integer"},
                                    "order_status": {"type": "string"},
                                },
                            }
                        }
                    },
                },
                "responses": {"201": {"description": "Created"}},
            },
        },
        "/api/v2/orders/{order_id}": {
            "get": {"responses": {"200": {"description": "Get order"}}},
        },
    },
}


@pytest.fixture(autouse=True)
def restore_discovery_transport():
    """Ensure main.discovery_service.transport is restored after each mocked test."""
    original_transport = main.discovery_service.transport
    yield
    main.discovery_service.transport = original_transport


def build_mock_transport(routes: Dict[str, Any]) -> httpx.MockTransport:
    """Create an httpx.MockTransport returning scripted responses or raising exceptions."""

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        outcome = routes.get(url_str)
        if outcome is None:
            return httpx.Response(404, json={"detail": "Not found"})
        if isinstance(outcome, Exception):
            raise outcome
        if callable(outcome):
            return outcome(request)
        status_code, body = outcome
        if isinstance(body, (dict, list)):
            return httpx.Response(status_code, json=body)
        return httpx.Response(status_code, text=str(body))

    return httpx.MockTransport(handler)


def test_discover_v1_mocked_success():
    """Verify successful discovery of V1 metadata and spec via POST /api/discover."""
    main.discovery_service.transport = build_mock_transport(
        {"http://127.0.0.1:8001/openapi.json": (200, MOCK_V1_OPENAPI)}
    )

    resp = client.post("/api/discover", json={"base_url": "http://127.0.0.1:8001/"})
    assert resp.status_code == 200
    data = resp.json()

    meta = data["metadata"]
    assert meta["base_url"] == "http://127.0.0.1:8001"
    assert meta["openapi_url"] == "http://127.0.0.1:8001/openapi.json"
    assert meta["title"] == "Legacy Orders API V1"
    assert meta["version"] == "1.0.0"
    assert meta["openapi_version"] == "3.1.0"
    assert meta["paths"] == ["/api/v1/orders", "/api/v1/orders/{order_id}", "/health"]
    assert meta["methods"]["/api/v1/orders"] == ["GET", "POST"]
    assert meta["operations_count"] == 4
    assert data["spec"]["info"]["title"] == "Legacy Orders API V1"


def test_discover_v2_mocked_success():
    """Verify successful discovery of V2 metadata and spec via POST /api/discover."""
    main.discovery_service.transport = build_mock_transport(
        {"http://127.0.0.1:8002/openapi.json": (200, MOCK_V2_OPENAPI)}
    )

    resp = client.post("/api/discover", json={"base_url": "http://127.0.0.1:8002"})
    assert resp.status_code == 200
    data = resp.json()

    meta = data["metadata"]
    assert meta["title"] == "Modern Orders API V2"
    assert meta["version"] == "2.0.0"
    assert meta["openapi_version"] == "3.1.0"
    assert meta["paths"] == ["/api/v2/orders", "/api/v2/orders/{order_id}", "/health"]
    assert meta["methods"]["/api/v2/orders"] == ["GET", "POST"]
    assert meta["operations_count"] == 4


@pytest.mark.parametrize(
    "bad_url",
    [
        "   ",
        "not-a-url",
        "file:///etc/passwd",
        "ftp://127.0.0.1:8001",
        "http://user:pass@127.0.0.1:8001",
        "http://169.254.169.254/latest/meta-data",
        "http://metadata.google.internal",
        "http://10.0.0.5:8000",
        "http://192.168.1.10:8000",
        "http://0.0.0.0:8000",
        "http://127.0.0.1:8001?debug=1",
    ],
)
def test_discover_invalid_or_blocked_urls_return_400(bad_url: str):
    """Verify invalid schemes, malformed URLs, metadata IPs, and private IPs are blocked."""
    resp = client.post("/api/discover", json={"base_url": bad_url})
    assert resp.status_code == 400
    assert "detail" in resp.json()


def test_loopback_urls_allowed_by_validator():
    """Verify explicit local demo loopback URLs pass URL validation."""
    v1 = validate_and_build_openapi_url("http://127.0.0.1:8001/")
    assert v1.base_url == "http://127.0.0.1:8001"
    assert v1.openapi_url == "http://127.0.0.1:8001/openapi.json"

    v2 = validate_and_build_openapi_url("http://localhost:8002/openapi.json")
    assert v2.base_url == "http://localhost:8002"
    assert v2.openapi_url == "http://localhost:8002/openapi.json"


def test_discover_blocks_http_redirects():
    """Verify upstream 3xx redirects are blocked to prevent SSRF redirect bypasses."""
    main.discovery_service.transport = build_mock_transport(
        {
            "http://127.0.0.1:8001/openapi.json": lambda _req: httpx.Response(
                302, headers={"Location": "http://169.254.169.254/latest/meta-data"}
            )
        }
    )

    resp = client.post("/api/discover", json={"base_url": "http://127.0.0.1:8001"})
    assert resp.status_code == 400
    assert "redirect" in resp.json()["detail"].lower()


def test_discover_unavailable_service_returns_503():
    """Verify connection failures return HTTP 503 without internal stack traces."""
    main.discovery_service.transport = build_mock_transport(
        {
            "http://127.0.0.1:8001/openapi.json": httpx.ConnectError("Connection refused")
        }
    )

    resp = client.post("/api/discover", json={"base_url": "http://127.0.0.1:8001"})
    assert resp.status_code == 503
    assert "unable to connect" in resp.json()["detail"].lower()


def test_discover_timeout_returns_504():
    """Verify request timeouts return HTTP 504."""
    main.discovery_service.transport = build_mock_transport(
        {
            "http://127.0.0.1:8001/openapi.json": httpx.ReadTimeout("Read timed out")
        }
    )

    resp = client.post(
        "/api/discover",
        json={"base_url": "http://127.0.0.1:8001", "timeout_seconds": 1.5},
    )
    assert resp.status_code == 504
    assert "timed out" in resp.json()["detail"].lower()


def test_discover_invalid_json_returns_400():
    """Verify non-JSON responses from /openapi.json are rejected cleanly with HTTP 400."""
    main.discovery_service.transport = build_mock_transport(
        {"http://127.0.0.1:8001/openapi.json": (200, "<html>not json</html>")}
    )

    resp = client.post("/api/discover", json={"base_url": "http://127.0.0.1:8001"})
    assert resp.status_code == 400
    assert "not valid json" in resp.json()["detail"].lower()


def test_discover_invalid_openapi_document_returns_400():
    """Verify valid JSON that is not an OpenAPI document is rejected with HTTP 400."""
    main.discovery_service.transport = build_mock_transport(
        {"http://127.0.0.1:8001/openapi.json": (200, {"service": "orders", "ok": True})}
    )

    resp = client.post("/api/discover", json={"base_url": "http://127.0.0.1:8001"})
    assert resp.status_code == 400
    assert "not a valid openapi document" in resp.json()["detail"].lower()


def test_discover_upstream_http_error_returns_502():
    """Verify upstream 404/500 responses from /openapi.json return HTTP 502."""
    main.discovery_service.transport = build_mock_transport(
        {"http://127.0.0.1:8001/openapi.json": (500, {"error": "boom"})}
    )

    resp = client.post("/api/discover", json={"base_url": "http://127.0.0.1:8001"})
    assert resp.status_code == 502
    assert "http 500" in resp.json()["detail"].lower()


def test_live_diff_mocked_detects_orders_breaking_changes():
    """Verify POST /api/diff/live fetches both specs and delegates to existing diff engine."""
    main.discovery_service.transport = build_mock_transport(
        {
            "http://127.0.0.1:8001/openapi.json": (200, MOCK_V1_OPENAPI),
            "http://127.0.0.1:8002/openapi.json": (200, MOCK_V2_OPENAPI),
        }
    )

    resp = client.post(
        "/api/diff/live",
        json={
            "v1_base_url": "http://127.0.0.1:8001",
            "v2_base_url": "http://127.0.0.1:8002",
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["v1_metadata"]["title"] == "Legacy Orders API V1"
    assert data["v2_metadata"]["title"] == "Modern Orders API V2"

    diff = data["diff"]
    assert diff["is_compatible"] is False
    assert diff["breaking_count"] == 2
    assert diff["non_breaking_count"] == 2

    removed_paths = {c["path"] for c in diff["changes"] if c["change_type"] == "PATH_REMOVED"}
    added_paths = {c["path"] for c in diff["changes"] if c["change_type"] == "PATH_ADDED"}
    assert removed_paths == {"/api/v1/orders", "/api/v1/orders/{order_id}"}
    assert added_paths == {"/api/v2/orders", "/api/v2/orders/{order_id}"}


def test_existing_post_api_diff_regression():
    """Verify existing POST /api/diff paste/upload workflow remains completely intact."""
    resp = client.post(
        "/api/diff",
        json={
            "spec_v1": json.dumps(MOCK_V1_OPENAPI),
            "spec_v2": json.dumps(MOCK_V2_OPENAPI),
        },
    )
    assert resp.status_code == 200
    diff = resp.json()
    assert diff["is_compatible"] is False
    assert diff["breaking_count"] == 2
    assert diff["non_breaking_count"] == 2
