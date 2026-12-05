//! APIBridge AI Auto-Generated WebAssembly Compatibility Adapter
//!
//! Adapter ID:   verify_standalone
//! Version:      0.1.0
//! Source API:   v1.0.0
//! Target API:   v2.0.0
//! Target Route: /users [POST]
//! Rules Count:  2
//! Generated at: 2026-11-03T19:56:50.041637+00:00

use std::io::{self, Read};
use serde_json::Value;

/// Transforms an incoming JSON payload adhering to the API v1.0.0 contract
/// into a compliant API v2.0.0 format.
pub fn transform_payload(mut payload: Value) -> Result<Value, String> {
    let obj = match payload.as_object_mut() {
        Some(map) => map,
        None => return Err("Expected JSON root to be an object".to_string()),
    };

    // V-01: Rename field 'old_name' -> 'new_name'
    if let Some(val) = obj.remove("old_name") {
        obj.insert("new_name".to_string(), val);
    }

    // V-02: Set default value for 'platform'
    if !obj.contains_key("platform") {
        obj.insert("platform".to_string(), serde_json::json!("APIBridge-WASM"));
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
