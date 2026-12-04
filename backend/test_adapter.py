"""Automated Tests for Milestone 4: Rust Adapter Generation, WebAssembly Compilation,
and Wasmtime Execution.
"""

from pathlib import Path
import pytest
from adapter_compiler import (
    AdapterRuleSpec,
    AdapterSpec,
    build_adapter_spec_from_analysis,
    compile_adapter_to_wasm,
    execute_wasm_adapter,
    generate_rust_source,
)
from compatibility import (
    CompatibilityAnalysisResponse,
    CompatibilityItem,
    CompatibilityStatus,
    FixStatus,
    TransformationActionType,
    TransformationInstruction,
)
from diff_engine import OpenAPIDiffEngine


@pytest.fixture
def sample_adapter_spec():
    return AdapterSpec(
        adapter_id="test_adapter_user",
        version="0.1.0",
        source_api="1.0.0",
        target_api="2.0.0",
        target_path="/users",
        target_method="POST",
        rules=[
            AdapterRuleSpec(
                rule_id="RULE-0001",
                action="split_string",
                from_field="full_name",
                to_fields=["first_name", "last_name"],
                delimiter=" ",
                description="Split full_name into first_name and last_name",
                is_safe=True,
            ),
            AdapterRuleSpec(
                rule_id="RULE-0002",
                action="convert_type",
                from_field="age",
                target_type="string",
                description="Convert age integer to string",
                is_safe=True,
            ),
            AdapterRuleSpec(
                rule_id="RULE-0003",
                action="set_default",
                to_field="tenant_id",
                default_value="default-org",
                description="Set default tenant_id",
                is_safe=True,
            ),
        ],
    )


# ----------------------------------------------------------------------------
# 1. Test Adapter Specification Validation
# ----------------------------------------------------------------------------
def test_adapter_spec_creation_and_validation(sample_adapter_spec):
    assert sample_adapter_spec.adapter_id == "test_adapter_user"
    assert len(sample_adapter_spec.rules) == 3
    assert sample_adapter_spec.rules[0].action == "split_string"
    assert sample_adapter_spec.rules[1].target_type == "string"


def test_build_adapter_spec_rejects_unsafe_pii_defaults():
    # If a rule tries to set personal user data as a default, it must be rejected
    mock_analysis = CompatibilityAnalysisResponse(
        total_changes=2,
        compatible_count=0,
        potentially_breaking_count=2,
        incompatible_count=0,
        inconclusive_count=0,
        fixes_generated_count=2,
        fixes_validated_count=0,
        manual_intervention_count=0,
        overall_compatibility=CompatibilityStatus.POTENTIALLY_BREAKING,
        summary_message="Mock analysis",
        items=[
            CompatibilityItem(
                change_id="CHG-001",
                change_type="REQUEST_BODY_FIELD_REQUIRED_ADDED",
                location="POST /users.requestBody.schema.properties.tenant_id",
                is_request=True,
                is_response=False,
                compatibility_status=CompatibilityStatus.POTENTIALLY_BREAKING,
                compatibility_reason="Required field added",
                can_automate_fix=True,
                suggested_transformations=[
                    TransformationInstruction(
                        action=TransformationActionType.SET_DEFAULT,
                        to_field="tenant_id",
                        default_value="org-123",
                        description="Safe default tenant",
                        is_safe=True,
                    )
                ],
            ),
            CompatibilityItem(
                change_id="CHG-002",
                change_type="REQUEST_BODY_FIELD_REQUIRED_ADDED",
                location="POST /users.requestBody.schema.properties.user_address",
                is_request=True,
                is_response=False,
                compatibility_status=CompatibilityStatus.POTENTIALLY_BREAKING,
                compatibility_reason="Required PII field added",
                can_automate_fix=False,
                suggested_transformations=[
                    TransformationInstruction(
                        action=TransformationActionType.SET_DEFAULT,
                        to_field="user_address",
                        default_value="Fake St",
                        description="Unsafe PII default",
                        is_safe=False,
                    )
                ],
            ),
        ],
    )

    spec = build_adapter_spec_from_analysis(mock_analysis, adapter_id="pii_check_adapter")
    assert len(spec.rules) == 1
    assert spec.rules[0].to_field == "tenant_id"
    assert not any("address" in (r.to_field or "") for r in spec.rules)


# ----------------------------------------------------------------------------
# 2. Test Rust Source Code Generation
# ----------------------------------------------------------------------------
def test_rust_source_generation_supports_all_actions():
    spec = AdapterSpec(
        adapter_id="full_test_adapter",
        version="0.1.0",
        source_api="1.0.0",
        target_api="2.0.0",
        target_path="/api/test",
        target_method="POST",
        rules=[
            AdapterRuleSpec(
                rule_id="R1",
                action="rename_field",
                from_field="old_code",
                to_field="new_code",
                description="Rename code",
            ),
            AdapterRuleSpec(
                rule_id="R2",
                action="map_field",
                from_field="source_tag",
                to_field="dest_tag",
                description="Map tag",
            ),
            AdapterRuleSpec(
                rule_id="R3",
                action="convert_type",
                from_field="num",
                target_type="string",
                description="Convert num to string",
            ),
            AdapterRuleSpec(
                rule_id="R4",
                action="split_string",
                from_field="full_name",
                to_fields=["first_name", "last_name"],
                delimiter=" ",
                description="Split name",
            ),
            AdapterRuleSpec(
                rule_id="R5",
                action="combine_fields",
                from_fields=["area_code", "local_number"],
                to_field="phone_full",
                delimiter="-",
                description="Combine phone",
            ),
            AdapterRuleSpec(
                rule_id="R6",
                action="set_default",
                to_field="status",
                default_value="active",
                description="Default status",
            ),
        ],
    )

    rust_code = generate_rust_source(spec)
    assert "use serde_json::Value;" in rust_code
    assert "pub fn transform_payload" in rust_code
    assert "fn main()" in rust_code

    # Check each action generates valid Rust snippets
    assert 'obj.remove("old_code")' in rust_code
    assert 'obj.insert("new_code"' in rust_code
    assert 'obj.get("source_tag").cloned()' in rust_code
    assert 'match "string"' in rust_code
    assert 's.split(" ")' in rust_code
    assert 'parts_to_combine.join("-")' in rust_code
    assert 'serde_json::json!("active")' in rust_code


# ----------------------------------------------------------------------------
# 3. Test Real WebAssembly Compilation & Execution
# ----------------------------------------------------------------------------
def test_wasm_compilation_and_execution(sample_adapter_spec, tmp_path):
    # Compile the adapter to a real WebAssembly module
    result = compile_adapter_to_wasm(
        sample_adapter_spec,
        target="wasm32-wasip1",
        base_dir=tmp_path,
        release=False,
    )

    assert result.success is True, f"WASM Compilation failed: {result.error_message}\nLogs:\n{result.cargo_logs}"
    assert result.wasm_file_path is not None
    assert Path(result.wasm_file_path).exists()
    assert result.wasm_size_bytes is not None and result.wasm_size_bytes > 1000

    # Execute the compiled WASM module with a sample JSON payload
    input_payload = {
        "full_name": "Alan Turing",
        "email": "alan@turing.org",
        "age": 41,
    }

    exec_res = execute_wasm_adapter(
        wasm_file_path=result.wasm_file_path,
        input_payload=input_payload,
        adapter_id=sample_adapter_spec.adapter_id,
    )

    assert exec_res.success is True, f"WASM execution error: {exec_res.error_message}"
    transformed = exec_res.output_payload
    assert transformed is not None

    # Verify transformations performed by the WASM module
    assert transformed["first_name"] == "Alan"
    assert transformed["last_name"] == "Turing"
    assert "full_name" not in transformed
    assert transformed["age"] == "41"  # converted from integer to string
    assert transformed["tenant_id"] == "default-org"  # injected default
    assert transformed["email"] == "alan@turing.org"
    assert exec_res.execution_time_ms > 0.0


# ----------------------------------------------------------------------------
# 4. Test FastAPI Adapter Endpoints
# ----------------------------------------------------------------------------
def test_adapter_api_endpoints(sample_adapter_spec):
    from fastapi.testclient import TestClient
    from main import app

    client = TestClient(app)

    # 1. POST /api/adapter/generate
    gen_resp = client.post("/api/adapter/generate", json={"adapter_spec": sample_adapter_spec.model_dump()})
    assert gen_resp.status_code == 200
    gen_data = gen_resp.json()
    assert "rust_source" in gen_data
    assert "fn transform_payload" in gen_data["rust_source"]
    assert gen_data["supported_rules_count"] == 3

    # 2. POST /api/adapter/compile
    comp_resp = client.post("/api/adapter/compile", json={"adapter_spec": sample_adapter_spec.model_dump()})
    assert comp_resp.status_code == 200
    comp_data = comp_resp.json()
    assert comp_data["success"] is True, f"Compilation error: {comp_data.get('error_message')}"
    assert comp_data["wasm_size_bytes"] > 1000

    # 3. GET /api/adapter/{adapter_id}/status
    status_resp = client.get(f"/api/adapter/{sample_adapter_spec.adapter_id}/status")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["compiled"] is True
    assert status_data["adapter_id"] == sample_adapter_spec.adapter_id

    # 4. POST /api/adapter/execute
    exec_resp = client.post(
        "/api/adapter/execute",
        json={
            "adapter_id": sample_adapter_spec.adapter_id,
            "input_payload": {
                "full_name": "Grace Hopper",
                "age": 85,
            },
        },
    )
    assert exec_resp.status_code == 200
    exec_data = exec_resp.json()
    assert exec_data["success"] is True
    assert exec_data["output_payload"]["first_name"] == "Grace"
    assert exec_data["output_payload"]["last_name"] == "Hopper"
    assert exec_data["output_payload"]["age"] == "85"
    assert exec_data["output_payload"]["tenant_id"] == "default-org"

    # 5. GET /api/adapter/{adapter_id}/wasm
    wasm_resp = client.get(f"/api/adapter/{sample_adapter_spec.adapter_id}/wasm")
    assert wasm_resp.status_code == 200
    assert wasm_resp.headers["content-type"] == "application/wasm"
    assert wasm_resp.content.startswith(b"\x00asm")


