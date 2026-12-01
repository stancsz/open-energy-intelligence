import { useEffect, useState } from 'react'
import { ArrowUpRight, Check, CircleAlert, Database, FileUp, Link2, Plus, RotateCcw, Search, ShieldCheck, X } from 'lucide-react'

type Entity = {
  id: string; dataset_id: string; entity_type: string; source_key: string; name: string | null
  attributes: Record<string, unknown>; dataset_name: string; source_url: string; data_as_of: string | null
  rights_state: string; terms_label: string; sha256: string
}
type LinkRecord = {
  id: string; link_type: string; confidence: number; method: string; state: 'proposed' | 'confirmed' | 'rejected'
  evidence_note: string; from_record_id: string; from_entity_type: string; from_source_key: string; from_name: string | null
  to_record_id: string; to_entity_type: string; to_source_key: string; to_name: string | null
}
type RegistryDataset = {
  dataset_id: string; name: string; source_url: string; rights_state: string; sha256: string
  entity_count: number; entity_types: string[]
}
type MatchCandidate = {
  left: Entity
  right: Entity
  matched_values: { left: string; right: string }
  ambiguity: { left_record_count: number; right_record_count: number; pair_count: number }
}

type RegistrySearch = {
  query?: string
  entityType?: string
  datasetId?: string
  attributeField?: string
  attributeValue?: string
}

const SCENARIO_SEARCHES = [
  { label: 'Harris County utilities', datasetHint: 'utility service territory by county', field: 'county', value: 'Harris' },
  { label: 'ERCOT utility roles', datasetHint: 'utility grid roles and RTO affiliations', field: 'operating_in_these_rtos_ercot', value: 'Y' },
  { label: 'Lithium deposits', datasetHint: 'Critical Mineral Deposits v3', field: 'critmin', value: 'lithium' },
  { label: 'Smackover water samples', datasetHint: 'Produced Waters Geochemical', query: 'Smackover' },
  { label: 'USGS EGDB Texas samples', datasetHint: 'USGS Energy Geochemistry Database v2.0 (Texas samples)', field: 'STATE/Province', value: 'Texas' },
  { label: 'USGS EGDB Texas analyses', datasetHint: 'USGS Energy Geochemistry Database v2.0 (Texas analyses)', field: 'joined_sample_state', value: 'Texas' },
  { label: 'Utility PV capacity factors', datasetHint: 'NLR 2025 ATB v2 capacity factor', field: 'technology', value: 'UtilityPV' },
  { label: 'ERCOT hourly demand', datasetHint: 'EIA-930 ERCOT hourly electricity demand', field: 'respondent', value: 'ERCO' },
  { label: 'ERCOT day-ahead forecast', datasetHint: 'ERCOT hourly forecast, net generation', field: 'series_id', value: 'DF' },
  { label: 'ERCOT net generation', datasetHint: 'ERCOT hourly forecast, net generation', field: 'series_id', value: 'NG' },
  { label: 'ERCOT total interchange', datasetHint: 'ERCOT hourly forecast, net generation', field: 'series_id', value: 'TI' },
  { label: 'Cushing WTI benchmark', datasetHint: 'Cushing, Oklahoma WTI spot price', field: 'series_id', value: 'RWTC' },
  { label: 'Henry Hub gas benchmark', datasetHint: 'Henry Hub natural gas spot price', field: 'series_id', value: 'RNGWHHD' },
  { label: 'South Central gas storage', datasetHint: 'South Central weekly working-gas inventory', field: 'series_id', value: 'NW2_EPG0_SWO_R33_BCF' },
  { label: 'South Central salt storage', datasetHint: 'South Central weekly working-gas inventory', field: 'series_id', value: 'NW2_EPG0_SSO_R33_BCF' },
  { label: 'South Central nonsalt storage', datasetHint: 'South Central weekly working-gas inventory', field: 'series_id', value: 'NW2_EPG0_SNO_R33_BCF' },
  { label: 'Texas solar generation', datasetHint: 'EIA-923 Texas plant/fuel generation', field: 'prime_mover', value: 'PV' },
  { label: 'ERCOT queue projects', datasetHint: 'Queued Up 2026, Texas interconnection', query: 'ERCOT' },
]

async function responseBody(response: Response) {
  const body = await response.json()
  if (!response.ok) {
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail || body, null, 2))
  }
  return body
}

export default function RegistryDesk() {
  const [records, setRecords] = useState<Entity[]>([])
  const [count, setCount] = useState(0)
  const [selected, setSelected] = useState<Entity | null>(null)
  const [links, setLinks] = useState<LinkRecord[]>([])
  const [matchDatasets, setMatchDatasets] = useState<RegistryDataset[]>([])
  const [leftDatasetId, setLeftDatasetId] = useState('')
  const [rightDatasetId, setRightDatasetId] = useState('')
  const [matchEntityType, setMatchEntityType] = useState('company')
  const [leftMatchField, setLeftMatchField] = useState('id')
  const [rightMatchField, setRightMatchField] = useState('id')
  const [matches, setMatches] = useState<MatchCandidate[]>([])
  const [matchSummary, setMatchSummary] = useState<{ total_candidate_pairs: number; more_candidates: boolean; excluded_ambiguous_key_count: number } | null>(null)
  const [query, setQuery] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [datasetFilterId, setDatasetFilterId] = useState('')
  const [attributeField, setAttributeField] = useState('')
  const [attributeValue, setAttributeValue] = useState('')
  const [powerCounty, setPowerCounty] = useState('Harris')
  const [file, setFile] = useState<File | null>(null)
  const [datasetName, setDatasetName] = useState('')
  const [entityType, setEntityType] = useState('company')
  const [keyField, setKeyField] = useState('id')
  const [nameField, setNameField] = useState('name')
  const [sourceUrl, setSourceUrl] = useState('')
  const [rights, setRights] = useState('user-provided')
  const [terms, setTerms] = useState('User supplied data; verify source terms before sharing or redistribution.')
  const [targetId, setTargetId] = useState('')
  const [linkType, setLinkType] = useState('same_entity')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const loadRecords = async (overrides: RegistrySearch = {}) => {
    const params = new URLSearchParams({ limit: '250' })
    const searchText = overrides.query ?? query
    const searchType = overrides.entityType ?? typeFilter
    const searchDataset = overrides.datasetId ?? datasetFilterId
    const searchField = overrides.attributeField ?? attributeField
    const searchValue = overrides.attributeValue ?? attributeValue
    if (searchText.trim()) params.set('q', searchText.trim())
    if (searchType.trim()) params.set('entity_type', searchType.trim())
    if (searchDataset) params.set('dataset_id', searchDataset)
    if (searchField.trim() && searchValue.trim()) {
      params.set('attribute_field', searchField.trim())
      params.set('attribute_value', searchValue.trim())
    }
    const result = await responseBody(await fetch(`/api/v1/registry/entities?${params}`))
    setRecords(result.items); setCount(result.count)
    if (selected && !result.items.some((item: Entity) => item.id === selected.id)) {
      setSelected(null); setLinks([])
    }
  }

  const runScenarioSearch = (label: string, datasetHint: string, field?: string, value?: string, searchText = '') => {
    const dataset = matchDatasets.find((item) => item.name.toLocaleLowerCase().includes(datasetHint.toLocaleLowerCase()))
    if (!dataset) {
      setError(`The ${label} dataset is not available in this Registry.`)
      return
    }
    setError(''); setNotice(`Searching ${dataset.name}.`)
    setQuery(searchText); setTypeFilter(''); setDatasetFilterId(dataset.dataset_id)
    setAttributeField(field || ''); setAttributeValue(value || '')
    void loadRecords({ query: searchText, entityType: '', datasetId: dataset.dataset_id, attributeField: field || '', attributeValue: value || '' })
  }

  const fetchDatasetRecords = async (datasetHint: string, field?: string, value?: string) => {
    const dataset = matchDatasets.find((item) => item.name.toLocaleLowerCase().includes(datasetHint.toLocaleLowerCase()))
    if (!dataset) throw new Error(`The ${datasetHint} dataset is not available in this Registry.`)
    const items: Entity[] = []
    let offset = 0
    let total = 0
    do {
      const params = new URLSearchParams({ dataset_id: dataset.dataset_id, limit: '1000', offset: String(offset) })
      if (field && value) {
        params.set('attribute_field', field)
        params.set('attribute_value', value)
      }
      const result = await responseBody(await fetch(`/api/v1/registry/entities?${params}`))
      items.push(...result.items)
      total = result.count
      offset += result.items.length
    } while (offset < total)
    return { dataset, items, count: total }
  }

  const runTexasCountyPowerContext = async () => {
    const county = powerCounty.trim()
    if (!county) { setError('Enter a Texas county name.'); return }
    setBusy(true); setError(''); setNotice('Loading Texas county power context…')
    try {
      const [territory, queue, roles, sales, reliability] = await Promise.all([
        fetchDatasetRecords('utility service territory by county', 'county', county),
        fetchDatasetRecords('Queued Up 2026, Texas interconnection', 'county', county),
        fetchDatasetRecords('utility grid roles and RTO affiliations', 'operating_in_these_rtos_ercot', 'Y'),
        fetchDatasetRecords('utility sales, revenue and customers by sector'),
        fetchDatasetRecords('utility-reported distribution reliability'),
      ])
      const utilityNumbers = new Set(territory.items.map((item) => String(item.attributes.utility_number || '')).filter(Boolean))
      const relatedRoles = roles.items.filter((item) => utilityNumbers.has(String(item.attributes.utility_number || '')))
      const relatedSales = sales.items.filter((item) => utilityNumbers.has(String(item.attributes.utility_number || '')))
      const relatedReliability = reliability.items.filter((item) => utilityNumbers.has(String(item.attributes.utility_number || '')))
      const combined = [...territory.items, ...queue.items, ...relatedRoles, ...relatedSales, ...relatedReliability]
      setRecords(combined); setCount(combined.length); setSelected(null); setLinks([])
      setQuery(''); setTypeFilter(''); setDatasetFilterId(''); setAttributeField(''); setAttributeValue('')
      setNotice(`${county}, TX: ${territory.items.length} reported county utility rows; ${utilityNumbers.size} utility numbers matched to ${relatedRoles.length} ERCOT-role, ${relatedSales.length} sector-sales and ${relatedReliability.length} reliability rows; ${queue.items.length} LBNL queue requests list the same county. EIA joins use utility number; county overlap is context only.`)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Could not load county power context.'); setNotice('') }
    finally { setBusy(false) }
  }

  const loadMatchDatasets = async () => {
    const result = await responseBody(await fetch('/api/v1/registry/datasets'))
    setMatchDatasets(result.items)
    setLeftDatasetId((current) => current || result.items[0]?.dataset_id || '')
    setRightDatasetId((current) => current || result.items[1]?.dataset_id || '')
  }

  useEffect(() => {
    let active = true
    fetch('/api/v1/registry/entities?limit=250')
      .then(responseBody)
      .then((result) => { if (active) { setRecords(result.items); setCount(result.count) } })
      .catch((caught) => { if (active) setError(caught instanceof Error ? caught.message : 'Registry could not be loaded.') })
    fetch('/api/v1/registry/datasets')
      .then(responseBody)
      .then((result) => {
        if (active) {
          setMatchDatasets(result.items)
          setLeftDatasetId((current) => current || result.items[0]?.dataset_id || '')
          setRightDatasetId((current) => current || result.items[1]?.dataset_id || '')
        }
      })
      .catch((caught) => { if (active) setError(caught instanceof Error ? caught.message : 'Registry datasets could not be loaded.') })
    return () => { active = false }
  }, [])

  const selectRecord = async (record: Entity) => {
    setSelected(record); setError('')
    try {
      const detail = await responseBody(await fetch(`/api/v1/registry/entities/${record.id}`))
      setSelected(detail); setLinks(detail.links || [])
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Could not open registry entity.') }
  }

  const importFile = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!file) { setError('Choose a CSV, JSON or GeoJSON file.'); return }
    if (!datasetName.trim()) { setError('Enter a dataset name.'); return }
    const form = new FormData(event.currentTarget)
    form.set('file', file)
    form.set('name', datasetName.trim())
    form.set('entity_type', entityType.trim())
    form.set('source_key_field', keyField.trim())
    form.set('name_field', nameField.trim())
    form.set('rights_state', rights)
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await responseBody(await fetch('/api/v1/registry/import', { method: 'POST', body: form }))
      setNotice(`Imported ${result.accepted_rows} ${result.entity_type} rows; ${result.rejected_rows} rows need attention.`)
      await loadRecords()
      await loadMatchDatasets()
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Registry import failed.') }
    finally { setBusy(false) }
  }

  const findMatches = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setBusy(true); setError(''); setNotice(''); setMatches([]); setMatchSummary(null)
    try {
      const result = await responseBody(await fetch('/api/v1/registry/match-candidates', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          left_dataset_id: leftDatasetId,
          right_dataset_id: rightDatasetId,
          entity_type: matchEntityType.trim(),
          left_field: leftMatchField.trim(),
          right_field: rightMatchField.trim(),
          limit: 200,
        }),
      }))
      setMatches(result.items)
      setMatchSummary({
        total_candidate_pairs: result.total_candidate_pairs,
        more_candidates: result.more_candidates,
        excluded_ambiguous_key_count: result.excluded_ambiguous_key_count,
      })
      setNotice(`Found ${result.total_candidate_pairs.toLocaleString()} exact candidate pairs. Review each source before proposing a relationship.`)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Could not compare selected registry datasets.') }
    finally { setBusy(false) }
  }

  const proposeLink = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!selected || !targetId.trim()) return
    const form = new FormData(event.currentTarget)
    setBusy(true); setError(''); setNotice('')
    try {
      await responseBody(await fetch('/api/v1/registry/links', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ from_record_id: selected.id, to_record_id: targetId.trim(), link_type: linkType.trim(), confidence: Number(form.get('confidence')), method: String(form.get('method')), evidence_note: String(form.get('evidence_note') || '') }),
      }))
      await selectRecord(selected)
      setNotice('Relationship saved as proposed. Confirm or reject it after checking both source records.')
      setTargetId('')
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Could not propose relationship.') }
    finally { setBusy(false) }
  }

  const reviewLink = async (linkId: string, decision: 'confirmed' | 'rejected') => {
    setBusy(true); setError(''); setNotice('')
    try {
      await responseBody(await fetch(`/api/v1/registry/links/${linkId}/review`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision, reviewer: 'local user', note: '' }),
      }))
      if (selected) await selectRecord(selected)
      setNotice(`Relationship ${decision}.`)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Could not update relationship review.') }
    finally { setBusy(false) }
  }

  return <section className="registry-desk">
    {error && <div className="workflow-alert error"><CircleAlert size={15} /><pre>{error}</pre><button onClick={() => setError('')} aria-label="Dismiss error"><X size={14} /></button></div>}
    {notice && <div className="workflow-alert success"><Check size={15} /><span>{notice}</span><button onClick={() => setNotice('')} aria-label="Dismiss notice"><X size={14} /></button></div>}

    <div className="registry-grid">
      <aside className="registry-import panel">
        <div className="section-title"><span><FileUp size={15} /> IMPORT SOURCE RECORDS</span></div>
        <form onSubmit={(event) => void importFile(event)}>
          <label className="registry-file"><input type="file" accept=".csv,.json,.geojson,application/json,text/csv,application/geo+json" onChange={(event) => setFile(event.target.files?.[0] || null)} /><span className="registry-file-icon"><FileUp size={16} /></span><span><strong>{file?.name || 'Choose CSV, JSON or GeoJSON'}</strong><small>100 MB maximum · source bytes hashed</small></span></label>
          <label className="field-label" htmlFor="registry-dataset-name">Dataset name</label><input id="registry-dataset-name" className="form-input" value={datasetName} onChange={(event) => setDatasetName(event.target.value)} placeholder="e.g. ERCOT queue snapshot" />
          <div className="registry-form-row"><div><label className="field-label" htmlFor="registry-entity-type">Entity type</label><input id="registry-entity-type" className="form-input" value={entityType} onChange={(event) => setEntityType(event.target.value)} placeholder="company / project / invoice" /></div><div><label className="field-label" htmlFor="registry-key-field">Source key field</label><input id="registry-key-field" className="form-input" value={keyField} onChange={(event) => setKeyField(event.target.value)} /></div></div>
          <label className="field-label" htmlFor="registry-name-field">Display name field</label><input id="registry-name-field" className="form-input" value={nameField} onChange={(event) => setNameField(event.target.value)} placeholder="name (auto-detect if empty)" />
          <label className="field-label" htmlFor="registry-source-url">Public source page <span>optional</span></label><input id="registry-source-url" className="form-input" value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value)} placeholder="https://…" />
          <label className="field-label" htmlFor="registry-rights">Terms state</label><div className="select-wrap"><select id="registry-rights" value={rights} onChange={(event) => setRights(event.target.value)}><option value="user-provided">User provided</option><option value="documented">Terms documented</option><option value="synthetic">Synthetic fixture</option><option value="public-record-terms-unverified">Public · terms unverified</option></select></div>
          <label className="field-label" htmlFor="registry-terms">Terms note</label><textarea id="registry-terms" className="registry-terms" value={terms} onChange={(event) => setTerms(event.target.value)} />
          <input type="hidden" name="source_url" value={sourceUrl} /><input type="hidden" name="terms_label" value={terms} />
          <button className="button button-primary registry-submit" type="submit" disabled={busy}><FileUp size={14} />{busy ? 'Importing…' : 'Import to registry'}</button>
        </form>
        <div className="registry-local-note"><ShieldCheck size={14} />Data stays in this local database. The selected rights state records what you entered; it does not grant permission.</div>
      </aside>

      <section className="registry-records panel">
        <div className="registry-records-head"><div className="section-title"><span><Database size={15} /> ENTITY REGISTER</span><span className="register-count">{count.toLocaleString()}</span></div><button className="icon-action" title="Refresh registry" onClick={() => void loadRecords()}><RotateCcw size={14} /></button></div>
        <div className="registry-scenario-search"><div className="detail-label">SCENARIO STARTERS <span>Search acquired public data</span></div><div className="registry-scenario-chips">{SCENARIO_SEARCHES.map((scenario) => <button className="registry-scenario-chip" type="button" key={scenario.label} disabled={busy || !matchDatasets.length} onClick={() => runScenarioSearch(scenario.label, scenario.datasetHint, 'field' in scenario ? scenario.field : undefined, 'value' in scenario ? scenario.value : undefined, 'query' in scenario ? scenario.query : '')}>{scenario.label}</button>)}</div><div className="registry-power-context"><input aria-label="Texas county for power context" value={powerCounty} onChange={(event) => setPowerCounty(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void runTexasCountyPowerContext() }} placeholder="Texas county" /><button type="button" disabled={busy || !matchDatasets.length} onClick={() => void runTexasCountyPowerContext()}>{busy ? 'Loading…' : 'County power context'}</button></div><small className="registry-context-note">EIA utility-number matches plus same-county queue requests; reported county presence is not an address-level service guarantee.</small></div>
        <div className="registry-filters"><div className="input-wrap"><Search size={14} /><input value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void loadRecords() }} placeholder="Search IDs and source fields…" /></div><input className="registry-type-filter" value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void loadRecords() }} placeholder="Entity type" /><button className="bbox-apply" onClick={() => void loadRecords()}>Apply</button></div>
        <div className="registry-filters-secondary"><select className="registry-dataset-filter" aria-label="Limit search to dataset" value={datasetFilterId} onChange={(event) => setDatasetFilterId(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void loadRecords() }}><option value="">All datasets</option>{matchDatasets.map((dataset) => <option key={dataset.dataset_id} value={dataset.dataset_id}>{dataset.name} · {dataset.entity_count}</option>)}</select><input className="registry-type-filter" value={attributeField} onChange={(event) => setAttributeField(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void loadRecords() }} placeholder="Source field (optional)" /><input className="registry-type-filter" value={attributeValue} onChange={(event) => setAttributeValue(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void loadRecords() }} placeholder="Field value equals…" /></div>
        <div className="registry-record-list">{records.map((record) => <button className={`registry-record-row ${selected?.id === record.id ? 'selected' : ''}`} key={record.id} onClick={() => void selectRecord(record)}>
          <span className="registry-type-chip">{record.entity_type}</span><strong>{record.name || record.source_key}</strong><small>{record.source_key} · {record.dataset_name}</small><code>{record.id}</code>
        </button>)}{!records.length && <div className="workflow-history-empty"><Database size={18} /><span>No registry records yet.</span><small>Import a CSV or JSON dataset to add companies, projects, trades or other non-spatial entities.</small></div>}</div>
        {count > records.length && <div className="registry-truncated">Showing {records.length} of {count.toLocaleString()} rows. Narrow the filter to inspect more.</div>}
        <form className="registry-match-form" onSubmit={(event) => void findMatches(event)}>
          <div className="detail-label"><Search size={13} /> EXACT MATCH CANDIDATES</div>
          <p>Compare one caller-selected field in two datasets. Candidates are suggestions; no relationship is created.</p>
          <label className="field-label" htmlFor="registry-match-type">Entity type</label>
          <input id="registry-match-type" className="form-input" value={matchEntityType} onChange={(event) => setMatchEntityType(event.target.value)} required />
          <div className="registry-form-row">
            <div><label className="field-label" htmlFor="registry-left-dataset">Left dataset</label><select id="registry-left-dataset" className="form-input" value={leftDatasetId} onChange={(event) => setLeftDatasetId(event.target.value)} required><option value="">Choose dataset</option>{matchDatasets.map((dataset) => <option key={dataset.dataset_id} value={dataset.dataset_id}>{dataset.name} · {dataset.entity_count}</option>)}</select></div>
            <div><label className="field-label" htmlFor="registry-left-field">Field</label><input id="registry-left-field" className="form-input" value={leftMatchField} onChange={(event) => setLeftMatchField(event.target.value)} required /></div>
          </div>
          <div className="registry-form-row">
            <div><label className="field-label" htmlFor="registry-right-dataset">Right dataset</label><select id="registry-right-dataset" className="form-input" value={rightDatasetId} onChange={(event) => setRightDatasetId(event.target.value)} required><option value="">Choose dataset</option>{matchDatasets.map((dataset) => <option key={dataset.dataset_id} value={dataset.dataset_id}>{dataset.name} · {dataset.entity_count}</option>)}</select></div>
            <div><label className="field-label" htmlFor="registry-right-field">Field</label><input id="registry-right-field" className="form-input" value={rightMatchField} onChange={(event) => setRightMatchField(event.target.value)} required /></div>
          </div>
          <button className="button button-quiet registry-submit" type="submit" disabled={busy || !matchDatasets.length}><Search size={13} />Find candidates</button>
        </form>
        {matchSummary && <div className="registry-match-results">
          <div className="detail-label">CANDIDATE RESULTS <span>{matchSummary.total_candidate_pairs.toLocaleString()}</span></div>
          {matchSummary.more_candidates && <p className="registry-match-warning">Showing the first {matches.length} pairs; narrow the source datasets or inspect the result set in smaller batches.</p>}
          {matchSummary.excluded_ambiguous_key_count > 0 && <p className="registry-match-warning">Skipped {matchSummary.excluded_ambiguous_key_count} key values with more than 100 possible pairs each.</p>}
          {matches.map((candidate) => <article className="registry-match-card" key={`${candidate.left.id}-${candidate.right.id}`}>
            <code>{candidate.matched_values.left}{candidate.matched_values.left !== candidate.matched_values.right ? ` ↔ ${candidate.matched_values.right}` : ''}</code>
            <small>{candidate.left.dataset_name}: {candidate.left.name || candidate.left.source_key} [{candidate.left.source_key}]</small>
            <small>{candidate.right.dataset_name}: {candidate.right.name || candidate.right.source_key} [{candidate.right.source_key}]</small>
            {candidate.ambiguity.pair_count > 1 && <small className="registry-match-warning">Ambiguous bucket: {candidate.ambiguity.left_record_count} left × {candidate.ambiguity.right_record_count} right = {candidate.ambiguity.pair_count} pairs</small>}
            <div className="registry-match-actions"><button className="button-review" type="button" onClick={() => void selectRecord({ ...candidate.left, attributes: {} })}>Inspect left</button><button className="button-review" type="button" onClick={() => void selectRecord({ ...candidate.right, attributes: {} })}>Inspect right</button></div>
          </article>)}
          {!matches.length && <p className="registry-no-links">No exact candidate pairs in the selected fields.</p>}
        </div>}
      </section>

      <aside className="registry-detail panel">
        {selected ? <>
          <div className="section-title"><span><Link2 size={14} /> SOURCE-LINKED ENTITY</span><span className="registry-type-chip">{selected.entity_type}</span></div>
          <div className="registry-detail-title"><h3>{selected.name || selected.source_key}</h3><span>{selected.source_key}</span></div>
          <div className="registry-source-card"><strong>{selected.dataset_name}</strong><small>{selected.rights_state} · {selected.data_as_of || 'No as-of date'}</small>{selected.source_url && <a href={selected.source_url} target="_blank" rel="noreferrer">Open source page <ArrowUpRight size={11} /></a>}<code>SHA-256 {selected.sha256}</code></div>
          <details className="registry-raw" open><summary>Original source fields</summary><pre>{JSON.stringify(selected.attributes, null, 2)}</pre></details>
          <div className="registry-link-section"><div className="detail-label">RELATIONSHIPS <span>{links.length}</span></div>
            {links.map((link) => <article className="registry-link-card" key={link.id}><div><span className={`workflow-state ${link.state === 'proposed' ? 'pending_review' : link.state}`}>{link.state}</span><strong>{link.link_type}</strong></div><small>{link.from_source_key} ↔ {link.to_source_key} · {Math.round(link.confidence * 100)}% submitted confidence</small><small>{link.method}{link.evidence_note ? ` · ${link.evidence_note}` : ''}</small>{link.state === 'proposed' && <div className="registry-link-actions"><button className="button-review reject" onClick={() => void reviewLink(link.id, 'rejected')} disabled={busy}><X size={12} /> Reject</button><button className="button-review approve" onClick={() => void reviewLink(link.id, 'confirmed')} disabled={busy}><Check size={12} /> Confirm</button></div>}</article>)}
            {!links.length && <p className="registry-no-links">No relationships recorded for this entity.</p>}
          </div>
          <form className="registry-link-form" onSubmit={(event) => void proposeLink(event)}><div className="detail-label"><Plus size={13} /> PROPOSE A LINK</div><label className="field-label" htmlFor="registry-link-target">Target record UUID</label><input id="registry-link-target" className="form-input" value={targetId} onChange={(event) => setTargetId(event.target.value)} placeholder="Select or paste another entity ID" /><div className="registry-form-row"><div><label className="field-label" htmlFor="registry-link-type">Relationship</label><input id="registry-link-type" className="form-input" value={linkType} onChange={(event) => setLinkType(event.target.value)} /></div><div><label className="field-label" htmlFor="registry-link-confidence">Confidence</label><input id="registry-link-confidence" name="confidence" className="form-input" type="number" min="0" max="1" step="0.01" defaultValue="1" /></div></div><label className="field-label" htmlFor="registry-link-method">Link method</label><input id="registry-link-method" name="method" className="form-input" required defaultValue="manual source review" /><label className="field-label" htmlFor="registry-link-note">Evidence note</label><textarea id="registry-link-note" name="evidence_note" className="registry-terms" /><button className="button button-quiet registry-submit" type="submit" disabled={busy}><Link2 size={13} />Save proposed link</button></form>
        </> : <div className="registry-detail-empty"><div><Database size={21} /></div><h3>Every record keeps its source.</h3><p>Select an entity to inspect its original fields and proposed cross-source links.</p><button className="button button-quiet" onClick={() => void loadRecords()}><RotateCcw size={13} />Refresh records</button></div>}
      </aside>
    </div>
  </section>
}
