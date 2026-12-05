//! APIBridge AI Auto-Generated WebAssembly Compatibility Adapter
//!
//! Adapter ID:   adapter_compat_request
//! Version:      0.1.0
//! Source API:   v1.0.0
//! Target API:   v2.0.0
//! Target Route: /users [POST]
//! Rules Count:  4
//! Generated at: 2026-12-04T20:21:29.011765+00:00

use std::io::{self, Read};
use serde_json::Value;

#[allow(dead_code)]
fn get_field<'a>(obj: &'a serde_json::Map<String, Value>, path: &str) -> Option<&'a Value> {
    if !path.contains('.') {
        return obj.get(path);
    }
    let mut parts = path.split('.');
    let first = parts.next()?;
    let mut current = obj.get(first)?;
    for part in parts {
        current = current.as_object()?.get(part)?;
    }
    Some(current)
}

#[allow(dead_code)]
fn get_field_mut<'a>(obj: &'a mut serde_json::Map<String, Value>, path: &str) -> Option<&'a mut Value> {
    if !path.contains('.') {
        return obj.get_mut(path);
    }
    let mut parts = path.split('.');
    let first = parts.next()?;
    let mut current = obj.get_mut(first)?;
    for part in parts {
        current = current.as_object_mut()?.get_mut(part)?;
    }
    Some(current)
}

#[allow(dead_code)]
fn remove_from_map(map: &mut serde_json::Map<String, Value>, parts: &[&str]) -> Option<Value> {
    if parts.is_empty() {
        return None;
    }
    if parts.len() == 1 {
        return map.remove(parts[0]);
    }
    let child_is_empty;
    let extracted;
    {
        let child_val = map.get_mut(parts[0])?;
        let child_map = child_val.as_object_mut()?;
        extracted = remove_from_map(child_map, &parts[1..]);
        child_is_empty = child_map.is_empty();
    }
    if child_is_empty {
        map.remove(parts[0]);
    }
    extracted
}

#[allow(dead_code)]
fn extract_field(obj: &mut serde_json::Map<String, Value>, path: &str) -> Option<Value> {
    if !path.contains('.') {
        return obj.remove(path);
    }
    let parts: Vec<&str> = path.split('.').collect();
    remove_from_map(obj, &parts)
}

#[allow(dead_code)]
fn insert_field(obj: &mut serde_json::Map<String, Value>, path: &str, val: Value) {
    if !path.contains('.') {
        obj.insert(path.to_string(), val);
        return;
    }
    let parts: Vec<&str> = path.split('.').collect();
    let mut current = obj;
    for part in &parts[..parts.len() - 1] {
        let needs_init = !matches!(current.get(*part), Some(Value::Object(_)));
        if needs_init {
            current.insert((*part).to_string(), Value::Object(serde_json::Map::new()));
        }
        if let Some(Value::Object(next_map)) = current.get_mut(*part) {
            current = next_map;
        } else {
            return;
        }
    }
    current.insert(parts[parts.len() - 1].to_string(), val);
}

/// Transforms an incoming JSON payload adhering to the API v1.0.0 contract
/// into a compliant API v2.0.0 format.
pub fn transform_payload(mut payload: Value) -> Result<Value, String> {
    let obj = match payload.as_object_mut() {
        Some(map) => map,
        None => return Err("Expected JSON root to be an object".to_string()),
    };

    // RULE-0001: Set default value for 'tenant_id'
    if !obj.contains_key("tenant_id") {
        obj.insert("tenant_id".to_string(), serde_json::json!("default"));
    }

    // RULE-0002: Split 'full_name' into [first_name, last_name]
    if let Some(Value::String(s)) = obj.remove("full_name") {
        let parts: Vec<&str> = s.split(" ").collect();
        let part0 = parts.get(0).copied().unwrap_or("");
        let part1 = if parts.len() > 1 { parts[1..].join(" ") } else { String::new() };
        obj.insert("first_name".to_string(), Value::String(part0.to_string()));
        obj.insert("last_name".to_string(), Value::String(part1));
    }

    // RULE-0003: Split 'full_name' into [first_name, last_name]
    if let Some(Value::String(s)) = obj.remove("full_name") {
        let parts: Vec<&str> = s.split(" ").collect();
        let part0 = parts.get(0).copied().unwrap_or("");
        let part1 = if parts.len() > 1 { parts[1..].join(" ") } else { String::new() };
        obj.insert("first_name".to_string(), Value::String(part0.to_string()));
        obj.insert("last_name".to_string(), Value::String(part1));
    }

    // RULE-0004: Convert field 'id' to string
    if let Some(val) = obj.get_mut("id") {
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
