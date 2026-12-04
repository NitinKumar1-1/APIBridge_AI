import { useState, useEffect } from 'react'
import './App.css'

function App() {
  // Backend health state
  const [healthData, setHealthData] = useState(null)
  const [rootData, setRootData] = useState(null)
  const [latency, setLatency] = useState(null)
  const [backendStatus, setBackendStatus] = useState('connecting') // 'connected' | 'connecting' | 'error'
  const [lastChecked, setLastChecked] = useState(null)
  const [loadingHealth, setLoadingHealth] = useState(false)

  // Diff Studio state
  const [specV1, setSpecV1] = useState('')
  const [specV2, setSpecV2] = useState('')
  const [isDiffLoading, setIsDiffLoading] = useState(false)
  const [diffResult, setDiffResult] = useState(null)
  const [diffError, setDiffError] = useState(null)
  const [changeFilter, setChangeFilter] = useState('all') // 'all' | 'breaking' | 'non_breaking'

  // AI Compatibility & Fixes state
  const [isFixLoading, setIsFixLoading] = useState(false)
  const [fixResult, setFixResult] = useState(null)
  const [fixError, setFixError] = useState(null)
  const [activeStudioTab, setActiveStudioTab] = useState('fixes') // 'fixes' | 'diff'
  const [samplePayloadText, setSamplePayloadText] = useState(
    JSON.stringify(
      {
        full_name: 'Jane Doe',
        email: 'jane.doe@example.com',
        age: 28,
      },
      null,
      2
    )
  )

  // Milestone 4: Rust & WebAssembly Adapter state
  const [adapterSpec, setAdapterSpec] = useState(null)
  const [rustSource, setRustSource] = useState('')
  const [compileResult, setCompileResult] = useState(null)
  const [isAdapterLoading, setIsAdapterLoading] = useState(false)
  const [adapterError, setAdapterError] = useState(null)
  const [wasmInputPayload, setWasmInputPayload] = useState(
    JSON.stringify(
      {
        full_name: 'Jane Doe',
        email: 'jane.doe@example.com',
        age: 28,
      },
      null,
      2
    )
  )
  const [wasmOutputPayload, setWasmOutputPayload] = useState(null)
  const [wasmExecTime, setWasmExecTime] = useState(null)
  const [isWasmExecuting, setIsWasmExecuting] = useState(false)
  const [wasmExecError, setWasmExecError] = useState(null)
  const [copiedRust, setCopiedRust] = useState(false)

  const checkBackend = async () => {
    setLoadingHealth(true)
    const startTime = performance.now()
    try {
      let res
      try {
        res = await fetch('/api/health')
      } catch {
        res = await fetch('http://127.0.0.1:8000/health')
      }

      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const healthJson = await res.json()
      const endTime = performance.now()

      let rootJson = null
      try {
        const rootRes = await fetch('/api/')
        if (rootRes.ok) rootJson = await rootRes.json()
      } catch {
        const rootRes = await fetch('http://127.0.0.1:8000/')
        if (rootRes.ok) rootJson = await rootRes.json()
      }

      setHealthData(healthJson)
      setRootData(rootJson)
      setLatency(Math.round(endTime - startTime))
      setBackendStatus('connected')
      setLastChecked(new Date().toLocaleTimeString())
    } catch (err) {
      console.error('Backend health check error:', err)
      setBackendStatus('error')
      setHealthData(null)
      setRootData(null)
      setLatency(null)
      setLastChecked(new Date().toLocaleTimeString())
    } finally {
      setLoadingHealth(false)
    }
  }

  useEffect(() => {
    checkBackend()
    const interval = setInterval(checkBackend, 15000)
    return () => clearInterval(interval)
  }, [])

  // Load sample OpenAPI v1 & v2 from backend
  const loadSampleSpecs = async () => {
    try {
      setDiffError(null)
      setFixError(null)
      let res
      try {
        res = await fetch('/api/samples')
      } catch {
        res = await fetch('http://127.0.0.1:8000/api/samples')
      }

      if (!res.ok) {
        throw new Error(`Failed to load samples: HTTP ${res.status}`)
      }
      const data = await res.json()
      setSpecV1(data.v1)
      setSpecV2(data.v2)
      setSamplePayloadText(
        JSON.stringify(
          {
            full_name: 'Jane Doe',
            email: 'jane.doe@example.com',
            age: 28,
          },
          null,
          2
        )
      )
    } catch (err) {
      console.error('Failed to load sample specifications:', err)
      setDiffError(err.message)
    }
  }

  // Handle file uploads
  const handleFileUpload = (e, target) => {
    const file = e.target.files?.[0]
    if (!file) return

    const reader = new FileReader()
    reader.onload = (event) => {
      const content = event.target?.result
      if (typeof content === 'string') {
        if (target === 'v1') setSpecV1(content)
        if (target === 'v2') setSpecV2(content)
      }
    }
    reader.readAsText(file)
  }

  // Submit Diff Analysis to backend
  const handleRunDiff = async () => {
    if (!specV1.trim() || !specV2.trim()) {
      setDiffError('Please provide both Specification v1 and Specification v2.')
      return
    }

    setIsDiffLoading(true)
    setDiffError(null)
    setDiffResult(null)

    try {
      let res
      const body = JSON.stringify({ spec_v1: specV1, spec_v2: specV2 })
      const headers = { 'Content-Type': 'application/json' }

      try {
        res = await fetch('/api/diff', { method: 'POST', headers, body })
      } catch {
        res = await fetch('http://127.0.0.1:8000/api/diff', { method: 'POST', headers, body })
      }

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.detail || `Server error: HTTP ${res.status}`)
      }

      setDiffResult(data)
    } catch (err) {
      console.error('Diff computation error:', err)
      setDiffError(err.message || 'Failed to compare specifications.')
    } finally {
      setIsDiffLoading(false)
    }
  }

  // Run End-to-End AI Compatibility & Fix Generation
  const handleRunCompatibilityAndFixes = async () => {
    if (!specV1.trim() || !specV2.trim()) {
      setDiffError('Please provide both Specification v1 and Specification v2.')
      return
    }

    setIsFixLoading(true)
    setFixError(null)
    setDiffError(null)

    let parsedSample = null
    try {
      if (samplePayloadText.trim()) {
        parsedSample = JSON.parse(samplePayloadText)
      }
    } catch {
      setFixError('Sample Request Payload is not valid JSON. Please verify syntax.')
      setIsFixLoading(false)
      return
    }

    try {
      let res
      const body = JSON.stringify({
        spec_v1: specV1,
        spec_v2: specV2,
        sample_request: parsedSample,
        target_path: '/users',
        target_method: 'POST',
      })
      const headers = { 'Content-Type': 'application/json' }

      try {
        res = await fetch('/api/analyze-fixes', { method: 'POST', headers, body })
      } catch {
        res = await fetch('http://127.0.0.1:8000/api/analyze-fixes', { method: 'POST', headers, body })
      }

      const data = await res.json()
      if (!res.ok) {
        throw new Error(data.detail || `Server error: HTTP ${res.status}`)
      }

      setFixResult(data)
      setActiveStudioTab('fixes')

      // Also generate structural diff if not already present
      if (!diffResult) {
        handleRunDiff()
      }
    } catch (err) {
      console.error('Compatibility & Fix error:', err)
      setFixError(err.message || 'Failed to analyze compatibility and fixes.')
    } finally {
      setIsFixLoading(false)
    }
  }

  // Milestone 4: Generate Adapter Spec, Rust Source, and Compile to WebAssembly
  const handleGenerateAndCompileAdapter = async () => {
    if (!specV1.trim() || !specV2.trim()) {
      setAdapterError('Please provide both Specification v1 and Specification v2.')
      return
    }

    setIsAdapterLoading(true)
    setAdapterError(null)

    try {
      // 1. Build Adapter Spec
      let parsedSample = null
      try {
        if (samplePayloadText.trim()) parsedSample = JSON.parse(samplePayloadText)
      } catch {
        // use raw if invalid
      }

      let specRes
      const specBody = JSON.stringify({
        analysis: fixResult || null,
        spec_v1: specV1,
        spec_v2: specV2,
        sample_request: parsedSample,
        adapter_id: 'adapter_user_service',
        source_api: '1.0.0',
        target_api: '2.0.0',
        target_path: '/users',
        target_method: 'POST',
      })
      const headers = { 'Content-Type': 'application/json' }

      try {
        specRes = await fetch('/api/adapter/spec', { method: 'POST', headers, body: specBody })
      } catch {
        specRes = await fetch('http://127.0.0.1:8000/api/adapter/spec', { method: 'POST', headers, body: specBody })
      }

      if (!specRes.ok) {
        const errJson = await specRes.json()
        throw new Error(errJson.detail || `Spec generation failed: HTTP ${specRes.status}`)
      }
      const builtSpec = await specRes.json()
      setAdapterSpec(builtSpec)

      // 2. Synthesize Rust Source
      let genRes
      const genBody = JSON.stringify({ adapter_spec: builtSpec })
      try {
        genRes = await fetch('/api/adapter/generate', { method: 'POST', headers, body: genBody })
      } catch {
        genRes = await fetch('http://127.0.0.1:8000/api/adapter/generate', { method: 'POST', headers, body: genBody })
      }

      if (!genRes.ok) {
        const errJson = await genRes.json()
        throw new Error(errJson.detail || `Rust synthesis failed: HTTP ${genRes.status}`)
      }
      const genData = await genRes.json()
      setRustSource(genData.rust_source)

      // 3. Compile to WebAssembly (wasm32-wasip1)
      let compRes
      const compBody = JSON.stringify({
        adapter_spec: builtSpec,
        target: 'wasm32-wasip1',
        release: false,
      })
      try {
        compRes = await fetch('/api/adapter/compile', { method: 'POST', headers, body: compBody })
      } catch {
        compRes = await fetch('http://127.0.0.1:8000/api/adapter/compile', { method: 'POST', headers, body: compBody })
      }

      if (!compRes.ok) {
        const errJson = await compRes.json()
        throw new Error(errJson.detail || `WASM compilation failed: HTTP ${compRes.status}`)
      }
      const compData = await compRes.json()
      setCompileResult(compData)
      setActiveStudioTab('adapter')
    } catch (err) {
      console.error('Adapter build error:', err)
      setAdapterError(err.message || 'Failed to generate and compile WebAssembly adapter.')
    } finally {
      setIsAdapterLoading(false)
    }
  }

  // Milestone 4: Live Execution of JSON Payload in Compiled WebAssembly Module
  const handleExecuteWasmAdapter = async () => {
    setIsWasmExecuting(true)
    setWasmExecError(null)
    setWasmOutputPayload(null)

    try {
      let parsedInput
      try {
        parsedInput = JSON.parse(wasmInputPayload)
      } catch {
        throw new Error('Input payload is not valid JSON. Please check syntax.')
      }

      const adapterId = adapterSpec?.adapter_id || 'adapter_user_service'
      let res
      const body = JSON.stringify({
        adapter_id: adapterId,
        input_payload: parsedInput,
      })
      const headers = { 'Content-Type': 'application/json' }

      try {
        res = await fetch('/api/adapter/execute', { method: 'POST', headers, body })
      } catch {
        res = await fetch('http://127.0.0.1:8000/api/adapter/execute', { method: 'POST', headers, body })
      }

      const data = await res.json()
      if (!res.ok || !data.success) {
        throw new Error(data.error_message || data.detail || 'WebAssembly execution returned an error.')
      }

      setWasmOutputPayload(data.output_payload)
      setWasmExecTime(data.execution_time_ms)
    } catch (err) {
      console.error('WASM execution error:', err)
      setWasmExecError(err.message || 'Failed to execute WebAssembly module.')
    } finally {
      setIsWasmExecuting(false)
    }
  }

  const copyRustToClipboard = () => {
    navigator.clipboard.writeText(rustSource)
    setCopiedRust(true)
    setTimeout(() => setCopiedRust(false), 2000)
  }

  const filteredChanges = diffResult?.changes?.filter((c) => {
    if (changeFilter === 'breaking') return c.category === 'BREAKING'
    if (changeFilter === 'non_breaking') return c.category === 'NON_BREAKING'
    return true
  }) || []

  return (
    <div className="app-container">
      {/* Brand Header */}
      <header className="app-header">
        <div className="brand-badge">
          <span className="dot"></span>
          <span>B.Tech CSE Capstone Project • Milestone 4 Active</span>
        </div>
        <h1 className="app-title">APIBridge AI</h1>
        <p className="app-subtitle">
          Autonomous API Breaking-Change Detection, Intelligent Schema Reasoning, and Dynamic WebAssembly Adapter Generation.
        </p>
      </header>

      {/* Backend Live Status Banner */}
      <section className={`status-card ${backendStatus}`}>
        <div className="status-card-header">
          <div className="status-indicator">
            <span className={`pulse-pill ${backendStatus}`}></span>
            <div>
              <h2 className="status-title">
                {backendStatus === 'connected' && 'FastAPI Backend Operational'}
                {backendStatus === 'connecting' && 'Connecting to Backend...'}
                {backendStatus === 'error' && 'Backend Disconnected (Port 8000)'}
              </h2>
              <p className="status-desc">
                {backendStatus === 'connected'
                  ? `Live link verified at ${lastChecked}`
                  : 'Probing http://127.0.0.1:8000/health'}
              </p>
            </div>
          </div>
          <button
            id="ping-backend-btn"
            className="ping-button"
            onClick={checkBackend}
            disabled={loadingHealth}
          >
            {loadingHealth ? 'Pinging...' : '⚡ Refresh Health Check'}
          </button>
        </div>

        <div className="metrics-grid">
          <div className="metric-item">
            <span className="metric-label">Service</span>
            <span className="metric-value">
              {healthData?.service || 'apibridge-backend'}
            </span>
          </div>

          <div className="metric-item">
            <span className="metric-label">Health Status</span>
            <span className={`metric-value ${backendStatus === 'connected' ? 'highlight' : ''}`}>
              {backendStatus === 'connected' ? healthData?.status?.toUpperCase() : 'OFFLINE'}
            </span>
          </div>

          <div className="metric-item">
            <span className="metric-label">API Version</span>
            <span className="metric-value">
              {rootData?.version || '0.1.0'}
            </span>
          </div>

          <div className="metric-item">
            <span className="metric-label">Round-Trip Latency</span>
            <span className="metric-value">
              {latency !== null ? `${latency} ms` : '—'}
            </span>
          </div>
        </div>
      </section>

      {/* Milestone 2: OpenAPI Diff Studio */}
      <section className="diff-studio-card">
        <div className="studio-header">
          <div className="studio-title-wrap">
            <span className="studio-badge">Milestone 2 • Core Engine</span>
            <h2 className="studio-title">OpenAPI Structural Diff Engine</h2>
            <p className="studio-subtitle">
              Upload or paste OpenAPI v1 & v2 specifications (JSON/YAML) for deterministic breaking-change detection.
            </p>
          </div>
          <div className="studio-actions">
            <button
              id="load-samples-btn"
              type="button"
              className="btn-secondary"
              onClick={loadSampleSpecs}
            >
              📂 Load Sample v1 & v2 Specs
            </button>
            <button
              id="clear-specs-btn"
              type="button"
              className="btn-secondary"
              onClick={() => {
                setSpecV1('')
                setSpecV2('')
                setDiffResult(null)
                setFixResult(null)
                setDiffError(null)
                setFixError(null)
                setAdapterSpec(null)
                setRustSource('')
                setCompileResult(null)
                setAdapterError(null)
                setWasmOutputPayload(null)
                setWasmExecTime(null)
                setWasmExecError(null)
              }}
            >
              ✕ Clear
            </button>
            <button
              id="run-diff-btn"
              type="button"
              className="btn-secondary"
              onClick={handleRunDiff}
              disabled={isDiffLoading || isFixLoading || isAdapterLoading || !specV1 || !specV2}
            >
              {isDiffLoading ? 'Comparing Specs...' : '⚡ Run Structural Diff'}
            </button>
            <button
              id="run-fixes-btn"
              type="button"
              className="btn-secondary"
              onClick={handleRunCompatibilityAndFixes}
              disabled={isFixLoading || isDiffLoading || isAdapterLoading || !specV1 || !specV2}
            >
              {isFixLoading ? 'Analyzing with Gemini...' : '🤖 Analyze Compatibility (Gemini)'}
            </button>
            <button
              id="run-adapter-btn"
              type="button"
              className="btn-primary"
              style={{ background: 'linear-gradient(135deg, #ea580c 0%, #c2410c 100%)', borderColor: 'rgba(251, 146, 60, 0.4)' }}
              onClick={handleGenerateAndCompileAdapter}
              disabled={isAdapterLoading || isFixLoading || isDiffLoading || !specV1 || !specV2}
            >
              {isAdapterLoading ? 'Compiling to WASM...' : '🦀 Generate & Compile WASM Adapter'}
            </button>
          </div>
        </div>

        {/* Error Notifications */}
        {(diffError || fixError || adapterError) && (
          <div className="diff-error-banner" id="diff-error-message">
            <span style={{ fontSize: '18px' }}>⚠️</span>
            <div>
              <div className="error-title">Analysis / Compilation Error</div>
              <div>{diffError || fixError || adapterError}</div>
            </div>
          </div>
        )}

        {/* Specification Editors */}
        <div className="diff-editors-grid">
          {/* Spec v1 Panel */}
          <div className="spec-editor-box">
            <div className="editor-header">
              <span className="editor-title">
                <span className="spec-tag spec-tag-v1">BASELINE</span>
                Specification v1 (Legacy)
              </span>
              <div className="editor-tools">
                <label className="upload-btn-label">
                  📁 Upload v1
                  <input
                    type="file"
                    accept=".json,.yaml,.yml"
                    style={{ display: 'none' }}
                    onChange={(e) => handleFileUpload(e, 'v1')}
                  />
                </label>
              </div>
            </div>
            <textarea
              id="spec-v1-textarea"
              className="spec-textarea"
              placeholder="Paste OpenAPI v1 JSON or YAML here, or click 'Upload v1' / 'Load Sample v1 & v2 Specs'..."
              value={specV1}
              onChange={(e) => setSpecV1(e.target.value)}
            />
          </div>

          {/* Spec v2 Panel */}
          <div className="spec-editor-box">
            <div className="editor-header">
              <span className="editor-title">
                <span className="spec-tag spec-tag-v2">TARGET</span>
                Specification v2 (Updated)
              </span>
              <div className="editor-tools">
                <label className="upload-btn-label">
                  📁 Upload v2
                  <input
                    type="file"
                    accept=".json,.yaml,.yml"
                    style={{ display: 'none' }}
                    onChange={(e) => handleFileUpload(e, 'v2')}
                  />
                </label>
              </div>
            </div>
            <textarea
              id="spec-v2-textarea"
              className="spec-textarea"
              placeholder="Paste OpenAPI v2 JSON or YAML here, or click 'Upload v2' / 'Load Sample v1 & v2 Specs'..."
              value={specV2}
              onChange={(e) => setSpecV2(e.target.value)}
            />
          </div>
        </div>

        {/* Optional Sample Request Payload Inspector */}
        <div className="sample-payload-box">
          <div className="sample-payload-header">
            <div>
              <span className="sample-payload-title">🧪 Sample Request Payload (v1 Baseline)</span>
              <span className="sample-payload-desc">
                Payload fed to the Transformation Engine to evaluate backward compatibility against v2.
              </span>
            </div>
          </div>
          <textarea
            id="sample-payload-textarea"
            className="sample-payload-textarea"
            rows="3"
            value={samplePayloadText}
            onChange={(e) => setSamplePayloadText(e.target.value)}
            placeholder='{"full_name": "Jane Doe", "email": "jane@example.com", "age": 28}'
          />
        </div>
      </section>

      {/* Results View Tabs (if Fixes, Diff, or Adapter results exist) */}
      {(fixResult || diffResult || adapterSpec || compileResult) && (
        <div className="studio-tabs-row">
          <button
            className={`studio-tab-btn ${activeStudioTab === 'fixes' ? 'active' : ''}`}
            onClick={() => setActiveStudioTab('fixes')}
          >
            🤖 AI Compatibility & Fix Suggestions {fixResult ? `(${fixResult.total_changes})` : ''}
          </button>
          <button
            className={`studio-tab-btn ${activeStudioTab === 'diff' ? 'active' : ''}`}
            onClick={() => setActiveStudioTab('diff')}
          >
            📊 Structural Diff Details {diffResult ? `(${diffResult.total_changes})` : ''}
          </button>
          <button
            className={`studio-tab-btn ${activeStudioTab === 'adapter' ? 'active' : ''}`}
            onClick={() => setActiveStudioTab('adapter')}
          >
            🦀 Rust & WebAssembly Adapter (Milestone 4) {adapterSpec ? `(${adapterSpec.rules.length} rules)` : ''}
          </button>
        </div>
      )}

      {/* TAB 1: AI Compatibility & Fix Suggestions */}
      {activeStudioTab === 'fixes' && fixResult && (
        <section className="diff-results-card" id="compatibility-results-card">
          {/* Verdict Banner */}
          <div className={`verdict-banner ${fixResult.overall_compatibility.toLowerCase()}`}>
            <div className="verdict-info">
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span className={`verdict-badge ${fixResult.overall_compatibility.toLowerCase()}`}>
                  {fixResult.overall_compatibility.replace('_', ' ')}
                </span>
                <span className="ai-source-tag">
                  ⚡ {fixResult.ai_provider}
                </span>
              </div>
              <div className="verdict-message">{fixResult.summary_message}</div>
            </div>

            <div className="results-stats-row">
              <div className="stat-pill">
                <span className="stat-num" style={{ color: '#34d399' }}>{fixResult.compatible_count}</span>
                <span className="stat-label">Compatible</span>
              </div>
              <div className="stat-pill">
                <span className="stat-num" style={{ color: '#f59e0b' }}>{fixResult.potentially_breaking_count}</span>
                <span className="stat-label">Potentially Breaking</span>
              </div>
              <div className="stat-pill">
                <span className="stat-num" style={{ color: '#f87171' }}>{fixResult.incompatible_count}</span>
                <span className="stat-label">Incompatible</span>
              </div>
              <div className="stat-pill">
                <span className="stat-num" style={{ color: '#38bdf8' }}>{fixResult.fixes_validated_count + fixResult.fixes_generated_count}</span>
                <span className="stat-label">Fixes Generated</span>
              </div>
              <div className="stat-pill">
                <span className="stat-num" style={{ color: '#e11d48' }}>{fixResult.manual_intervention_count}</span>
                <span className="stat-label">Manual Action</span>
              </div>
            </div>
          </div>

          {/* Side-by-Side Payload Transformation View */}
          {fixResult.sample_request_original && fixResult.sample_request_transformed && (
            <div className="payload-comparison-container">
              <div className="payload-comparison-header">
                <div>
                  <h3 className="payload-section-title">🔄 Sample Payload Transformation & Schema Validation</h3>
                  <p className="payload-section-subtitle">
                    Transformation engine applied generated fixes to the sample request and verified compliance with v2.
                  </p>
                </div>
                {fixResult.payload_validation && (
                  <span className={`validation-badge ${fixResult.payload_validation.is_valid ? 'valid' : 'invalid'}`}>
                    {fixResult.payload_validation.is_valid ? '✓ v2 Schema Validated' : '✕ Validation Errors'}
                  </span>
                )}
              </div>

              <div className="payload-grid">
                <div className="payload-col">
                  <div className="payload-col-header">
                    <span className="payload-tag v1">Original Client Request (v1)</span>
                  </div>
                  <pre className="payload-pre">
                    {JSON.stringify(fixResult.sample_request_original, null, 2)}
                  </pre>
                </div>

                <div className="payload-arrow-col">
                  <span className="payload-arrow">➔</span>
                  <span className="payload-arrow-label">Transformation Engine</span>
                </div>

                <div className="payload-col">
                  <div className="payload-col-header">
                    <span className="payload-tag v2">Transformed Request (v2)</span>
                  </div>
                  <pre className="payload-pre">
                    {JSON.stringify(fixResult.sample_request_transformed, null, 2)}
                  </pre>
                </div>
              </div>

              {fixResult.payload_validation && (
                <div className={`validation-summary-box ${fixResult.payload_validation.is_valid ? 'valid' : 'invalid'}`}>
                  <div className="validation-note">
                    <strong>Note: </strong>
                    {fixResult.payload_validation.notes}
                  </div>
                  {fixResult.payload_validation.validation_errors.length > 0 && (
                    <ul className="validation-error-list">
                      {fixResult.payload_validation.validation_errors.map((err, idx) => (
                        <li key={idx}>⚠️ {err}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Detailed Compatibility & Fix Cards */}
          <div className="changes-stack">
            <h3 className="section-title" style={{ fontSize: '18px' }}>
              Detailed Compatibility Analysis & Gemini Suggestions
            </h3>

            {fixResult.items.map((item) => {
              const statusClass = item.compatibility_status.toLowerCase()
              const fixClass = item.fix_status.toLowerCase()
              return (
                <div key={item.change_id} className={`change-card ${statusClass}`}>
                  <div className="change-card-header">
                    <div className="change-card-badges">
                      <span className={`status-badge status-${statusClass}`}>
                        {item.compatibility_status.replace('_', ' ')}
                      </span>
                      {item.fix_status !== 'NONE' && (
                        <span className={`fix-badge fix-${fixClass}`}>
                          {item.fix_status.replace(/_/g, ' ')}
                        </span>
                      )}
                      <span className="type-tag">{item.change_type}</span>
                      {item.method && <span className="method-tag">{item.method}</span>}
                      <span className="change-location">{item.location}</span>
                    </div>
                    <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                      {item.change_id}
                    </span>
                  </div>

                  {/* Compatibility Reason */}
                  <div className="change-description">
                    <strong>Contract Impact: </strong>
                    {item.compatibility_reason}
                  </div>

                  {/* Suspected Rename Banner */}
                  {item.suspected_rename && (
                    <div className="suspected-rename-box">
                      <span className="rename-icon">🔍</span>
                      <div>
                        <strong>Rename Discovery: </strong>
                        {item.suspected_rename}
                      </div>
                    </div>
                  )}

                  {/* Gemini Explanation & Suggested Fix */}
                  {item.gemini_explanation && (
                    <div className="ai-fix-box">
                      <div className="ai-fix-header">
                        <span className="ai-fix-icon">🤖</span>
                        <span className="ai-fix-title">Gemini Root-Cause & Fix Suggestion</span>
                      </div>
                      <div className="ai-fix-body">
                        <div><strong>Explanation: </strong>{item.gemini_explanation}</div>
                        {item.suggested_fix && (
                          <div style={{ marginTop: '6px' }}>
                            <strong>Suggested Fix: </strong>{item.suggested_fix}
                          </div>
                        )}
                        {item.missing_information && (
                          <div className="missing-info-alert">
                            <strong>Missing Information: </strong>{item.missing_information}
                          </div>
                        )}
                      </div>
                    </div>
                  )}

                  {/* Generated Transformations */}
                  {item.suggested_transformations.length > 0 && (
                    <div className="transformations-tag-list">
                      <span style={{ fontSize: '12px', color: 'var(--text-muted)', fontWeight: 600 }}>
                        Applied Action:
                      </span>
                      {item.suggested_transformations.map((t, idx) => (
                        <span key={idx} className="transformation-action-pill">
                          ⚡ {t.action}
                          {t.from_field && t.to_field && `: ${t.from_field} → ${t.to_field}`}
                          {t.from_field && t.to_fields && `: ${t.from_field} → [${t.to_fields.join(', ')}]`}
                          {t.target_type && `: ${t.target_type}`}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* TAB 2: Diff Results Display (Structural Diff) */}
      {activeStudioTab === 'diff' && diffResult && (
        <section className="diff-results-card" id="diff-results-card">
          {/* Verdict Banner */}
          <div className={`verdict-banner ${diffResult.is_compatible ? 'compatible' : 'breaking'}`}>
            <div className="verdict-info">
              <span className={`verdict-badge ${diffResult.is_compatible ? 'compatible' : 'breaking'}`}>
                {diffResult.is_compatible ? '100% Backward Compatible' : 'Breaking Changes Detected'}
              </span>
              <div className="verdict-message">{diffResult.summary_message}</div>
              {(diffResult.v1_title || diffResult.v2_title) && (
                <div className="verdict-spec-names">
                  Comparing: {diffResult.v1_title || 'v1'} ({diffResult.v1_version || '1.0'}) &rarr;{' '}
                  {diffResult.v2_title || 'v2'} ({diffResult.v2_version || '2.0'})
                </div>
              )}
            </div>

            <div className="results-stats-row">
              <div className="stat-pill">
                <span className="stat-num" style={{ color: '#38bdf8' }}>{diffResult.total_changes}</span>
                <span className="stat-label">Total Changes</span>
              </div>
              <div className="stat-pill">
                <span className="stat-num" style={{ color: '#f87171' }}>{diffResult.breaking_count}</span>
                <span className="stat-label">Breaking</span>
              </div>
              <div className="stat-pill">
                <span className="stat-num" style={{ color: '#34d399' }}>{diffResult.non_breaking_count}</span>
                <span className="stat-label">Non-Breaking</span>
              </div>
            </div>
          </div>

          {/* Filter Bar */}
          <div className="filter-bar">
            <button
              className={`filter-tab ${changeFilter === 'all' ? 'active' : ''}`}
              onClick={() => setChangeFilter('all')}
            >
              All Changes ({diffResult.total_changes})
            </button>
            <button
              className={`filter-tab ${changeFilter === 'breaking' ? 'active' : ''}`}
              onClick={() => setChangeFilter('breaking')}
            >
              Breaking Only ({diffResult.breaking_count})
            </button>
            <button
              className={`filter-tab ${changeFilter === 'non_breaking' ? 'active' : ''}`}
              onClick={() => setChangeFilter('non_breaking')}
            >
              Non-Breaking Only ({diffResult.non_breaking_count})
            </button>
          </div>

          {/* Categorized Changes List */}
          <div className="changes-stack">
            {filteredChanges.length === 0 ? (
              <div className="no-changes-msg">
                No changes matching current filter.
              </div>
            ) : (
              filteredChanges.map((change) => {
                const isBreaking = change.category === 'BREAKING'
                return (
                  <div
                    key={change.id}
                    className={`change-card ${isBreaking ? 'breaking' : 'non_breaking'}`}
                  >
                    <div className="change-card-header">
                      <div className="change-card-badges">
                        <span className={`cat-badge ${isBreaking ? 'breaking' : 'non_breaking'}`}>
                          {isBreaking ? 'BREAKING' : 'COMPATIBLE'}
                        </span>
                        <span className="type-tag">{change.change_type}</span>
                        {change.method && (
                          <span className="method-tag">{change.method}</span>
                        )}
                        <span className="change-location">{change.location}</span>
                      </div>
                      <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                        {change.id}
                      </span>
                    </div>

                    <div className="change-description">{change.description}</div>

                    {isBreaking && change.breaking_reason && (
                      <div className="breaking-reason-box">
                        <span className="breaking-reason-icon">⚠️</span>
                        <div>
                          <strong>Impact: </strong>
                          {change.breaking_reason}
                        </div>
                      </div>
                    )}
                  </div>
                )
              })
            )}
          </div>
        </section>
      )}

      {/* TAB 3: Rust & WebAssembly Adapter Studio (Milestone 4) */}
      {activeStudioTab === 'adapter' && (
        <section className="diff-results-card" id="adapter-studio-card">
          {/* Header Banner */}
          <div className="adapter-overview-banner">
            <div className="adapter-overview-info">
              <div className="adapter-title">
                <span>🦀 Rust Adapter Synthesis & WebAssembly Compiler</span>
                <span className="wasm-target-badge">{compileResult?.target || 'wasm32-wasip1'}</span>
              </div>
              <p style={{ margin: 0, fontSize: '13px', color: 'var(--text-secondary)' }}>
                Deterministic Rust code synthesized from validated compatibility mappings and compiled to native WebAssembly.
              </p>
            </div>
            <div className="adapter-actions-row">
              <button
                type="button"
                className="btn-secondary"
                onClick={handleGenerateAndCompileAdapter}
                disabled={isAdapterLoading || !specV1 || !specV2}
              >
                {isAdapterLoading ? 'Recompiling...' : '⚡ Recompile WASM Adapter'}
              </button>
              {compileResult?.success && (
                <a
                  href={`http://127.0.0.1:8000/api/adapter/${adapterSpec?.adapter_id || 'adapter_user_service'}/wasm`}
                  download
                  className="btn-primary"
                  style={{ background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)', textDecoration: 'none' }}
                >
                  ⬇ Download .wasm Module
                </a>
              )}
            </div>
          </div>

          {/* Compilation Metrics Cards */}
          <div className="adapter-metrics-grid">
            <div className={`adapter-metric-card ${compileResult?.success ? 'success' : ''}`}>
              <span className="adapter-metric-label">Compilation Status</span>
              <span className={`adapter-metric-value ${compileResult?.success ? 'success' : ''}`}>
                {isAdapterLoading ? 'COMPILING...' : compileResult?.success ? 'COMPILED' : compileResult ? 'FAILED' : 'READY'}
              </span>
            </div>

            <div className="adapter-metric-card">
              <span className="adapter-metric-label">Target Architecture</span>
              <span className="adapter-metric-value highlight">
                {compileResult?.target || 'wasm32-wasip1'}
              </span>
            </div>

            <div className="adapter-metric-card">
              <span className="adapter-metric-label">Module Binary Size</span>
              <span className="adapter-metric-value">
                {compileResult?.wasm_size_bytes
                  ? `${(compileResult.wasm_size_bytes / 1024).toFixed(1)} KB`
                  : '—'}
              </span>
            </div>

            <div className="adapter-metric-card">
              <span className="adapter-metric-label">Cargo Build Time</span>
              <span className="adapter-metric-value">
                {compileResult?.build_duration_ms
                  ? `${compileResult.build_duration_ms} ms`
                  : '—'}
              </span>
            </div>

            <div className="adapter-metric-card">
              <span className="adapter-metric-label">Validated Rules</span>
              <span className="adapter-metric-value highlight">
                {adapterSpec?.rules?.length || 0}
              </span>
            </div>
          </div>

          {/* Section 1: Approved Transformation Rules */}
          {adapterSpec && adapterSpec.rules.length > 0 && (
            <div style={{ marginBottom: '28px' }}>
              <h3 className="section-title" style={{ fontSize: '18px', marginBottom: '12px' }}>
                📋 Approved Transformation Mappings (Adapter Specification)
              </h3>
              <div className="rules-table-container">
                <table className="rules-table">
                  <thead>
                    <tr>
                      <th>Rule ID</th>
                      <th>Action</th>
                      <th>Direction</th>
                      <th>Field Mapping</th>
                      <th>Description</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {adapterSpec.rules.map((rule) => (
                      <tr key={rule.rule_id}>
                        <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 600 }}>{rule.rule_id}</td>
                        <td>
                          <span className="rule-action-badge">{rule.action}</span>
                        </td>
                        <td style={{ textTransform: 'uppercase', fontSize: '11px', color: 'var(--text-muted)' }}>
                          {rule.direction}
                        </td>
                        <td style={{ fontFamily: 'var(--font-mono)', fontSize: '12px' }}>
                          {rule.from_field && rule.to_field && (
                            <span>{rule.from_field} &rarr; <strong style={{ color: '#38bdf8' }}>{rule.to_field}</strong></span>
                          )}
                          {rule.from_field && rule.to_fields && (
                            <span>{rule.from_field} &rarr; <strong style={{ color: '#38bdf8' }}>[{rule.to_fields.join(', ')}]</strong></span>
                          )}
                          {rule.from_fields && rule.to_field && (
                            <span>[{rule.from_fields.join(', ')}] &rarr; <strong style={{ color: '#38bdf8' }}>{rule.to_field}</strong></span>
                          )}
                          {rule.target_type && (
                            <span style={{ color: '#fb923c' }}> ({rule.target_type})</span>
                          )}
                          {rule.action === 'set_default' && (
                            <span>Set <strong style={{ color: '#38bdf8' }}>{rule.to_field}</strong> = &quot;{rule.default_value}&quot;</span>
                          )}
                        </td>
                        <td>{rule.description}</td>
                        <td>
                          <span className="safety-badge validated">
                            ✓ {rule.validation_status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Section 2: Interactive WebAssembly Live Execution */}
          <div className="wasm-runner-card">
            <div className="wasm-runner-header">
              <div className="wasm-runner-title">
                <span>⚡ Live WebAssembly Payload Execution (Wasmtime)</span>
              </div>
              {wasmExecTime !== null && (
                <span className="wasm-exec-time-pill">
                  ⚡ WASM Latency: {wasmExecTime.toFixed(2)} ms
                </span>
              )}
            </div>
            <p style={{ margin: '0 0 16px 0', fontSize: '13px', color: 'var(--text-secondary)' }}>
              Test real transformation in the compiled WebAssembly module. Payloads pass through WASI stdin and the converted JSON returns via stdout.
            </p>

            {wasmExecError && (
              <div className="diff-error-banner" style={{ marginBottom: '16px' }}>
                <span>⚠️</span>
                <div>{wasmExecError}</div>
              </div>
            )}

            <div className="wasm-runner-grid">
              <div className="wasm-runner-col">
                <span className="wasm-runner-label">Legacy Client Request (v1 JSON)</span>
                <textarea
                  className="wasm-payload-textarea"
                  value={wasmInputPayload}
                  onChange={(e) => setWasmInputPayload(e.target.value)}
                  placeholder='{"full_name": "Alan Turing", "age": 41}'
                />
              </div>

              <div className="wasm-arrow-col">
                <button
                  type="button"
                  className="wasm-exec-btn"
                  onClick={handleExecuteWasmAdapter}
                  disabled={isWasmExecuting || !compileResult?.success}
                >
                  {isWasmExecuting ? 'Running...' : '▶ Execute in WASM'}
                </button>
                <span style={{ fontSize: '11px', color: 'var(--text-muted)', textAlign: 'center' }}>
                  Wasmtime WASI
                </span>
              </div>

              <div className="wasm-runner-col">
                <span className="wasm-runner-label">Transformed v2 Payload (WASM Output)</span>
                {wasmOutputPayload ? (
                  <pre className="wasm-output-pre">
                    {JSON.stringify(wasmOutputPayload, null, 2)}
                  </pre>
                ) : (
                  <div className="wasm-output-empty">
                    <span>Click &quot;Execute in WASM&quot; to transform payload via WebAssembly module</span>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Section 3: Generated Rust Source Code */}
          {rustSource && (
            <div className="rust-inspector-container">
              <div className="rust-inspector-header">
                <div className="rust-inspector-title">
                  <span>🦀 Synthesized Rust Source Code (src/main.rs)</span>
                  <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                    serde_json • Safe Type Coercion • WASI stdio
                  </span>
                </div>
                <button
                  type="button"
                  className="btn-secondary"
                  style={{ padding: '6px 12px', fontSize: '12px' }}
                  onClick={copyRustToClipboard}
                >
                  {copiedRust ? '✓ Copied!' : '📋 Copy Source'}
                </button>
              </div>
              <pre className="rust-code-pre">
                <code>{rustSource}</code>
              </pre>
            </div>
          )}

          {/* Section 4: Cargo Build Diagnostics */}
          {compileResult?.cargo_logs && (
            <details className="cargo-logs-container">
              <summary className="cargo-logs-summary">
                ⚙️ View Cargo Compiler Logs & Build Diagnostics
              </summary>
              <pre className="cargo-logs-pre">
                {compileResult.cargo_logs}
              </pre>
            </details>
          )}
        </section>
      )}

      {/* Architectural Pipeline Milestones */}
      <section className="section-title-wrap">
        <h2 className="section-title">System Pipeline & Architecture</h2>
        <p className="section-subtitle">
          Logical execution workflow for autonomous API breaking change reconciliation
        </p>

        <div className="pipeline-grid">
          <div className="pipeline-card">
            <span className="pipeline-step-badge step-active">Milestone 1 • Complete</span>
            <h3>Core Baseline & Health</h3>
            <p>
              FastAPI backend running on port 8000 with Pydantic validation, CORS middleware, and React Vite frontend.
            </p>
          </div>

          <div className="pipeline-card">
            <span className="pipeline-step-badge step-active">Milestone 2 • Complete</span>
            <h3>OpenAPI Diff Engine</h3>
            <p>
              Deterministic structural comparison of OpenAPI JSON/YAML specs detecting breaking vs compatible contract shifts.
            </p>
          </div>

          <div className="pipeline-card">
            <span className="pipeline-step-badge step-active">Milestone 3 • Complete</span>
            <h3>Gemini Compatibility & Fix Reasoner</h3>
            <p>
              AI-driven reasoning to infer suspected renames, evaluate backward compatibility, generate safe transformations, and validate payloads.
            </p>
          </div>

          <div className="pipeline-card">
            <span className="pipeline-step-badge step-active">Milestone 4 • Complete</span>
            <h3>Wasm Adapter & Compilation</h3>
            <p>
              Compiles synthesized Rust adapters into wasm32-wasip1 WebAssembly modules with real-time Wasmtime execution.
            </p>
          </div>

          <div className="pipeline-card">
            <span className="pipeline-step-badge step-upcoming">Milestone 5 • Planned</span>
            <h3>Runtime Compatibility Proxy</h3>
            <p>
              Transparent reverse proxy applying WebAssembly adapters dynamically to mediate live API traffic.
            </p>
          </div>
        </div>
      </section>

      {/* Live Endpoints & Quick Links */}
      <section className="endpoints-card">
        <h3 className="section-title" style={{ fontSize: '20px' }}>Backend API Quick Links</h3>
        <div className="endpoint-list">
          <div className="endpoint-row">
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span className="endpoint-badge" style={{ background: 'rgba(234, 88, 12, 0.2)', color: '#fb923c' }}>POST</span>
              <span className="endpoint-path">/api/adapter/compile</span>
            </div>
            <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
              Compiles synthesized Rust adapter into a real wasm32-wasip1 WebAssembly module
            </span>
          </div>

          <div className="endpoint-row">
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span className="endpoint-badge" style={{ background: 'rgba(16, 185, 129, 0.2)', color: '#34d399' }}>POST</span>
              <span className="endpoint-path">/api/adapter/execute</span>
            </div>
            <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
              Executes compiled WASM module with sample JSON payload via Wasmtime
            </span>
          </div>

          <div className="endpoint-row">
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span className="endpoint-badge" style={{ background: 'rgba(99, 102, 241, 0.2)', color: '#a5b4fc' }}>POST</span>
              <span className="endpoint-path">/api/analyze-fixes</span>
            </div>
            <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
              Gemini compatibility reasoning, payload transformations & schema validation
            </span>
          </div>

          <div className="endpoint-row">
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span className="endpoint-badge">POST</span>
              <span className="endpoint-path">/api/diff</span>
            </div>
            <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
              Deterministic structural OpenAPI comparator
            </span>
          </div>

          <div className="endpoint-row">
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span className="endpoint-badge">GET</span>
              <span className="endpoint-path">/api/samples</span>
            </div>
            <a
              href="http://127.0.0.1:8000/api/samples"
              target="_blank"
              rel="noreferrer"
              className="endpoint-action"
            >
              Open Samples JSON &rarr;
            </a>
          </div>

          <div className="endpoint-row">
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span className="endpoint-badge">DOCS</span>
              <span className="endpoint-path">/docs</span>
            </div>
            <a
              href="http://127.0.0.1:8000/docs"
              target="_blank"
              rel="noreferrer"
              className="endpoint-action"
            >
              Interactive Swagger UI &rarr;
            </a>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="app-footer">
        <p>APIBridge AI • B.Tech CSE AI/ML Project</p>
        <div className="tech-tags">
          <span className="tech-tag">Python 3.10</span>
          <span className="tech-tag">FastAPI</span>
          <span className="tech-tag">Pydantic v2</span>
          <span className="tech-tag">OpenAPI 3.x Diff</span>
          <span className="tech-tag">React 19</span>
          <span className="tech-tag">Vite</span>
        </div>
      </footer>
    </div>
  )
}

export default App
