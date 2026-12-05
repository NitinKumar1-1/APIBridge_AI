//! APIBridge AI Auto-Generated WebAssembly Compatibility Adapter
//!
//! Adapter ID:   adapter_compat_response
//! Version:      0.1.0
//! Source API:   v2.0.0
//! Target API:   v1.0.0
//! Target Route: /api/v1/orders/101 [GET]
//! Rules Count:  4
//! Generated at: 2026-12-04T19:19:51.247631+00:00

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

/// Transforms an incoming JSON payload adhering to the API v2.0.0 contract
/// into a compliant API v1.0.0 format.
pub fn transform_payload(mut payload: Value) -> Result<Value, String> {
    let obj = match payload.as_object_mut() {
        Some(map) => map,
        None => return Err("Expected JSON root to be an object".to_string()),
    };

    // RULE-0001: Rename field 'customer.name' -> 'customer_name'
    if let Some(val) = extract_field(obj, "customer.name") {
        obj.insert("customer_name".to_string(), val);
    }

    // RULE-0002: Rename field 'id' -> 'order_id'
    if let Some(val) = obj.remove("id") {
        obj.insert("order_id".to_string(), val);
    }

    // RULE-0003: Rename field 'order_status' -> 'status'
    if let Some(val) = obj.remove("order_status") {
        obj.insert("status".to_string(), val);
    }

    // RULE-0004: Rename field 'amount' -> 'total'
    if let Some(val) = obj.remove("amount") {
        obj.insert("total".to_string(), val);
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
