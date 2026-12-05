"""APIBridge AI - Backend Entry Point

Provides core FastAPI application, root status endpoint, health check,
and the OpenAPI structural diff engine API.
"""

import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional
import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

from diff_engine import DiffRequest, DiffSummary, OpenAPIDiffEngine
from discovery import (
    DiscoverAPIRequest,
    DiscoverAPIResponse,
    DiscoveryError,
    LiveDiffRequest,
    LiveDiffResponse,
    OpenAPIDiscoveryService,
)
from compatibility import (
    AnalyzeFixesRequest,
    CompatibilityAnalysisResponse,
    analyze_and_generate_fixes,
    validate_payload_against_schema,
)
from adapter_compiler import (
    AdapterRuleSpec,
    AdapterSpec,
    CompileRequest,
    CompileResult,
    GenerateSourceRequest,
    GenerateSourceResponse,
    WasmExecuteRequest,
    WasmExecuteResponse,
    build_adapter_spec_from_analysis,
    compile_adapter_to_wasm,
    execute_wasm_adapter,
    generate_rust_source,
)


class RootResponse(BaseModel):
    name: str
    version: str
    status: str
    message: str


class HealthResponse(BaseModel):
    status: str
    service: str


class SamplesResponse(BaseModel):
    v1: str
    v2: str
    v1_filename: str
    v2_filename: str


app = FastAPI(
    title="APIBridge AI",
    description="Autonomous API Breaking-Change Detection & WebAssembly Adapter Engine",
    version="0.1.0",
)

# Configure CORS for local development (e.g., React/Vite on port 5173)
raw_origins = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
allowed_origins: List[str] = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

diff_engine = OpenAPIDiffEngine()
discovery_service = OpenAPIDiscoveryService()


@app.get("/", response_model=RootResponse, tags=["General"])
async def root() -> RootResponse:
    """Root endpoint returning service identity and status."""
    return RootResponse(
        name="APIBridge AI",
        version="0.1.0",
        status="running",
        message="APIBridge AI backend is operational",
    )


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check() -> HealthResponse:
    """Health check endpoint to verify backend service readiness."""
    return HealthResponse(
        status="healthy",
        service="apibridge-backend",
    )


@app.post("/api/diff", response_model=DiffSummary, tags=["Diff Engine"])
@app.post("/diff", response_model=DiffSummary, include_in_schema=False)
async def compute_diff(payload: DiffRequest) -> DiffSummary:
    """Computes deterministic structural difference between OpenAPI v1 and v2 specifications.

    Accepts JSON or YAML OpenAPI specifications and returns categorized breaking
    and non-breaking changes.
    """
    try:
        summary = diff_engine.compare(payload.spec_v1, payload.spec_v2)
        return summary
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Diff engine encountered an unexpected error: {str(exc)}",
        )


@app.post("/api/discover", response_model=DiscoverAPIResponse, tags=["OpenAPI Discovery"])
@app.post("/discover", response_model=DiscoverAPIResponse, include_in_schema=False)
async def discover_openapi_spec(payload: DiscoverAPIRequest) -> DiscoverAPIResponse:
    """Discovers and validates an OpenAPI specification from a running API base URL."""
    try:
        metadata, spec, _ = await discovery_service.discover(
            base_url=payload.base_url,
            timeout_seconds=payload.timeout_seconds,
        )
        return DiscoverAPIResponse(metadata=metadata, spec=spec)
    except DiscoveryError as disc_err:
        raise HTTPException(status_code=disc_err.status_code, detail=disc_err.detail)
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="OpenAPI discovery encountered an internal error.",
        )


@app.post("/api/diff/live", response_model=LiveDiffResponse, tags=["Diff Engine", "OpenAPI Discovery"])
@app.post("/diff/live", response_model=LiveDiffResponse, include_in_schema=False)
async def compare_live_apis(payload: LiveDiffRequest) -> LiveDiffResponse:
    """Discovers OpenAPI specs from two live API URLs and runs the structural diff engine."""
    try:
        (v1_meta, _, v1_raw), (v2_meta, _, v2_raw) = await asyncio.gather(
            discovery_service.discover(
                base_url=payload.v1_base_url,
                timeout_seconds=payload.timeout_seconds,
            ),
            discovery_service.discover(
                base_url=payload.v2_base_url,
                timeout_seconds=payload.timeout_seconds,
            ),
        )
        diff_summary = diff_engine.compare(v1_raw, v2_raw)
        return LiveDiffResponse(
            v1_metadata=v1_meta,
            v2_metadata=v2_meta,
            diff=diff_summary,
        )
    except DiscoveryError as disc_err:
        raise HTTPException(status_code=disc_err.status_code, detail=disc_err.detail)
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Live API comparison encountered an internal error.",
        )


@app.post("/api/analyze-fixes", response_model=CompatibilityAnalysisResponse, tags=["Compatibility & Fixes"])
@app.post("/analyze-fixes", response_model=CompatibilityAnalysisResponse, include_in_schema=False)
async def analyze_compatibility_and_fixes(payload: AnalyzeFixesRequest) -> CompatibilityAnalysisResponse:
    """Analyzes backward compatibility, reasons over breaking changes, generates fixes,

    applies transformations to a sample payload, and validates against OpenAPI v2 schema.
    """
    try:
        diff_summary = diff_engine.compare(payload.spec_v1, payload.spec_v2)
        analysis_report = analyze_and_generate_fixes(
            diff_summary=diff_summary,
            v1_spec_raw=payload.spec_v1,
            v2_spec_raw=payload.spec_v2,
            sample_request=payload.sample_request,
            target_path=payload.target_path,
            target_method=payload.target_method,
        )
        return analysis_report
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Compatibility analyzer encountered an unexpected error: {str(exc)}",
        )


@app.get("/api/samples", response_model=SamplesResponse, tags=["Diff Engine"])
@app.get("/samples", response_model=SamplesResponse, include_in_schema=False)
async def get_sample_specs() -> SamplesResponse:
    """Returns sample OpenAPI v1 and v2 specifications demonstrating breaking and non-breaking changes."""
    samples_dir = Path(__file__).parent / "samples"
    v1_path = samples_dir / "v1_user_service.yaml"
    v2_path = samples_dir / "v2_user_service.yaml"

    if not v1_path.exists() or not v2_path.exists():
        raise HTTPException(status_code=404, detail="Sample OpenAPI files could not be found.")

    v1_content = v1_path.read_text(encoding="utf-8")
    v2_content = v2_path.read_text(encoding="utf-8")

    return SamplesResponse(
        v1=v1_content,
        v2=v2_content,
        v1_filename="v1_user_service.yaml",
        v2_filename="v2_user_service.yaml",
    )


# ============================================================================
# Milestone 4: WebAssembly Adapter Endpoints
# ============================================================================

class BuildSpecRequest(BaseModel):
    analysis: Optional[CompatibilityAnalysisResponse] = None
    spec_v1: Optional[str] = None
    spec_v2: Optional[str] = None
    sample_request: Optional[Dict[str, Any]] = None
    adapter_id: Optional[str] = "adapter_user_service"
    source_api: Optional[str] = "1.0.0"
    target_api: Optional[str] = "2.0.0"
    target_path: Optional[str] = "/users"
    target_method: Optional[str] = "POST"
    direction: Optional[str] = None


class WasmVerifyRequest(BaseModel):
    adapter_id: str
    input_payload: Optional[Dict[str, Any]] = None
    v2_payload: Optional[Dict[str, Any]] = None
    expected_v1_payload: Optional[Dict[str, Any]] = None
    target_spec: Optional[str] = None
    target_path: Optional[str] = None
    target_method: Optional[str] = "POST"
    direction: Optional[str] = None
    v1_base_url: Optional[str] = None
    v1_endpoint_path: Optional[str] = "/api/v1/orders/101"
    v2_base_url: Optional[str] = None
    v2_endpoint_path: Optional[str] = "/api/v2/orders/101"


class WasmVerifyResponse(BaseModel):
    passed: bool
    adapter_id: str
    v2_input: Optional[Dict[str, Any]] = None
    wasm_output: Optional[Dict[str, Any]] = None
    expected_v1: Optional[Dict[str, Any]] = None
    differences: List[str] = []
    execution_time_ms: float = 0.0
    error_message: Optional[str] = None
    verification_notes: Optional[str] = None


class AdapterStatusResponse(BaseModel):
    adapter_id: str
    compiled: bool
    wasm_path: Optional[str] = None
    wasm_size_bytes: Optional[int] = None
    target: str = "wasm32-wasip1"


@app.post("/api/adapter/spec", response_model=AdapterSpec, tags=["WebAssembly Adapter"])
@app.post("/adapter/spec", response_model=AdapterSpec, include_in_schema=False)
async def generate_adapter_specification(payload: BuildSpecRequest) -> AdapterSpec:
    """Builds a structured, validated Adapter Specification from compatibility analysis.

    Rejects unsafe default value synthesis and unsupported mapping patterns.
    """
    try:
        if payload.analysis:
            analysis_data = payload.analysis
        elif payload.spec_v1 and payload.spec_v2:
            diff_summary = diff_engine.compare(payload.spec_v1, payload.spec_v2)
            analysis_data = analyze_and_generate_fixes(
                diff_summary=diff_summary,
                v1_spec_raw=payload.spec_v1,
                v2_spec_raw=payload.spec_v2,
                sample_request=payload.sample_request,
                target_path=payload.target_path or "/users",
                target_method=payload.target_method or "POST",
            )
        else:
            raise HTTPException(
                status_code=400,
                detail="Either 'analysis' or both 'spec_v1' and 'spec_v2' must be supplied to build an adapter spec.",
            )

        spec = build_adapter_spec_from_analysis(
            analysis=analysis_data,
            adapter_id=payload.adapter_id or "adapter_user_service",
            source_api=payload.source_api or "1.0.0",
            target_api=payload.target_api or "2.0.0",
            target_path=payload.target_path or "/users",
            target_method=payload.target_method or "POST",
            direction=payload.direction,
        )
        return spec
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to build adapter specification: {str(exc)}")


@app.post("/api/adapter/generate", response_model=GenerateSourceResponse, tags=["WebAssembly Adapter"])
@app.post("/adapter/generate", response_model=GenerateSourceResponse, include_in_schema=False)
async def generate_source_code(payload: GenerateSourceRequest) -> GenerateSourceResponse:
    """Generates clean, safe, type-preserving Rust adapter source code from an Adapter Specification."""
    try:
        rust_source = generate_rust_source(payload.adapter_spec)
        return GenerateSourceResponse(
            adapter_spec=payload.adapter_spec,
            rust_source=rust_source,
            supported_rules_count=len(payload.adapter_spec.rules),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate Rust adapter source: {str(exc)}")


@app.post("/api/adapter/compile", response_model=CompileResult, tags=["WebAssembly Adapter"])
@app.post("/adapter/compile", response_model=CompileResult, include_in_schema=False)
async def compile_adapter(payload: CompileRequest) -> CompileResult:
    """Compiles the Rust adapter into a real wasm32-wasip1 WebAssembly module via Cargo/rustc."""
    try:
        spec = payload.adapter_spec
        if not spec:
            adapter_id = payload.adapter_id or "adapter_user_service"
            spec = AdapterSpec(adapter_id=adapter_id)

        result = compile_adapter_to_wasm(
            spec=spec,
            target=payload.target,
            release=payload.release,
        )
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Adapter compilation error: {str(exc)}")


@app.post("/api/adapter/execute", response_model=WasmExecuteResponse, tags=["WebAssembly Adapter"])
@app.post("/adapter/execute", response_model=WasmExecuteResponse, include_in_schema=False)
async def execute_adapter(payload: WasmExecuteRequest) -> WasmExecuteResponse:
    """Executes the compiled WebAssembly adapter against a real JSON payload via Wasmtime."""
    try:
        result = execute_wasm_adapter(
            adapter_id=payload.adapter_id,
            input_payload=payload.input_payload,
        )
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"WASM adapter runtime execution error: {str(exc)}")


def _extract_target_contract_schema(
    raw_spec: str,
    target_path: Optional[str],
    target_method: Optional[str],
    direction: Optional[str],
) -> Dict[str, Any]:
    """Extracts the request or response JSON schema from an OpenAPI spec for contract verification."""
    doc = diff_engine.resolve_references(diff_engine.parse_and_validate(raw_spec, "Target Spec"))
    paths = doc.get("paths", {}) or {}
    method_key = (target_method or ("get" if direction == "response" else "post")).lower()
    chosen_path = target_path

    if not chosen_path or chosen_path not in paths or not isinstance(paths[chosen_path].get(method_key), dict):
        chosen_path = None
        for cand_path, cand_ops in paths.items():
            if not isinstance(cand_ops, dict) or not isinstance(cand_ops.get(method_key), dict):
                continue
            op = cand_ops[method_key]
            if direction == "response" and isinstance(op.get("responses"), dict):
                chosen_path = cand_path
                break
            if direction != "response" and isinstance(op.get("requestBody"), dict):
                chosen_path = cand_path
                break

    if not chosen_path:
        return {}

    operation = paths.get(chosen_path, {}).get(method_key, {}) or {}
    if direction == "response":
        responses = operation.get("responses", {}) or {}
        resp_obj = responses.get("200") or responses.get("201")
        if resp_obj is None:
            for code, candidate_resp in responses.items():
                if str(code).startswith("2"):
                    resp_obj = candidate_resp
                    break
        schema = (
            (resp_obj or {})
            .get("content", {})
            .get("application/json", {})
            .get("schema", {})
        ) or {}
        if schema.get("type") == "array" and isinstance(schema.get("items"), dict):
            return schema["items"]
        return schema

    return (
        operation.get("requestBody", {})
        .get("content", {})
        .get("application/json", {})
        .get("schema", {})
    ) or {}


@app.post("/api/adapter/verify", response_model=WasmVerifyResponse, tags=["WebAssembly Adapter"])
@app.post("/adapter/verify", response_model=WasmVerifyResponse, include_in_schema=False)
async def verify_adapter_contract(payload: WasmVerifyRequest) -> WasmVerifyResponse:
    """Executes the compiled WASM adapter via Wasmtime and verifies the transformed output
    against either an expected payload (exact parity) or a target OpenAPI schema contract.
    """
    try:
        v2_input = payload.input_payload if payload.input_payload is not None else payload.v2_payload
        expected_v1 = payload.expected_v1_payload

        if v2_input is None and payload.v2_base_url:
            fetched_v2 = await discovery_service.fetch_json_endpoint(
                payload.v2_base_url,
                payload.v2_endpoint_path or "/api/v2/orders/101",
            )
            if isinstance(fetched_v2, list) and fetched_v2:
                fetched_v2 = fetched_v2[0]
            if not isinstance(fetched_v2, dict):
                raise HTTPException(status_code=400, detail="Fetched V2 sample payload must be a JSON object.")
            v2_input = fetched_v2

        if expected_v1 is None and payload.v1_base_url:
            fetched_v1 = await discovery_service.fetch_json_endpoint(
                payload.v1_base_url,
                payload.v1_endpoint_path or "/api/v1/orders/101",
            )
            if isinstance(fetched_v1, list) and fetched_v1:
                fetched_v1 = fetched_v1[0]
            if not isinstance(fetched_v1, dict):
                raise HTTPException(status_code=400, detail="Fetched V1 sample payload must be a JSON object.")
            expected_v1 = fetched_v1

        if v2_input is None:
            raise HTTPException(
                status_code=400,
                detail="Input payload (input_payload/v2_payload or v2_base_url) is required.",
            )

        if expected_v1 is None and not (payload.target_spec and payload.target_spec.strip()):
            raise HTTPException(
                status_code=400,
                detail="Either expected_v1_payload (or v1_base_url) or target_spec is required for verification.",
            )

        exec_res = execute_wasm_adapter(
            adapter_id=payload.adapter_id,
            input_payload=v2_input,
        )
        if not exec_res.success or exec_res.output_payload is None:
            return WasmVerifyResponse(
                passed=False,
                adapter_id=payload.adapter_id,
                v2_input=v2_input,
                wasm_output=exec_res.output_payload,
                expected_v1=expected_v1,
                differences=["WebAssembly execution failed."],
                execution_time_ms=exec_res.execution_time_ms,
                error_message=exec_res.error_message,
            )

        actual = exec_res.output_payload

        if expected_v1 is not None:
            differences: List[str] = []
            all_keys = sorted(set(expected_v1.keys()) | set(actual.keys()))
            for key in all_keys:
                if key not in actual:
                    differences.append(f"Missing expected key '{key}' (expected {expected_v1[key]!r}).")
                elif key not in expected_v1:
                    differences.append(f"Unexpected extra key '{key}' in WASM output ({actual[key]!r}).")
                elif actual[key] != expected_v1[key]:
                    differences.append(
                        f"Value mismatch on '{key}': expected {expected_v1[key]!r}, got {actual[key]!r}."
                    )

            return WasmVerifyResponse(
                passed=len(differences) == 0,
                adapter_id=payload.adapter_id,
                v2_input=v2_input,
                wasm_output=actual,
                expected_v1=expected_v1,
                differences=differences,
                execution_time_ms=exec_res.execution_time_ms,
                verification_notes="Verified exact field-by-field parity against expected target payload.",
            )

        # OpenAPI target schema validation mode (for pasted/uploaded specs)
        target_schema = _extract_target_contract_schema(
            raw_spec=payload.target_spec or "",
            target_path=payload.target_path,
            target_method=payload.target_method,
            direction=payload.direction,
        )
        if not target_schema:
            return WasmVerifyResponse(
                passed=False,
                adapter_id=payload.adapter_id,
                v2_input=v2_input,
                wasm_output=actual,
                expected_v1=None,
                differences=["Could not locate target OpenAPI request/response schema in target specification."],
                execution_time_ms=exec_res.execution_time_ms,
                verification_notes="Target OpenAPI contract schema could not be extracted.",
            )

        schema_validation = validate_payload_against_schema(actual, target_schema)
        return WasmVerifyResponse(
            passed=schema_validation.is_valid,
            adapter_id=payload.adapter_id,
            v2_input=v2_input,
            wasm_output=actual,
            expected_v1=None,
            differences=schema_validation.validation_errors,
            execution_time_ms=exec_res.execution_time_ms,
            verification_notes=schema_validation.notes,
        )
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except DiscoveryError as disc_err:
        raise HTTPException(status_code=disc_err.status_code, detail=disc_err.detail)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="WASM verification encountered an internal error.")


@app.get("/api/adapter/{adapter_id}/status", response_model=AdapterStatusResponse, tags=["WebAssembly Adapter"])
@app.get("/adapter/{adapter_id}/status", response_model=AdapterStatusResponse, include_in_schema=False)
async def get_adapter_status(adapter_id: str) -> AdapterStatusResponse:
    """Checks the compilation status and binary metadata of a WebAssembly adapter artifact."""
    adapters_dir = Path(__file__).parent / "adapters"
    candidate_debug = adapters_dir / adapter_id / "target" / "wasm32-wasip1" / "debug" / f"{adapter_id}.wasm"
    candidate_release = adapters_dir / adapter_id / "target" / "wasm32-wasip1" / "release" / f"{adapter_id}.wasm"

    target_file = None
    if candidate_release.exists():
        target_file = candidate_release
    elif candidate_debug.exists():
        target_file = candidate_debug

    if target_file and target_file.exists():
        return AdapterStatusResponse(
            adapter_id=adapter_id,
            compiled=True,
            wasm_path=str(target_file.resolve()),
            wasm_size_bytes=target_file.stat().st_size,
            target="wasm32-wasip1",
        )
    return AdapterStatusResponse(
        adapter_id=adapter_id,
        compiled=False,
    )


@app.get("/api/adapter/{adapter_id}/wasm", tags=["WebAssembly Adapter"])
@app.get("/adapter/{adapter_id}/wasm", include_in_schema=False)
async def download_adapter_wasm(adapter_id: str):
    """Downloads the compiled .wasm WebAssembly module binary."""
    adapters_dir = Path(__file__).parent / "adapters"
    candidate_debug = adapters_dir / adapter_id / "target" / "wasm32-wasip1" / "debug" / f"{adapter_id}.wasm"
    candidate_release = adapters_dir / adapter_id / "target" / "wasm32-wasip1" / "release" / f"{adapter_id}.wasm"

    target_file = None
    if candidate_release.exists():
        target_file = candidate_release
    elif candidate_debug.exists():
        target_file = candidate_debug

    if not target_file or not target_file.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Compiled WebAssembly module for '{adapter_id}' was not found. Please compile it first.",
        )

    return FileResponse(
        path=str(target_file),
        media_type="application/wasm",
        filename=f"{adapter_id}.wasm",
    )


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=True)
