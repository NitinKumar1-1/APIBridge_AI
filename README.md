# APIBridge AI
### API Compatibility Detection & WebAssembly Adapter Platform

**APIBridge AI** is an intelligent API compatibility platform designed to detect breaking changes between different versions of REST APIs and automatically generate adapters to maintain backward compatibility.

The platform compares OpenAPI V1 and V2 specifications using a deterministic structural diff engine, analyzes compatibility issues using Google Gemini with a deterministic fallback, and generates Rust-based adapters that are compiled into WebAssembly (WASM) modules.

These adapters are executed securely through Wasmtime, allowing transformed API payloads to be tested and verified in real time.

The ultimate goal of APIBridge AI is to simplify API version migration by automating breaking-change detection, compatibility analysis, adapter generation, and runtime verification.

---

## 1. Project Architecture & Structure

```text
miniproject/
├── backend/
│   ├── adapters/                 # Generated Rust and WASM adapters
│   │   └── .gitignore
│   ├── samples/                  # Sample OpenAPI specifications
│   │   ├── v1_user_service.yaml
│   │   └── v2_user_service.yaml
│   ├── .env.example              # Environment configuration template
│   ├── adapter_compiler.py       # Rust generation, WASM compilation and execution
│   ├── compatibility.py          # AI-based compatibility analysis and fix suggestions
│   ├── diff_engine.py            # Structural OpenAPI comparison engine
│   ├── discovery.py              # Live API discovery and URL validation
│   ├── main.py                   # FastAPI application and REST endpoints
│   ├── requirements.txt          # Backend dependencies
│   ├── test_adapter.py           # Adapter generation and WASM tests
│   ├── test_compatibility.py     # Compatibility reasoning tests
│   ├── test_diff_engine.py       # Structural comparison tests
│   ├── test_discovery.py         # API discovery tests
│   └── test_main.py              # Backend endpoint tests
│
├── frontend/
│   ├── src/
│   │   ├── App.css               # Application styling
│   │   ├── App.jsx               # Main application interface
│   │   ├── index.css             # Global styles and theme variables
│   │   └── main.jsx              # React entry point
│   ├── .oxlintrc.json            # Linter configuration
│   ├── index.html
│   ├── package.json              # Frontend dependencies and scripts
│   └── vite.config.js            # Vite configuration and API proxy
│
├── .gitignore
└── README.md
```

## 2. Core Features & Implementation

### 2.1 OpenAPI Specification Comparison

APIBridge AI supports both static specification comparison and automatic discovery of live API specifications.

- Accepts OpenAPI 3.x specifications in JSON and YAML formats.
- Supports specification input through direct text, file uploads, and built-in sample files.
- Automatically discovers OpenAPI specifications from running API services using their base URLs.
- Supports live API comparison through dedicated discovery and comparison endpoints.

**Implementation:** `diff_engine.py`, `discovery.py`

### 2.2 Intelligent Breaking Change Detection

The structural diff engine compares API versions and identifies changes that could affect existing clients.

It supports:

- Removed API endpoints and HTTP methods.
- Newly required parameters.
- Changes in parameter and property data types.
- Removed response fields.
- Request and response schema modifications.
- Nested schema comparisons.
- Internal `$ref` resolution with circular reference protection.

Each detected change includes:

- Affected API path and HTTP method.
- Structural location of the change.
- Previous and updated definitions.
- Change classification (`BREAKING` or `NON_BREAKING`).
- Explanation of the potential compatibility impact.

**Implementation:** `diff_engine.py`

### 2.3 AI-Powered Compatibility Analysis

After identifying breaking changes, APIBridge AI analyzes whether those changes can be resolved through automated transformations.

The compatibility engine uses Google Gemini for intelligent reasoning and automatically switches to deterministic heuristic-based analysis when an API key is unavailable.

Supported transformation strategies include:

- `rename_field` – Rename fields between API versions.
- `map_field` – Map values from one field to another.
- `convert_type` – Convert values between compatible data types.
- `split_string` – Split a single field into multiple fields.
- `combine_fields` – Combine multiple fields into one.
- `set_default` – Assign predefined default values.

The engine also validates proposed transformations and rejects unsafe operations, such as fabricating sensitive personal information, by marking them as `MANUAL_INTERVENTION_REQUIRED`.

**Implementation:** `compatibility.py`

### 2.4 Autonomous Rust Adapter Generation

Once compatibility rules are approved, APIBridge AI converts them into executable Rust adapter code.

Key capabilities include:

- Automatic Rust source-code synthesis.
- Support for request transformation (`V1 → V2`).
- Support for response transformation (`V2 → V1`).
- Nested JSON field mapping using dot-separated paths.
- JSON serialization and deserialization using `serde_json`.
- Generation of standalone adapter projects.

The generated Rust code acts as a compatibility layer between different API versions without requiring modifications to the original services.

**Implementation:** `adapter_compiler.py`

### 2.5 WebAssembly Compilation & Execution

Generated Rust adapters are compiled into WebAssembly modules using the `wasm32-wasip1` compilation target.

APIBridge AI uses Wasmtime to execute the compiled modules.

This enables:

- Compilation of generated Rust adapters into `.wasm` binaries.
- Execution of adapters through the Wasmtime runtime.
- Real-time JSON payload transformation.
- Measurement of adapter execution latency.
- Download of compiled WebAssembly modules.
- Inspection of generated adapter status and binary size.

**Implementation:** `adapter_compiler.py`

### 2.6 Runtime Verification & Compatibility Testing

The platform includes a verification engine to validate whether generated adapters produce the expected output.

Transformed payloads can be verified against:

- Expected JSON fixtures.
- Live API endpoints.
- Target OpenAPI request and response schemas.

The verification process returns an explicit `PASS` or `FAIL` result, allowing users to determine whether the generated adapter satisfies the expected compatibility contract.

**Implementation:** `main.py`, `adapter_compiler.py`

---

## 3. Technology Stack

| Component | Technology |
|---|---|
| Frontend | React 19, Vite |
| Backend | Python, FastAPI |
| API Specification | OpenAPI 3.x |
| Specification Parsing | JSON, YAML |
| AI Reasoning | Google Gemini (`google-genai`) |
| Adapter Generation | Rust |
| JSON Processing | Serde JSON |
| Compilation Target | WebAssembly (`wasm32-wasip1`) |
| WASM Runtime | Wasmtime |
| Testing | Pytest, HTTPX |
| Development Tools | Git, Cargo, npm |

---

## 4. REST API Endpoints

APIBridge AI exposes REST endpoints through its FastAPI backend.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Check backend health and readiness |
| GET | `/api/samples` | Retrieve built-in OpenAPI sample specifications |
| POST | `/api/discover` | Discover an OpenAPI specification from a live API |
| POST | `/api/diff` | Compare two OpenAPI specifications |
| POST | `/api/diff/live` | Discover and compare two running APIs |
| POST | `/api/analyze-fixes` | Analyze breaking changes and suggest transformations |
| POST | `/api/adapter/spec` | Generate and validate adapter transformation rules |
| POST | `/api/adapter/generate` | Generate Rust adapter source code |
| POST | `/api/adapter/compile` | Compile Rust source into a WASM module |
| POST | `/api/adapter/execute` | Execute a compiled adapter using Wasmtime |
| POST | `/api/adapter/verify` | Verify transformed payloads against expected contracts |
| GET | `/api/adapter/{adapter_id}/status` | Retrieve adapter compilation status and binary size |
| GET | `/api/adapter/{adapter_id}/wasm` | Download the generated WASM binary |

Interactive API documentation is available through FastAPI Swagger UI.

---

## 5. Installation & Local Setup

### Prerequisites

Ensure the following tools are installed:

- Python 3.10 or later
- Node.js and npm
- Rust toolchain and Cargo
- WebAssembly compilation target (`wasm32-wasip1`)

Install the required WebAssembly target:

```bash
rustup target add wasm32-wasip1
```

### Step 1: Start the Backend

Open a terminal and navigate to the backend directory:

```powershell
cd backend
```

Activate your virtual environment or use the existing environment.

Start the FastAPI server:

```powershell
.\.venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000 --reload
```

Backend server:

`http://127.0.0.1:8000`

Interactive Swagger documentation:

`http://127.0.0.1:8000/docs`

### Step 2: Start the Frontend

Open another terminal:

```powershell
cd frontend
```

Install frontend dependencies:

```bash
npm install
```

Start the Vite development server:

```bash
npm run dev
```

Frontend application:

`http://localhost:5173/`

The Vite configuration automatically proxies `/api` requests to the backend running on port `8000`.

---

## 6. Testing & Verification

APIBridge AI includes automated tests covering its major backend components.

### 6.1 Backend Tests

Navigate to the backend directory:

```powershell
cd backend
```

Execute the complete test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

The test suite covers:

- OpenAPI structural comparison.
- Breaking-change classification.
- `$ref` resolution.
- Compatibility reasoning and transformation validation.
- Rust adapter generation.
- WebAssembly compilation and execution.
- Live API discovery.
- REST endpoint functionality.

### 6.2 Frontend Linting

Run the frontend lint checks:

```bash
npm --prefix frontend run lint
```

### 6.3 Production Build

Generate an optimized frontend production build:

```bash
npm --prefix frontend run build
```

---

## 7. End-to-End Workflow

The complete APIBridge AI pipeline follows these stages:

1. **API Discovery:** Retrieve OpenAPI specifications from existing API services or load them manually.
2. **Structural Comparison:** Compare V1 and V2 specifications to identify breaking and non-breaking changes.
3. **Compatibility Analysis:** Analyze detected changes and generate possible transformation rules using Gemini or deterministic fallback logic.
4. **Adapter Specification:** Validate and construct the transformation rules required for backward compatibility.
5. **Rust Code Generation:** Automatically synthesize Rust adapter source code.
6. **WebAssembly Compilation:** Compile the generated Rust adapter into a WASM binary.
7. **Runtime Execution:** Execute the compiled adapter through Wasmtime to transform incoming JSON payloads.
8. **Contract Verification:** Validate the transformed payload against expected fixtures, live endpoints, or OpenAPI schemas.

### System Workflow

```text
     Legacy API (V1)       Modern API (V2)
             │                    │
             └─────────┬──────────┘
                       ▼
              OpenAPI Discovery
                       │
                       ▼
              Structural Diff Engine
                       │
                       ▼
              Breaking Change Report
                       │
                       ▼
             Compatibility Reasoning
                (Gemini / Fallback)
                       │
                       ▼
              Adapter Specification
                       │
                       ▼
               Rust Code Generator
                       │
                       ▼
                WASM Compilation
                       │
                       ▼
                Wasmtime Runtime
                       │
                       ▼
              Payload Transformation
                       │
                       ▼
               Contract Verification
                       │
                       ▼
                  PASS / FAIL
```

---

## 8. Project Objective

APIBridge AI aims to reduce the complexity of maintaining backward compatibility across evolving REST APIs.

Instead of manually identifying breaking changes and rewriting client integrations, developers can use the platform to detect compatibility issues, generate transformation logic, compile it into portable WebAssembly modules, and verify the results.

By combining deterministic structural analysis, AI-assisted reasoning, Rust-based adapter generation, and WebAssembly execution, APIBridge AI provides an automated approach to API version compatibility and migration.