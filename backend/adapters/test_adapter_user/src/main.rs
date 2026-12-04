//! APIBridge AI Auto-Generated WebAssembly Compatibility Adapter
//!
//! Adapter ID:   test_adapter_user
//! Version:      0.1.0
//! Source API:   v1.0.0
//! Target API:   v2.0.0
//! Target Route: /users [POST]
//! Rules Count:  3
//! Generated at: 2026-12-04T17:51:38.572102+00:00

use std::io::{self, Read};
use serde_json::Value;

/// Transforms an incoming JSON payload adhering to the API v1.0.0 contract
/// into a compliant API v2.0.0 format.
pub fn transform_payload(mut payload: Value) -> Result<Value, String> {
    let obj = match payload.as_object_mut() {
        Some(map) => map,
        None => return Err("Expected JSON root to be an object".to_string()),
    };

    // RULE-0001: Split 'full_name' into [first_name, last_name]
    if let Some(Value::String(s)) = obj.remove("full_name") {
        let parts: Vec<&str> = s.split(" ").collect();
        let part0 = parts.get(0).copied().unwrap_or("");
        let part1 = if parts.len() > 1 { parts[1..].join(" ") } else { String::new() };
        obj.insert("first_name".to_string(), Value::String(part0.to_string()));
        obj.insert("last_name".to_string(), Value::String(part1));
    }

    // RULE-0002: Convert field 'age' to string
    if let Some(val) = obj.get_mut("age") {
        match "string" {
            "string" => {
                let s = match val {
                    Value::String(s) => s.clone(),
                    Value::Number(n) => n.to_string(),
                    Value::Bool(b) => b.to_string(),
                    _ => val.to_string(),
                };
                *val = Value::String(s);
            }
            "integer" | "int" => {
                if let Some(s) = val.as_str() {
                    if let Ok(i) = s.parse::<i64>() {
                        *val = Value::Number(i.into());
                    }
                } else if let Some(f) = val.as_f64() {
                    *val = Value::Number((f as i64).into());
                }
            }
            "number" | "float" => {
                if let Some(s) = val.as_str() {
                    if let Ok(f) = s.parse::<f64>() {
                        if let Some(num) = serde_json::Number::from_f64(f) {
                            *val = Value::Number(num);
                        }
                    }
                }
            }
            "boolean" | "bool" => {
                if let Some(s) = val.as_str() {
                    *val = Value::Bool(s.eq_ignore_ascii_case("true") || s == "1");
                }
            }
            _ => {}
        }
    }

    // RULE-0003: Set default value for 'tenant_id'
    if !obj.contains_key("tenant_id") {
        obj.insert("tenant_id".to_string(), serde_json::json!("default-org"));
    }

    Ok(payload)
}

/// WebAssembly entrypoint via standard I/O (compatible with wasm32-wasip1 runtime and CLI)
fn main() {
    let mut input = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut input) {
        eprintln!("Failed to read stdin: {}", e);
        std::process::exit(1);
    }

    let parsed: Value = match serde_json::from_str(&input) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("Invalid JSON input: {}", e);
            std::process::exit(2);
        }
    };

    match transform_payload(parsed) {
        Ok(transformed) => {
            let output = match serde_json::to_string_pretty(&transformed) {
                Ok(s) => s,
                Err(e) => {
                    eprintln!("Failed to serialize transformed JSON: {}", e);
                    std::process::exit(3);
                }
            };
            print!("{}", output);
        }
        Err(err_msg) => {
            eprintln!("Transformation error: {}", err_msg);
            std::process::exit(4);
        }
    }
}
