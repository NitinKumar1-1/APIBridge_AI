"""Live Integration Tests for Stage 5: Automatic OpenAPI Discovery & Live Comparison.

Exercises the real APIBridge backend (/api/discover and /api/diff/live) against the
actual running Legacy Orders API V1 (port 8001) and Modern Orders API V2 (port 8002)
without any HTTP mocking.
"""

import json
import os
from pathlib import Path
import sys

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app  # noqa: E402

V1_BASE_URL = os.getenv("V1_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
V2_BASE_URL = os.getenv("V2_BASE_URL", "http://127.0.0.1:8002").rstrip("/")

client = TestClient(app)


def test_live_discover_v1_service():
    """Discover OpenAPI specification and metadata from the actual running V1 service."""
    resp = client.post("/api/discover", json={"base_url": V1_BASE_URL})
    assert resp.status_code == 200, f"Discovery failed for V1 ({V1_BASE_URL}): {resp.text}"

    payload = resp.json()
    meta = payload["metadata"]
    print("\n[LIVE V1 METADATA]", json.dumps(meta, indent=2))

    assert meta["base_url"] == V1_BASE_URL
    assert meta["openapi_url"] == f"{V1_BASE_URL}/openapi.json"
    assert meta["title"] == "Legacy Orders API V1"
    assert meta["version"] == "1.0.0"
    assert meta["openapi_version"].startswith("3.")
    assert meta["paths"] == ["/api/v1/orders", "/api/v1/orders/{order_id}", "/health"]
    assert meta["methods"]["/api/v1/orders"] == ["GET", "POST"]
    assert meta["methods"]["/api/v1/orders/{order_id}"] == ["GET"]
    assert meta["methods"]["/health"] == ["GET"]
    assert meta["operations_count"] == 4
    assert "OrderResponse" in payload["spec"]["components"]["schemas"]


def test_live_discover_v2_service():
    """Discover OpenAPI specification and metadata from the actual running V2 service."""
    resp = client.post("/api/discover", json={"base_url": V2_BASE_URL})
    assert resp.status_code == 200, f"Discovery failed for V2 ({V2_BASE_URL}): {resp.text}"

    payload = resp.json()
    meta = payload["metadata"]
    print("\n[LIVE V2 METADATA]", json.dumps(meta, indent=2))

    assert meta["base_url"] == V2_BASE_URL
    assert meta["openapi_url"] == f"{V2_BASE_URL}/openapi.json"
    assert meta["title"] == "Modern Orders API V2"
    assert meta["version"] == "2.0.0"
    assert meta["openapi_version"].startswith("3.")
    assert meta["paths"] == ["/api/v2/orders", "/api/v2/orders/{order_id}", "/health"]
    assert meta["methods"]["/api/v2/orders"] == ["GET", "POST"]
    assert meta["methods"]["/api/v2/orders/{order_id}"] == ["GET"]
    assert meta["methods"]["/health"] == ["GET"]
    assert meta["operations_count"] == 4
    assert "CustomerInfo" in payload["spec"]["components"]["schemas"]


def test_live_diff_v1_vs_v2_orders_services():
    """Run POST /api/diff/live against running V1 and V2 services and verify breaking changes."""
    resp = client.post(
        "/api/diff/live",
        json={"v1_base_url": V1_BASE_URL, "v2_base_url": V2_BASE_URL},
    )
    assert resp.status_code == 200, f"Live diff failed: {resp.text}"

    data = resp.json()
    v1_meta = data["v1_metadata"]
    v2_meta = data["v2_metadata"]
    diff = data["diff"]

    print("\n[LIVE DIFF SUMMARY]", json.dumps(diff, indent=2))

    assert v1_meta["title"] == "Legacy Orders API V1"
    assert v2_meta["title"] == "Modern Orders API V2"
    assert diff["is_compatible"] is False
    assert diff["breaking_count"] >= 2
    assert diff["non_breaking_count"] >= 2

    breaking_changes = [c for c in diff["changes"] if c["category"] == "BREAKING"]
    non_breaking_changes = [c for c in diff["changes"] if c["category"] == "NON_BREAKING"]

    removed_paths = {c["path"] for c in breaking_changes if c["change_type"] == "PATH_REMOVED"}
    added_paths = {c["path"] for c in non_breaking_changes if c["change_type"] == "PATH_ADDED"}

    assert "/api/v1/orders" in removed_paths
    assert "/api/v1/orders/{order_id}" in removed_paths
    assert "/api/v2/orders" in added_paths
    assert "/api/v2/orders/{order_id}" in added_paths


def test_end_to_end_live_orders_wasm_compatibility_fix():
    """Full end-to-end verification against running V1 (8001) and V2 (8002):
    Discover -> Live Diff -> Compatibility Rules -> Rust/WASM Compile -> Wasmtime Verify vs V1.
    """
    v1_spec = client.post("/api/discover", json={"base_url": V1_BASE_URL}).json()["spec"]
    v2_spec = client.post("/api/discover", json={"base_url": V2_BASE_URL}).json()["spec"]

    analysis_resp = client.post(
        "/api/analyze-fixes",
        json={
            "spec_v1": json.dumps(v1_spec),
            "spec_v2": json.dumps(v2_spec),
            "sample_request": {"customer_name": "Kiran Rao", "total": 1850, "status": "processing"},
            "target_path": "/api/v2/orders",
            "target_method": "POST",
        },
    )
    assert analysis_resp.status_code == 200, analysis_resp.text
    analysis = analysis_resp.json()
    assert analysis["sample_request_transformed"] == {
        "customer": {"name": "Kiran Rao"},
        "amount": 1850,
        "order_status": "processing",
    }

    spec_resp = client.post(
        "/api/adapter/spec",
        json={
            "analysis": analysis,
            "adapter_id": "adapter_orders_e2e_live",
            "source_api": "2.0.0",
            "target_api": "1.0.0",
            "target_path": "/api/v1/orders/101",
            "target_method": "GET",
            "direction": "response",
        },
    )
    assert spec_resp.status_code == 200, spec_resp.text
    adapter_spec = spec_resp.json()
    assert len(adapter_spec["rules"]) == 4

    compile_resp = client.post(
        "/api/adapter/compile",
        json={"adapter_spec": adapter_spec, "target": "wasm32-wasip1"},
    )
    assert compile_resp.status_code == 200, compile_resp.text
    compile_data = compile_resp.json()
    assert compile_data["success"] is True, compile_data.get("error_message")

    verify_resp = client.post(
        "/api/adapter/verify",
        json={
            "adapter_id": adapter_spec["adapter_id"],
            "v1_base_url": V1_BASE_URL,
            "v1_endpoint_path": "/api/v1/orders/101",
            "v2_base_url": V2_BASE_URL,
            "v2_endpoint_path": "/api/v2/orders/101",
        },
    )
    assert verify_resp.status_code == 200, verify_resp.text
    verify_data = verify_resp.json()
    print("\n[E2E WASM VERIFICATION OUTPUT]", json.dumps(verify_data, indent=2))

    assert verify_data["passed"] is True
    assert verify_data["differences"] == []
    assert verify_data["wasm_output"] == verify_data["expected_v1"] == {
        "order_id": 101,
        "customer_name": "Rahul Sharma",
        "total": 2500,
        "status": "delivered",
    }

