import { useEffect, useRef, useState } from 'react'
import { Check, CircleAlert, FileSearch, FileText, FileUp, RotateCcw, Search, ShieldCheck, X } from 'lucide-react'

type EvidenceAnnotation = {
  annotation_id: string; page_number: number; start_offset: number; end_offset: number; quote: string
  category: string; note: string; entity_record_id: string | null; entity_name: string | null
  source_sha256: string; state: 'pending_review' | 'approved' | 'rejected'
  reviews: { decision: string; reviewer: string; note: string; created_at: string }[]
}
type EvidenceDocument = {
  document_id: string; title: string; document_type: string; original_filename: string; media_type: string
  source_url: string; data_as_of: string | null; rights_state: string; terms_label: string; sha256: string
  page_count: number; extracted_chars: number; created_at: string; entity_record_id: string | null; entity_name: string | null
}
type EvidenceDetail = EvidenceDocument & { extracted_pages: string[]; annotations: EvidenceAnnotation[] }

async function responseBody(response: Response) {
  const body = await response.json()
  if (!response.ok) {
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail || body, null, 2))
  }
  return body
}

export default function EvidenceDesk() {
  const [documents, setDocuments] = useState<EvidenceDocument[]>([])
  const [selected, setSelected] = useState<EvidenceDetail | null>(null)
  const [query, setQuery] = useState('')
  const [documentType, setDocumentType] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [pageNumber, setPageNumber] = useState(1)
  const [quote, setQuote] = useState('')
  const [startOffset, setStartOffset] = useState<number | null>(null)
  const [category, setCategory] = useState('research')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const textRef = useRef<HTMLTextAreaElement>(null)

  const loadDocuments = async () => {
    const params = new URLSearchParams({ limit: '250' })
    if (query.trim()) params.set('q', query.trim())
    if (documentType) params.set('document_type', documentType)
    const result = await responseBody(await fetch(`/api/v1/evidence-documents?${params}`))
    setDocuments(result.items)
  }

  useEffect(() => {
    let active = true
    fetch('/api/v1/evidence-documents?limit=250')
      .then(responseBody)
      .then((result) => { if (active) setDocuments(result.items) })
      .catch((caught) => { if (active) setError(caught instanceof Error ? caught.message : 'Evidence library could not be loaded.') })
    return () => { active = false }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => void loadDocuments().catch((caught) => setError(caught instanceof Error ? caught.message : 'Search failed.')), 250)
    return () => window.clearTimeout(timer)
  }, [query, documentType])

  const openDocument = async (documentId: string) => {
    setError(''); setQuote(''); setStartOffset(null); setPageNumber(1)
    try { setSelected(await responseBody(await fetch(`/api/v1/evidence-documents/${documentId}`))) }
    catch (caught) { setError(caught instanceof Error ? caught.message : 'Could not open evidence document.') }
  }

  const uploadDocument = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!file) { setError('Choose a local PDF, Markdown or UTF-8 text file.'); return }
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    form.set('file', file)
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await responseBody(await fetch('/api/v1/evidence-documents', { method: 'POST', body: form }))
      setNotice(`Added ${result.title}: ${result.page_count} page${result.page_count === 1 ? '' : 's'} extracted. The original bytes were fingerprinted and were not retained.`)
      setFile(null)
      formElement.reset()
      await loadDocuments()
      await openDocument(result.document_id)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Document extraction failed.') }
    finally { setBusy(false) }
  }

  const selectQuote = (event: React.SyntheticEvent<HTMLTextAreaElement>) => {
    const start = event.currentTarget.selectionStart
    const end = event.currentTarget.selectionEnd
    if (start === end) return
    setStartOffset(start)
    setQuote(event.currentTarget.value.slice(start, end))
  }

  const createAnnotation = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!selected || !quote.trim()) { setError('Select an exact passage from the source page first.'); return }
    setBusy(true); setError(''); setNotice('')
    try {
      const body: Record<string, unknown> = { page_number: pageNumber, quote, category, note }
      if (startOffset !== null) body.start_offset = startOffset
      const entityId = new FormData(event.currentTarget).get('entity_record_id')?.toString().trim()
      if (entityId) body.entity_record_id = entityId
      await responseBody(await fetch(`/api/v1/evidence-documents/${selected.document_id}/annotations`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      }))
      setNotice('Evidence span saved for review. The quoted text and source digest are attached to the record.')
      setQuote(''); setStartOffset(null); setNote('')
      await openDocument(selected.document_id)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Could not save evidence span.') }
    finally { setBusy(false) }
  }

  const reviewAnnotation = async (annotationId: string, decision: 'approved' | 'rejected') => {
    if (!selected) return
    setBusy(true); setError(''); setNotice('')
    try {
      await responseBody(await fetch(`/api/v1/evidence-annotations/${annotationId}/review`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision, reviewer: 'local user', note: '' }),
      }))
      await openDocument(selected.document_id)
      setNotice(`Evidence note ${decision}.`)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Could not review evidence note.') }
    finally { setBusy(false) }
  }

  const pageText = selected?.extracted_pages[pageNumber - 1] || ''

  return <section className="evidence-desk">
    {error && <div className="workflow-alert error"><CircleAlert size={15} /><pre>{error}</pre><button onClick={() => setError('')} aria-label="Dismiss error"><X size={14} /></button></div>}
    {notice && <div className="workflow-alert success"><Check size={15} /><span>{notice}</span><button onClick={() => setNotice('')} aria-label="Dismiss notice"><X size={14} /></button></div>}

    <div className="evidence-grid">
      <aside className="evidence-import panel">
        <div className="section-title"><span><FileUp size={15} /> ADD A DOCUMENT</span></div>
        <form onSubmit={(event) => void uploadDocument(event)}>
          <label className="evidence-file"><input type="file" accept=".txt,.md,.pdf,text/plain,text/markdown,application/pdf" onChange={(event) => setFile(event.target.files?.[0] || null)} /><span className="evidence-file-icon"><FileText size={17} /></span><span><strong>{file?.name || 'Choose PDF, Markdown or text'}</strong><small>15 MB max · processed on this device</small></span></label>
          <label className="field-label" htmlFor="evidence-title">Display title</label><input className="form-input" id="evidence-title" name="title" maxLength={200} placeholder="Uses the filename if blank" />
          <label className="field-label" htmlFor="evidence-type">Document type</label><select className="form-input" id="evidence-type" name="document_type" defaultValue="research"><option value="title">Title</option><option value="deal">Deal</option><option value="permit">Permit</option><option value="contract">Contract</option><option value="invoice">Invoice</option><option value="research">Research</option><option value="other">Other</option></select>
          <label className="field-label" htmlFor="evidence-url">Public source page <span>optional</span></label><input className="form-input" id="evidence-url" name="source_url" type="url" placeholder="https://…" />
          <label className="field-label" htmlFor="evidence-as-of">Document date <span>optional</span></label><input className="form-input" id="evidence-as-of" name="data_as_of" type="date" />
          <label className="field-label" htmlFor="evidence-entity">Registry entity UUID <span>optional</span></label><input className="form-input" id="evidence-entity" name="entity_record_id" maxLength={36} placeholder="Attach this document to an entity" />
          <label className="field-label" htmlFor="evidence-rights">Terms state</label><select className="form-input" id="evidence-rights" name="rights_state" defaultValue="user-provided"><option value="user-provided">User provided</option><option value="documented">Terms documented</option><option value="synthetic">Synthetic fixture</option><option value="public-record-terms-unverified">Public · terms unverified</option></select>
          <label className="field-label" htmlFor="evidence-terms">Terms / provenance note</label><textarea className="registry-terms" id="evidence-terms" name="terms_label" required maxLength={240} defaultValue="User supplied material; verify source terms before sharing or redistribution." />
          <button className="button button-primary evidence-submit" type="submit" disabled={busy}>{busy ? 'Extracting…' : <><FileUp size={14} /> Add to evidence library</>}</button>
        </form>
        <div className="registry-local-note"><ShieldCheck size={14} />The original bytes are hashed but not retained. Text and annotations stay in this local database. The rights label records your input; it does not grant permission.</div>
      </aside>

      <section className="evidence-library panel">
        <div className="registry-records-head"><div className="section-title"><span><FileSearch size={15} /> EVIDENCE LIBRARY</span><span className="register-count">{documents.length}</span></div><button className="icon-action" title="Refresh documents" onClick={() => void loadDocuments()}><RotateCcw size={14} /></button></div>
        <div className="evidence-search"><div className="input-wrap"><Search size={14} /><input aria-label="Search evidence documents" value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void loadDocuments() }} placeholder="Search title and extracted text…" /></div><select aria-label="Filter evidence documents by type" value={documentType} onChange={(event) => setDocumentType(event.target.value)}><option value="">All types</option><option value="title">Title</option><option value="deal">Deal</option><option value="permit">Permit</option><option value="contract">Contract</option><option value="invoice">Invoice</option><option value="research">Research</option><option value="other">Other</option></select></div>
        <div className="evidence-document-list">{documents.map((document) => <button className={`evidence-document-row ${selected?.document_id === document.document_id ? 'selected' : ''}`} key={document.document_id} onClick={() => void openDocument(document.document_id)}><span className="evidence-type-chip">{document.document_type}</span><strong>{document.title}</strong><small>{document.original_filename} · {document.page_count} page{document.page_count === 1 ? '' : 's'}</small><span className="evidence-document-meta">{document.rights_state}{document.entity_name ? ` · ${document.entity_name}` : ''}</span><code>{document.sha256.slice(0, 16)}…</code></button>)}{!documents.length && <div className="workflow-history-empty"><FileSearch size={18} /><span>No evidence documents yet.</span><small>Add a user-supplied text document or searchable PDF to create page anchored notes.</small></div>}</div>
      </section>

      <aside className="evidence-detail panel">
        {selected ? <>
          <div className="section-title"><span><FileText size={14} /> SOURCE DOCUMENT</span><span className="evidence-type-chip">{selected.document_type}</span></div>
          <div className="evidence-document-title"><h3>{selected.title}</h3><small>{selected.original_filename} · {selected.extracted_chars.toLocaleString()} extracted characters</small></div>
          <div className="evidence-source-card"><strong>{selected.rights_state} · {selected.data_as_of || 'No document date'}</strong><small>{selected.terms_label}</small>{selected.source_url && <a href={selected.source_url} target="_blank" rel="noreferrer">Open public source page</a>}<code>SHA-256 {selected.sha256}</code>{selected.entity_name && <small>Linked entity: {selected.entity_name}</small>}</div>
          <div className="evidence-page-head"><label className="field-label" htmlFor="evidence-page">SOURCE TEXT <span>select a passage to anchor it</span></label><select id="evidence-page" value={pageNumber} onChange={(event) => { setPageNumber(Number(event.target.value)); setQuote(''); setStartOffset(null) }}>{selected.extracted_pages.map((_, index) => <option key={index} value={index + 1}>Page {index + 1}</option>)}</select></div>
          <textarea ref={textRef} className="evidence-page-text" value={pageText} readOnly onSelect={selectQuote} aria-label={`Extracted text from page ${pageNumber}`} />
          <form className="evidence-annotation-form" onSubmit={(event) => void createAnnotation(event)}><div className="detail-label">ADD A SOURCE-ANCHORED NOTE</div><label className="field-label" htmlFor="evidence-quote">Exact selected passage</label><textarea id="evidence-quote" className="registry-terms evidence-quote" value={quote} onChange={(event) => { setQuote(event.target.value); setStartOffset(null) }} placeholder="Select text above or paste an exact quote" required /><div className="evidence-form-row"><div><label className="field-label" htmlFor="evidence-category">Category</label><select id="evidence-category" className="form-input" value={category} onChange={(event) => setCategory(event.target.value)}><option value="ownership">Ownership</option><option value="interest">Interest</option><option value="obligation">Obligation</option><option value="financial">Financial</option><option value="permit">Permit</option><option value="risk">Risk</option><option value="research">Research</option><option value="other">Other</option></select></div><div><label className="field-label" htmlFor="evidence-note-entity">Entity UUID <span>optional</span></label><input id="evidence-note-entity" className="form-input" name="entity_record_id" maxLength={36} placeholder="Registry record" /></div></div><label className="field-label" htmlFor="evidence-note">Interpretive note <span>mark it as an interpretation</span></label><textarea id="evidence-note" className="registry-terms" value={note} onChange={(event) => setNote(event.target.value)} placeholder="What should a reviewer check?" /><button className="button button-quiet evidence-submit" type="submit" disabled={busy || !quote.trim()}>Save for human review</button></form>
          <div className="evidence-annotations"><div className="detail-label">SOURCE NOTES <span>{selected.annotations.length}</span></div>{selected.annotations.map((annotation) => <article className="evidence-annotation-card" key={annotation.annotation_id}><div className="evidence-annotation-heading"><span className={`workflow-state ${annotation.state}`}>{annotation.state.replace('_', ' ')}</span><span>p. {annotation.page_number} · {annotation.category}</span></div><blockquote>{annotation.quote}</blockquote>{annotation.note && <p>{annotation.note}</p>}{annotation.entity_name && <small>Entity: {annotation.entity_name}</small>}<code>chars {annotation.start_offset}–{annotation.end_offset} · {annotation.source_sha256.slice(0, 12)}…</code>{annotation.reviews.map((review, index) => <small key={index}>Reviewed {review.decision} by {review.reviewer}{review.note ? ` · ${review.note}` : ''}</small>)}{annotation.state === 'pending_review' && <div className="registry-link-actions"><button className="button-review reject" onClick={() => void reviewAnnotation(annotation.annotation_id, 'rejected')} disabled={busy}><X size={12} /> Reject</button><button className="button-review approve" onClick={() => void reviewAnnotation(annotation.annotation_id, 'approved')} disabled={busy}><Check size={12} /> Approve</button></div>}</article>)}{!selected.annotations.length && <p className="registry-no-links">No source notes yet. Select a span of text and add an annotation.</p>}</div>
        </> : <div className="registry-detail-empty"><div><FileSearch size={21} /></div><h3>Keep the source with the note.</h3><p>Select a document to inspect extracted pages, exact quoted spans and the human review trail.</p><button className="button button-quiet" onClick={() => void loadDocuments()}><RotateCcw size={13} />Refresh documents</button></div>}
      </aside>
    </div>
  </section>
}
