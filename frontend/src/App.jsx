import { useState, useEffect } from 'react'
import './App.css'

const NAV_ITEMS = [
  { id: 'overview', label: 'Overview' },
  { id: 'compare', label: 'Compare APIs' },
  { id: 'changes', label: 'Breaking Changes' },
  { id: 'fixes', label: 'Fix Suggestions' },
  { id: 'adapter', label: 'WASM Adapter' },
  { id: 'execute', label: 'Execution & Verification' },
]

function formatDef(val) {
  if (val === undefined || val === null) return '— (not defined)'
  if (typeof val === 'string') return val
  try {
    return JSON.stringify(val, null, 2)
  } catch {
    return String(val)
  }
}

function formatTransformationLogic(t) {
  if (!t) return '—'
  if (t.action === 'split_string' && t.from_field && t.to_fields) {
    return `split_string("${t.from_field}") → [${t.to_fields.join(', ')}]`
  }
  if (t.action === 'combine_fields' && t.from_fields && t.to_field) {
    return `combine_fields([${t.from_fields.join(', ')}]) → "${t.to_field}"`
  }
  if ((t.action === 'rename_field' || t.action === 'map_field') && t.from_field && t.to_field) {
    return `${t.action}("${t.from_field}" → "${t.to_field}")`
  }
  if (t.action === 'convert_type' && t.from_field) {
    return `convert_type("${t.from_field}" as ${t.target_type || 'string'})`
  }
  if (t.action === 'set_default' && t.to_field) {
    return `set_default("${t.to_field}" = ${JSON.stringify(t.default_value)})`
  }
  return t.description || t.action
}

function classifyFixTier(item) {
  if (!item) return 'COMPATIBLE'
  if (item.compatibility_status === 'COMPATIBLE') return 'COMPATIBLE'
  if (item.fix_status === 'FIX_VALIDATED' || item.fix_status === 'FIX_GENERATED') {
    return 'AUTO_FIXED'
  }
  if (item.fix_status === 'MANUAL_INTERVENTION_REQUIRED') {
    return 'MANUAL_REQUIRED'
  }
  return 'SUGGESTION_AVAILABLE'
}

function summarizeFixCounts(fixResult) {
  const counts = {
    autoFixed: 0,
    suggestionsAvailable: 0,
    manualRequired: 0,
    compatible: 0,
  }
  if (!fixResult || !Array.isArray(fixResult.items)) return counts
  for (const item of fixResult.items) {
    const tier = classifyFixTier(item)
    if (tier === 'AUTO_FIXED') counts.autoFixed += 1
    else if (tier === 'MANUAL_REQUIRED') counts.manualRequired += 1
    else if (tier === 'SUGGESTION_AVAILABLE') counts.suggestionsAvailable += 1
    else counts.compatible += 1
  }
  return counts
}

function formatEngineLabel(provider) {
  if (!provider) return 'Not Run'
  if (String(provider).startsWith('Google Gemini')) return provider
  return 'Rule-Based Compatibility Engine'
}

function App() {
  const [activeNav, setActiveNav] = useState('overview')

  // Backend health state
  const [backendStatus, setBackendStatus] = useState('connecting') // 'connected' | 'connecting' | 'error'
  const [latency, setLatency] = useState(null)
  const [lastChecked, setLastChecked] = useState(null)
  const [loadingHealth, setLoadingHealth] = useState(false)

  // Step 1: OpenAPI Specifications (paste / upload / samples / optional live URLs)
  const [specV1, setSpecV1] = useState('')
  const [specV2, setSpecV2] = useState('')
  const [v1Url, setV1Url] = useState('')
  const [v2Url, setV2Url] = useState('')
  const [v1Meta, setV1Meta] = useState(null)
  const [v2Meta, setV2Meta] = useState(null)
  const [isDiscovering, setIsDiscovering] = useState(false)
  const [discoveryError, setDiscoveryError] = useState(null)

  // Step 2 & 3: Structural Diff / Breaking Changes
  const [isDiffLoading, setIsDiffLoading] = useState(false)
  const [diffResult, setDiffResult] = useState(null)
  const [diffError, setDiffError] = useState(null)
  const [changeFilter, setChangeFilter] = useState('all') // 'all' | 'breaking' | 'non_breaking'

  // Step 4: Fix Suggestions & Compatibility Reasoning
  const [samplePayloadText, setSamplePayloadText] = useState(
    JSON.stringify(
      {
        full_name: 'Jane Doe',
        email: 'jane.doe@example.com',
        age: 28,
      },
      null,
      2,
    ),
  )
  const [isFixLoading, setIsFixLoading] = useState(false)
  const [fixResult, setFixResult] = useState(null)
  const [fixError, setFixError] = useState(null)

  // Step 5: Rust & WASM Adapter Generation / Compilation
  const [adapterDirection, setAdapterDirection] = useState('auto') // 'auto' | 'request' | 'response'
  const [adapterSpec, setAdapterSpec] = useState(null)
  const [rustSource, setRustSource] = useState('')
  const [compileResult, setCompileResult] = useState(null)
  const [isAdapterLoading, setIsAdapterLoading] = useState(false)
  const [adapterError, setAdapterError] = useState(null)
  const [copiedRust, setCopiedRust] = useState(false)

  // Step 6, 7 & 8: WASM Execution & Contract Verification
  const [wasmInputPayload, setWasmInputPayload] = useState(
    JSON.stringify(
      {
        full_name: 'Alan Turing',
        email: 'alan@example.com',
        age: 41,
      },
      null,
      2,
    ),
  )
  const [expectedOutputText, setExpectedOutputText] = useState('')
  const [verifyPath, setVerifyPath] = useState('/users')
  const [verifyMethod, setVerifyMethod] = useState('POST')
  const [execResult, setExecResult] = useState(null)
  const [verifyResult, setVerifyResult] = useState(null)
  const [isExecuting, setIsExecuting] = useState(false)
  const [isVerifying, setIsVerifying] = useState(false)
  const [execError, setExecError] = useState(null)

  const apiGet = async (path) => {
    let res
    try {
      res = await fetch(`/api${path}`)
    } catch {
      res = await fetch(`http://127.0.0.1:8000/api${path}`)
    }
    const data = await res.json()
    if (!res.ok) {
      throw new Error(data.detail || `Server error: HTTP ${res.status}`)
    }
    return data
  }

  const apiPost = async (path, payloadObj) => {
    const body = JSON.stringify(payloadObj)
    const headers = { 'Content-Type': 'application/json' }
    let res
    try {
      res = await fetch(`/api${path}`, { method: 'POST', headers, body })
    } catch {
      res = await fetch(`http://127.0.0.1:8000/api${path}`, { method: 'POST', headers, body })
    }
    const data = await res.json()
    if (!res.ok) {
      throw new Error(data.detail || `Server error: HTTP ${res.status}`)
    }
    return data
  }

  const refreshHealth = async () => {
    setLoadingHealth(true)
    const start = performance.now()
    try {
      let res
      try {
        res = await fetch('/api/health')
      } catch {
        res = await fetch('http://127.0.0.1:8000/health')
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      await res.json()
      setLatency(Math.round(performance.now() - start))
      setBackendStatus('connected')
      setLastChecked(new Date().toLocaleTimeString())
    } catch {
      setBackendStatus('error')
      setLatency(null)
      setLastChecked(new Date().toLocaleTimeString())
    } finally {
      setLoadingHealth(false)
    }
  }

  useEffect(() => {
    let active = true
    const probeHealth = async () => {
      const start = performance.now()
      try {
        let res
        try {
          res = await fetch('/api/health')
        } catch {
          res = await fetch('http://127.0.0.1:8000/health')
        }
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        await res.json()
        if (active) {
          setLatency(Math.round(performance.now() - start))
          setBackendStatus('connected')
          setLastChecked(new Date().toLocaleTimeString())
        }
      } catch {
        if (active) {
          setBackendStatus('error')
          setLatency(null)
          setLastChecked(new Date().toLocaleTimeString())
        }
      }
    }
    probeHealth()
    const timer = setInterval(probeHealth, 15000)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [])

  const inferTargetEndpoint = () => {
    const postPath = v2Meta?.paths?.find((p) => (v2Meta?.methods?.[p] || []).includes('POST'))
    if (postPath) return { path: postPath, method: 'POST' }
    return { path: verifyPath.trim() || '/users', method: verifyMethod || 'POST' }
  }

  const handleLoadSampleSpecs = async () => {
    setDiffError(null)
    setFixError(null)
    setDiscoveryError(null)
    try {
      const data = await apiGet('/samples')
      setSpecV1(data.v1)
      setSpecV2(data.v2)
      setV1Meta({ title: 'User Management Service API', version: '1.0.0' })
      setV2Meta({ title: 'User Management Service API', version: '2.0.0' })
      const starter = JSON.stringify(
        {
          full_name: 'Alan Turing',
          email: 'alan@example.com',
          age: 41,
        },
        null,
        2,
      )
      setSamplePayloadText(starter)
      setWasmInputPayload(starter)
      setExpectedOutputText('')
      setVerifyPath('/users')
      setVerifyMethod('POST')
      setDiffResult(null)
      setFixResult(null)
      setAdapterSpec(null)
      setCompileResult(null)
      setRustSource('')
      setExecResult(null)
      setVerifyResult(null)
    } catch (err) {
      setDiffError(err.message || 'Failed to load sample OpenAPI specifications.')
    }
  }

  const handleFileUpload = (e, target) => {
    const file = e.target.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = (event) => {
      const text = event.target?.result
      if (typeof text === 'string') {
        if (target === 'v1') setSpecV1(text)
        if (target === 'v2') setSpecV2(text)
      }
    }
    reader.readAsText(file)
  }

  const handleDiscoverLiveSpecs = async () => {
    if (!v1Url.trim() || !v2Url.trim()) {
      setDiscoveryError('Enter both V1 and V2 base URLs to fetch live OpenAPI specs.')
      return
    }
    setIsDiscovering(true)
    setDiscoveryError(null)
    setDiffError(null)

    try {
      const [v1Res, v2Res] = await Promise.all([
        apiPost('/discover', { base_url: v1Url.trim() }),
        apiPost('/discover', { base_url: v2Url.trim() }),
      ])
      setV1Meta(v1Res.metadata)
      setV2Meta(v2Res.metadata)
      setSpecV1(JSON.stringify(v1Res.spec, null, 2))
      setSpecV2(JSON.stringify(v2Res.spec, null, 2))

      const liveDiff = await apiPost('/diff/live', {
        v1_base_url: v1Url.trim(),
        v2_base_url: v2Url.trim(),
      })
      setDiffResult(liveDiff.diff)
      setFixResult(null)
      setAdapterSpec(null)
      setCompileResult(null)
      setRustSource('')
      setExecResult(null)
      setVerifyResult(null)
      setActiveNav('changes')
    } catch (err) {
      setDiscoveryError(err.message || 'Live OpenAPI discovery failed.')
    } finally {
      setIsDiscovering(false)
    }
  }

  const handleCompareSpecs = async () => {
    if (!specV1.trim() || !specV2.trim()) {
      setDiffError('Provide both OpenAPI V1 and V2 specifications (paste, upload, or load samples).')
      return
    }
    setIsDiffLoading(true)
    setDiffError(null)
    try {
      const summary = await apiPost('/diff', { spec_v1: specV1, spec_v2: specV2 })
      setDiffResult(summary)
      setChangeFilter('all')
      setActiveNav('changes')
    } catch (err) {
      setDiffError(err.message || 'Structural comparison failed.')
    } finally {
      setIsDiffLoading(false)
    }
  }

  const handleGenerateFixSuggestions = async () => {
    if (!specV1.trim() || !specV2.trim()) {
      setFixError('Provide both OpenAPI V1 and V2 specifications first.')
      setActiveNav('compare')
      return
    }

    let parsedSample = null
    if (samplePayloadText.trim()) {
      try {
        parsedSample = JSON.parse(samplePayloadText)
      } catch {
        setFixError('Sample payload JSON is invalid. Fix JSON syntax before analyzing.')
        return
      }
    }

    setIsFixLoading(true)
    setFixError(null)
    try {
      if (!diffResult) {
        const diff = await apiPost('/diff', { spec_v1: specV1, spec_v2: specV2 })
        setDiffResult(diff)
      }
      const inferred = inferTargetEndpoint()
      const analysis = await apiPost('/analyze-fixes', {
        spec_v1: specV1,
        spec_v2: specV2,
        sample_request: parsedSample,
        target_path: inferred.path,
        target_method: inferred.method,
      })
      setFixResult(analysis)
      setActiveNav('fixes')
    } catch (err) {
      setFixError(err.message || 'Compatibility reasoning failed.')
    } finally {
      setIsFixLoading(false)
    }
  }

  const resolveEffectiveDirection = (analysisObj, overrideDir = null) => {
    const chosen = typeof overrideDir === 'string' ? overrideDir : adapterDirection
    if (chosen === 'request' || chosen === 'response') return chosen
    const hasRequestRules = analysisObj?.items?.some(
      (itm) => !itm.is_response && itm.suggested_transformations?.length > 0,
    )
    const hasResponseRules = analysisObj?.items?.some(
      (itm) => itm.is_response && itm.suggested_transformations?.length > 0,
    )
    if (hasRequestRules) return 'request'
    if (hasResponseRules) return 'response'
    return null
  }

  const handleCompileWasmAdapter = async (overrideDir = null) => {
    if (!specV1.trim() || !specV2.trim()) {
      setAdapterError('Provide V1 and V2 specifications first.')
      return
    }

    setIsAdapterLoading(true)
    setAdapterError(null)
    setExecResult(null)
    setVerifyResult(null)

    try {
      let analysis = fixResult
      let parsedSample = null
      if (samplePayloadText.trim()) {
        try {
          parsedSample = JSON.parse(samplePayloadText)
        } catch {
          parsedSample = null
        }
      }

      const inferred = inferTargetEndpoint()
      if (!analysis) {
        analysis = await apiPost('/analyze-fixes', {
          spec_v1: specV1,
          spec_v2: specV2,
          sample_request: parsedSample,
          target_path: inferred.path,
          target_method: inferred.method,
        })
        setFixResult(analysis)
      }

      const effectiveDir = resolveEffectiveDirection(analysis, overrideDir)
      const adapterId =
        effectiveDir === 'response'
          ? 'adapter_compat_response'
          : effectiveDir === 'request'
          ? 'adapter_compat_request'
          : 'adapter_user_service'

      const builtSpec = await apiPost('/adapter/spec', {
        analysis,
        spec_v1: specV1,
        spec_v2: specV2,
        sample_request: parsedSample,
        adapter_id: adapterId,
        source_api: effectiveDir === 'response' ? v2Meta?.version || '2.0.0' : v1Meta?.version || '1.0.0',
        target_api: effectiveDir === 'response' ? v1Meta?.version || '1.0.0' : v2Meta?.version || '2.0.0',
        target_path: inferred.path,
        target_method: effectiveDir === 'response' ? 'GET' : inferred.method,
        direction: effectiveDir,
      })
      setAdapterSpec(builtSpec)

      const genRes = await apiPost('/adapter/generate', { adapter_spec: builtSpec })
      setRustSource(genRes.rust_source)

      const compRes = await apiPost('/adapter/compile', {
        adapter_spec: builtSpec,
        target: 'wasm32-wasip1',
        release: false,
      })
      setCompileResult(compRes)
      setActiveNav('adapter')

      if (!compRes.success) {
        throw new Error(compRes.error_message || 'WebAssembly compilation failed.')
      }
    } catch (err) {
      setAdapterError(err.message || 'Failed to generate and compile WASM adapter.')
    } finally {
      setIsAdapterLoading(false)
    }
  }

  const handleExecuteOnly = async () => {
    if (!compileResult?.success || !adapterSpec?.adapter_id) {
      setExecError('Compile a WebAssembly adapter first before executing.')
      return
    }
    let parsedInput
    try {
      parsedInput = JSON.parse(wasmInputPayload)
    } catch {
      setExecError('Sample input payload is not valid JSON.')
      return
    }

    setIsExecuting(true)
    setExecError(null)
    try {
      const data = await apiPost('/adapter/execute', {
        adapter_id: adapterSpec.adapter_id,
        input_payload: parsedInput,
      })
      if (!data.success) {
        throw new Error(data.error_message || 'WebAssembly execution failed.')
      }
      setExecResult({
        input: parsedInput,
        output: data.output_payload,
        latencyMs: data.execution_time_ms,
      })
    } catch (err) {
      setExecResult(null)
      setExecError(err.message || 'WASM execution error.')
    } finally {
      setIsExecuting(false)
    }
  }

  const handleExecuteAndVerify = async () => {
    if (!compileResult?.success || !adapterSpec?.adapter_id) {
      setExecError('Compile a WebAssembly adapter first before verifying.')
      return
    }

    let parsedInput
    try {
      parsedInput = JSON.parse(wasmInputPayload)
    } catch {
      setExecError('Sample input payload is not valid JSON.')
      return
    }

    let parsedExpected = null
    if (expectedOutputText.trim()) {
      try {
        parsedExpected = JSON.parse(expectedOutputText)
      } catch {
        setExecError('Expected output JSON is invalid.')
        return
      }
    }

    const effectiveDir = resolveEffectiveDirection(fixResult)
    const targetSpecRaw = effectiveDir === 'response' ? specV1 : specV2
    if (!parsedExpected && !targetSpecRaw.trim()) {
      setExecError('Provide a Target Specification (V2/V1) or an Expected Output JSON to verify the contract.')
      return
    }

    setIsVerifying(true)
    setExecError(null)
    try {
      const verifyBody = {
        adapter_id: adapterSpec.adapter_id,
        input_payload: parsedInput,
      }
      if (parsedExpected) {
        verifyBody.expected_v1_payload = parsedExpected
      } else {
        verifyBody.target_spec = targetSpecRaw
        verifyBody.target_path = verifyPath.trim() || '/users'
        verifyBody.target_method = verifyMethod || (effectiveDir === 'response' ? 'GET' : 'POST')
        verifyBody.direction = effectiveDir || 'request'
      }

      const data = await apiPost('/adapter/verify', verifyBody)
      setVerifyResult(data)
      setExecResult({
        input: data.v2_input ?? parsedInput,
        output: data.wasm_output,
        latencyMs: data.execution_time_ms,
      })
    } catch (err) {
      setVerifyResult(null)
      setExecError(err.message || 'Contract verification failed.')
    } finally {
      setIsVerifying(false)
    }
  }

  const copyRustSource = () => {
    if (!rustSource) return
    navigator.clipboard.writeText(rustSource)
    setCopiedRust(true)
    setTimeout(() => setCopiedRust(false), 1800)
  }

  const filteredChanges = (diffResult?.changes || []).filter((c) => {
    if (changeFilter === 'breaking') return c.category === 'BREAKING'
    if (changeFilter === 'non_breaking') return c.category === 'NON_BREAKING'
    return true
  })

  const activeDirResolved = resolveEffectiveDirection(fixResult)
  const fixCounts = summarizeFixCounts(fixResult)
  const specV1Lines = specV1 ? specV1.split('\n').length : 0
  const specV2Lines = specV2 ? specV2.split('\n').length : 0

  return (
    <div className="app-shell">
      {/* Header */}
      <header className="top-bar">
        <div className="brand-group">
          <div className="brand-mark">AB</div>
          <div>
            <div className="brand-title">APIBridge AI</div>
            <div className="brand-subtitle">
              OpenAPI Breaking-Change Detection &amp; WebAssembly Compatibility Repair
            </div>
          </div>
        </div>

        <div className="btn-row">
          <div className={`health-chip ${backendStatus}`}>
            <span className="health-dot" />
            <span>
              Backend:{' '}
              {backendStatus === 'connected'
                ? `Connected${latency !== null ? ` (${latency} ms)` : ''}`
                : backendStatus === 'connecting'
                ? 'Connecting...'
                : 'Offline'}
            </span>
            {lastChecked && <span style={{ color: 'var(--text-muted)' }}>• {lastChecked}</span>}
          </div>
          <button
            type="button"
            className="btn btn-sm"
            onClick={refreshHealth}
            disabled={loadingHealth}
          >
            {loadingHealth ? 'Checking...' : 'Refresh'}
          </button>
        </div>
      </header>

      {/* Primary Section Navigation */}
      <nav className="main-nav" aria-label="Primary Sections">
        {NAV_ITEMS.map((item) => {
          let countBadge = null
          let badgeTone = ''
          if (item.id === 'changes' && diffResult) {
            countBadge = diffResult.breaking_count > 0 ? `${diffResult.breaking_count} breaking` : `${diffResult.total_changes}`
            badgeTone = diffResult.breaking_count > 0 ? 'danger' : 'success'
          } else if (item.id === 'fixes' && fixResult) {
            countBadge = `${fixResult.fixes_validated_count + fixResult.fixes_generated_count} fixes`
          } else if (item.id === 'adapter' && compileResult) {
            countBadge = compileResult.success ? 'WASM OK' : 'FAILED'
            badgeTone = compileResult.success ? 'success' : 'danger'
          } else if (item.id === 'execute' && verifyResult) {
            countBadge = verifyResult.passed ? 'PASS' : 'FAIL'
            badgeTone = verifyResult.passed ? 'success' : 'danger'
          }

          return (
            <button
              key={item.id}
              type="button"
              className={`nav-tab ${activeNav === item.id ? 'active' : ''}`}
              onClick={() => setActiveNav(item.id)}
            >
              <span>{item.label}</span>
              {countBadge !== null && <span className={`nav-count ${badgeTone}`}>{countBadge}</span>}
            </button>
          )
        })}
      </nav>

      {/* SECTION 1: OVERVIEW */}
      {activeNav === 'overview' && (
        <section className="panel">
          <div className="panel-header">
            <div>
              <h1 className="panel-title">Compatibility Repair Pipeline</h1>
              <p className="panel-desc">
                Deterministic OpenAPI comparison, rule-based/optional Gemini compatibility analysis, native Rust/WebAssembly compilation, and real Wasmtime verification.
              </p>
            </div>
            <div className="btn-row">
              <button
                type="button"
                className="btn"
                onClick={async () => {
                  await handleLoadSampleSpecs()
                  setActiveNav('compare')
                }}
              >
                Load Sample Specs &amp; Start
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => setActiveNav('compare')}
              >
                Open Compare APIs &rarr;
              </button>
            </div>
          </div>

          <div className="metrics-strip">
            <div className="metric-box">
              <span className="metric-label">Breaking Changes</span>
              <span className={`metric-value ${diffResult?.breaking_count ? 'danger' : ''}`}>
                {diffResult ? diffResult.breaking_count : 0}
              </span>
            </div>
            <div className="metric-box">
              <span className="metric-label">Auto Fixed</span>
              <span className="metric-value success">{fixCounts.autoFixed}</span>
            </div>
            <div className="metric-box">
              <span className="metric-label">Suggestion Available</span>
              <span className="metric-value amber">{fixCounts.suggestionsAvailable}</span>
            </div>
            <div className="metric-box">
              <span className="metric-label">Manual Input Required</span>
              <span className="metric-value danger">{fixCounts.manualRequired}</span>
            </div>
            <div className="metric-box">
              <span className="metric-label">Analysis Engine</span>
              <span className="metric-value amber" style={{ fontSize: '13px' }}>
                {fixResult ? formatEngineLabel(fixResult.ai_provider) : 'Rule-Based Ready'}
              </span>
            </div>
          </div>

          <div className="workflow-list">
            <div className={`workflow-item ${specV1 && specV2 ? 'done' : ''}`}>
              <span className="workflow-step-num">STEP 01</span>
              <h3>Provide V1 &amp; V2 Specs</h3>
              <p>Paste JSON/YAML, upload <code>.yaml</code>/<code>.json</code> files, or discover specs from URLs.</p>
            </div>
            <div className={`workflow-item ${diffResult ? 'done' : ''}`}>
              <span className="workflow-step-num">STEP 02</span>
              <h3>Compare APIs</h3>
              <p>Run the deterministic structural diff engine across endpoints, parameters, and schemas.</p>
            </div>
            <div className={`workflow-item ${diffResult ? 'done' : ''}`}>
              <span className="workflow-step-num">STEP 03</span>
              <h3>Review Breaking Changes</h3>
              <p>Inspect affected endpoint, HTTP method, old/new definitions, and breakage rationale.</p>
            </div>
            <div className={`workflow-item ${fixResult ? 'done' : ''}`}>
              <span className="workflow-step-num">STEP 04</span>
              <h3>Fix Suggestions</h3>
              <p>Generate field mappings, split/combine transformations, and type coercions.</p>
            </div>
            <div className={`workflow-item ${compileResult?.success ? 'done' : ''}`}>
              <span className="workflow-step-num">STEP 05</span>
              <h3>Compile WASM Adapter</h3>
              <p>Synthesize safe Rust source and compile a <code>wasm32-wasip1</code> binary via Cargo.</p>
            </div>
            <div className={`workflow-item ${wasmInputPayload.trim() ? 'done' : ''}`}>
              <span className="workflow-step-num">STEP 06</span>
              <h3>Supply Sample Payload</h3>
              <p>Provide a JSON input payload matching the client contract.</p>
            </div>
            <div className={`workflow-item ${execResult ? 'done' : ''}`}>
              <span className="workflow-step-num">STEP 07</span>
              <h3>Execute Adapter</h3>
              <p>Run the actual <code>.wasm</code> module in Wasmtime and compare input vs output side by side.</p>
            </div>
            <div className={`workflow-item ${verifyResult?.passed ? 'done' : ''}`}>
              <span className="workflow-step-num">STEP 08</span>
              <h3>Verify Contract</h3>
              <p>Validate transformed JSON against the target OpenAPI schema with PASS/FAIL output.</p>
            </div>
          </div>
        </section>
      )}

      {/* SECTION 2: COMPARE APIS */}
      {activeNav === 'compare' && (
        <section className="panel">
          <div className="panel-header">
            <div>
              <h1 className="panel-title">API Version Comparison</h1>
              <p className="panel-desc">
                Supply OpenAPI V1 and V2 specifications via paste, file upload, built-in samples, or live <code>/openapi.json</code> URL discovery.
              </p>
            </div>
            <div className="btn-row">
              <button type="button" className="btn" onClick={handleLoadSampleSpecs}>
                Load Sample OpenAPI Specs
              </button>
              <button
                type="button"
                id="compare-specs-btn"
                className="btn btn-primary"
                onClick={handleCompareSpecs}
                disabled={isDiffLoading || !specV1.trim() || !specV2.trim()}
              >
                {isDiffLoading ? 'Comparing...' : 'Compare Specifications'}
              </button>
            </div>
          </div>

          {diffError && <div className="alert error">{diffError}</div>}

          {/* Optional Live OpenAPI Discovery */}
          <details className="sub-surface">
            <summary style={{ cursor: 'pointer', fontSize: '13px', fontWeight: 600 }}>
              Optional: Discover Specifications from Running OpenAPI URLs
            </summary>
            <div className="grid-2" style={{ marginTop: '8px' }}>
              <div className="field-group">
                <label className="field-label" htmlFor="v1-url-input">
                  API V1 Base URL
                </label>
                <input
                  id="v1-url-input"
                  type="text"
                  className="text-input mono"
                  value={v1Url}
                  onChange={(e) => setV1Url(e.target.value)}
                  placeholder="http://127.0.0.1:8001"
                />
              </div>
              <div className="field-group">
                <label className="field-label" htmlFor="v2-url-input">
                  API V2 Base URL
                </label>
                <input
                  id="v2-url-input"
                  type="text"
                  className="text-input mono"
                  value={v2Url}
                  onChange={(e) => setV2Url(e.target.value)}
                  placeholder="http://127.0.0.1:8002"
                />
              </div>
            </div>
            {discoveryError && <div className="alert error">{discoveryError}</div>}
            <div className="btn-row">
              <button
                type="button"
                className="btn"
                onClick={handleDiscoverLiveSpecs}
                disabled={isDiscovering || !v1Url.trim() || !v2Url.trim()}
              >
                {isDiscovering ? 'Discovering & Comparing...' : 'Discover & Compare Live URLs'}
              </button>
              {v1Meta && v2Meta && (
                <span className="editor-meta">
                  Loaded: {v1Meta.title} ({v1Meta.version}) &rarr; {v2Meta.title} ({v2Meta.version})
                </span>
              )}
            </div>
          </details>

          {/* Dual Code Editors for V1 and V2 OpenAPI */}
          <div className="grid-2">
            <div className="editor-pane">
              <div className="editor-header">
                <div>
                  <span className="editor-title">OpenAPI V1 (Baseline)</span>{' '}
                  <span className="editor-meta">• {specV1Lines} lines</span>
                </div>
                <label className="btn btn-sm" style={{ cursor: 'pointer' }}>
                  Upload File
                  <input
                    type="file"
                    accept=".yaml,.yml,.json,.txt"
                    style={{ display: 'none' }}
                    onChange={(e) => handleFileUpload(e, 'v1')}
                  />
                </label>
              </div>
              <textarea
                aria-label="OpenAPI V1 Specification"
                className="code-textarea"
                value={specV1}
                onChange={(e) => setSpecV1(e.target.value)}
                placeholder="Paste OpenAPI V1 JSON or YAML specification..."
              />
            </div>

            <div className="editor-pane">
              <div className="editor-header">
                <div>
                  <span className="editor-title">OpenAPI V2 (Target)</span>{' '}
                  <span className="editor-meta">• {specV2Lines} lines</span>
                </div>
                <label className="btn btn-sm" style={{ cursor: 'pointer' }}>
                  Upload File
                  <input
                    type="file"
                    accept=".yaml,.yml,.json,.txt"
                    style={{ display: 'none' }}
                    onChange={(e) => handleFileUpload(e, 'v2')}
                  />
                </label>
              </div>
              <textarea
                aria-label="OpenAPI V2 Specification"
                className="code-textarea"
                value={specV2}
                onChange={(e) => setSpecV2(e.target.value)}
                placeholder="Paste OpenAPI V2 JSON or YAML specification..."
              />
            </div>
          </div>

          <div className="editor-pane">
            <div className="editor-header">
              <span className="editor-title">Sample Client Payload JSON (used for validation &amp; testing)</span>
              <span className="editor-meta">Optional</span>
            </div>
            <textarea
              aria-label="Sample Client Payload JSON"
              className="code-textarea compact"
              value={samplePayloadText}
              onChange={(e) => setSamplePayloadText(e.target.value)}
              placeholder='{"full_name": "Jane Doe", "email": "jane@example.com"}'
            />
          </div>
        </section>
      )}

      {/* SECTION 3: BREAKING CHANGES */}
      {activeNav === 'changes' && (
        <section className="panel">
          <div className="panel-header">
            <div>
              <h1 className="panel-title">Breaking Change Detection</h1>
              <p className="panel-desc">
                Structural diff results across paths, HTTP methods, parameters, request schemas, and responses.
              </p>
            </div>
            <div className="btn-row">
              <button
                type="button"
                className="btn"
                onClick={handleCompareSpecs}
                disabled={isDiffLoading || !specV1.trim() || !specV2.trim()}
              >
                {isDiffLoading ? 'Re-running...' : 'Re-run Comparison'}
              </button>
              <button
                type="button"
                id="generate-fixes-btn"
                className="btn btn-primary"
                onClick={handleGenerateFixSuggestions}
                disabled={isFixLoading || !specV1.trim() || !specV2.trim()}
              >
                {isFixLoading ? 'Analyzing...' : 'Generate Compatibility Suggestions →'}
              </button>
            </div>
          </div>

          {fixError && <div className="alert error">{fixError}</div>}

          {!diffResult ? (
            <div className="empty-box">
              <span>No comparison results yet. Provide V1 &amp; V2 specifications and click Compare.</span>
              <button type="button" className="btn btn-primary" onClick={() => setActiveNav('compare')}>
                Go to Compare APIs
              </button>
            </div>
          ) : (
            <>
              <div className={`alert ${diffResult.is_compatible ? 'success' : 'error'}`}>
                <div>
                  <strong>{diffResult.is_compatible ? 'COMPATIBLE: ' : 'BREAKING CHANGES DETECTED: '}</strong>
                  {diffResult.summary_message}
                </div>
                {(diffResult.v1_title || diffResult.v2_title) && (
                  <span className="badge">
                    {diffResult.v1_title || 'V1'} ({diffResult.v1_version || '?'}) &rarr;{' '}
                    {diffResult.v2_title || 'V2'} ({diffResult.v2_version || '?'})
                  </span>
                )}
              </div>

              <div className="metrics-strip">
                <div className="metric-box">
                  <span className="metric-label">Total Changes</span>
                  <span className="metric-value amber">{diffResult.total_changes}</span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Breaking</span>
                  <span className="metric-value danger">{diffResult.breaking_count}</span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Non-Breaking</span>
                  <span className="metric-value success">{diffResult.non_breaking_count}</span>
                </div>
              </div>

              <div className="filter-pills">
                <button
                  type="button"
                  className={`filter-pill ${changeFilter === 'all' ? 'active' : ''}`}
                  onClick={() => setChangeFilter('all')}
                >
                  All ({diffResult.total_changes})
                </button>
                <button
                  type="button"
                  className={`filter-pill ${changeFilter === 'breaking' ? 'active' : ''}`}
                  onClick={() => setChangeFilter('breaking')}
                >
                  Breaking Only ({diffResult.breaking_count})
                </button>
                <button
                  type="button"
                  className={`filter-pill ${changeFilter === 'non_breaking' ? 'active' : ''}`}
                  onClick={() => setChangeFilter('non_breaking')}
                >
                  Non-Breaking ({diffResult.non_breaking_count})
                </button>
              </div>

              <div className="change-list">
                {filteredChanges.map((change) => {
                  const isBreaking = change.category === 'BREAKING'
                  return (
                    <div
                      key={change.id}
                      className={`change-row ${isBreaking ? 'breaking' : 'compatible'}`}
                    >
                      <div className="change-row-top">
                        <div className="change-tags">
                          <span className={`badge ${isBreaking ? 'breaking' : 'compatible'}`}>
                            {change.category}
                          </span>
                          <span className="badge">{change.change_type}</span>
                          {change.method && <span className="badge amber">{change.method}</span>}
                          <span className="endpoint-code">{change.path || change.location}</span>
                        </div>
                        <span className="editor-meta">
                          {change.id} • {change.location}
                        </span>
                      </div>

                      <div style={{ fontSize: '13px', color: 'var(--text-primary)' }}>
                        {change.description}
                      </div>

                      {isBreaking && change.breaking_reason && (
                        <div className="reason-box">
                          <strong>Why it breaks compatibility: </strong>
                          {change.breaking_reason}
                        </div>
                      )}

                      {(change.v1_value !== null && change.v1_value !== undefined) ||
                      (change.v2_value !== null && change.v2_value !== undefined) ? (
                        <div className="def-diff-grid">
                          <div className="def-box">
                            <span className="def-label">Old Definition (V1)</span>
                            <pre className="def-pre">{formatDef(change.v1_value)}</pre>
                          </div>
                          <div className="def-box">
                            <span className="def-label">New Definition (V2)</span>
                            <pre className="def-pre">{formatDef(change.v2_value)}</pre>
                          </div>
                        </div>
                      ) : null}
                    </div>
                  )
                })}
              </div>
            </>
          )}
        </section>
      )}

      {/* SECTION 4: FIX SUGGESTIONS */}
      {activeNav === 'fixes' && (
        <section className="panel">
          <div className="panel-header">
            <div>
              <h1 className="panel-title">Compatibility &amp; Fix Suggestions</h1>
              <p className="panel-desc">
                Concrete transformation rules generated by the compatibility reasoning engine for breaking contract differences.
              </p>
            </div>
            <div className="btn-row">
              <button
                type="button"
                className="btn"
                onClick={handleGenerateFixSuggestions}
                disabled={isFixLoading || !specV1.trim() || !specV2.trim()}
              >
                {isFixLoading ? 'Re-analyzing...' : 'Refresh Fix Suggestions'}
              </button>
              <button
                type="button"
                id="compile-wasm-from-fixes-btn"
                className="btn btn-primary"
                onClick={() => handleCompileWasmAdapter()}
                disabled={isAdapterLoading || !specV1.trim() || !specV2.trim()}
              >
                {isAdapterLoading ? 'Compiling WASM...' : 'Generate & Compile WASM Adapter →'}
              </button>
            </div>
          </div>

          {fixError && <div className="alert error">{fixError}</div>}
          {adapterError && <div className="alert error">{adapterError}</div>}

          {!fixResult ? (
            <div className="empty-box">
              <span>No compatibility suggestions generated yet.</span>
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleGenerateFixSuggestions}
                disabled={isFixLoading || !specV1.trim() || !specV2.trim()}
              >
                {isFixLoading ? 'Analyzing...' : 'Generate Compatibility Suggestions'}
              </button>
            </div>
          ) : (
            <>
              <div className="metrics-strip">
                <div className="metric-box">
                  <span className="metric-label">Analysis Engine</span>
                  <span className="metric-value amber" style={{ fontSize: '13px' }}>
                    {formatEngineLabel(fixResult.ai_provider)}
                  </span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Auto Fixed</span>
                  <span className="metric-value success">{fixCounts.autoFixed}</span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Suggestion Available</span>
                  <span className="metric-value amber">{fixCounts.suggestionsAvailable}</span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Manual Input Required</span>
                  <span className="metric-value danger">{fixCounts.manualRequired}</span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Compatible</span>
                  <span className="metric-value success">{fixCounts.compatible}</span>
                </div>
              </div>

              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Change &amp; Location</th>
                      <th>Old Field(s)</th>
                      <th>New Field(s)</th>
                      <th>Suggested Action &amp; Rule</th>
                      <th>Resolution Status &amp; Context</th>
                    </tr>
                  </thead>
                  <tbody>
                    {fixResult.items.map((item) => {
                      const rules = item.suggested_transformations || []
                      const oldFieldText =
                        rules.length > 0
                          ? rules
                              .map((r) =>
                                r.from_fields ? r.from_fields.join(', ') : r.from_field || '—',
                              )
                              .join(' | ')
                          : '—'
                      const newFieldText =
                        rules.length > 0
                          ? rules
                              .map((r) => (r.to_fields ? r.to_fields.join(', ') : r.to_field || '—'))
                              .join(' | ')
                          : '—'
                      const ruleLogicText =
                        rules.length > 0 ? rules.map((r) => formatTransformationLogic(r)).join('; ') : null

                      const tier = classifyFixTier(item)
                      const tierBadgeClass =
                        tier === 'AUTO_FIXED'
                          ? 'validated'
                          : tier === 'SUGGESTION_AVAILABLE'
                          ? 'amber'
                          : tier === 'MANUAL_REQUIRED'
                          ? 'fail'
                          : 'compatible'
                      const tierLabel =
                        tier === 'AUTO_FIXED'
                          ? 'AUTO FIXED'
                          : tier === 'SUGGESTION_AVAILABLE'
                          ? 'SUGGESTION AVAILABLE'
                          : tier === 'MANUAL_REQUIRED'
                          ? 'MANUAL INPUT REQUIRED'
                          : 'COMPATIBLE'

                      const statusLower = item.compatibility_status.toLowerCase()
                      return (
                        <tr key={item.change_id}>
                          <td>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                              <span className={`badge ${statusLower}`}>{item.compatibility_status}</span>
                              <span className="endpoint-code">
                                {item.method ? `${item.method} ` : ''}
                                {item.path || item.location}
                              </span>
                              <span className="editor-meta">{item.change_type}</span>
                            </div>
                          </td>
                          <td style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>
                            {oldFieldText}
                          </td>
                          <td style={{ fontFamily: 'var(--font-mono)', color: 'var(--accent-amber-bright)' }}>
                            {newFieldText}
                          </td>
                          <td>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                              {ruleLogicText && (
                                <span style={{ fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--text-primary)' }}>
                                  {ruleLogicText}
                                </span>
                              )}
                              <span style={{ fontSize: '12.5px', color: ruleLogicText ? 'var(--text-secondary)' : 'var(--text-primary)' }}>
                                {item.suggested_fix || item.compatibility_reason}
                              </span>
                            </div>
                          </td>
                          <td>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                              <span className={`badge ${tierBadgeClass}`}>{tierLabel}</span>
                              <span style={{ fontSize: '12px' }}>
                                {item.gemini_explanation || item.compatibility_reason}
                              </span>
                              {item.missing_information && (
                                <span style={{ fontSize: '11.5px', color: 'var(--status-danger-text)' }}>
                                  Input needed: {item.missing_information}
                                </span>
                              )}
                              {item.suspected_rename && (
                                <span style={{ fontSize: '11.5px', color: 'var(--accent-amber-bright)' }}>
                                  Rename match: {item.suspected_rename}
                                </span>
                              )}
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      )}

      {/* SECTION 5: WASM ADAPTER */}
      {activeNav === 'adapter' && (
        <section className="panel">
          <div className="panel-header">
            <div>
              <h1 className="panel-title">Rust Source &amp; WebAssembly Adapter</h1>
              <p className="panel-desc">
                Generates deterministic Rust code (<code>serde_json</code> + WASI stdio) from compatibility rules and compiles it to <code>wasm32-wasip1</code>.
              </p>
            </div>
            <div className="btn-row">
              <select
                aria-label="Adapter Direction"
                className="select-input"
                style={{ width: 'auto' }}
                value={adapterDirection}
                onChange={(e) => setAdapterDirection(e.target.value)}
              >
                <option value="auto">Direction: Auto</option>
                <option value="request">Request (V1 &rarr; V2)</option>
                <option value="response">Response (V2 &rarr; V1)</option>
              </select>
              <button
                type="button"
                id="compile-wasm-btn"
                className="btn btn-primary"
                onClick={() => handleCompileWasmAdapter()}
                disabled={isAdapterLoading || !specV1.trim() || !specV2.trim()}
              >
                {isAdapterLoading ? 'Compiling Rust → WASM...' : 'Generate & Compile WASM'}
              </button>
              {compileResult?.success && (
                <>
                  <a
                    href={`http://127.0.0.1:8000/api/adapter/${adapterSpec?.adapter_id || 'adapter_user_service'}/wasm`}
                    download
                    className="btn"
                  >
                    Download .wasm
                  </a>
                  <button
                    type="button"
                    className="btn btn-success"
                    onClick={() => setActiveNav('execute')}
                  >
                    Execute &amp; Verify &rarr;
                  </button>
                </>
              )}
            </div>
          </div>

          {adapterError && <div className="alert error">{adapterError}</div>}

          {!adapterSpec && !compileResult ? (
            <div className="empty-box">
              <span>No adapter generated yet. Click Generate &amp; Compile WASM to build the <code>.wasm</code> binary.</span>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => handleCompileWasmAdapter()}
                disabled={isAdapterLoading || !specV1.trim() || !specV2.trim()}
              >
                {isAdapterLoading ? 'Compiling...' : 'Generate & Compile WASM'}
              </button>
            </div>
          ) : (
            <>
              <div className="metrics-strip">
                <div className="metric-box">
                  <span className="metric-label">Status</span>
                  <span
                    className={`metric-value ${
                      compileResult?.success ? 'success' : compileResult ? 'danger' : 'amber'
                    }`}
                  >
                    {compileResult?.success ? 'COMPILED' : compileResult ? 'FAILED' : 'PENDING'}
                  </span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Adapter ID</span>
                  <span className="metric-value" style={{ fontSize: '13px' }}>
                    {adapterSpec?.adapter_id || '—'}
                  </span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Target</span>
                  <span className="metric-value amber" style={{ fontSize: '13px' }}>
                    {compileResult?.target || 'wasm32-wasip1'}
                  </span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Binary Size</span>
                  <span className="metric-value">
                    {compileResult?.wasm_size_bytes
                      ? `${(compileResult.wasm_size_bytes / 1024).toFixed(1)} KB`
                      : '—'}
                  </span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Build Duration</span>
                  <span className="metric-value">
                    {compileResult?.build_duration_ms ? `${compileResult.build_duration_ms} ms` : '—'}
                  </span>
                </div>
                <div className="metric-box">
                  <span className="metric-label">Rules Compiled</span>
                  <span className="metric-value amber">{adapterSpec?.rules?.length || 0}</span>
                </div>
              </div>

              {adapterSpec?.rules?.length > 0 && (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Rule</th>
                        <th>Action</th>
                        <th>Direction</th>
                        <th>Mapping</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {adapterSpec.rules.map((r) => (
                        <tr key={r.rule_id}>
                          <td style={{ fontFamily: 'var(--font-mono)' }}>{r.rule_id}</td>
                          <td>
                            <span className="badge amber">{r.action}</span>
                          </td>
                          <td style={{ fontFamily: 'var(--font-mono)' }}>{r.direction}</td>
                          <td style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>
                            {formatTransformationLogic(r)}
                          </td>
                          <td>
                            <span className="badge validated">{r.validation_status}</span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {rustSource && (
                <div className="editor-pane">
                  <div className="editor-header">
                    <span className="editor-title">Synthesized Rust Source (<code>src/main.rs</code>)</span>
                    <button type="button" className="btn btn-sm" onClick={copyRustSource}>
                      {copiedRust ? 'Copied' : 'Copy Source'}
                    </button>
                  </div>
                  <pre className="code-block" style={{ border: 'none', borderRadius: 0 }}>
                    <code>{rustSource}</code>
                  </pre>
                </div>
              )}

              {compileResult?.cargo_logs && (
                <details className="sub-surface">
                  <summary style={{ cursor: 'pointer', fontSize: '12.5px', fontWeight: 600 }}>
                    Cargo Build Logs
                  </summary>
                  <pre className="code-block">{compileResult.cargo_logs}</pre>
                </details>
              )}
            </>
          )}
        </section>
      )}

      {/* SECTION 6: EXECUTION & VERIFICATION */}
      {activeNav === 'execute' && (
        <section className="panel">
          <div className="panel-header">
            <div>
              <h1 className="panel-title">WASM Execution &amp; Contract Verification</h1>
              <p className="panel-desc">
                Runs the compiled <code>.wasm</code> module via Wasmtime on a sample JSON payload and validates output against the target API contract.
              </p>
            </div>
            <div className="btn-row">
              <button
                type="button"
                className="btn"
                onClick={handleExecuteOnly}
                disabled={isExecuting || isVerifying || !compileResult?.success}
              >
                {isExecuting ? 'Executing...' : 'Execute WASM Only'}
              </button>
              <button
                type="button"
                id="execute-verify-btn"
                className="btn btn-primary"
                onClick={handleExecuteAndVerify}
                disabled={isVerifying || isExecuting || !compileResult?.success}
              >
                {isVerifying ? 'Executing & Verifying...' : 'Execute & Verify Contract'}
              </button>
            </div>
          </div>

          {!compileResult?.success && (
            <div className="alert warn">
              <span>No compiled WASM module is ready yet. Compile the adapter first so Wasmtime can execute it.</span>
              <button
                type="button"
                className="btn btn-sm btn-primary"
                onClick={() => setActiveNav('adapter')}
              >
                Go to WASM Adapter
              </button>
            </div>
          )}

          {execError && <div className="alert error">{execError}</div>}

          <div className="grid-3">
            <div className="field-group">
              <label className="field-label" htmlFor="verify-path-input">
                Target Endpoint Path
              </label>
              <input
                id="verify-path-input"
                type="text"
                className="text-input mono"
                value={verifyPath}
                onChange={(e) => setVerifyPath(e.target.value)}
                placeholder="/users"
              />
            </div>
            <div className="field-group">
              <label className="field-label" htmlFor="verify-method-select">
                HTTP Method
              </label>
              <select
                id="verify-method-select"
                className="select-input"
                value={verifyMethod}
                onChange={(e) => setVerifyMethod(e.target.value)}
              >
                <option value="POST">POST</option>
                <option value="PUT">PUT</option>
                <option value="PATCH">PATCH</option>
                <option value="GET">GET</option>
              </select>
            </div>
            <div className="field-group">
              <span className="field-label">Active Compiled Adapter</span>
              <div className="text-input mono" style={{ color: 'var(--accent-amber-bright)' }}>
                {adapterSpec?.adapter_id || 'None compiled'} ({activeDirResolved || 'auto'})
              </div>
            </div>
          </div>

          {/* Input Payload + Optional Expected Fixture */}
          <div className="grid-2">
            <div className="editor-pane">
              <div className="editor-header">
                <span className="editor-title">Original Sample Input JSON</span>
                <span className="editor-meta">Passed to WASI stdin</span>
              </div>
              <textarea
                aria-label="WASM Input JSON Payload"
                className="code-textarea compact"
                style={{ minHeight: '210px' }}
                value={wasmInputPayload}
                onChange={(e) => setWasmInputPayload(e.target.value)}
                placeholder='{"full_name": "Alan Turing", "email": "alan@example.com", "age": 41}'
              />
            </div>

            <div className="editor-pane">
              <div className="editor-header">
                <span className="editor-title">Transformed Output JSON (Actual WASM Output)</span>
                <span className="editor-meta">
                  {execResult ? `Wasmtime: ${Number(execResult.latencyMs).toFixed(2)} ms` : 'Awaiting execution'}
                </span>
              </div>
              <pre className="code-block" style={{ border: 'none', minHeight: '210px', borderRadius: 0 }}>
                {execResult?.output
                  ? JSON.stringify(execResult.output, null, 2)
                  : '// Click "Execute & Verify Contract" to transform payload in Wasmtime'}
              </pre>
            </div>
          </div>

          <details className="sub-surface">
            <summary style={{ cursor: 'pointer', fontSize: '12.5px', fontWeight: 600 }}>
              Optional: Expected Target Output JSON Fixture (leave empty to verify automatically against Target OpenAPI Schema)
            </summary>
            <textarea
              aria-label="Expected Target Output JSON"
              className="code-textarea compact"
              value={expectedOutputText}
              onChange={(e) => setExpectedOutputText(e.target.value)}
              placeholder='Optional exact JSON expectation (e.g. {"first_name": "Alan", "last_name": "Turing", "email": "alan@example.com", "age": 41})'
            />
          </details>

          {(execResult || verifyResult) && (
            <div className="sub-surface">
              {verifyResult ? (
                <div className={`verdict-box ${verifyResult.passed ? 'pass' : 'fail'}`}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
                    <span className={`verdict-stamp ${verifyResult.passed ? 'pass' : 'fail'}`}>
                      {verifyResult.passed ? 'PASS' : 'FAIL'}
                    </span>
                    <span style={{ fontSize: '13.5px', fontWeight: 600 }}>
                      {verifyResult.passed
                        ? 'Verification Status: PASS — Transformed WASM output conforms to the target API contract.'
                        : 'Verification Status: FAIL — Transformed WASM output failed target API contract checks.'}
                    </span>
                  </div>
                  <div className="btn-row">
                    <span className="badge">{verifyResult.adapter_id}</span>
                    <span className="badge amber">
                      Wasmtime: {Number(verifyResult.execution_time_ms).toFixed(2)} ms
                    </span>
                  </div>
                </div>
              ) : (
                <div className="verdict-box">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
                    <span className="badge amber">EXECUTED</span>
                    <span style={{ fontSize: '13.5px', fontWeight: 600 }}>
                      Wasmtime transformation succeeded (click &quot;Execute &amp; Verify Contract&quot; for PASS/FAIL schema check).
                    </span>
                  </div>
                  <span className="badge amber">
                    Wasmtime: {Number(execResult.latencyMs).toFixed(2)} ms
                  </span>
                </div>
              )}

              {verifyResult?.verification_notes && (
                <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)' }}>
                  {verifyResult.verification_notes}
                </div>
              )}

              {verifyResult?.differences && verifyResult.differences.length > 0 && (
                <div className="alert error" style={{ flexDirection: 'column', gap: '6px' }}>
                  <strong>Contract Mismatches:</strong>
                  <ul style={{ paddingLeft: '18px' }}>
                    {verifyResult.differences.map((msg, idx) => (
                      <li key={idx}>{msg}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="field-group">
                <span className="field-label">
                  Applied WASM Adapter Rules ({adapterSpec?.rules?.length || 0})
                </span>
                {adapterSpec?.rules?.length > 0 ? (
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Rule</th>
                          <th>Direction</th>
                          <th>Transformation</th>
                        </tr>
                      </thead>
                      <tbody>
                        {adapterSpec.rules.map((r) => (
                          <tr key={r.rule_id}>
                            <td style={{ fontFamily: 'var(--font-mono)' }}>{r.rule_id}</td>
                            <td style={{ fontFamily: 'var(--font-mono)' }}>{r.direction}</td>
                            <td style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>
                              {formatTransformationLogic(r)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <span className="editor-meta">No transformation rules recorded on active adapter.</span>
                )}
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  )
}

export default App
