"""APIBridge AI - Milestone 4: Rust Adapter Generation and WebAssembly Compilation.

Provides structured adapter specifications, safe Rust source synthesis using serde_json,
headless WebAssembly compilation via Cargo/rustc, and real runtime execution using Wasmtime.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import json
import os
import shutil
import subprocess
import time
from pydantic import BaseModel, Field

from compatibility import (
    CompatibilityAnalysisResponse,
    CompatibilityItem,
    RESTRICTED_PII_KEYWORDS,
    TransformationActionType,
    TransformationInstruction,
)


# ============================================================================
# Adapter Specification Data Models
# ============================================================================

class AdapterRuleSpec(BaseModel):
    rule_id: str
    action: str
    direction: str = "request"  # request or response
    from_field: Optional[str] = None
    to_field: Optional[str] = None
    from_fields: Optional[List[str]] = None
    to_fields: Optional[List[str]] = None
    target_type: Optional[str] = None
    default_value: Optional[Any] = None
    delimiter: Optional[str] = " "
    description: str
    is_safe: bool = True
    validation_status: str = "VALIDATED"  # VALIDATED, GENERATED, REJECTED


class AdapterSpec(BaseModel):
    adapter_id: str = "adapter_user_service"
    version: str = "0.1.0"
    source_api: str = "1.0.0"
    target_api: str = "2.0.0"
    target_path: str = "/users"
    target_method: str = "POST"
    rules: List[AdapterRuleSpec] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class GenerateSourceRequest(BaseModel):
    adapter_spec: AdapterSpec


class GenerateSourceResponse(BaseModel):
    adapter_spec: AdapterSpec
    rust_source: str
    supported_rules_count: int


class CompileRequest(BaseModel):
    adapter_spec: Optional[AdapterSpec] = None
    adapter_id: Optional[str] = None
    target: str = "wasm32-wasip1"
    release: bool = False


class CompileResult(BaseModel):
    success: bool
    adapter_id: str
    target: str
    wasm_file_path: Optional[str] = None
    wasm_size_bytes: Optional[int] = None
    build_duration_ms: int = 0
    error_message: Optional[str] = None
    cargo_logs: str = ""


class WasmExecuteRequest(BaseModel):
    adapter_id: str
    input_payload: Dict[str, Any]


class WasmExecuteResponse(BaseModel):
    success: bool
    adapter_id: str
    output_payload: Optional[Dict[str, Any]] = None
    execution_time_ms: float = 0.0
    error_message: Optional[str] = None


# ============================================================================
# Step 2: Adapter Specification Builder
# ============================================================================

def build_adapter_spec_from_analysis(
    analysis: CompatibilityAnalysisResponse,
    adapter_id: str = "adapter_user_service",
    source_api: str = "1.0.0",
    target_api: str = "2.0.0",
    target_path: str = "/users",
    target_method: str = "POST",
    direction: Optional[str] = None,
) -> AdapterSpec:
    """Extracts approved, validated, and safe transformation mappings into a structured

    Adapter Specification. Rejects unvalidated or unsafe mappings.
    Optional 'direction' ('request' or 'response') filters rules to a single flow direction.
    """
    rules: List[AdapterRuleSpec] = []
    rule_counter = 0
    desired_dir = direction.lower() if direction in ("request", "response") else None

    for item in analysis.items:
        item_direction = "response" if item.is_response else "request"
        if desired_dir is not None and item_direction != desired_dir:
            continue

        for instr in item.suggested_transformations:
            # Enforce safety check: reject unsafe mappings or missing information
            if not instr.is_safe:
                continue

            # Check for PII safety: Never allow automated default invention of personal data
            if instr.action == TransformationActionType.SET_DEFAULT and instr.to_field:
                field_lower = instr.to_field.lower()
                if any(pii in field_lower for pii in RESTRICTED_PII_KEYWORDS):
                    continue

            rule_counter += 1

            rules.append(
                AdapterRuleSpec(
                    rule_id=f"RULE-{rule_counter:04d}",
                    action=instr.action.value if hasattr(instr.action, "value") else str(instr.action),
                    direction=item_direction,
                    from_field=instr.from_field,
                    to_field=instr.to_field,
                    from_fields=instr.from_fields,
                    to_fields=instr.to_fields,
                    target_type=instr.target_type,
                    default_value=instr.default_value,
                    delimiter=instr.delimiter or " ",
                    description=instr.description,
                    is_safe=True,
                    validation_status="VALIDATED",
                )
            )

    return AdapterSpec(
        adapter_id=adapter_id,
        version="0.1.0",
        source_api=source_api,
        target_api=target_api,
        target_path=target_path,
        target_method=target_method,
        rules=rules,
    )


# ============================================================================
# Step 3: Rust Adapter Source Code Generator
# ============================================================================

def _rust_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _rust_extract_expr(field: str) -> str:
    esc = _rust_escape(field)
    if "." in field:
        return f'extract_field(obj, "{esc}")'
    return f'obj.remove("{esc}")'


def _rust_get_cloned_expr(field: str) -> str:
    esc = _rust_escape(field)
    if "." in field:
        return f'get_field(obj, "{esc}").cloned()'
    return f'obj.get("{esc}").cloned()'


def _rust_get_mut_expr(field: str) -> str:
    esc = _rust_escape(field)
    if "." in field:
        return f'get_field_mut(obj, "{esc}")'
    return f'obj.get_mut("{esc}")'


def _rust_insert_stmt(field: str, val_expr: str, indent: str = "        ") -> str:
    esc = _rust_escape(field)
    if "." in field:
        return f'{indent}insert_field(obj, "{esc}", {val_expr});'
    return f'{indent}obj.insert("{esc}".to_string(), {val_expr});'


def generate_rust_source(spec: AdapterSpec) -> str:
    """Synthesizes high-performance, safe Rust code from an AdapterSpec using serde_json.

    Supports both flat keys and nested dot-separated field paths (e.g. 'customer.name')
    across all six transformation actions:
    - rename_field
    - map_field
    - convert_type
    - split_string
    - combine_fields
    - set_default
    """
    rule_snippets: List[str] = []

    for rule in spec.rules:
        action = rule.action

        if action == "rename_field" and rule.from_field and rule.to_field:
            extract_expr = _rust_extract_expr(rule.from_field)
            insert_stmt = _rust_insert_stmt(rule.to_field, "val")
            rule_snippets.append(f"""    // {rule.rule_id}: Rename field '{rule.from_field}' -> '{rule.to_field}'
    if let Some(val) = {extract_expr} {{
{insert_stmt}
    }}""")

        elif action == "map_field" and rule.from_field and rule.to_field:
            get_expr = _rust_get_cloned_expr(rule.from_field)
            insert_stmt = _rust_insert_stmt(rule.to_field, "val")
            rule_snippets.append(f"""    // {rule.rule_id}: Map field '{rule.from_field}' -> '{rule.to_field}'
    if let Some(val) = {get_expr} {{
{insert_stmt}
    }}""")

        elif action == "convert_type" and rule.from_field and rule.target_type:
            target_key = rule.to_field or rule.from_field
            target_type = rule.target_type.lower()
            get_mut_expr = _rust_get_mut_expr(target_key)
            rule_snippets.append(f"""    // {rule.rule_id}: Convert field '{target_key}' to {target_type}
    if let Some(val) = {get_mut_expr} {{
        match "{target_type}" {{
            "string" => {{
                let s = match val {{
                    Value::String(s) => s.clone(),
                    Value::Number(n) => n.to_string(),
                    Value::Bool(b) => b.to_string(),
                    _ => val.to_string(),
                }};
                *val = Value::String(s);
            }}
            "integer" | "int" => {{
                if let Some(s) = val.as_str() {{
                    if let Ok(i) = s.parse::<i64>() {{
                        *val = Value::Number(i.into());
                    }}
                }} else if let Some(f) = val.as_f64() {{
                    *val = Value::Number((f as i64).into());
                }}
            }}
            "number" | "float" => {{
                if let Some(s) = val.as_str() {{
                    if let Ok(f) = s.parse::<f64>() {{
                        if let Some(num) = serde_json::Number::from_f64(f) {{
                            *val = Value::Number(num);
                        }}
                    }}
                }}
            }}
            "boolean" | "bool" => {{
                if let Some(s) = val.as_str() {{
                    *val = Value::Bool(s.eq_ignore_ascii_case("true") || s == "1");
                }}
            }}
            _ => {{}}
        }}
    }}""")

        elif action == "split_string" and rule.from_field and rule.to_fields:
            delimiter = _rust_escape(rule.delimiter or " ")
            extract_expr = _rust_extract_expr(rule.from_field)
            to_fields = rule.to_fields
            if len(to_fields) == 2:
                ins0 = _rust_insert_stmt(to_fields[0], "Value::String(part0.to_string())")
                ins1 = _rust_insert_stmt(to_fields[1], "Value::String(part1)")
                rule_snippets.append(f"""    // {rule.rule_id}: Split '{rule.from_field}' into [{to_fields[0]}, {to_fields[1]}]
    if let Some(Value::String(s)) = {extract_expr} {{
        let parts: Vec<&str> = s.split("{delimiter}").collect();
        let part0 = parts.get(0).copied().unwrap_or("");
        let part1 = if parts.len() > 1 {{ parts[1..].join("{delimiter}") }} else {{ String::new() }};
{ins0}
{ins1}
    }}""")
            else:
                fields_assign = "\n".join([
                    f"""        let part_{i} = parts.get({i}).copied().unwrap_or("");
{_rust_insert_stmt(f, f"Value::String(part_{i}.to_string())")}"""
                    for i, f in enumerate(to_fields)
                ])
                rule_snippets.append(f"""    // {rule.rule_id}: Split '{rule.from_field}' into {to_fields}
    if let Some(Value::String(s)) = {extract_expr} {{
        let parts: Vec<&str> = s.split("{delimiter}").collect();
{fields_assign}
    }}""")

        elif action == "combine_fields" and rule.from_fields and rule.to_field:
            delimiter = _rust_escape(rule.delimiter or " ")
            fields_arr = ", ".join([f'"{_rust_escape(f)}"' for f in rule.from_fields])
            insert_stmt = _rust_insert_stmt(rule.to_field, f'Value::String(parts_to_combine.join("{delimiter}"))')
            rule_snippets.append(f"""    // {rule.rule_id}: Combine [{fields_arr}] into '{rule.to_field}'
    let mut parts_to_combine = Vec::new();
    for field_name in &[{fields_arr}] {{
        if let Some(val) = extract_field(obj, *field_name) {{
            let str_val = match val {{
                Value::String(s) => s,
                _ => val.to_string(),
            }};
            parts_to_combine.push(str_val);
        }}
    }}
    if !parts_to_combine.is_empty() {{
{insert_stmt}
    }}""")

        elif action == "set_default" and rule.to_field:
            def_val_json = json.dumps(rule.default_value if rule.default_value is not None else "")
            esc_to = _rust_escape(rule.to_field)
            missing_cond = f'get_field(obj, "{esc_to}").is_none()' if "." in rule.to_field else f'!obj.contains_key("{esc_to}")'
            insert_stmt = _rust_insert_stmt(rule.to_field, f"serde_json::json!({def_val_json})")
            rule_snippets.append(f"""    // {rule.rule_id}: Set default value for '{rule.to_field}'
    if {missing_cond} {{
{insert_stmt}
    }}""")

    rules_body = "\n\n".join(rule_snippets) if rule_snippets else "    // No transformation rules defined\n"

    rust_code = f"""//! APIBridge AI Auto-Generated WebAssembly Compatibility Adapter
//!
//! Adapter ID:   {spec.adapter_id}
//! Version:      {spec.version}
//! Source API:   v{spec.source_api}
//! Target API:   v{spec.target_api}
//! Target Route: {spec.target_path} [{spec.target_method}]
//! Rules Count:  {len(spec.rules)}
//! Generated at: {spec.created_at}

use std::io::{{self, Read}};
use serde_json::Value;

#[allow(dead_code)]
fn get_field<'a>(obj: &'a serde_json::Map<String, Value>, path: &str) -> Option<&'a Value> {{
    if !path.contains('.') {{
        return obj.get(path);
    }}
    let mut parts = path.split('.');
    let first = parts.next()?;
    let mut current = obj.get(first)?;
    for part in parts {{
        current = current.as_object()?.get(part)?;
    }}
    Some(current)
}}

#[allow(dead_code)]
fn get_field_mut<'a>(obj: &'a mut serde_json::Map<String, Value>, path: &str) -> Option<&'a mut Value> {{
    if !path.contains('.') {{
        return obj.get_mut(path);
    }}
    let mut parts = path.split('.');
    let first = parts.next()?;
    let mut current = obj.get_mut(first)?;
    for part in parts {{
        current = current.as_object_mut()?.get_mut(part)?;
    }}
    Some(current)
}}

#[allow(dead_code)]
fn remove_from_map(map: &mut serde_json::Map<String, Value>, parts: &[&str]) -> Option<Value> {{
    if parts.is_empty() {{
        return None;
    }}
    if parts.len() == 1 {{
        return map.remove(parts[0]);
    }}
    let child_is_empty;
    let extracted;
    {{
        let child_val = map.get_mut(parts[0])?;
        let child_map = child_val.as_object_mut()?;
        extracted = remove_from_map(child_map, &parts[1..]);
        child_is_empty = child_map.is_empty();
    }}
    if child_is_empty {{
        map.remove(parts[0]);
    }}
    extracted
}}

#[allow(dead_code)]
fn extract_field(obj: &mut serde_json::Map<String, Value>, path: &str) -> Option<Value> {{
    if !path.contains('.') {{
        return obj.remove(path);
    }}
    let parts: Vec<&str> = path.split('.').collect();
    remove_from_map(obj, &parts)
}}

#[allow(dead_code)]
fn insert_field(obj: &mut serde_json::Map<String, Value>, path: &str, val: Value) {{
    if !path.contains('.') {{
        obj.insert(path.to_string(), val);
        return;
    }}
    let parts: Vec<&str> = path.split('.').collect();
    let mut current = obj;
    for part in &parts[..parts.len() - 1] {{
        let needs_init = !matches!(current.get(*part), Some(Value::Object(_)));
        if needs_init {{
            current.insert((*part).to_string(), Value::Object(serde_json::Map::new()));
        }}
        if let Some(Value::Object(next_map)) = current.get_mut(*part) {{
            current = next_map;
        }} else {{
            return;
        }}
    }}
    current.insert(parts[parts.len() - 1].to_string(), val);
}}

/// Transforms an incoming JSON payload adhering to the API v{spec.source_api} contract
/// into a compliant API v{spec.target_api} format.
pub fn transform_payload(mut payload: Value) -> Result<Value, String> {{
    let obj = match payload.as_object_mut() {{
        Some(map) => map,
        None => return Err("Expected JSON root to be an object".to_string()),
    }};

{rules_body}

    Ok(payload)
}}

/// WebAssembly entrypoint via standard I/O (compatible with wasm32-wasip1 runtime and CLI)
fn main() {{
    let mut input = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut input) {{
        eprintln!("Failed to read stdin: {{}}", e);
        std::process::exit(1);
    }}

    let parsed: Value = match serde_json::from_str(&input) {{
        Ok(v) => v,
        Err(e) => {{
            eprintln!("Invalid JSON input: {{}}", e);
            std::process::exit(2);
        }}
    }};

    match transform_payload(parsed) {{
        Ok(transformed) => {{
            let output = match serde_json::to_string_pretty(&transformed) {{
                Ok(s) => s,
                Err(e) => {{
                    eprintln!("Failed to serialize transformed JSON: {{}}", e);
                    std::process::exit(3);
                }}
            }};
            print!("{{}}", output);
        }}
        Err(err_msg) => {{
            eprintln!("Transformation error: {{}}", err_msg);
            std::process::exit(4);
        }}
    }}
}}
"""
    return rust_code


# ============================================================================
# Step 4: WebAssembly Compilation Engine
# ============================================================================

CARGO_LOCK_TEMPLATE = """# This file is automatically @generated by Cargo.
# It is not intended for manual editing.
version = 4

[[package]]
name = "itoa"
version = "1.0.18"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "8f42a60cbdf9a97f5d2305f08a87dc4e09308d1276d28c869c684d7777685682"

[[package]]
name = "memchr"
version = "2.8.3"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "cf8baf1c55e62ffcace7a9f06f4bd9cd3f0c4beb022d3b367256b91b87513d98"

[[package]]
name = "proc-macro2"
version = "1.0.107"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "985e7ec9bb745e6ce6535b544d84d6cd6f7ad8bd711c398938ae983b91a766d9"
dependencies = [
 "unicode-ident",
]

[[package]]
name = "quote"
version = "1.0.47"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "1fbf4db142a473a8d80c26bbf18454ed458bf8d26c8219c331daecfdbd079001"
dependencies = [
 "proc-macro2",
]

[[package]]
name = "serde"
version = "1.0.229"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "4148590afebada386688f18773da617792bf2ef03ffc1e4cbd2b1d45b023e0ba"
dependencies = [
 "serde_core",
 "serde_derive",
]

[[package]]
name = "serde_core"
version = "1.0.229"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "67dca2c9c51e58a4791a4b1ed58308b39c64224d349a935ab5039aa360942a48"
dependencies = [
 "serde_derive",
]

[[package]]
name = "serde_derive"
version = "1.0.229"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "e7a5d71263a5a7d47b41f6b3f06ba276f10cc18b0931f1799f710578e2309348"
dependencies = [
 "proc-macro2",
 "quote",
 "syn",
]

[[package]]
name = "serde_json"
version = "1.0.154"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "e7e9cc8b1b85264074fbcc02a88680c4096b1e47df8f739dceb03bf482f04bd6"
dependencies = [
 "itoa",
 "memchr",
 "serde",
 "serde_core",
 "zmij",
]

[[package]]
name = "syn"
version = "3.0.9"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "d78c8dee4c7bf0e14673097256fed6142ce9d3b85a408189d07482442145823b"
dependencies = [
 "proc-macro2",
 "quote",
 "unicode-ident",
]

[[package]]
name = "{PACKAGE_NAME}"
version = "0.1.0"
dependencies = [
 "serde",
 "serde_json",
]

[[package]]
name = "unicode-ident"
version = "1.0.27"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "a2c754d6c33795a1c324727428e5a7dedb5b06195f9890bdbcba760d3e246563"

[[package]]
name = "zmij"
version = "1.0.23"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "29666d0abbfad1e3dc4dcf6144730dd3a3ab225bbbdac83319345b1b44ccfc1b"
"""


def get_adapters_base_dir() -> Path:
    """Returns directory where generated adapters are stored."""
    base = Path(__file__).parent / "adapters"
    base.mkdir(parents=True, exist_ok=True)
    return base


def compile_adapter_to_wasm(
    spec: AdapterSpec,
    target: str = "wasm32-wasip1",
    release: bool = False,
    base_dir: Optional[Path] = None,
) -> CompileResult:
    """Generates Rust adapter project files, builds with Cargo, and compiles to WebAssembly.

    Returns:
        CompileResult with module path, size, timing, and compilation logs.
    """
    adapter_id = spec.adapter_id or "adapter_user_service"
    adapters_root = base_dir or get_adapters_base_dir()
    project_dir = adapters_root / adapter_id

    # Create project directory structure
    src_dir = project_dir / "src"
    src_dir.mkdir(parents=True, exist_ok=True)

    # 1. Write Cargo.toml
    cargo_toml_content = f"""[package]
name = "{adapter_id}"
version = "{spec.version}"
edition = "2021"

[dependencies]
serde = {{ version = "1.0", features = ["derive"] }}
serde_json = "1.0"
"""
    (project_dir / "Cargo.toml").write_text(cargo_toml_content, encoding="utf-8")

    # 2. Pre-seed Cargo.lock to ensure fast, offline compilation
    lock_content = CARGO_LOCK_TEMPLATE.replace("{PACKAGE_NAME}", adapter_id)
    (project_dir / "Cargo.lock").write_text(lock_content, encoding="utf-8")

    # 3. Write generated src/main.rs
    rust_source = generate_rust_source(spec)
    (src_dir / "main.rs").write_text(rust_source, encoding="utf-8")

    # 4. Execute Cargo compilation
    start_time = time.time()
    profile = "release" if release else "debug"

    # Try offline build first
    cmd = ["cargo", "build", "--target", target, "--offline"]
    if release:
        cmd.append("--release")

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            timeout=120,
        )

        # Fallback without --offline if offline fails
        if proc.returncode != 0:
            cmd_online = ["cargo", "build", "--target", target]
            if release:
                cmd_online.append("--release")
            proc = subprocess.run(
                cmd_online,
                cwd=str(project_dir),
                capture_output=True,
                text=True,
                timeout=120,
            )

        duration_ms = int((time.time() - start_time) * 1000)
        logs = f"=== STDOUT ===\n{proc.stdout}\n=== STDERR ===\n{proc.stderr}"

        if proc.returncode != 0:
            return CompileResult(
                success=False,
                adapter_id=adapter_id,
                target=target,
                build_duration_ms=duration_ms,
                error_message=f"Cargo build failed with exit code {proc.returncode}:\n{proc.stderr}",
                cargo_logs=logs,
            )

        # 5. Verify output wasm file exists
        output_wasm = project_dir / "target" / target / profile / f"{adapter_id}.wasm"
        if not output_wasm.exists():
            return CompileResult(
                success=False,
                adapter_id=adapter_id,
                target=target,
                build_duration_ms=duration_ms,
                error_message=f"Expected WASM output file not found at {output_wasm}",
                cargo_logs=logs,
            )

        file_size = output_wasm.stat().st_size
        return CompileResult(
            success=True,
            adapter_id=adapter_id,
            target=target,
            wasm_file_path=str(output_wasm.resolve()),
            wasm_size_bytes=file_size,
            build_duration_ms=duration_ms,
            cargo_logs=logs,
        )

    except subprocess.TimeoutExpired:
        return CompileResult(
            success=False,
            adapter_id=adapter_id,
            target=target,
            build_duration_ms=120000,
            error_message="Cargo build timed out after 120 seconds.",
        )
    except Exception as exc:
        return CompileResult(
            success=False,
            adapter_id=adapter_id,
            target=target,
            error_message=f"Unexpected compiler execution error: {str(exc)}",
        )


# ============================================================================
# Step 5: WebAssembly Runtime Execution Engine (Wasmtime)
# ============================================================================

def execute_wasm_adapter(
    input_or_path: Optional[Union[str, Path, Dict[str, Any]]] = None,
    input_payload: Optional[Dict[str, Any]] = None,
    adapter_id: str = "adapter",
    wasm_file_path: Optional[Union[str, Path]] = None,
) -> WasmExecuteResponse:
    """Executes a compiled WebAssembly adapter using Python's wasmtime runtime.

    Passes the input JSON payload via WASI stdin and captures the transformed
    JSON from WASI stdout. Supports both positional and keyword invocation styles.
    """
    if isinstance(input_or_path, (str, Path)):
        path = Path(input_or_path)
        actual_payload = input_payload or {}
    elif isinstance(input_or_path, dict):
        actual_payload = input_or_path
        if wasm_file_path:
            path = Path(wasm_file_path)
        else:
            adapters_root = get_adapters_base_dir()
            candidate_release = adapters_root / adapter_id / "target" / "wasm32-wasip1" / "release" / f"{adapter_id}.wasm"
            candidate_debug = adapters_root / adapter_id / "target" / "wasm32-wasip1" / "debug" / f"{adapter_id}.wasm"
            path = candidate_release if candidate_release.exists() else candidate_debug
    else:
        actual_payload = input_payload or {}
        if wasm_file_path:
            path = Path(wasm_file_path)
        else:
            adapters_root = get_adapters_base_dir()
            candidate_release = adapters_root / adapter_id / "target" / "wasm32-wasip1" / "release" / f"{adapter_id}.wasm"
            candidate_debug = adapters_root / adapter_id / "target" / "wasm32-wasip1" / "debug" / f"{adapter_id}.wasm"
            path = candidate_release if candidate_release.exists() else candidate_debug

    if not path or not path.exists():
        return WasmExecuteResponse(
            success=False,
            adapter_id=adapter_id,
            error_message=f"WASM file not found at '{path}'. Please compile the adapter first.",
        )

    start_time = time.perf_counter()

    try:
        import wasmtime
        import tempfile

        # Configure wasmtime engine, store and WASI
        engine = wasmtime.Engine()
        linker = wasmtime.Linker(engine)
        linker.define_wasi()

        wasi = wasmtime.WasiConfig()

        # Write stdin bytes
        stdin_bytes = json.dumps(input_payload).encode("utf-8")
        stdin_temp = tempfile.NamedTemporaryFile(delete=False)
        stdin_temp.write(stdin_bytes)
        stdin_temp.flush()
        stdin_temp.close()
        wasi.stdin_file = stdin_temp.name

        # Prepare stdout capture file
        stdout_temp = tempfile.NamedTemporaryFile(delete=False)
        stdout_temp.close()
        wasi.stdout_file = stdout_temp.name

        # Prepare stderr capture file
        stderr_temp = tempfile.NamedTemporaryFile(delete=False)
        stderr_temp.close()
        wasi.stderr_file = stderr_temp.name

        store = wasmtime.Store(engine)
        store.set_wasi(wasi)

        module = wasmtime.Module.from_file(engine, str(path))
        instance = linker.instantiate(store, module)

        # Call WASI entrypoint
        start_fn = instance.exports(store).get("_start")
        if start_fn:
            try:
                start_fn(store)
            except wasmtime.ExitTrap as trap:
                if trap.code != 0:
                    stderr_content = Path(stderr_temp.name).read_text(encoding="utf-8", errors="replace")
                    return WasmExecuteResponse(
                        success=False,
                        adapter_id=adapter_id,
                        error_message=f"WASM execution exited with code {trap.code}: {stderr_content}",
                    )

        # Read output from stdout
        stdout_content = Path(stdout_temp.name).read_text(encoding="utf-8", errors="replace")
        stderr_content = Path(stderr_temp.name).read_text(encoding="utf-8", errors="replace")

        # Clean up temp files
        for f in (stdin_temp.name, stdout_temp.name, stderr_temp.name):
            try:
                os.remove(f)
            except OSError:
                pass

        if not stdout_content.strip():
            return WasmExecuteResponse(
                success=False,
                adapter_id=adapter_id,
                error_message=f"WASM output was empty. Stderr: {stderr_content}",
            )

        parsed_output = json.loads(stdout_content)
        duration_ms = (time.perf_counter() - start_time) * 1000

        return WasmExecuteResponse(
            success=True,
            adapter_id=adapter_id,
            output_payload=parsed_output,
            execution_time_ms=round(duration_ms, 2),
        )

    except Exception as exc:
        duration_ms = (time.perf_counter() - start_time) * 1000
        return WasmExecuteResponse(
            success=False,
            adapter_id=adapter_id,
            execution_time_ms=round(duration_ms, 2),
            error_message=f"Wasmtime execution failed: {str(exc)}",
        )
