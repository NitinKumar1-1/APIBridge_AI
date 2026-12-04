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

  // Stage 5 & Final E2E Demo: Live API Discovery, Comparison, & Contract Verification state
  const [v1Url, setV1Url] = useState('http://127.0.0.1:8001')
  const [v2Url, setV2Url] = useState('http://127.0.0.1:8002')
  const [v1ConnStatus, setV1ConnStatus] = useState('idle') // 'idle' | 'connecting' | 'connected' | 'error'
  const [v2ConnStatus, setV2ConnStatus] = useState('idle')
  const [v1Meta, setV1Meta] = useState(null)
  const [v2Meta, setV2Meta] = useState(null)
  const [v1ConnError, setV1ConnError] = useState(null)
  const [v2ConnError, setV2ConnError] = useState(null)
  const [isDiscovering, setIsDiscovering] = useState(false)
  const [isLiveComparing, setIsLiveComparing] = useState(false)
  const [liveCompareError, setLiveCompareError] = useState(null)
  const [adapterDirection, setAdapterDirection] = useState('auto') // 'auto' | 'response' | 'request'
  const [v1SampleEndpoint, setV1SampleEndpoint] = useState('/api/v1/orders/101')
  const [v2SampleEndpoint, setV2SampleEndpoint] = useState('/api/v2/orders/101')
  const [verifyResult, setVerifyResult] = useState(null)
  const [isVerifying, setIsVerifying] = useState(false)
  const [verifyError, setVerifyError] = useState(null)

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
      const inferredTargetPath =
        v2Meta?.paths?.find((p) => (v2Meta?.methods?.[p] || []).includes('POST')) || '/users'
      let res
      const body = JSON.stringify({
        spec_v1: specV1,
        spec_v2: specV2,
        sample_request: parsedSample,
        target_path: inferredTargetPath,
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

  // Stage 5 / Step 2: Connect & Discover V1 and V2 APIs via Backend Discovery Service
  const handleDiscoverApis = async () => {
    if (!v1Url.trim() || !v2Url.trim()) {
      setLiveCompareError('Please enter both Legacy V1 and Modern V2 base URLs.')
      return
    }

    setIsDiscovering(true)
    setLiveCompareError(null)
    setV1ConnError(null)
    setV2ConnError(null)
    setV1ConnStatus('connecting')
    setV2ConnStatus('connecting')

    const [v1Res, v2Res] = await Promise.allSettled([
      apiPost('/discover', { base_url: v1Url.trim() }),
      apiPost('/discover', { base_url: v2Url.trim() }),
    ])

    if (v1Res.status === 'fulfilled') {
      setV1ConnStatus('connected')
      setV1Meta(v1Res.value.metadata)
      setSpecV1(JSON.stringify(v1Res.value.spec, null, 2))
      const firstV1ItemPath = v1Res.value.metadata?.paths?.find((p) => p.includes('{'))
      if (firstV1ItemPath) {
        setV1SampleEndpoint(firstV1ItemPath.replace(/\{[^}]+\}/g, '101'))
      }
    } else {
      setV1ConnStatus('error')
      setV1Meta(null)
      setV1ConnError(v1Res.reason?.message || 'Unable to discover V1 OpenAPI specification.')
    }

    if (v2Res.status === 'fulfilled') {
      setV2ConnStatus('connected')
      setV2Meta(v2Res.value.metadata)
      setSpecV2(JSON.stringify(v2Res.value.spec, null, 2))
      const firstV2ItemPath = v2Res.value.metadata?.paths?.find((p) => p.includes('{'))
      if (firstV2ItemPath) {
        setV2SampleEndpoint(firstV2ItemPath.replace(/\{[^}]+\}/g, '101'))
      }
    } else {
      setV2ConnStatus('error')
      setV2Meta(null)
      setV2ConnError(v2Res.reason?.message || 'Unable to discover V2 OpenAPI specification.')
    }

    if (v1Res.status === 'fulfilled' && v2Res.status === 'fulfilled') {
      // Populate a clean starter sample payload if the discovered service uses Orders fields
      const v1Schemas = JSON.stringify(v1Res.value.spec?.components?.schemas || {})
      if (v1Schemas.includes('customer_name') && v1Schemas.includes('total')) {
        setSamplePayloadText(
          JSON.stringify(
            {
              customer_name: 'Kiran Rao',
              total: 1850,
              status: 'processing',
            },
            null,
            2
          )
        )
      }
    }

    setIsDiscovering(false)
  }

  // Stage 5 / Step 2: Compare Two Live APIs via POST /api/diff/live
  const handleCompareLiveApis = async () => {
    if (!v1Url.trim() || !v2Url.trim()) {
      setLiveCompareError('Please enter both Legacy V1 and Modern V2 base URLs.')
      return
    }

    setIsLiveComparing(true)
    setLiveCompareError(null)
    setDiffError(null)
    setV1ConnError(null)
    setV2ConnError(null)

    try {
      const liveData = await apiPost('/diff/live', {
        v1_base_url: v1Url.trim(),
        v2_base_url: v2Url.trim(),
      })

      setV1Meta(liveData.v1_metadata)
      setV2Meta(liveData.v2_metadata)
      setV1ConnStatus('connected')
      setV2ConnStatus('connected')
      setDiffResult(liveData.diff)
      setActiveStudioTab('diff')

      // Ensure specV1 & specV2 editors hold the discovered specs for Step 3 & Step 4
      if (!specV1.trim() || !specV2.trim()) {
        const [d1, d2] = await Promise.all([
          apiPost('/discover', { base_url: v1Url.trim() }),
          apiPost('/discover', { base_url: v2Url.trim() }),
        ])
        setSpecV1(JSON.stringify(d1.spec, null, 2))
        setSpecV2(JSON.stringify(d2.spec, null, 2))
      }
    } catch (err) {
      console.error('Live comparison error:', err)
      setLiveCompareError(err.message || 'Live API comparison failed.')
    } finally {
      setIsLiveComparing(false)
    }
  }

  // Step 5: Execute compiled WASM adapter against real V2 payload & verify V1 contract parity
  const handleVerifyAdapterContract = async (overrideAdapterId = null, overrideV2Payload = null) => {
    const targetAdapterId = overrideAdapterId || adapterSpec?.adapter_id
    if (!targetAdapterId) {
      setVerifyError('Please generate and compile a WebAssembly adapter first.')
      return
    }

    setIsVerifying(true)
    setVerifyError(null)

    try {
      const requestBody = {
        adapter_id: targetAdapterId,
      }

      if (v1ConnStatus === 'connected' && v2ConnStatus === 'connected') {
        requestBody.v1_base_url = v1Url.trim()
        requestBody.v1_endpoint_path = v1SampleEndpoint.trim() || '/api/v1/orders/101'
        requestBody.v2_base_url = v2Url.trim()
        requestBody.v2_endpoint_path = v2SampleEndpoint.trim() || '/api/v2/orders/101'
      } else if (overrideV2Payload) {
        requestBody.v2_payload = overrideV2Payload
      } else {
        throw new Error('Connect live V1 & V2 services first so actual V2 and V1 payloads can be fetched for verification.')
      }

      const data = await apiPost('/adapter/verify', requestBody)
      setVerifyResult(data)
      if (data.v2_input) {
        setWasmInputPayload(JSON.stringify(data.v2_input, null, 2))
      }
      if (data.wasm_output) {
        setWasmOutputPayload(data.wasm_output)
        setWasmExecTime(data.execution_time_ms)
      }
    } catch (err) {
      console.error('Adapter verification error:', err)
      setVerifyError(err.message || 'Failed to verify WebAssembly adapter against V1 contract.')
    } finally {
      setIsVerifying(false)
    }
  }

  // Milestone 4 + Step 4: Generate Adapter Spec, Rust Source, Compile to WebAssembly, and Run
  const handleGenerateAndCompileAdapter = async (overrideDirection = null) => {
    if (!specV1.trim() || !specV2.trim()) {
      setAdapterError('Please provide both Specification v1 and Specification v2 (discover live APIs or paste specs).')
      return
    }

    setIsAdapterLoading(true)
    setAdapterError(null)
    setVerifyResult(null)
    setVerifyError(null)

    try {
      let currentAnalysis = fixResult
      let parsedSample = null
      try {
        if (samplePayloadText.trim()) parsedSample = JSON.parse(samplePayloadText)
      } catch {
        // ignore invalid optional sample
      }

      // Ensure compatibility rules exist first if user jumped straight to Fix generation
      if (!currentAnalysis) {
        const inferredTargetPath = v2Meta?.paths?.find((p) => (v2Meta?.methods?.[p] || []).includes('POST')) || '/users'
        currentAnalysis = await apiPost('/analyze-fixes', {
          spec_v1: specV1,
          spec_v2: specV2,
          sample_request: parsedSample,
          target_path: inferredTargetPath,
          target_method: 'POST',
        })
        setFixResult(currentAnalysis)
      }

      const chosenDirPref = typeof overrideDirection === 'string' ? overrideDirection : adapterDirection
      const hasResponseRules = currentAnalysis?.items?.some(
        (itm) => itm.is_response && itm.suggested_transformations?.length > 0
      )
      const effectiveDirection =
        chosenDirPref === 'response' || chosenDirPref === 'request'
          ? chosenDirPref
          : hasResponseRules
          ? 'response'
          : null

      const adapterId =
        effectiveDirection === 'response'
          ? 'adapter_compat_response'
          : effectiveDirection === 'request'
          ? 'adapter_compat_request'
          : 'adapter_user_service'

      // 1. Build Adapter Spec from validated compatibility rules
      const builtSpec = await apiPost('/adapter/spec', {
        analysis: currentAnalysis,
        spec_v1: specV1,
        spec_v2: specV2,
        sample_request: parsedSample,
        adapter_id: adapterId,
        source_api: effectiveDirection === 'response' ? (v2Meta?.version || '2.0.0') : (v1Meta?.version || '1.0.0'),
        target_api: effectiveDirection === 'response' ? (v1Meta?.version || '1.0.0') : (v2Meta?.version || '2.0.0'),
        target_path: effectiveDirection === 'response' ? v1SampleEndpoint : v2SampleEndpoint,
        target_method: effectiveDirection === 'response' ? 'GET' : 'POST',
        direction: effectiveDirection,
      })
      setAdapterSpec(builtSpec)

      // 2. Synthesize Rust Source
      const genData = await apiPost('/adapter/generate', { adapter_spec: builtSpec })
      setRustSource(genData.rust_source)

      // 3. Compile to real WebAssembly (wasm32-wasip1)
      const compData = await apiPost('/adapter/compile', {
        adapter_spec: builtSpec,
        target: 'wasm32-wasip1',
        release: false,
      })
      setCompileResult(compData)
      setActiveStudioTab('adapter')

      if (!compData.success) {
        throw new Error(compData.error_message || 'WebAssembly compilation failed.')
      }

      // 4. Execute & Verify in Wasmtime immediately when live APIs are connected in response mode
      if (effectiveDirection === 'response' && v1ConnStatus === 'connected' && v2ConnStatus === 'connected') {
        await handleVerifyAdapterContract(builtSpec.adapter_id)
      }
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

      {/* Guided End-to-End Workflow Progress Strip */}
      <section className="workflow-stepper-card">
        <div className="workflow-stepper-title">End-to-End Compatibility Pipeline</div>
        <div className="workflow-steps-row">
          <div className={`workflow-step-pill ${v1ConnStatus === 'connected' && v2ConnStatus === 'connected' ? 'done' : isDiscovering ? 'active' : ''}`}>
            <span>{v1ConnStatus === 'connected' && v2ConnStatus === 'connected' ? '✓' : '1.'}</span>
            <span>Connect V1 &amp; V2</span>
          </div>
          <div className={`workflow-step-pill ${v1Meta && v2Meta ? 'done' : isDiscovering ? 'active' : ''}`}>
            <span>{v1Meta && v2Meta ? '✓' : '2.'}</span>
            <span>Discover Specs</span>
          </div>
          <div className={`workflow-step-pill ${diffResult ? 'done' : isLiveComparing || isDiffLoading ? 'active' : ''}`}>
            <span>{diffResult ? '✓' : '3.'}</span>
            <span>Compare APIs</span>
          </div>
          <div className={`workflow-step-pill ${diffResult ? 'done' : ''}`}>
            <span>{diffResult ? '✓' : '4.'}</span>
            <span>Breaking Changes</span>
          </div>
          <div className={`workflow-step-pill ${fixResult ? 'done' : isFixLoading ? 'active' : ''}`}>
            <span>{fixResult ? '✓' : '5.'}</span>
            <span>AI Compat Rules</span>
          </div>
          <div className={`workflow-step-pill ${compileResult?.success ? 'done' : isAdapterLoading ? 'active' : ''}`}>
            <span>{compileResult?.success ? '✓' : '6.'}</span>
            <span>Compile WASM</span>
          </div>
          <div className={`workflow-step-pill ${wasmOutputPayload ? 'done' : isWasmExecuting ? 'active' : ''}`}>
            <span>{wasmOutputPayload ? '✓' : '7.'}</span>
            <span>Execute WASM</span>
          </div>
          <div className={`workflow-step-pill ${verifyResult?.passed ? 'done' : isVerifying ? 'active' : ''}`}>
            <span>{verifyResult?.passed ? '✓' : '8.'}</span>
            <span>Verify V1 Contract</span>
          </div>
        </div>
      </section>

      {/* Stage 5 & E2E Demo: Live API Discovery & Comparison */}
      <section className="live-discovery-card" id="live-discovery-card">
        <div className="studio-header">
          <div className="studio-title-wrap">
            <span className="studio-badge" style={{ background: 'rgba(56, 189, 248, 0.15)', color: '#7dd3fc', borderColor: 'rgba(56, 189, 248, 0.35)' }}>
              Live APIs • OpenAPI Discovery
            </span>
            <h2 className="studio-title">Live Service Connection &amp; API Discovery</h2>
            <p className="studio-subtitle">
              Connect directly through the APIBridge backend to running Legacy V1 and Modern V2 services, inspect discovered OpenAPI contracts, and compare versions.
            </p>
          </div>
          <div className="studio-actions">
            <button
              id="discover-apis-btn"
              type="button"
              className="btn-secondary"
              onClick={handleDiscoverApis}
              disabled={isDiscovering || isLiveComparing}
            >
              {isDiscovering ? 'Discovering Specs...' : '🔌 Connect / Discover APIs'}
            </button>
            <button
              id="compare-live-apis-btn"
              type="button"
              className="btn-primary"
              onClick={handleCompareLiveApis}
              disabled={isLiveComparing || isDiscovering}
            >
              {isLiveComparing ? 'Comparing Live APIs...' : '⚡ Compare Live APIs'}
            </button>
          </div>
        </div>

        {liveCompareError && (
          <div className="diff-error-banner">
            <span style={{ fontSize: '18px' }}>⚠️</span>
            <div>
              <div className="error-title">Live Discovery / Comparison Error</div>
              <div>{liveCompareError}</div>
            </div>
          </div>
        )}

        <div className="discovery-inputs-grid">
          {/* V1 Service Box */}
          <div className={`discovery-service-box ${v1ConnStatus}`}>
            <div className="discovery-service-header">
              <span className="editor-title">
                <span className="spec-tag spec-tag-v1">LEGACY V1</span>
                Baseline Service URL
              </span>
              <span className={`discovery-status-pill ${v1ConnStatus}`}>
                {v1ConnStatus === 'connected' && '● Connected'}
                {v1ConnStatus === 'connecting' && '◌ Discovering'}
                {v1ConnStatus === 'error' && '✕ Unreachable'}
                {v1ConnStatus === 'idle' && '○ Not Connected'}
              </span>
            </div>
            <input
              id="v1-url-input"
              type="text"
              className="url-input"
              value={v1Url}
              onChange={(e) => setV1Url(e.target.value)}
              placeholder="http://127.0.0.1:8001"
            />
            {v1ConnError && (
              <div style={{ fontSize: '12px', color: '#fda4af' }}>⚠️ {v1ConnError}</div>
            )}
            {v1Meta && (
              <div className="discovered-meta-box">
                <div>
                  <strong style={{ color: '#f8fafc' }}>{v1Meta.title || 'Unnamed API'}</strong>{' '}
                  <span>(v{v1Meta.version || '?'} • OpenAPI {v1Meta.openapi_version})</span>
                </div>
                <div>Operations: <strong>{v1Meta.operations_count}</strong></div>
                <div className="discovered-paths-row">
                  {v1Meta.paths.map((p) => (
                    <span key={p} className="discovered-path-chip">
                      {(v1Meta.methods?.[p] || []).join('/')} {p}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* V2 Service Box */}
          <div className={`discovery-service-box ${v2ConnStatus}`}>
            <div className="discovery-service-header">
              <span className="editor-title">
                <span className="spec-tag spec-tag-v2">MODERN V2</span>
                Target Service URL
              </span>
              <span className={`discovery-status-pill ${v2ConnStatus}`}>
                {v2ConnStatus === 'connected' && '● Connected'}
                {v2ConnStatus === 'connecting' && '◌ Discovering'}
                {v2ConnStatus === 'error' && '✕ Unreachable'}
                {v2ConnStatus === 'idle' && '○ Not Connected'}
              </span>
            </div>
            <input
              id="v2-url-input"
              type="text"
              className="url-input"
              value={v2Url}
              onChange={(e) => setV2Url(e.target.value)}
              placeholder="http://127.0.0.1:8002"
            />
            {v2ConnError && (
              <div style={{ fontSize: '12px', color: '#fda4af' }}>⚠️ {v2ConnError}</div>
            )}
            {v2Meta && (
              <div className="discovered-meta-box">
                <div>
                  <strong style={{ color: '#f8fafc' }}>{v2Meta.title || 'Unnamed API'}</strong>{' '}
                  <span>(v{v2Meta.version || '?'} • OpenAPI {v2Meta.openapi_version})</span>
                </div>
                <div>Operations: <strong>{v2Meta.operations_count}</strong></div>
                <div className="discovered-paths-row">
                  {v2Meta.paths.map((p) => (
                    <span key={p} className="discovered-path-chip">
                      {(v2Meta.methods?.[p] || []).join('/')} {p}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {diffResult && v1Meta && v2Meta && (
          <div className="live-comparison-banner">
            <div>
              <div style={{ fontSize: '14px', fontWeight: 700, color: '#f8fafc' }}>
                {v1Meta.title} (v{v1Meta.version}) &rarr; {v2Meta.title} (v{v2Meta.version})
              </div>
              <div style={{ fontSize: '13px', color: 'var(--text-secondary)', marginTop: '4px' }}>
                {diffResult.summary_message}
              </div>
            </div>
            <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn-primary"
                onClick={handleRunCompatibilityAndFixes}
                disabled={isFixLoading || !specV1 || !specV2}
              >
                {isFixLoading ? 'Analyzing Compatibility...' : '🤖 Analyze Compatibility & Rules'}
              </button>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => handleGenerateAndCompileAdapter()}
                disabled={isAdapterLoading || !specV1 || !specV2}
              >
                {isAdapterLoading ? 'Compiling WASM...' : '🔧 Generate Compatibility Fix (WASM)'}
              </button>
            </div>
          </div>
        )}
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
                setVerifyResult(null)
                setVerifyError(null)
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
              <button
                id="generate-compat-fix-btn"
                type="button"
                className="btn-primary"
                style={{ background: 'linear-gradient(135deg, #ea580c 0%, #c2410c 100%)', borderColor: 'rgba(251, 146, 60, 0.4)' }}
                onClick={() => handleGenerateAndCompileAdapter()}
                disabled={isAdapterLoading}
              >
                {isAdapterLoading ? 'Compiling WASM...' : '🔧 Generate Compatibility Fix (Rust & WASM)'}
              </button>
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
                      <span className={`direction-pill ${item.is_response ? 'response' : 'request'}`}>
                        {item.is_response ? '📥 RESPONSE (V2 → V1)' : '📤 REQUEST (V1 → V2)'}
                      </span>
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
              <button
                type="button"
                className="btn-primary"
                onClick={handleRunCompatibilityAndFixes}
                disabled={isFixLoading || !specV1 || !specV2}
              >
                {isFixLoading ? 'Analyzing Compatibility...' : '🤖 Analyze Compatibility & Rules'}
              </button>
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
              <select
                aria-label="Adapter Direction"
                className="url-input"
                style={{ width: 'auto', padding: '8px 12px', fontSize: '12px' }}
                value={adapterDirection}
                onChange={(e) => {
                  const nextDir = e.target.value
                  setAdapterDirection(nextDir)
                  if (specV1 && specV2) handleGenerateAndCompileAdapter(nextDir)
                }}
              >
                <option value="auto">Direction: Auto</option>
                <option value="response">Response (V2 → V1 Client)</option>
                <option value="request">Request (V1 → V2 Server)</option>
              </select>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => handleGenerateAndCompileAdapter()}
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

          {/* Section 1.5 (Step 5): Live Contract Verification Proof */}
          <div className="contract-proof-card" id="contract-proof-card">
            <div className="wasm-runner-header" style={{ marginBottom: 0 }}>
              <div>
                <div className="wasm-runner-title">
                  <span>✅ Adapter Contract Verification (Live WASM Proof)</span>
                </div>
                <p style={{ margin: '4px 0 0 0', fontSize: '13px', color: 'var(--text-secondary)' }}>
                  Fetches real payloads from running V1 &amp; V2 services via backend, executes the compiled <code>.wasm</code> binary in Wasmtime, and verifies exact parity with the legacy V1 contract.
                </p>
              </div>
              <button
                id="verify-wasm-contract-btn"
                type="button"
                className="btn-primary"
                style={{ background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)', borderColor: 'rgba(52, 211, 153, 0.4)' }}
                onClick={() => handleVerifyAdapterContract()}
                disabled={isVerifying || !compileResult?.success}
              >
                {isVerifying ? 'Verifying in Wasmtime...' : '✅ Verify Adapter Against V1 Contract'}
              </button>
            </div>

            <div className="contract-proof-controls">
              <div>
                <span className="wasm-runner-label">V1 Expected Endpoint Path</span>
                <input
                  type="text"
                  className="url-input"
                  value={v1SampleEndpoint}
                  onChange={(e) => setV1SampleEndpoint(e.target.value)}
                  placeholder="/api/v1/orders/101"
                />
              </div>
              <div>
                <span className="wasm-runner-label">V2 Source Endpoint Path</span>
                <input
                  type="text"
                  className="url-input"
                  value={v2SampleEndpoint}
                  onChange={(e) => setV2SampleEndpoint(e.target.value)}
                  placeholder="/api/v2/orders/101"
                />
              </div>
            </div>

            {verifyError && (
              <div className="diff-error-banner">
                <span>⚠️</span>
                <div>{verifyError}</div>
              </div>
            )}

            {verifyResult && (
              <>
                <div className={`verify-verdict-banner ${verifyResult.passed ? 'pass' : 'fail'}`}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
                    <span className={`verify-verdict-badge ${verifyResult.passed ? 'pass' : 'fail'}`}>
                      {verifyResult.passed ? 'PASS' : 'FAIL'}
                    </span>
                    <strong>
                      {verifyResult.passed
                        ? 'Compiled WASM adapter output matches the Legacy V1 contract 100%.'
                        : 'WASM output did not match the expected Legacy V1 contract.'}
                    </strong>
                  </div>
                  <span className="wasm-exec-time-pill">
                    ⚡ Wasmtime Latency: {verifyResult.execution_time_ms.toFixed(2)} ms
                  </span>
                </div>

                {verifyResult.differences && verifyResult.differences.length > 0 && (
                  <ul className="validation-error-list">
                    {verifyResult.differences.map((diffMsg, idx) => (
                      <li key={idx}>⚠️ {diffMsg}</li>
                    ))}
                  </ul>
                )}

                <div className="contract-proof-grid">
                  <div className="wasm-runner-col">
                    <span className="wasm-runner-label">Modern V2 Response (WASM Input)</span>
                    <pre className="payload-pre" style={{ margin: 0, height: '180px' }}>
                      {JSON.stringify(verifyResult.v2_input, null, 2)}
                    </pre>
                  </div>
                  <div className="wasm-runner-col">
                    <span className="wasm-runner-label">Actual Compiled WASM Output</span>
                    <pre className="wasm-output-pre" style={{ height: '180px' }}>
                      {JSON.stringify(verifyResult.wasm_output, null, 2)}
                    </pre>
                  </div>
                  <div className="wasm-runner-col">
                    <span className="wasm-runner-label">Expected Legacy V1 Contract</span>
                    <pre className="payload-pre" style={{ margin: 0, height: '180px', borderColor: 'rgba(56, 189, 248, 0.35)' }}>
                      {JSON.stringify(verifyResult.expected_v1, null, 2)}
                    </pre>
                  </div>
                </div>
              </>
            )}
          </div>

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
              <span className="endpoint-badge" style={{ background: 'rgba(56, 189, 248, 0.2)', color: '#7dd3fc' }}>POST</span>
              <span className="endpoint-path">/api/discover</span>
            </div>
            <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
              Discovers and validates live OpenAPI specs and metadata from running API base URLs
            </span>
          </div>

          <div className="endpoint-row">
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span className="endpoint-badge" style={{ background: 'rgba(56, 189, 248, 0.2)', color: '#7dd3fc' }}>POST</span>
              <span className="endpoint-path">/api/diff/live</span>
            </div>
            <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
              Compares two live running APIs via OpenAPI discovery and structural diff engine
            </span>
          </div>

          <div className="endpoint-row">
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span className="endpoint-badge" style={{ background: 'rgba(16, 185, 129, 0.2)', color: '#34d399' }}>POST</span>
              <span className="endpoint-path">/api/adapter/verify</span>
            </div>
            <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
              Verifies compiled WASM adapter output against live V1 &amp; V2 contract payloads
            </span>
          </div>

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
