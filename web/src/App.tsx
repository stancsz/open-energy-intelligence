import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity, ArrowDownToLine, ArrowUpRight, Check, ChevronDown, CircleHelp, Database,
  FileText, FileUp, Filter, Layers3, LoaderCircle, MapPinned, PanelRightClose, RotateCcw,
  Search, ShieldCheck, SlidersHorizontal, X,
} from 'lucide-react'
import WorkflowDesk from './WorkflowDesk'
import RegistryDesk from './RegistryDesk'
import EvidenceDesk from './EvidenceDesk'

type Asset = {
  id: string; dataset_id: string; source_key: string; record_type: string; name: string | null
  operator: string | null; county: string | null; status: string | null; latitude: number | null; longitude: number | null
  geometry_type: string; geometry: GeoGeometry
  location_datum: string; location_reliability: string | null; location_granularity: string
  attributes: Record<string, unknown>; dataset_name: string; source_url: string; data_as_of: string | null
  rights_state: string; terms_label: string; sha256: string; dataset_retrieved_at: string
}
type CatalogItem = Record<string, string>
type ImportItem = { import_id: string; filename: string; retrieved_at: string; total_rows: number; accepted_rows: number; rejected_rows: number; dataset_name: string; rights_state: string; terms_label: string }
type DatasetOption = { dataset_id: string; name: string; asset_count: number; rights_state: string }
type Summary = { asset_count: number; dataset_count: number; well_count: number; permit_count: number }
type Bounds = { west: number; south: number; east: number; north: number }
type Position = [number, number, ...number[]]
type AssetLink = { link_id: string; state: 'proposed' | 'confirmed' | 'rejected'; reviewer: string | null; review_note: string; evidence_note: string; reviewed_at: string | null }
type LinkCandidate = Asset & { link: AssetLink | null }
type LinkCandidates = { match_value: string | null; from_field?: string; to_field?: string; candidate_count: number; ambiguous: boolean; automatic_link_created: boolean; reason: string; items: LinkCandidate[] }
type GeoGeometry =
  | { type: 'Point'; coordinates: Position }
  | { type: 'LineString'; coordinates: Position[] }
  | { type: 'MultiLineString'; coordinates: Position[][] }

const TEXAS: Bounds = { west: -106.7, south: 25.8, east: -93.4, north: 36.6 }
const SASKATCHEWAN_PILOT: Bounds = { west: -108.5, south: 52, east: -107.5, north: 53 }
const MAP = { x: 28, y: 22, width: 744, height: 468 }
const RIGHTS = [
  ['public-record-terms-unverified', 'Public record · terms unverified'],
  ['documented', 'Terms documented'],
  ['user-provided', 'User provided'],
  ['synthetic', 'Synthetic fixture'],
]

function apiError(error: unknown): string {
  return error instanceof Error ? error.message : 'The local API could not be reached.'
}
function toMap(lon: number, lat: number, bounds: Bounds) {
  return {
    x: MAP.x + ((lon - bounds.west) / (bounds.east - bounds.west)) * MAP.width,
    y: MAP.y + ((bounds.north - lat) / (bounds.north - bounds.south)) * MAP.height,
  }
}
function fromMap(x: number, y: number, bounds: Bounds) {
  return {
    lon: bounds.west + ((x - MAP.x) / MAP.width) * (bounds.east - bounds.west),
    lat: bounds.north - ((y - MAP.y) / MAP.height) * (bounds.north - bounds.south),
  }
}
function geometryPositions(geometry: GeoGeometry): Position[] {
  if (geometry.type === 'Point') return [geometry.coordinates]
  if (geometry.type === 'LineString') return geometry.coordinates
  return geometry.coordinates.flat()
}
function geometryPath(geometry: GeoGeometry, bounds: Bounds): string {
  const lines = geometry.type === 'LineString' ? [geometry.coordinates]
    : geometry.type === 'MultiLineString' ? geometry.coordinates : []
  return lines.map((line) => line.map(([lon, lat], index) => {
    const point = toMap(lon, lat, bounds)
    return `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`
  }).join(' ')).join(' ')
}
function paddedBounds(assets: Asset[]): Bounds | null {
  let west = Infinity, east = -Infinity, south = Infinity, north = -Infinity
  for (const asset of assets) {
    for (const [lon, lat] of geometryPositions(asset.geometry)) {
      west = Math.min(west, lon); east = Math.max(east, lon)
      south = Math.min(south, lat); north = Math.max(north, lat)
    }
  }
  if (!Number.isFinite(west)) return null
  const dx = Math.max(east - west, 0.04), dy = Math.max(north - south, 0.04)
  const px = dx * 0.08, py = dy * 0.08
  return { west: west - px, east: east + px, south: south - py, north: north + py }
}
function formatDate(value: string | null | undefined) {
  if (!value) return 'Not supplied'
  const date = new Date(value)
  return Number.isNaN(date.valueOf()) ? value : date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}
function downloadUrl(filters: URLSearchParams, format: string) {
  const params = new URLSearchParams(filters)
  params.set('format', format)
  window.location.href = `/api/v1/export?${params.toString()}`
}
function downloadCaseUrl(filters: URLSearchParams) {
  window.location.href = `/api/v1/cases/export?${filters.toString()}`
}
function locationQuality(asset: Asset) {
  const note = asset.location_granularity || ''
  const normalized = note.toLowerCase()
  if (normalized.includes('centroid')) return { label: 'Approximate point', kind: 'approximate', note }
  if (normalized.includes('best-fit')) return { label: 'Best-fit line', kind: 'best-fit', note }
  if (asset.location_reliability) return { label: 'Source reliability code', kind: 'coded', note: `Source reliability code ${asset.location_reliability}` }
  if (note && note !== 'record_point') return { label: 'Location note', kind: 'noted', note }
  return { label: 'Precision not supplied', kind: 'unknown', note: 'The source does not provide a location precision statement.' }
}

export default function App() {
  const [workspaceMode, setWorkspaceMode] = useState<'field' | 'workflows' | 'registry' | 'evidence'>('field')
  const [mobilePane, setMobilePane] = useState<'map' | 'records'>('map')
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [assets, setAssets] = useState<Asset[]>([])
  const [summary, setSummary] = useState<Summary>({ asset_count: 0, dataset_count: 0, well_count: 0, permit_count: 0 })
  const [catalog, setCatalog] = useState<CatalogItem[]>([])
  const [catalogTotal, setCatalogTotal] = useState(0)
  const [imports, setImports] = useState<ImportItem[]>([])
  const [datasets, setDatasets] = useState<DatasetOption[]>([])
  const [catalogOpen, setCatalogOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
  const [catalogQuery, setCatalogQuery] = useState('')
  const [query, setQuery] = useState('')
  const [county, setCounty] = useState('')
  const [operator, setOperator] = useState('')
  const [recordType, setRecordType] = useState('all')
  const [datasetId, setDatasetId] = useState('')
  const [bbox, setBbox] = useState<Bounds | null>(() => new URLSearchParams(window.location.search).get('demo') === 'saskatchewan-corridor' ? SASKATCHEWAN_PILOT : null)
  const [bboxInput, setBboxInput] = useState('')
  const [bboxInputError, setBboxInputError] = useState('')
  const [selected, setSelected] = useState<Asset | null>(null)
  const [linkCandidates, setLinkCandidates] = useState<LinkCandidates | null>(null)
  const [linkLoading, setLinkLoading] = useState(false)
  const [linkError, setLinkError] = useState('')
  const [linkBusy, setLinkBusy] = useState('')
  const [linkReviewNote, setLinkReviewNote] = useState('')
  const [counties, setCounties] = useState<string[]>([])
  const [catalogPortfolio, setCatalogPortfolio] = useState('')
  const [apiState, setApiState] = useState<'checking' | 'ready' | 'offline'>('checking')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [mapDrag, setMapDrag] = useState<{ x: number; y: number; cx: number; cy: number } | null>(null)
  const mapRef = useRef<SVGSVGElement>(null)
  const linkRequestId = useRef(0)
  const assetRequestId = useRef(0)

  const workspaceCopy = {
    field: { label: 'Field desk', eyebrow: 'AREA SCREENING', title: 'Area screening', description: 'Filter local records, inspect source quality, and export the exact reviewed set.' },
    workflows: { label: 'Workflow lab', eyebrow: 'ENERGY CALCULATIONS', title: 'Workflow lab', description: 'Run versioned energy calculations with explicit assumptions and human review.' },
    registry: { label: 'Data registry', eyebrow: 'CANONICAL RECORDS', title: 'Data registry', description: 'Search source records and propose evidence-backed links across datasets.' },
    evidence: { label: 'Evidence desk', eyebrow: 'DOCUMENT REVIEW', title: 'Evidence desk', description: 'Keep source passages attached to a record, with a review history.' },
  }[workspaceMode]

  const mapBounds = useMemo(() => bbox ?? paddedBounds(assets) ?? TEXAS, [assets, bbox])
  const showTexasOutline = !bbox && assets.length > 0 && assets.every((asset) =>
    geometryPositions(asset.geometry).every(([lon, lat]) => lon >= -107 && lon <= -93 && lat >= 25 && lat <= 37),
  )
  const hasSaskatchewanPilot = datasets.some((item) => item.name === 'Saskatchewan pipelines (pilot AOI)')
    && datasets.some((item) => item.name === 'Saskatchewan reported incidents (pilot AOI)')

  const filters = useMemo(() => {
    const params = new URLSearchParams()
    if (query.trim()) params.set('q', query.trim())
    if (county) params.set('county', county)
    if (operator.trim()) params.set('operator', operator.trim())
    if (recordType !== 'all') params.set('record_type', recordType)
    if (datasetId) params.set('dataset_id', datasetId)
    if (bbox) params.set('bbox', [bbox.west, bbox.south, bbox.east, bbox.north].join(','))
    return params
  }, [query, county, operator, recordType, datasetId, bbox])

  const refreshAssets = useCallback(async () => {
    const requestId = ++assetRequestId.current
    setLoading(true)
    try {
      const [assetResponse, summaryResponse, importResponse, countyResponse, datasetResponse] = await Promise.all([
        fetch(`/api/v1/assets?${filters}&limit=1000`), fetch('/api/v1/summary'),
        fetch('/api/v1/imports?limit=10'), fetch('/api/v1/counties'), fetch('/api/v1/datasets'),
      ])
      if (![assetResponse, summaryResponse, importResponse, countyResponse, datasetResponse].every((response) => response.ok)) throw new Error('API returned an error while loading local records.')
      const [assetData, summaryData, importData, countyData, datasetData] = await Promise.all([assetResponse.json(), summaryResponse.json(), importResponse.json(), countyResponse.json(), datasetResponse.json()])
      if (requestId !== assetRequestId.current) return
      setAssets(assetData.items)
      setSummary(summaryData)
      setImports(importData.items)
      setCounties(countyData.items)
      setDatasets(datasetData.items)
      setApiState('ready')
      setError('')
    } catch (caught) {
      if (requestId !== assetRequestId.current) return
      setApiState('offline')
      setError(apiError(caught))
    } finally { if (requestId === assetRequestId.current) setLoading(false) }
  }, [filters])

  useEffect(() => { void refreshAssets() }, [refreshAssets])
  useEffect(() => { document.title = `OpenEnergy Intelligence · ${workspaceCopy.label}` }, [workspaceCopy.label])
  useEffect(() => {
    if (hasSaskatchewanPilot && new URLSearchParams(window.location.search).get('demo') === 'saskatchewan-corridor') {
      setNotice('Saskatchewan corridor case opened. Review the best-fit pipeline and approximate incident-location notes before interpreting proximity.')
    }
  }, [hasSaskatchewanPilot])
  useEffect(() => {
    setBboxInput(bbox ? [bbox.west, bbox.south, bbox.east, bbox.north].join(',') : '')
    setBboxInputError('')
  }, [bbox])
  useEffect(() => {
    if (selected && !assets.some((item) => item.id === selected.id)) setSelected(null)
  }, [assets, selected])
  const loadLinkCandidates = useCallback(async (assetId: string) => {
    const requestId = ++linkRequestId.current
    setLinkLoading(true)
    try {
      const response = await fetch(`/api/v1/assets/${assetId}/link-candidates`)
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'Could not load source-key link candidates.')
      if (requestId === linkRequestId.current) { setLinkCandidates(payload); setLinkError('') }
    } catch (caught) {
      if (requestId === linkRequestId.current) { setLinkCandidates(null); setLinkError(apiError(caught)) }
    } finally { if (requestId === linkRequestId.current) setLinkLoading(false) }
  }, [])
  useEffect(() => {
    setLinkReviewNote('')
    if (selected?.record_type === 'reported_incident') void loadLinkCandidates(selected.id)
    else { linkRequestId.current += 1; setLinkCandidates(null); setLinkError(''); setLinkLoading(false); setLinkReviewNote('') }
  }, [selected?.id, selected?.record_type, loadLinkCandidates])
  useEffect(() => {
    const timer = window.setTimeout(async () => {
      try {
        const response = await fetch(`/api/v1/products?q=${encodeURIComponent(catalogQuery)}${catalogPortfolio ? `&portfolio=${encodeURIComponent(catalogPortfolio)}` : ''}`)
        if (response.ok) {
          const result = await response.json()
          setCatalog(result.items)
          if (!catalogQuery && !catalogPortfolio) setCatalogTotal(result.count)
        }
      } catch { /* product search remains available again when the API returns */ }
    }, 180)
    return () => window.clearTimeout(timer)
  }, [catalogQuery, catalogPortfolio])

  const loadDemo = async () => {
    setLoading(true)
    try {
      const response = await fetch('/api/v1/demo', { method: 'POST' })
      if (!response.ok) throw new Error((await response.json()).detail || 'Could not load demo records.')
      const result = await response.json()
      setNotice(`Loaded ${result.accepted_rows} synthetic example records.`)
      setBbox(null); setQuery(''); setCounty(''); setOperator(''); setRecordType('all'); setDatasetId('')
      await refreshAssets()
    } catch (caught) { setError(apiError(caught)) } finally { setLoading(false) }
  }

  const onMapDown = (event: React.PointerEvent<SVGSVGElement>) => {
    const svg = mapRef.current
    if (!svg) return
    const point = svg.createSVGPoint(); point.x = event.clientX; point.y = event.clientY
    const local = point.matrixTransform(svg.getScreenCTM()?.inverse())
    setMapDrag({ x: local.x, y: local.y, cx: local.x, cy: local.y })
    svg.setPointerCapture(event.pointerId)
  }
  const onMapMove = (event: React.PointerEvent<SVGSVGElement>) => {
    if (!mapDrag || !mapRef.current) return
    const point = mapRef.current.createSVGPoint(); point.x = event.clientX; point.y = event.clientY
    const local = point.matrixTransform(mapRef.current.getScreenCTM()?.inverse())
    setMapDrag({ ...mapDrag, cx: local.x, cy: local.y })
  }
  const onMapUp = () => {
    if (!mapDrag) return
    const dx = mapDrag.cx - mapDrag.x, dy = mapDrag.cy - mapDrag.y
    if (Math.abs(dx) > 9 && Math.abs(dy) > 9) {
      const a = fromMap(Math.min(mapDrag.x, mapDrag.cx), Math.max(mapDrag.y, mapDrag.cy), mapBounds)
      const b = fromMap(Math.max(mapDrag.x, mapDrag.cx), Math.min(mapDrag.y, mapDrag.cy), mapBounds)
      setBbox({ west: a.lon, south: a.lat, east: b.lon, north: b.lat })
    }
    setMapDrag(null)
  }
  const onFeatureKeyDown = (event: React.KeyboardEvent<SVGElement>, asset: Asset) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      setSelected(asset)
    }
  }
  const clearFilters = () => {
    setQuery(''); setCounty(''); setOperator(''); setRecordType('all'); setDatasetId(''); setBbox(null)
  }
  const proposeAssetLink = async (candidateId: string) => {
    if (!selected) return
    setLinkBusy(candidateId)
    try {
      const response = await fetch('/api/v1/assets/links', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ from_asset_id: selected.id, to_asset_id: candidateId }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'Could not propose the source-key candidate.')
      setNotice('A source-key match is proposed. Review it before treating the records as linked.')
      await loadLinkCandidates(selected.id)
    } catch (caught) { setLinkError(apiError(caught)) } finally { setLinkBusy('') }
  }
  const reviewAssetLink = async (linkId: string, decision: 'confirmed' | 'rejected') => {
    if (!selected) return
    if (linkReviewNote.trim().length < 3) { setLinkError('Add a short source-based review note before deciding this candidate.'); return }
    setLinkBusy(linkId)
    try {
      const response = await fetch(`/api/v1/assets/links/${linkId}/review`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision, reviewer: 'local user', note: linkReviewNote.trim() }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'Could not save the link review.')
      setNotice(`Candidate link ${decision}.`)
      setLinkReviewNote('')
      await loadLinkCandidates(selected.id)
    } catch (caught) { setLinkError(apiError(caught)) } finally { setLinkBusy('') }
  }

  const applyBboxInput = () => {
    const parts = bboxInput.split(',').map((value) => value.trim())
    if (parts.length !== 4 || parts.some((value) => !value)) {
      setBboxInputError('Enter four numbers: west,south,east,north.')
      return
    }
    const values = parts.map(Number)
    if (values.some((value) => !Number.isFinite(value))) {
      setBboxInputError('Enter four numbers: west,south,east,north.')
      return
    }
    const [west, south, east, north] = values
    if (west < -180 || east > 180 || south < -90 || north > 90 || west >= east || south >= north) {
      setBboxInputError('Use valid WGS84 bounds with west < east and south < north.')
      return
    }
    setBbox({ west, south, east, north })
  }

  const mapOutline = [
    [-106.5, 31.8], [-103.0, 36.5], [-100.0, 36.5], [-100.0, 34.6], [-103.0, 34.6], [-103.0, 32.0],
    [-103.0, 29.8], [-102.2, 29.8], [-101.5, 29.0], [-100.1, 28.0], [-98.0, 26.1], [-97.0, 26.0],
    [-97.5, 28.0], [-96.0, 29.7], [-94.5, 32.0], [-93.5, 33.0], [-94.0, 33.5], [-94.5, 33.6],
    [-94.5, 36.5], [-103.0, 36.5], [-106.5, 31.8],
  ].map(([lon, lat]) => { const p = toMap(lon, lat, mapBounds); return `${p.x},${p.y}` }).join(' ')

  const portfolios = Array.from(new Set(catalog.map((item) => item.portfolio).filter(Boolean))).sort()
  const activeFilterCount = Number(Boolean(query.trim())) + Number(Boolean(county)) + Number(Boolean(operator.trim())) + Number(recordType !== 'all') + Number(Boolean(datasetId)) + Number(Boolean(bbox))

  return (
    <div className="app-shell">
      <a className="skip-link" href="#workspace-content">Skip to workspace</a>
      <header className="topbar">
        <a className="brand" href="#home" aria-label="OpenEnergy Intelligence home" onClick={() => setWorkspaceMode('field')}>
          <span className="brand-mark"><span /><span /><span /></span>
          <span className="brand-name">openenergy<span> / intelligence</span></span>
        </a>
        <nav className="workspace-nav" aria-label="Workspaces">
          <button type="button" className={`workspace-nav-item ${workspaceMode === 'field' ? 'active' : ''}`} aria-pressed={workspaceMode === 'field'} onClick={() => setWorkspaceMode('field')}><MapPinned size={16} /><span>Field desk</span></button>
          <button type="button" className={`workspace-nav-item ${workspaceMode === 'workflows' ? 'active' : ''}`} aria-pressed={workspaceMode === 'workflows'} onClick={() => setWorkspaceMode('workflows')}><Activity size={16} /><span>Workflow lab</span></button>
          <button type="button" className={`workspace-nav-item ${workspaceMode === 'registry' ? 'active' : ''}`} aria-pressed={workspaceMode === 'registry'} onClick={() => setWorkspaceMode('registry')}><Database size={16} /><span>Data registry</span></button>
          <button type="button" className={`workspace-nav-item ${workspaceMode === 'evidence' ? 'active' : ''}`} aria-pressed={workspaceMode === 'evidence'} onClick={() => setWorkspaceMode('evidence')}><FileText size={16} /><span>Evidence desk</span></button>
          <button type="button" className="workspace-nav-item workspace-nav-products" aria-haspopup="dialog" onClick={() => { setCatalogOpen(true); setCatalogQuery(''); setCatalogPortfolio('') }}><Layers3 size={16} /><span>Products</span><span className="nav-count">{catalogTotal || '···'}</span></button>
        </nav>
        <div className="topbar-right">
          <span className={`api-pill ${apiState}`}><i />{apiState === 'ready' ? 'Local workspace' : apiState === 'offline' ? 'API offline' : 'Connecting'}</span>
          <button type="button" className="topbar-add-data" onClick={() => setImportOpen(true)}><FileUp size={16} /><span>Add data</span></button>
          <button type="button" className="topbar-icon" aria-label="About this workspace" title="About this workspace" onClick={() => setNotice('OpenEnergy is an independent, local-first project. It is not affiliated with Enverus or the Texas Railroad Commission.')}><CircleHelp size={17} /></button>
        </div>
      </header>

      <main className="main-shell" id="workspace-content" tabIndex={-1}>
        <div className="page-head">
          <div>
            <div className="eyebrow"><span className="eyebrow-rule" />{workspaceCopy.eyebrow}</div>
            <h1>{workspaceCopy.title}</h1>
            <p className="lede">{workspaceCopy.description}</p>
          </div>
        </div>

        {error && <div className="notice notice-error"><span>{error}</span><button onClick={() => void refreshAssets()}><RotateCcw size={14} /> Retry</button></div>}
        {notice && <div className="notice notice-ok"><Check size={15} /><span>{notice}</span><button aria-label="Dismiss" onClick={() => setNotice('')}><X size={14} /></button></div>}

        {workspaceMode === 'workflows' ? <WorkflowDesk /> : workspaceMode === 'registry' ? <RegistryDesk /> : workspaceMode === 'evidence' ? <EvidenceDesk /> : <>
        <section className="metric-row" aria-label="Workspace summary">
          <div className="metric-card"><div className="metric-label"><MapPinned size={15} /> SCREENING RECORDS</div><div className="metric-value">{summary.asset_count.toLocaleString()}<span> records</span></div><div className="metric-note">{loading ? 'Refreshing workspace…' : `${assets.length.toLocaleString()} in current view`}</div></div>
          <div className="metric-card"><div className="metric-label"><Database size={15} /> SOURCE DATASETS</div><div className="metric-value">{summary.dataset_count.toLocaleString()}<span> loaded</span></div><div className="metric-note">Provenance kept per imported record</div></div>
          <div className="metric-card metric-card-accent"><div className="metric-label"><Activity size={15} /> LOCAL BY DESIGN</div><div className="metric-value metric-word">Your data stays here</div><div className="metric-note">No third party map tiles or telemetry</div></div>
          <div className="metric-stamp"><span>FIELD NOTE</span><strong>TX · 01</strong><small>Area screening</small></div>
        </section>

        <section className="workspace">
          <aside id="field-filters" className={`filter-panel panel ${filtersOpen ? 'filters-open' : ''}`}>
            <div className="section-title"><span><SlidersHorizontal size={15} /> FILTERS</span><span className="filter-total">{activeFilterCount ? `${activeFilterCount} on` : 'All data'}</span><button type="button" className="filter-toggle-mobile" aria-expanded={filtersOpen} aria-controls="field-filters" onClick={() => setFiltersOpen((open) => !open)}>{filtersOpen ? 'Hide filters' : 'Show filters'}<ChevronDown size={15} /></button></div>
            <label className="field-label" htmlFor="asset-search">Find a record</label>
            <div className="input-wrap"><Search size={15} /><input id="asset-search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Name, API, operator…" /></div>
            <label className="field-label" htmlFor="record-type">Record class</label>
            <div className="select-wrap"><select id="record-type" value={recordType} onChange={(e) => setRecordType(e.target.value)}><option value="all">All classes</option><option value="well">Wells</option><option value="permit">Permits</option><option value="pipeline">Pipelines</option><option value="reported_incident">Reported incidents</option></select><ChevronDown size={14} /></div>
            <label className="field-label" htmlFor="dataset-filter">Source dataset</label>
            <div className="select-wrap"><select id="dataset-filter" value={datasetId} onChange={(e) => setDatasetId(e.target.value)}><option value="">All datasets</option>{datasets.map((item) => <option key={item.dataset_id} value={item.dataset_id}>{item.name} · {item.asset_count}</option>)}</select><ChevronDown size={14} /></div>
            <label className="field-label" htmlFor="county-filter">County</label>
            <div className="select-wrap"><select id="county-filter" value={county} onChange={(e) => setCounty(e.target.value)}><option value="">All counties</option>{counties.map((item) => <option key={item}>{item}</option>)}</select><ChevronDown size={14} /></div>
            <label className="field-label" htmlFor="operator-filter">Operator</label>
            <div className="input-wrap"><input id="operator-filter" value={operator} onChange={(e) => setOperator(e.target.value)} placeholder="Any operator" /></div>
            <div className="filter-divider" />
            <div className="filter-caption"><span>MAP EXTENT</span><span className="live-dot" />{bbox ? 'Filtered' : 'Auto-fit'}</div>
            <p className="filter-help">Drag a map box, or enter exact WGS84 bounds in west,south,east,north order.</p>
            <div className="bbox-entry"><input className="bbox-input" aria-label="WGS84 map bounds" value={bboxInput} onChange={(e) => { setBboxInput(e.target.value); setBboxInputError('') }} onKeyDown={(e) => { if (e.key === 'Enter') applyBboxInput() }} placeholder="west,south,east,north" /><button className="bbox-apply" onClick={applyBboxInput}>Apply</button></div>
            {hasSaskatchewanPilot && <button className="pilot-filter" onClick={() => { setQuery(''); setCounty(''); setOperator(''); setRecordType('all'); setDatasetId(''); setBbox(SASKATCHEWAN_PILOT); setNotice('Showing the bounded Saskatchewan pilot area. Incident locations can be approximate; inspect each record note.') }}>Show Saskatchewan pilot area</button>}
            {bboxInputError && <p className="bbox-error" role="alert">{bboxInputError}</p>}
            {bbox && <button className="extent-pill" onClick={() => setBbox(null)}><span>{bbox.west}° to {bbox.east}°</span><X size={13} /></button>}
            <button className="reset-button" onClick={clearFilters}><RotateCcw size={13} /> Clear all filters</button>
            <div className="filter-footer"><ShieldCheck size={15} /><span>Every imported row gets a source trail.</span></div>
          </aside>

          <div className="center-column">
            <div className="mobile-view-switch" role="group" aria-label="Map or record list">
              <button type="button" className={mobilePane === 'map' ? 'active' : ''} aria-pressed={mobilePane === 'map'} onClick={() => setMobilePane('map')}><MapPinned size={15} /> Map</button>
              <button type="button" className={mobilePane === 'records' ? 'active' : ''} aria-pressed={mobilePane === 'records'} onClick={() => setMobilePane('records')}><FileText size={15} /> Records <span>{assets.length}</span></button>
            </div>
            <section className={`map-card panel mobile-pane ${mobilePane === 'map' ? 'mobile-pane-active' : ''}`}>
              <div className="map-toolbar">
                <div><div className="map-title"><span className="map-pin-icon"><MapPinned size={15} /></span> Energy spatial view</div><div className="map-subtitle">Local features · WGS84 · no external basemap</div></div>
                <div className="map-tools"><span className="map-counter"><i />{assets.length} plotted</span><button className="icon-action" title="Clear map extent" onClick={() => setBbox(null)}><Filter size={15} /></button><button className="icon-action" title="Refresh data" onClick={() => void refreshAssets()}><RotateCcw size={15} /></button></div>
              </div>
              <div className="map-stage">
                <svg ref={mapRef} viewBox="0 0 800 520" role="group" aria-label="Local WGS84 point and line records. Drag to select an area." onPointerDown={onMapDown} onPointerMove={onMapMove} onPointerUp={onMapUp} onPointerCancel={onMapUp}>
                  <defs><pattern id="grid" width="61" height="54" patternUnits="userSpaceOnUse"><path d="M 61 0 L 0 0 0 54" fill="none" stroke="#d9ddd3" strokeWidth="1" strokeDasharray="2 5" /></pattern><pattern id="hatch" width="8" height="8" patternTransform="rotate(36)" patternUnits="userSpaceOnUse"><line x1="0" y1="0" x2="0" y2="8" stroke="#a4b5a8" strokeWidth="1" opacity=".35" /></pattern></defs>
                  <rect x="0" y="0" width="800" height="520" fill="#e9eee8" />
                  <rect x={MAP.x} y={MAP.y} width={MAP.width} height={MAP.height} fill="url(#grid)" />
                  {showTexasOutline && <><polygon points={mapOutline} fill="#dce5da" stroke="#829585" strokeWidth="1.4" /><polygon points={mapOutline} fill="url(#hatch)" opacity=".45" /><path d={`M ${toMap(-103, 36.4, mapBounds).x} ${toMap(-103, 36.4, mapBounds).y} L ${toMap(-103, 29.8, mapBounds).x} ${toMap(-103, 29.8, mapBounds).y}`} stroke="#a2afa1" strokeDasharray="3 4" /><path d={`M ${toMap(-100, 36.4, mapBounds).x} ${toMap(-100, 36.4, mapBounds).y} L ${toMap(-100, 34.6, mapBounds).x} ${toMap(-100, 34.6, mapBounds).y}`} stroke="#a2afa1" strokeDasharray="3 4" /><text x="112" y="105" className="map-region-label">PERMIAN BASIN</text><text x="112" y="122" className="map-region-sub">WEST TEXAS · SCREENING VIEW</text><text x="580" y="309" className="map-state-label">TEXAS</text></>}
                  {[0, 1, 2, 3].map((tick) => { const lon = mapBounds.west + (mapBounds.east - mapBounds.west) * tick / 3; const p = toMap(lon, mapBounds.south, mapBounds); return <text key={tick} x={p.x} y="510" className="map-coordinate">{Math.abs(lon).toFixed(2)}°{lon < 0 ? 'W' : 'E'}</text> })}
                  {assets.map((asset, index) => {
                    const selectedAsset = selected?.id === asset.id
                    const label = `${asset.record_type}: ${asset.name || asset.source_key}`
                    if (asset.geometry.type !== 'Point') return <path key={asset.id} d={geometryPath(asset.geometry, mapBounds)} className={`asset-line ${asset.record_type.toLowerCase().includes('pipeline') ? 'pipeline-line' : ''} ${selectedAsset ? 'selected' : ''}`} onClick={(event) => { event.stopPropagation(); setSelected(asset) }} onKeyDown={(event) => onFeatureKeyDown(event, asset)} role="button" tabIndex={0} aria-pressed={selectedAsset} aria-label={label}><title>{label}</title></path>
                    const [longitude, latitude] = asset.geometry.coordinates
                    const p = toMap(longitude, latitude, mapBounds)
                    const isIncident = asset.record_type.toLowerCase().includes('incident')
                    const isPermit = asset.record_type.toLowerCase().includes('permit')
                    return <g key={asset.id} onClick={(event) => { event.stopPropagation(); setSelected(asset) }} onKeyDown={(event) => onFeatureKeyDown(event, asset)} className="asset-marker" role="button" tabIndex={0} aria-pressed={selectedAsset} aria-label={label}><circle cx={p.x} cy={p.y} r={selectedAsset ? 14 : 11} className="marker-halo" /><circle cx={p.x} cy={p.y} r={selectedAsset ? 8 : 6} className={isIncident ? 'marker-incident' : isPermit ? 'marker-permit' : 'marker-well'} style={{ animationDelay: `${index * 75}ms` }} /><circle cx={p.x} cy={p.y} r="2" fill="#fbfaf6" /></g>
                  })}
                  {bbox && (() => { const a = toMap(bbox.west, bbox.north, mapBounds), b = toMap(bbox.east, bbox.south, mapBounds); return <rect x={a.x} y={a.y} width={b.x - a.x} height={b.y - a.y} className="extent-rect" /> })()}
                  {mapDrag && <rect x={Math.min(mapDrag.x, mapDrag.cx)} y={Math.min(mapDrag.y, mapDrag.cy)} width={Math.abs(mapDrag.cx - mapDrag.x)} height={Math.abs(mapDrag.cy - mapDrag.y)} className="extent-rect drawing" />}
                  <g transform="translate(735 72)" className="north-mark"><path d="M10 0 17 22 10 18 3 22Z" /><text x="10" y="36" textAnchor="middle">N</text></g>
                </svg>
                <div className="map-legend"><span><i className="legend-well" /> Well / asset</span><span><i className="legend-pipeline" /> Pipeline</span><span><i className="legend-incident" /> Reported incident</span>{showTexasOutline && <span className="legend-note">Illustrative Texas outline</span>}</div>
                {assets.length === 0 && apiState === 'ready' && <div className="map-empty"><div className="empty-icon"><MapPinned size={21} /></div><strong>{activeFilterCount ? 'No records match this view.' : 'Your local map is ready.'}</strong><span>{activeFilterCount ? 'Widen the map extent or clear filters to see other records.' : 'Add a dataset or load the synthetic demo to start screening.'}</span>{activeFilterCount ? <button className="button button-quiet" onClick={clearFilters}><RotateCcw size={15} /> Clear filters</button> : <button className="button button-primary" onClick={() => void loadDemo()}><Activity size={15} /> Load synthetic demo</button>}</div>}
                {apiState === 'offline' && <div className="map-empty"><div className="empty-icon"><Database size={20} /></div><strong>Waiting for the local API</strong><span>Start the Compose workspace, then retry the connection.</span><button className="button button-primary" onClick={() => void refreshAssets()}><RotateCcw size={14} /> Retry connection</button></div>}
              </div>
              <div className="map-foot"><span><span className="drag-cursor">＋</span> Drag to select a map extent</span><span><span className="map-scale"><i /></span>{showTexasOutline ? 'Approximate Texas outline · screening use' : 'Source geometry · local WGS84 view'}</span></div>
            </section>

            <section className={`records-card panel mobile-pane ${mobilePane === 'records' ? 'mobile-pane-active' : ''}`}>
              <div className="records-head"><div><div className="section-title"><span>RECORD REGISTER</span><span className="register-count">{assets.length}</span></div><div className="records-caption">Visible rows · source-linked local data</div></div><div className="export-actions"><button onClick={() => downloadUrl(filters, 'csv')} disabled={!assets.length}><ArrowDownToLine size={14} /> CSV</button><button onClick={() => downloadUrl(filters, 'geojson')} disabled={!assets.length}><ArrowDownToLine size={14} /> GeoJSON</button><button onClick={() => downloadCaseUrl(filters)} disabled={!assets.length} title="Export the exact filter result with source, rights, geometry, and location-quality receipt"><FileText size={14} /> Case</button></div></div>
              <div className="table-wrap"><table><thead><tr><th>RECORD</th><th>TYPE</th><th>COUNTY</th><th>OPERATOR</th><th>SOURCE</th></tr></thead><tbody>
                {assets.slice(0, 7).map((item) => { const quality = locationQuality(item); return <tr key={item.id} className={selected?.id === item.id ? 'selected-row' : ''} tabIndex={0} aria-selected={selected?.id === item.id} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); setSelected(item) } }} onClick={() => setSelected(item)}><td><strong>{item.name || item.source_key}</strong><small>{item.source_key}</small><span className={`quality-chip ${quality.kind}`} title={quality.note}>{quality.label}</span></td><td><span className={`type-chip ${item.record_type.toLowerCase().includes('permit') ? 'permit' : ''}`}>{item.record_type}</span></td><td>{item.county || '—'}</td><td>{item.operator || '—'}</td><td><span className={`source-chip ${item.rights_state}`}>{item.rights_state === 'synthetic' ? 'Synthetic' : item.rights_state === 'user-provided' ? 'User data' : 'Public · verify'}</span></td></tr>})}
                {!assets.length && <tr><td colSpan={5} className="empty-table">No records match the current filters.</td></tr>}
              </tbody></table></div>
              {assets.length > 7 && <div className="table-more">Showing 7 of {assets.length} rows <span>Export to get the full filtered set</span></div>}
            </section>
          </div>

          <aside className="inspector panel">
            {selected ? <>
              <div className="inspector-head"><div><div className="section-title"><span>RECORD DETAIL</span></div><div className="inspector-kicker">SOURCE TRACE · {selected.record_type.toUpperCase()}</div></div><button className="icon-action" title="Close record details" onClick={() => setSelected(null)}><PanelRightClose size={16} /></button></div>
              <div className="detail-title"><h2>{selected.name || selected.source_key}</h2><div className="detail-key"><span>Source ID</span><strong>{selected.source_key}</strong></div></div>
              <div className="detail-tags"><span className={`type-chip ${selected.record_type.toLowerCase().includes('permit') ? 'permit' : ''}`}>{selected.record_type}</span><span className={`source-chip ${selected.rights_state}`}>{selected.rights_state}</span><span className={`quality-chip ${locationQuality(selected).kind}`} title={locationQuality(selected).note}>{locationQuality(selected).label}</span></div>
              <div className="detail-section"><div className="detail-label">LOCATION</div><div className="detail-grid"><div><span>County</span><strong>{selected.county || 'Not supplied'}</strong></div><div><span>Geometry</span><strong>{selected.geometry_type}</strong></div><div><span>Coordinates</span><strong>{selected.latitude !== null && selected.longitude !== null ? `${selected.latitude.toFixed(4)}, ${selected.longitude.toFixed(4)}` : 'See line geometry in export'}</strong></div><div><span>Datum</span><strong>{selected.location_datum}</strong></div><div><span>Precision note</span><strong>{selected.location_reliability || 'Not supplied'}</strong></div></div></div>
              <div className="detail-section"><div className="detail-label">SOURCE DATASET</div><div className="source-block"><div className="source-name"><Database size={14} />{selected.dataset_name}</div><div className="source-meta"><span>As of</span><strong>{formatDate(selected.data_as_of)}</strong></div><div className="source-meta"><span>Imported</span><strong>{formatDate(selected.dataset_retrieved_at)}</strong></div><div className="source-meta"><span>Granularity</span><strong>{selected.location_granularity}</strong></div>{selected.source_url && <a href={selected.source_url} target="_blank" rel="noreferrer" className="source-link">Open source page <ArrowUpRight size={12} /></a>}</div></div>
              {selected.record_type === 'reported_incident' && <div className="detail-section link-candidates"><div className="detail-label">SOURCE-KEY LINK CANDIDATES</div><p>Only the publisher's incident licence field is compared with pipeline licence fields. This creates a candidate, never an automatic relationship.</p>{linkLoading && <small>Checking exact source-key matches…</small>}{linkError && <div className="link-error" role="alert">{linkError}</div>}{linkCandidates && <><div className="link-match-summary"><span>{linkCandidates.from_field || 'SOURCELICENCENUMBER'} = {linkCandidates.match_value || 'Not supplied'}</span><strong>{linkCandidates.candidate_count} candidate{linkCandidates.candidate_count === 1 ? '' : 's'}{linkCandidates.ambiguous ? ' · ambiguous' : ''}</strong></div>{linkCandidates.candidate_count > 0 && <div className="link-review-note"><label htmlFor="link-review-note">Review note for a decision</label><textarea id="link-review-note" value={linkReviewNote} onChange={(event) => setLinkReviewNote(event.target.value)} maxLength={2000} placeholder="For confirmation, cite additional source evidence that identifies this segment." /></div>}{linkCandidates.items.map((candidate) => <article key={candidate.id} className="link-candidate"><div><strong>{candidate.name || candidate.source_key}</strong><small>{candidate.source_key} · {candidate.status || 'Status not supplied'}</small></div>{candidate.link ? <><span className={`link-state ${candidate.link.state}`}>{candidate.link.state}</span>{candidate.link.state === 'proposed' && <div className="link-review-actions"><button disabled={linkBusy === candidate.link.link_id || linkReviewNote.trim().length < 3} onClick={() => void reviewAssetLink(candidate.link!.link_id, 'confirmed')}>Confirm</button><button disabled={linkBusy === candidate.link.link_id || linkReviewNote.trim().length < 3} onClick={() => void reviewAssetLink(candidate.link!.link_id, 'rejected')}>Reject</button></div>}{candidate.link.review_note && <small className="link-review-text">Review: {candidate.link.review_note}</small>}</> : <button className="link-propose" disabled={Boolean(linkBusy)} onClick={() => void proposeAssetLink(candidate.id)}>{linkBusy === candidate.id ? 'Saving…' : 'Propose for review'}</button>}</article>)}{linkCandidates.candidate_count > 1 && <div className="link-caution">Several segments share this licence. The licence match alone cannot attribute the incident to a segment; confirm only with additional source evidence.</div>}{!linkCandidates.candidate_count && <small>{linkCandidates.reason}</small>}</>}</div>}
              <div className="rights-callout"><ShieldCheck size={15} /><span>{selected.terms_label}</span></div>
              <details className="raw-details"><summary>Original source fields <ChevronDown size={13} /></summary><pre>{JSON.stringify(selected.attributes, null, 2)}</pre></details>
              <div className="detail-hash"><span>SHA-256</span><code>{selected.sha256.slice(0, 16)}…</code></div>
            </> : <>
              <div className="inspector-head"><div><div className="section-title"><span>FIELD NOTES</span></div><div className="inspector-kicker">DATASET PROVENANCE</div></div><span className="inspector-mark"><ShieldCheck size={17} /></span></div>
              <div className="notes-intro"><div className="notes-number">01</div><h2>A source trail for every feature.</h2><p>Screening gets more useful when each record comes with enough context to check it.</p></div>
              <div className="note-rule" />
              <div className="note-list"><div><span className="note-index">A</span><p><strong>Record by record</strong><small>Keep identifiers, original fields, coordinates and reliability notes together.</small></p></div><div><span className="note-index">B</span><p><strong>Dataset by dataset</strong><small>Capture the source page, file digest, import time and terms label.</small></p></div><div><span className="note-index">C</span><p><strong>Local by default</strong><small>Uploads stay in your local database. Nothing is sent to a map provider.</small></p></div></div>
              <div className="import-history"><div className="detail-label">RECENT IMPORTS <span>{imports.length}</span></div>{imports.slice(0, 3).map((item) => <div className="history-row" key={item.import_id}><div className="history-icon"><Database size={14} /></div><div><strong>{item.dataset_name}</strong><small>{item.accepted_rows} kept · {item.rejected_rows} flagged · {formatDate(item.retrieved_at)}</small></div><span className={`history-dot ${item.rights_state}`} /></div>)}{!imports.length && <p className="history-empty">No datasets yet. Add a source file to create a field note.</p>}</div>
              <div className="inspector-foot"><span className="live-dot" /> WORKSPACE STORED LOCALLY</div>
            </>}
          </aside>
        </section>
        </>}

        <footer className="page-footer"><span>OPENENERGY INTELLIGENCE <b>·</b> INDEPENDENT OPEN SOURCE PROJECT</span><span>Research snapshot 2026-11-29 <b>·</b> source rights remain with their owners</span></footer>
      </main>

      {catalogOpen && <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) setCatalogOpen(false) }}><section className="catalog-modal" role="dialog" aria-modal="true" aria-label="Public product map">
        <div className="modal-head"><div><div className="eyebrow"><span className="eyebrow-rule" />PUBLIC PORTFOLIO RESEARCH</div><h2>Product map</h2><p>Evidence-backed public catalog · uncertain current status is labelled.</p></div><button className="icon-action" onClick={() => setCatalogOpen(false)} aria-label="Close product map"><X size={18} /></button></div>
        <div className="catalog-controls"><div className="input-wrap"><Search size={15} /><input autoFocus value={catalogQuery} onChange={(e) => setCatalogQuery(e.target.value)} placeholder="Search products, workflow, capability…" /></div><div className="select-wrap"><select value={catalogPortfolio} onChange={(e) => setCatalogPortfolio(e.target.value)}><option value="">All portfolios</option>{portfolios.map((item) => <option key={item}>{item}</option>)}</select><ChevronDown size={14} /></div></div>
        <div className="catalog-count"><span>{catalog.length} {catalogQuery || catalogPortfolio ? 'matching entries' : 'public catalog entries'}</span><span>Source: official Enverus public pages and support labels</span></div>
        <div className="catalog-list">{catalog.map((item, index) => <article className="catalog-row" key={`${item.product_name}-${index}`}><div className="catalog-index">{String(index + 1).padStart(2, '0')}</div><div className="catalog-info"><h3>{item.product_name}</h3><p>{item.workflow}</p><div className="catalog-candidate">Open capability <span>{item.open_source_candidate}</span></div></div><div className="catalog-meta"><span className={`confidence ${item.evidence_confidence.toLowerCase()}`}>{item.evidence_confidence} evidence</span><small>{item.portfolio}</small><span className="catalog-status">{item.public_status}</span><a href={item.evidence_url} target="_blank" rel="noreferrer">Review source <ArrowUpRight size={12} /></a></div></article>)}{!catalog.length && <div className="catalog-none">No products match that search.</div>}</div>
        <div className="modal-foot"><span>Catalog snapshot, not a current sales or entitlement list.</span><button className="button button-quiet" onClick={() => { setCatalogOpen(false); window.open('/api/v1/products', '_blank', 'noreferrer') }}>Open catalog JSON <ArrowUpRight size={14} /></button></div>
      </section></div>}

      {importOpen && <ImportModal onClose={() => setImportOpen(false)} onComplete={async (message) => { setImportOpen(false); setNotice(message); setBbox(null); setQuery(''); setCounty(''); setOperator(''); setRecordType('all'); setDatasetId(''); await refreshAssets() }} onError={setError} />}
    </div>
  )
}

function ImportModal({ onClose, onComplete, onError }: { onClose: () => void; onComplete: (message: string) => Promise<void>; onError: (message: string) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [rights, setRights] = useState('public-record-terms-unverified')
  const [status, setStatus] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)
  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = event.currentTarget
    if (!file) { setStatus('Choose a CSV, GeoJSON or zipped point Shapefile first.'); return }
    const data = new FormData(form)
    data.set('file', file); data.set('rights_state', rights)
    setBusy(true); setStatus('Importing and checking source rows…')
    try {
      const response = await fetch('/api/v1/imports', { method: 'POST', body: data })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || 'The file could not be imported.')
      await onComplete(`${result.accepted_rows} rows accepted · ${result.rejected_rows} flagged with reasons.`)
    } catch (error) { onError(apiError(error)); setStatus(apiError(error)) } finally { setBusy(false) }
  }
  return <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget && !busy) onClose() }}><section className="import-modal" role="dialog" aria-modal="true" aria-label="Add a local dataset"><div className="modal-head"><div><div className="eyebrow"><span className="eyebrow-rule" />LOCAL SOURCE INTAKE</div><h2>Add a dataset</h2><p>File content stays in this local workspace.</p></div><button className="icon-action" onClick={onClose} disabled={busy} aria-label="Close import dialog"><X size={18} /></button></div>
    <form onSubmit={submit}>
      <label className="field-label" htmlFor="dataset-name">Dataset name <span>Required</span></label><input className="form-input" id="dataset-name" name="name" required maxLength={160} placeholder="Texas county well layer" />
      <div className="form-row"><div><label className="field-label" htmlFor="dataset-date">Data as of</label><input className="form-input" id="dataset-date" name="data_as_of" type="date" /></div><div><label className="field-label" htmlFor="dataset-rights">Rights status <span>Required</span></label><div className="select-wrap"><select id="dataset-rights" value={rights} onChange={(e) => setRights(e.target.value)}>{RIGHTS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select><ChevronDown size={14} /></div></div></div>
      <label className="field-label" htmlFor="source-url">Source page URL <span>Optional</span></label><input className="form-input" id="source-url" name="source_url" type="url" placeholder="https://…" />
      <label className="field-label" htmlFor="terms-label">Terms / provenance note <span>Required</span></label><input className="form-input" id="terms-label" name="terms_label" required maxLength={240} placeholder="Public file; redistribution terms not verified" />
      <label className="field-label" htmlFor="coordinate-crs">CSV coordinate reference system</label><div className="select-wrap"><select id="coordinate-crs" name="coordinate_crs" defaultValue="EPSG:4326"><option>EPSG:4326</option><option>EPSG:4269</option><option>EPSG:4267</option><option>EPSG:26914</option><option>EPSG:26915</option><option>EPSG:26913</option></select><ChevronDown size={14} /></div><p className="field-hint">GeoJSON uses WGS84. Shapefiles use their .prj; LAT83/LONG83 fields use NAD83. Set the CSV CRS before import.</p>
      <label className="field-label">Source file <span>CSV · point or line GeoJSON · point Shapefile</span></label><input ref={fileRef} type="file" accept=".csv,.json,.geojson,.zip" hidden onChange={(e) => setFile(e.target.files?.[0] || null)} /><button type="button" className={`dropzone ${file ? 'has-file' : ''}`} onClick={() => fileRef.current?.click()}><span className="dropzone-icon"><FileUp size={19} /></span><span><strong>{file?.name || 'Choose a local file'}</strong><small>{file ? `${(file.size / (1024 * 1024)).toFixed(2)} MB · ready to import` : 'Up to 100 MB · points and lines in GeoJSON'}</small></span><span className="dropzone-action">Browse</span></button>
      {status && <div className={`import-status ${status.includes('accepted') ? 'success' : ''}`}>{status}</div>}
      <div className="form-note"><ShieldCheck size={15} /><span>Import stores source attributes, original CRS, row issues and a SHA-256 file fingerprint. No file is uploaded to an external service.</span></div>
      <div className="modal-actions"><button type="button" className="button button-quiet" onClick={onClose} disabled={busy}>Cancel</button><button type="submit" className="button button-primary" disabled={busy || !file}>{busy ? <LoaderCircle size={15} className="spin" /> : <FileUp size={15} />}{busy ? 'Checking…' : 'Import dataset'}</button></div>
    </form></section></div>
}
