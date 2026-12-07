# APIBridge AI

> **API Compatibility Detection & WebAssembly Adapter Platform**

APIBridge AI compares OpenAPI V1 and V2 specifications, detects breaking changes with structural diffing, reasons about backward-compatible transformations (using Google Gemini with deterministic fallback), synthesizes safe Rust adapters, compiles them to WebAssembly (`wasm32-wasip1`), and executes & verifies payloads in real time via Wasmtime.

---

## Project Structure

```text
miniproject/
├── backend/                      # FastAPI application, diff, reasoning & WASM engine
│   ├── adapters/                 # Dynamic output folder for generated Rust/WASM modules
│   │   └── .gitignore
│   ├── samples/                  # Built-in sample OpenAPI V1 & V2 specifications
│   │   ├── v1_user_service.yaml
│   │   └── v2_user_service.yaml
│   ├── .env.example              # Backend environment template (Gemini key, host/port, CORS)
│   ├── adapter_compiler.py       # Rust adapter synthesis, Cargo wasm32-wasip1 build & Wasmtime runner
│   ├── compatibility.py          # AI/deterministic compatibility reasoning & schema validation
│   ├── diff_engine.py            # Deterministic OpenAPI structural diff & $ref resolver
│   ├── discovery.py              # Async live OpenAPI /openapi.json discovery & URL validator
│   ├── main.py                   # FastAPI application and REST API endpoints
│   ├── requirements.txt          # Python dependencies (FastAPI, Pydantic, HTTPX, PyYAML, google-genai, wasmtime)
│   ├── test_adapter.py           # Rust/WASM generation, compilation, execution & verification tests
│   ├── test_compatibility.py     # Compatibility reasoning & transformation tests
│   ├── test_diff_engine.py       # Structural diff engine & $ref tests
│   ├── test_discovery.py         # OpenAPI discovery & live diff unit tests
│   └── test_main.py              # Core FastAPI endpoint tests
├── frontend/                     # React 19 + Vite UI
│   ├── src/
│   │   ├── App.css               # Dark graphite & amber developer-tool styling
│   │   ├── App.jsx               # Compare, Breaking Changes, Fix Suggestions, WASM & Verify UI
│   │   ├── index.css             # Theme CSS variables and base typography
│   │   └── main.jsx              # React entry point
│   ├── .oxlintrc.json            # Linter configuration
│   ├── index.html
│   ├── package.json              # Frontend dependencies & scripts (dev, build, lint)
│   └── vite.config.js            # Vite config & /api proxy to backend port 8000
├── .gitignore
└── README.md
```

---

## Implemented Features

1. **API Version Comparison (`backend/diff_engine.py`, `backend/discovery.py`)**
   - Accepts OpenAPI 3.x specifications in JSON or YAML via paste, file upload, or built-in sample loader (`v1_user_service.yaml` vs `v2_user_service.yaml`).
   - Supports live `/openapi.json` discovery and direct live comparison from running API URLs (`/api/discover`, `/api/diff/live`) with SSRF and timeout guards.

2. **Breaking Change Detection (`backend/diff_engine.py`)**
   - Resolves internal `$ref` pointers (with circular reference detection) and classifies `BREAKING` vs `NON_BREAKING` changes.
   - Surfaces affected endpoint (`path`), HTTP method (`method`), structural location, old definition (`v1_value`), new definition (`v2_value`), and compatibility impact (`breaking_reason`).

3. **Compatibility Reasoning & Fix Suggestions (`backend/compatibility.py`)**
   - Uses Google Gemini (`google-genai`) when configured and automatically falls back to deterministic heuristic reasoning offline.
   - Discovers suspected field renames and recommends concrete transformations (`rename_field`, `map_field`, `convert_type`, `split_string`, `combine_fields`, `set_default`) while rejecting unsafe PII fabrication (`MANUAL_INTERVENTION_REQUIRED`).

4. **Rust/WASM Adapter Generation & Compilation (`backend/adapter_compiler.py`)**
   - Converts approved rules into standalone `serde_json` Rust source (`src/main.rs`) supporting request (`V1 -> V2`) and response (`V2 -> V1`) directions, including nested dot-path mappings.
   - Compiles adapters via Cargo to `wasm32-wasip1` and exposes downloadable `.wasm` modules.

5. **WASM Execution & Contract Verification (`backend/main.py`, `backend/adapter_compiler.py`)**
   - Runs the compiled `.wasm` binary through `wasmtime` (`POST /api/adapter/execute`) and shows input/output JSON side by side with measured latency.
   - Verifies transformed payloads (`POST /api/adapter/verify`) against expected JSON fixtures, live API endpoints, or target OpenAPI request/response schemas with explicit `PASS`/`FAIL` verdicts.

---

## Key API Endpoints

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Backend readiness status |
| `GET` | `/api/samples` | Load sample V1 & V2 OpenAPI YAML specifications |
| `POST` | `/api/discover` | Fetch and inspect an OpenAPI spec from a base URL |
| `POST` | `/api/diff` | Compare two pasted/uploaded OpenAPI specs |
| `POST` | `/api/diff/live` | Discover and compare specs from two running base URLs |
| `POST` | `/api/analyze-fixes` | Analyze compatibility and generate transformation suggestions |
| `POST` | `/api/adapter/spec` | Build validated `AdapterSpec` rules |
| `POST` | `/api/adapter/generate` | Synthesize Rust adapter source code |
| `POST` | `/api/adapter/compile` | Compile Rust adapter to `wasm32-wasip1` |
| `POST` | `/api/adapter/execute` | Execute compiled `.wasm` adapter via Wasmtime |
| `POST` | `/api/adapter/verify` | Verify WASM output against expected JSON or OpenAPI schema |
| `GET` | `/api/adapter/{adapter_id}/status` | Inspect compiled `.wasm` status & size |
| `GET` | `/api/adapter/{adapter_id}/wasm` | Download compiled `.wasm` binary |

---

## Running Locally

### Prerequisites
- Python 3.10+
- Node.js & npm
- Rust toolchain with the `wasm32-wasip1` target (`rustup target add wasm32-wasip1`) for WebAssembly compilation

### 1. Start the Backend (Port 8000)

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000 --reload
```

Interactive Swagger docs: `http://127.0.0.1:8000/docs`

### 2. Start the Frontend (Port 5173)

```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173/` in your browser (`vite.config.js` proxies `/api/*` requests to `http://127.0.0.1:8000`).

---

## Verification Commands

### Backend Automated Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend Lint & Production Build

```powershell
npm --prefix frontend run lint
npm --prefix frontend run build
```
