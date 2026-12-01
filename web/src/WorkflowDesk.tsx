import { useEffect, useMemo, useRef, useState } from 'react'
import { Activity, Check, CircleAlert, Clock3, FileJson2, LoaderCircle, Play, RotateCcw, ShieldCheck, X } from 'lucide-react'

type Workflow = {
  workflow_id: string
  family: string
  title: string
  description: string
  version: string
  input_schema: {
    properties?: Record<string, {
      type?: string
      title?: string
      description?: string
      enum?: Array<string | number | boolean>
      minimum?: number
      maximum?: number
      default?: unknown
    }>
    required?: string[]
  }
  example: Record<string, unknown>
  execution: string
  output_unit_basis?: Record<string, string>
}
type WorkflowRun = {
  run_id: string
  workflow_id: string
  workflow_version: string
  engine_version: string
  state: 'pending_review' | 'approved' | 'rejected'
  inputs?: Record<string, unknown>
  output?: Record<string, unknown>
  source_refs: string[]
  source_refs_missing?: boolean
  input_sha256: string
  output_sha256: string
  created_at?: string
  reviewed_at?: string | null
  replay_of?: string | null
  reviews?: Array<{ decision: string; reviewer: string; note: string; created_at: string }>
}

function describeApiError(value: unknown): string {
  if (typeof value === 'string') return value
  if (value && typeof value === 'object' && 'detail' in value) {
    const detail = (value as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
    return JSON.stringify(detail, null, 2)
  }
  return 'The local workflow API returned an error.'
}

function formatTime(value?: string | null) {
  if (!value) return 'Just now'
  const date = new Date(value)
  return Number.isNaN(date.valueOf()) ? value : date.toLocaleString()
}

export default function WorkflowDesk() {
  const [workflows, setWorkflows] = useState<Workflow[]>([])
  const [engineVersion, setEngineVersion] = useState('—')
  const [runs, setRuns] = useState<WorkflowRun[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [inputText, setInputText] = useState('')
  const [inputValues, setInputValues] = useState<Record<string, unknown>>({})
  const [sourceText, setSourceText] = useState('')
  const [activeRun, setActiveRun] = useState<WorkflowRun | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const skipSelectionReset = useRef(false)

  const selectedWorkflow = workflows.find((item) => item.workflow_id === selectedId)
  const families = useMemo(() => Array.from(new Set(workflows.map((item) => item.family))), [workflows])
  const simpleFields = useMemo(() => Object.entries(selectedWorkflow?.input_schema.properties || {})
    .filter(([, field]) => ['string', 'number', 'integer', 'boolean'].includes(field.type || '') || Boolean(field.enum)), [selectedWorkflow])

  const setWorkflowInputs = (inputs: Record<string, unknown>) => {
    setInputValues(inputs)
    setInputText(JSON.stringify(inputs, null, 2))
  }

  const updateSimpleField = (key: string, value: unknown, remove = false) => {
    const next = { ...inputValues }
    if (remove) delete next[key]
    else next[key] = value
    setWorkflowInputs(next)
  }

  const updateAdvancedJson = (value: string) => {
    setInputText(value)
    try {
      const parsed: unknown = JSON.parse(value)
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) setInputValues(parsed as Record<string, unknown>)
    } catch {
      // Keep the last valid structured values while a JSON edit is incomplete.
    }
  }

  const refreshRuns = async () => {
    const response = await fetch('/api/v1/workflow-runs?limit=40')
    if (response.ok) setRuns((await response.json()).items)
  }

  useEffect(() => {
    let active = true
    Promise.all([fetch('/api/v1/workflows'), fetch('/api/v1/workflow-runs?limit=40')])
      .then(async ([workflowResponse, runResponse]) => {
        if (!workflowResponse.ok) throw new Error('Could not load the local workflow catalog.')
        const workflowData = await workflowResponse.json()
        const runData = runResponse.ok ? await runResponse.json() : { items: [] }
        if (!active) return
        setWorkflows(workflowData.items)
        setEngineVersion(workflowData.engine_version || 'unknown')
        setRuns(runData.items)
        setSelectedId((current) => current || workflowData.items[0]?.workflow_id || '')
      })
      .catch((caught) => { if (active) setError(caught instanceof Error ? caught.message : 'Workflow service is unavailable.') })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (skipSelectionReset.current) {
      skipSelectionReset.current = false
      return
    }
    if (selectedWorkflow) {
      setWorkflowInputs(selectedWorkflow.example)
      setSourceText('synthetic:workflow-example')
      setActiveRun(null)
      setError('')
      setNotice('')
    }
  }, [selectedId, workflows])

  const loadRun = async (runId: string) => {
    setBusy(true)
    setError('')
    try {
      const response = await fetch(`/api/v1/workflow-runs/${runId}`)
      const payload = await response.json()
      if (!response.ok) throw new Error(describeApiError(payload))
      setActiveRun(payload)
      if (payload.workflow_id !== selectedId) {
        skipSelectionReset.current = true
        setSelectedId(payload.workflow_id)
      }
      setWorkflowInputs(payload.inputs)
      setSourceText((payload.source_refs || []).join('\n'))
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Could not open the selected run.') }
    finally { setBusy(false) }
  }

  const submitRun = async () => {
    if (!selectedWorkflow) return
    setBusy(true); setError(''); setNotice('')
    try {
      const inputs = JSON.parse(inputText)
      const response = await fetch('/api/v1/workflow-runs', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ workflow_id: selectedWorkflow.workflow_id, inputs, source_refs: sourceText.split('\n').map((item) => item.trim()).filter(Boolean) }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(describeApiError(payload))
      setActiveRun(payload)
      setNotice('Run saved locally and marked for human review.')
      await refreshRuns()
    } catch (caught) {
      setError(caught instanceof SyntaxError ? 'Input is not valid JSON. Check commas, quotes and braces.' : caught instanceof Error ? caught.message : 'Workflow run failed.')
    } finally { setBusy(false) }
  }

  const reviewRun = async (decision: 'approved' | 'rejected') => {
    if (!activeRun) return
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await fetch(`/api/v1/workflow-runs/${activeRun.run_id}/review`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision, reviewer: 'local user', note: '' }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(describeApiError(payload))
      await loadRun(activeRun.run_id)
      await refreshRuns()
      setNotice(`Run marked ${decision}.`)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Review action failed.') }
    finally { setBusy(false) }
  }

  const replayRun = async () => {
    if (!activeRun) return
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await fetch(`/api/v1/workflow-runs/${activeRun.run_id}/replay`, { method: 'POST' })
      const payload = await response.json()
      if (!response.ok) throw new Error(describeApiError(payload))
      setActiveRun(payload)
      if (payload.workflow_id !== selectedId) {
        skipSelectionReset.current = true
        setSelectedId(payload.workflow_id)
      }
      setWorkflowInputs(payload.inputs)
      setSourceText((payload.source_refs || []).join('\n'))
      setNotice('Inputs replayed as a new, independently reviewable run.')
      await refreshRuns()
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Replay failed.') }
    finally { setBusy(false) }
  }

  return <section className="workflow-desk">
    {error && <div className="workflow-alert error"><CircleAlert size={15} /><pre>{error}</pre><button onClick={() => setError('')} aria-label="Dismiss error"><X size={14} /></button></div>}
    {notice && <div className="workflow-alert success"><Check size={15} /><span>{notice}</span><button onClick={() => setNotice('')} aria-label="Dismiss notice"><X size={14} /></button></div>}

    <div className="workflow-grid">
      <aside className="workflow-browser panel">
        <div className="section-title"><span><Activity size={15} /> CAPABILITY LIBRARY</span><span className="filter-total">{workflows.length}</span></div>
        {families.map((family) => <div className="workflow-family" key={family}>
          <div className="workflow-family-label">{family}</div>
          {workflows.filter((item) => item.family === family).map((workflow) => <button key={workflow.workflow_id} className={`workflow-option ${selectedId === workflow.workflow_id ? 'selected' : ''}`} onClick={() => setSelectedId(workflow.workflow_id)}>
            <span>{workflow.title}</span><small>{workflow.workflow_id}</small>
          </button>)}
        </div>)}
      </aside>

      <section className="workflow-editor panel">
        {selectedWorkflow ? <>
          <div className="workflow-editor-head"><div><span className="workflow-category">{selectedWorkflow.family}</span><h3>{selectedWorkflow.title}</h3><p>{selectedWorkflow.description}</p></div><div className="workflow-version-stack"><span className="workflow-version">v{selectedWorkflow.version}</span><span className="workflow-engine-version">Engine {engineVersion}</span></div></div>
          <div className="workflow-assurance"><ShieldCheck size={15} /><span>{selectedWorkflow.execution}. Output is a calculation, not an autonomous decision.</span></div>
          {selectedWorkflow.output_unit_basis && <section className="workflow-unit-basis" aria-label="Output unit basis">
            <div className="workflow-input-label">OUTPUT UNIT BASIS</div>
            <dl>{Object.entries(selectedWorkflow.output_unit_basis).map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{value}</dd></div>)}</dl>
          </section>}
          {simpleFields.length > 0 && <section className="workflow-simple-section" aria-label="Simple workflow inputs">
            <div className="workflow-simple-heading"><div className="workflow-input-label">CORE INPUTS</div><p>Structured fields for common values. Use advanced JSON for nested records and lists.</p></div>
            <div className="workflow-simple-inputs">
              {simpleFields.map(([key, field]) => {
                const id = `workflow-field-${key}`
                const required = selectedWorkflow.input_schema.required?.includes(key) || false
                const current = inputValues[key] ?? field.default ?? ''
                const label = field.title || key.replaceAll('_', ' ')
                return <div className="workflow-simple-field" key={key}>
                  <label htmlFor={id}>{label}{required && <span>Required</span>}</label>
                  {field.enum ? <select id={id} required={required} value={String(current)} onChange={(event) => {
                    const value = field.enum?.find((option) => String(option) === event.currentTarget.value)
                    updateSimpleField(key, value)
                  }}>
                    <option value="" disabled>Select…</option>
                    {field.enum.map((option) => <option value={String(option)} key={String(option)}>{String(option)}</option>)}
                  </select> : field.type === 'boolean' ? <input id={id} type="checkbox" checked={Boolean(current)} onChange={(event) => updateSimpleField(key, event.currentTarget.checked)} /> : <input
                    id={id}
                    type={field.type === 'number' || field.type === 'integer' ? 'number' : 'text'}
                    step={field.type === 'integer' ? 1 : field.type === 'number' ? 'any' : undefined}
                    min={field.minimum}
                    max={field.maximum}
                    required={required}
                    value={String(current)}
                    onChange={(event) => {
                      const raw = event.currentTarget.value
                      if (field.type === 'number' || field.type === 'integer') {
                        if (raw === '') updateSimpleField(key, undefined, true)
                        else updateSimpleField(key, field.type === 'integer' ? Number.parseInt(raw, 10) : Number(raw))
                      } else updateSimpleField(key, raw)
                    }}
                    aria-describedby={field.description ? `${id}-help` : undefined}
                  />}
                  {field.description && <small id={`${id}-help`}>{field.description}</small>}
                  {!field.description && (field.minimum !== undefined || field.maximum !== undefined) && <small>{field.minimum !== undefined ? `Min ${field.minimum}` : ''}{field.minimum !== undefined && field.maximum !== undefined ? ' · ' : ''}{field.maximum !== undefined ? `Max ${field.maximum}` : ''}</small>}
                </div>
              })}
            </div>
          </section>}
          <details className="workflow-advanced">
            <summary><FileJson2 size={14} /> Advanced JSON · nested records and lists</summary>
            <label className="workflow-input-label" htmlFor="workflow-input">FULL INPUT OBJECT · JSON</label>
            <textarea id="workflow-input" className="workflow-json" spellCheck={false} value={inputText} onChange={(event) => updateAdvancedJson(event.target.value)} aria-label={`${selectedWorkflow.title} input JSON`} />
          </details>
          <label className="workflow-input-label" htmlFor="workflow-sources">SOURCE REFERENCES <small>one dataset ID, URL or local reference per line</small></label>
          <textarea id="workflow-sources" className="workflow-sources" value={sourceText} onChange={(event) => setSourceText(event.target.value)} placeholder="synthetic:workflow-example\nlocal-dataset-id or source URL" />
          <div className="workflow-editor-actions"><button className="button button-quiet" onClick={() => { setWorkflowInputs(selectedWorkflow.example); setSourceText(''); setActiveRun(null) }}><RotateCcw size={14} /> Load example</button><button className="button button-primary" onClick={() => void submitRun()} disabled={busy}><Play size={14} /> {busy ? 'Running…' : 'Run and save'}</button></div>
          {activeRun && <div className="workflow-result">
            <div className="workflow-result-head"><div><span className="workflow-input-label">RUN OUTPUT</span><h4>{activeRun.state === 'pending_review' ? 'Awaiting human review' : `Marked ${activeRun.state}`}</h4></div><span className={`workflow-state ${activeRun.state}`}>{activeRun.state.replace('_', ' ')}</span></div>
            {activeRun.source_refs_missing && <div className="workflow-source-warning"><CircleAlert size={14} />No source reference was attached to this run.</div>}
            {activeRun.output && <pre className="workflow-output">{JSON.stringify(activeRun.output, null, 2)}</pre>}
            <div className="workflow-hashes"><span>Input <code>{activeRun.input_sha256}</code></span><span>Output <code>{activeRun.output_sha256}</code></span></div>
            <div className="workflow-run-actions"><button className="button button-quiet" onClick={() => void replayRun()} disabled={busy}><RotateCcw size={13} /> Replay inputs</button>{activeRun.state === 'pending_review' && <><button className="button button-review reject" onClick={() => void reviewRun('rejected')} disabled={busy}><X size={13} /> Reject</button><button className="button button-review approve" onClick={() => void reviewRun('approved')} disabled={busy}><Check size={13} /> Approve</button></>}</div>
            {activeRun.reviews?.map((review, index) => <div className="workflow-review-history" key={`${review.created_at}-${index}`}>{review.decision} by {review.reviewer} · {formatTime(review.created_at)}{review.note && ` · ${review.note}`}</div>)}
          </div>}
        </> : <div className="workflow-empty"><LoaderCircle className="spin" size={19} /> Loading local workflow definitions…</div>}
      </section>

      <aside className="workflow-history panel">
        <div className="section-title"><span><Clock3 size={15} /> RECENT RUNS</span><button className="icon-action" title="Refresh runs" onClick={() => void refreshRuns()}><RotateCcw size={14} /></button></div>
        <p className="workflow-history-intro">Run artifacts remain in your local database. Click one to inspect or replay it.</p>
        {runs.map((run) => <button className={`workflow-history-row ${activeRun?.run_id === run.run_id ? 'selected' : ''}`} key={run.run_id} onClick={() => void loadRun(run.run_id)}>
          <span className={`workflow-state ${run.state}`}>{run.state.replace('_', ' ')}</span><strong>{workflows.find((item) => item.workflow_id === run.workflow_id)?.title || run.workflow_id}</strong><small>{formatTime(run.created_at)}</small><code>{run.output_sha256.slice(0, 12)}…</code>
        </button>)}
        {!runs.length && <div className="workflow-history-empty"><Activity size={19} /><span>No saved runs yet.</span><small>Run an example or enter your own source-backed inputs.</small></div>}
        <div className="workflow-governance"><ShieldCheck size={14} /><span>Every run is versioned, hashed and held for review. No LLM call is made.</span></div>
      </aside>
    </div>
  </section>
}
