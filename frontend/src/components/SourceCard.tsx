import { useEffect, useRef } from 'react'
import { modalityLabel } from '../lib/format'
import type { Source } from '../lib/types'
import { AuthedImage } from './AuthedImage'
import { Badge, cx } from './ui'

export function SourceCard({ s, active }: { s: Source; active: boolean }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => { if (active) ref.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }, [active])
  const visual = s.doc_type === 'screenshot' || s.doc_type === 'diagram'
  const relevance = s.rerank_score ?? s.dense_score ?? null
  const modality = modalityLabel(s.modality)

  return (
    <div ref={ref} className={cx('rounded-lg border p-3 text-sm transition',
      active ? 'border-indigo-500 ring-2 ring-indigo-200 dark:ring-indigo-900' : 'border-slate-200 dark:border-slate-700')}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded bg-indigo-600 px-1.5 text-xs font-bold text-white">{s.n}</span>
        <span className="font-medium break-all">{s.filename}</span>
        {s.cited && <Badge tone="green">cited</Badge>}
        <Badge>{s.doc_type}</Badge>
        {modality && <Badge tone="violet">{modality}</Badge>}
      </div>
      {s.heading && <div className="mt-1 text-xs text-slate-500">{s.heading}{s.page ? ` · p.${s.page}` : ''}</div>}
      {relevance !== null && <div className="mt-1 text-xs text-slate-500">relevance {relevance.toFixed(3)}</div>}
      {visual && <AuthedImage documentId={s.document_id} alt={s.filename} className="mt-2 max-h-40 rounded border border-slate-200 dark:border-slate-700" />}
      <p className="mt-2 line-clamp-4 text-xs text-slate-600 dark:text-slate-400">{s.snippet}</p>
    </div>
  )
}
