import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Badge, Button, Card, ErrorBox, Modal, PageHeader, Spinner, cx, inputCls } from '../components/ui'
import { api, apiFetch } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtBytes, fmtDate, modalityLabel, statusTone } from '../lib/format'
import { useDebounced } from '../lib/hooks'
import type { ChunkOut, DocumentOut } from '../lib/types'

const DOC_TYPES = ['runbook', 'incident_report', 'architecture_doc', 'code', 'log', 'screenshot', 'diagram', 'other']
const STRATEGIES = ['auto', 'fixed', 'recursive', 'semantic', 'parent_child', 'structure_aware']
const ACTIVE = ['queued', 'parsing', 'indexing']

interface UploadResult { name: string; status: 'created' | 'duplicate' | 'error'; message?: string }

function ChunksModal({ doc, onClose }: { doc: DocumentOut; onClose: () => void }) {
  const chunks = useQuery({
    queryKey: ['chunks', doc.id],
    queryFn: () => api<ChunkOut[]>(`/knowledge/documents/${doc.id}/chunks?limit=500`),
  })
  return (
    <Modal title={`Chunks · ${doc.filename}`} onClose={onClose}>
      {chunks.isLoading && <Spinner />}
      <ErrorBox error={chunks.error} />
      <div className="space-y-3">
        {chunks.data?.map((c) => {
          const modality = modalityLabel(c.meta.modality)
          return (
            <div key={c.id} className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-700">
              <div className="mb-1 flex flex-wrap gap-2">
                <Badge>#{c.chunk_index}</Badge>
                {c.is_parent && <Badge tone="blue">parent</Badge>}
                {c.parent_id && <Badge tone="gray">child</Badge>}
                {c.page && <Badge>p.{c.page}</Badge>}
                {modality && <Badge tone="violet">{modality}</Badge>}
                <span className="text-slate-500">{c.heading}</span>
              </div>
              <pre className="whitespace-pre-wrap break-words font-mono">{c.text}</pre>
            </div>
          )
        })}
      </div>
    </Modal>
  )
}

export default function Documents() {
  const { hasRole } = useAuth()
  const queryClient = useQueryClient()
  const canEdit = hasRole('engineer')
  const isAdmin = hasRole('admin')
  const [filters, setFilters] = useState({ q: '', status: '', doc_type: '' })
  const debouncedQ = useDebounced(filters.q, 300)
  const [uploadType, setUploadType] = useState('other')
  const [autoIndex, setAutoIndex] = useState(true)
  const [strategy, setStrategy] = useState('auto')
  const [results, setResults] = useState<UploadResult[]>([])
  const [uploading, setUploading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [chunksFor, setChunksFor] = useState<DocumentOut | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  const docs = useQuery({
    queryKey: ['documents', debouncedQ, filters.status, filters.doc_type],
    queryFn: () => {
      const p = new URLSearchParams({ limit: '200' })
      if (debouncedQ) p.set('q', debouncedQ)
      if (filters.status) p.set('status', filters.status)
      if (filters.doc_type) p.set('doc_type', filters.doc_type)
      return api<DocumentOut[]>(`/knowledge/documents?${p}`)
    },
    refetchInterval: (query) => (query.state.data?.some((d) => ACTIVE.includes(d.status)) ? 2000 : false),
  })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['documents'] })

  const reindex = useMutation({
    mutationFn: (id: string) => api('/knowledge/ingest', { method: 'POST', json: { document_id: id, strategy } }),
    onSuccess: refresh,
  })
  const remove = useMutation({
    mutationFn: (id: string) => api(`/knowledge/documents/${id}`, { method: 'DELETE' }),
    onSuccess: refresh,
  })

  async function uploadFiles(files: File[]) {
    if (!files.length) return
    setUploading(true)
    const out: UploadResult[] = []
    for (const file of files) {
      try {
        const form = new FormData()
        form.append('file', file)
        form.append('doc_type', uploadType)
        const res = await api<{ document: DocumentOut; duplicate: boolean }>('/documents/upload', { method: 'POST', body: form })
        out.push({ name: file.name, status: res.duplicate ? 'duplicate' : 'created' })
        if (autoIndex && !res.duplicate) {
          await api('/knowledge/ingest', { method: 'POST', json: { document_id: res.document.id, strategy } })
        }
      } catch (err) {
        out.push({ name: file.name, status: 'error', message: err instanceof Error ? err.message : 'failed' })
      }
    }
    setResults(out)
    setUploading(false)
    refresh()
  }

  async function openOriginal(doc: DocumentOut) {
    const win = window.open('about:blank', '_blank')
    const res = await apiFetch(`/knowledge/documents/${doc.id}/raw`)
    if (!res.ok || !win) { win?.close(); return }
    win.location.href = URL.createObjectURL(await res.blob())
  }

  return (
    <div>
      <PageHeader title="Documents" subtitle="Runbooks, incident reports, logs, configs, screenshots and scanned PDFs." />

      {canEdit && (
        <Card className="mb-5">
          <div
            onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => { e.preventDefault(); setDragging(false); uploadFiles([...e.dataTransfer.files]) }}
            onClick={() => fileInput.current?.click()}
            className={cx('cursor-pointer rounded-lg border-2 border-dashed p-8 text-center text-sm',
              dragging ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-950' : 'border-slate-300 dark:border-slate-600')}
          >
            {uploading ? <span className="inline-flex items-center gap-2"><Spinner /> Uploading…</span>
              : <>Drop files here or <span className="font-medium text-indigo-600">browse</span><div className="mt-1 text-xs text-slate-500">md, pdf, txt, log, html, yaml, py, … png, jpg, webp · up to 25 MB</div></>}
            <input ref={fileInput} type="file" multiple hidden onChange={(e) => { uploadFiles([...(e.target.files ?? [])]); e.target.value = '' }} />
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
            <label className="flex items-center gap-2">Type
              <select className={cx(inputCls, 'w-auto')} value={uploadType} onChange={(e) => setUploadType(e.target.value)}>
                <option value="other">auto-detect / other</option>
                {DOC_TYPES.filter((t) => t !== 'other').map((t) => <option key={t}>{t}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-2">Chunking
              <select className={cx(inputCls, 'w-auto')} value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                {STRATEGIES.map((s) => <option key={s}>{s}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={autoIndex} onChange={(e) => setAutoIndex(e.target.checked)} /> Index immediately</label>
          </div>
          {results.length > 0 && (
            <ul className="mt-3 space-y-1 text-sm">
              {results.map((r, i) => (
                <li key={i} className="flex items-center gap-2">
                  <Badge tone={r.status === 'created' ? 'green' : r.status === 'duplicate' ? 'amber' : 'red'}>{r.status}</Badge>
                  <span>{r.name}</span>{r.message && <span className="text-red-600">{r.message}</span>}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      <div className="mb-3 flex flex-wrap gap-2">
        <input className={cx(inputCls, 'max-w-xs')} placeholder="Search filename…" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
        <select className={cx(inputCls, 'w-auto')} value={filters.doc_type} onChange={(e) => setFilters({ ...filters, doc_type: e.target.value })}>
          <option value="">all types</option>{DOC_TYPES.map((t) => <option key={t}>{t}</option>)}
        </select>
        <select className={cx(inputCls, 'w-auto')} value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
          <option value="">all statuses</option>{['uploaded', 'queued', 'parsing', 'indexing', 'indexed', 'failed'].map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>

      <ErrorBox error={docs.error ?? reindex.error ?? remove.error} />
      <Card className="overflow-x-auto p-0">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-700">
            <tr><th className="p-3">File</th><th>Type</th><th>Status</th><th>Chunks</th><th>Size</th><th>Uploaded</th><th className="pr-3 text-right">Actions</th></tr>
          </thead>
          <tbody>
            {docs.isLoading && <tr><td className="p-4" colSpan={7}><Spinner /></td></tr>}
            {docs.data?.length === 0 && <tr><td className="p-6 text-center text-slate-500" colSpan={7}>No documents yet.</td></tr>}
            {docs.data?.map((d) => {
              const lowOcr = (d.parse_info?.ocr_low_confidence_pages as number[] | undefined) ?? []
              return (
                <tr key={d.id} className="border-b border-slate-100 align-top dark:border-slate-800">
                  <td className="p-3">
                    <div className="font-medium break-all">{d.filename}</div>
                    <div className="text-xs text-slate-500">v{d.version}{d.chunk_strategy ? ` · ${d.chunk_strategy}` : ''}</div>
                    {d.status === 'failed' && d.error && <div className="mt-1 max-w-xs text-xs text-red-600">{d.error}</div>}
                    {lowOcr.length > 0 && <div className="mt-1"><Badge tone="amber">OCR low confidence p.{lowOcr.join(', ')}</Badge></div>}
                  </td>
                  <td><Badge>{d.doc_type}</Badge></td>
                  <td><Badge tone={statusTone(d.status)}>{ACTIVE.includes(d.status) && <Spinner />}&nbsp;{d.status}</Badge></td>
                  <td>{d.chunk_count ?? '—'}</td>
                  <td>{fmtBytes(d.size_bytes)}</td>
                  <td className="whitespace-nowrap text-xs">{fmtDate(d.created_at)}</td>
                  <td className="pr-3">
                    <div className="flex flex-wrap justify-end gap-1">
                      {d.status === 'indexed' && <Button variant="ghost" onClick={() => setChunksFor(d)}>Chunks</Button>}
                      {/\.(png|jpe?g|webp|pdf)$/i.test(d.filename) && <Button variant="ghost" onClick={() => openOriginal(d)}>Open</Button>}
                      {canEdit && <Button variant="secondary" disabled={ACTIVE.includes(d.status) || reindex.isPending} onClick={() => reindex.mutate(d.id)}>
                        {d.status === 'indexed' ? 'Re-index' : 'Index'}</Button>}
                      {isAdmin && <Button variant="danger" disabled={remove.isPending} onClick={() => { if (confirm(`Delete ${d.filename}? This removes its index entries too.`)) remove.mutate(d.id) }}>Delete</Button>}
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </Card>
      {chunksFor && <ChunksModal doc={chunksFor} onClose={() => setChunksFor(null)} />}
    </div>
  )
}
