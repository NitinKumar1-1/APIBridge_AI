# APIBridge AI — E-Commerce Orders API Demo Environment

> **Stage 1 Status:** Initial directory layout and architecture documentation only. Demo services, OpenAPI schemas, and endpoints are **not yet implemented** and will be built in subsequent stages.

---

## 1. Purpose of This Demonstration

**APIBridge AI** already implements its core analysis and compilation pipeline:
- Deterministic OpenAPI structural diff engine
- Google Gemini–based compatibility reasoning and transformation rule generation
- Rust adapter source code generation
- Real WebAssembly (`.wasm`) compilation (`wasm32-wasip1`)
- In-process WebAssembly execution using `wasmtime`

The purpose of the `demo-environment/` workspace is to provide a realistic, small-scale **e-commerce Orders API** setup with two live, independently running backend services (**Legacy Orders API V1** and **Modern Orders API V2**) so APIBridge AI can be demonstrated end-to-end against actual running HTTP services rather than static sample files alone.

Specifically, this environment will demonstrate how:
1. Legacy clients built against **Orders API V1** break when communicating directly with **Orders API V2** due to intentional contract changes.
2. **APIBridge AI** compares the live V1 and V2 OpenAPI specifications, identifies the breaking changes, generates compatibility transformation rules, and compiles them into a sandboxed Rust/WebAssembly adapter.
3. The generated WebAssembly adapter restores backward compatibility between legacy V1 request/response payloads and the modern V2 Orders service.

---

## 2. Directory Responsibilities

```text
demo-environment/
├── legacy-api-v1/   # Legacy Orders API V1 service (FastAPI, Python 3.10, port 8001)
├── modern-api-v2/   # Modern Orders API V2 service with breaking changes (FastAPI, Python 3.10, port 8002)
├── shared/          # Shared demo assets (e.g., sample payloads, test fixtures, exported specs, docs)
└── README.md        # Architecture, service responsibilities, and planned setup guide
```

### `legacy-api-v1/`
- Houses the **Legacy Orders API V1** service implemented with **FastAPI** and **Python 3.10**.
- Represents an older production e-commerce orders contract that existing clients depend on.
- Exposes its own OpenAPI V1 schema and uses in-memory state (no external databases).

### `modern-api-v2/`
- Houses the **Modern Orders API V2** service implemented with **FastAPI** and **Python 3.10**.
- Represents the evolved orders service that **intentionally introduces breaking changes** relative to V1 (for example: renamed fields, field splits/restructuring, altered data types, or newly required request properties).
- Exposes its updated OpenAPI V2 schema and uses in-memory state (no external databases).

### `shared/`
- Stores shared non-service artifacts used across both demo services and APIBridge AI demonstrations, such as:
  - Sample legacy V1 request/response payloads
  - Shared constants, fixtures, or verification scripts for comparing direct V1→V2 calls against adapted calls

---

## 3. Planned Service Architecture & Ports

Both demo services will run locally alongside the existing **APIBridge AI** platform using standard Python virtual environments (no Docker containers or databases).

| Service | Directory | Technology Stack | Port | Role |
| :--- | :--- | :--- | :---: | :--- |
| **APIBridge AI Backend** | `backend/` | Python 3.10, FastAPI, Gemini, Rust, Wasmtime | `8000` | Diffs V1 vs V2 OpenAPI specs, reasons over breaking changes, generates Rust source, compiles `.wasm` adapters, and executes payloads via Wasmtime |
| **Legacy Orders API V1** | `demo-environment/legacy-api-v1/` | Python 3.10, FastAPI, Uvicorn | `8001` | Baseline legacy e-commerce Orders service representing existing client expectations |
| **Modern Orders API V2** | `demo-environment/modern-api-v2/` | Python 3.10, FastAPI, Uvicorn | `8002` | Updated e-commerce Orders service with intentional breaking contract changes |

*(Optional: The existing APIBridge AI React/Vite frontend runs separately on port `5173` and communicates with the APIBridge backend on port `8000`.)*

### Planned Compatibility Workflow

```text
+---------------------------+        +---------------------------+
|  Legacy Orders API V1     |        |  Modern Orders API V2     |
|  FastAPI (Python 3.10)    |        |  FastAPI (Python 3.10)    |
|  http://127.0.0.1:8001    |        |  http://127.0.0.1:8002    |
+-------------+-------------+        +-------------+-------------+
              |                                    |
              |  OpenAPI V1 Spec                   |  OpenAPI V2 Spec
              +-----------------+------------------+
                                |
                                v
              +------------------------------------+
              |      APIBridge AI Backend          |
              |      http://127.0.0.1:8000         |
              |                                    |
              |  1. Structural OpenAPI Diff        |
              |  2. Gemini Compatibility Analysis  |
              |  3. Rust Adapter Generation        |
              |  4. WASM Compilation (wasm32-wasip1)|
              |  5. Wasmtime Payload Execution     |
              +-----------------+------------------+
                                |
                                v
              +------------------------------------+
              |  Restored Backward Compatibility   |
              |  (Legacy V1 Payloads -> V2 Format) |
              +------------------------------------+
```

---

## 4. Intentional Breaking Changes & Compatibility Goal

In upcoming stages, **Modern Orders API V2 (`:8002`)** will intentionally introduce backward-incompatible API changes against **Legacy Orders API V1 (`:8001`)**, such as:
- Renaming or restructuring order and customer fields
- Changing primitive field data types (e.g., numeric vs. string identifiers or amounts)
- Adding newly required request fields or modifying payload structure
- Altering response object layouts

Without an adapter, a legacy V1 client sending a V1 payload directly to V2 will encounter validation failures (e.g., HTTP `422 Unprocessable Entity`).

**APIBridge AI (`:8000`)** will resolve this by:
1. Comparing the V1 and V2 OpenAPI specifications via its structural diff engine.
2. Using Gemini-based compatibility reasoning to classify changes and derive safe transformation rules.
3. Generating safe Rust transformation code from validated rules and compiling it into a real `.wasm` adapter module.
4. Executing the `.wasm` adapter via Wasmtime to transform legacy V1 payloads into valid V2 payloads, restoring backward compatibility.

---

## 5. Planned Startup & Testing Instructions *(Future Implementation Steps)*

> **Note:** The commands and endpoints listed below are **planned for future stages** after `legacy-api-v1/` and `modern-api-v2/` are implemented. They are **not runnable yet** in Stage 1.

### Step 1 — Start APIBridge AI Backend *(Already Implemented)*
From the repository root:
```powershell
cd backend
.venv\Scripts\Activate.ps1
uvicorn main:app --reload --port 8000
```

### Step 2 — Start Legacy Orders API V1 *(Future Implementation Step)*
Once implemented in `demo-environment/legacy-api-v1/`:
```powershell
cd demo-environment/legacy-api-v1
uvicorn main:app --reload --port 8001
```
Planned inspection URLs:
- `http://127.0.0.1:8001/health`
- `http://127.0.0.1:8001/openapi.json`

### Step 3 — Start Modern Orders API V2 *(Future Implementation Step)*
Once implemented in `demo-environment/modern-api-v2/`:
```powershell
cd demo-environment/modern-api-v2
uvicorn main:app --reload --port 8002
```
Planned inspection URLs:
- `http://127.0.0.1:8002/health`
- `http://127.0.0.1:8002/openapi.json`

### Step 4 — Planned End-to-End Verification *(Future Implementation Step)*
Once both demo services are active:
1. Verify V1 requests succeed on Legacy Orders API V1 (`http://127.0.0.1:8001`).
2. Confirm that sending the same legacy V1 payload directly to Modern Orders API V2 (`http://127.0.0.1:8002`) fails due to the intentional breaking changes.
3. Submit the V1 and V2 OpenAPI specs to APIBridge AI (`http://127.0.0.1:8000`) to detect breaking changes, synthesize the Rust adapter, and compile the `.wasm` binary.
4. Transform the legacy V1 payload through the compiled WASM adapter and verify that the transformed payload succeeds against Modern Orders API V2 (`http://127.0.0.1:8002`).
