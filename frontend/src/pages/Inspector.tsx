import { useState, type FormEvent } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Badge, Button, Card, ErrorBox, PageHeader, ScoreBar, Spinner, cx, inputCls } from '../components/ui'
import { api } from '../lib/api'
import { modalityLabel } from '../lib/format'
import type { RetrievedEvidence } from '../lib/types'

const DOC_TYPES = ['runbook', 'incident_report', 'architecture_doc', 'code', 'log', 'screenshot', 'diagram', 'other']
const toIso = (v: string) => (v ? new Date(v).toISOString() : null)

export default function Inspector() {
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState('')
  const [rerank, setRerank] = useState('')
  const [topK, setTopK] = useState(5)
  const [types, setTypes] = useState<string[]>([])
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [showContext, setShowContext] = useState<Record<string, boolean>>({})
  const [elapsed, setElapsed] = useState<number | null>(null)

  const search = useMutation({
    mutationFn: async () => {
      const start = performance.now()
      const data = await api<RetrievedEvidence[]>('/retrieval/search', {
        method: 'POST',
        json: {
          query, top_k: topK, doc_types: types.length ? types : null,
          mode: mode || null, rerank: rerank === '' ? null : rerank === 'on',
          time_from: toIso(from), time_to: toIso(to),
        },
      })
      setElapsed(Math.round(performance.now() - start))
      return data
    },
  })

  function submit(e: FormEvent) { e.preventDefault(); if (query.trim().length >= 2) search.mutate() }

  return (
    <div>
      <PageHeader title="Retrieval Inspector" subtitle="See exactly what the retriever returns and why: scores per method, with no LLM involved." />
      <Card className="mb-5">
        <form onSubmit={submit} className="space-y-3">
          <input className={inputCls} placeholder="Query, e.g. ERR_CONNECTION_REFUSED or “why is payment returning 503”" value={query} onChange={(e) => setQuery(e.target.value)} />
          <div className="flex flex-wrap items-end gap-3 text-sm">
            <label>Mode<select className={cx(inputCls, 'mt-1')} value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="">default</option><option>dense</option><option>sparse</option><option>hybrid</option></select></label>
            <label>Reranker<select className={cx(inputCls, 'mt-1')} value={rerank} onChange={(e) => setRerank(e.target.value)}>
              <option value="">default</option><option value="on">on</option><option value="off">off</option></select></label>
            <label>Top K<input type="number" min={1} max={20} className={cx(inputCls, 'mt-1 w-20')} value={topK} onChange={(e) => setTopK(Number(e.target.value))} /></label>
            <label>From<input type="datetime-local" className={cx(inputCls, 'mt-1')} value={from} onChange={(e) => setFrom(e.target.value)} /></label>
            <label>To<input type="datetime-local" className={cx(inputCls, 'mt-1')} value={to} onChange={(e) => setTo(e.target.value)} /></label>
            <Button type="submit" disabled={search.isPending}>{search.isPending && <Spinner />}Search</Button>
          </div>
          <div className="flex flex-wrap gap-1">
            {DOC_TYPES.map((t) => (
              <button key={t} type="button" onClick={() => setTypes((c) => c.includes(t) ? c.filter((x) => x !== t) : [...c, t])}
                className={cx('rounded-full border px-2.5 py-0.5 text-xs', types.includes(t) ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300' : 'border-slate-300 text-slate-500 dark:border-slate-700')}>{t}</button>
            ))}
          </div>
          <p className="text-xs text-slate-500">Time window (local time) only affects log chunks; documents without timestamps always pass.</p>
        </form>
      </Card>

      <ErrorBox error={search.error} />
      {search.data && (
        <div className="space-y-3">
          <div className="text-sm text-slate-500">{search.data.length} results{elapsed !== null && ` · ${elapsed} ms`}</div>
          {search.data.length === 0 && <Card className="text-sm text-slate-500">No relevant results.</Card>}
          {search.data.map((e) => {
            const modality = modalityLabel(e.meta.modality)
            const expanded = showContext[e.chunk_id]
            return (
              <Card key={e.chunk_id}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-indigo-600 px-1.5 text-xs font-bold text-white">{e.n}</span>
                  <span className="font-medium break-all">{e.filename}</span>
                  <Badge>{e.doc_type}</Badge>{modality && <Badge tone="violet">{modality}</Badge>}
                  {e.parent_id && <Badge tone="blue">child → parent</Badge>}
                  {typeof e.meta.ts_start === 'string' && <Badge tone="gray">{e.meta.ts_start}</Badge>}
                </div>
                {e.heading && <div className="mt-1 text-xs text-slate-500">{e.heading}{e.page ? ` · p.${e.page}` : ''}</div>}
                <div className="mt-2 flex flex-wrap gap-x-6 gap-y-1">
                  <ScoreBar label="dense" value={e.dense_score} />
                  <ScoreBar label="rerank" value={e.rerank_score} />
                  {e.sparse_score !== null && <div className="text-xs"><span className="mr-2 text-slate-500">bm25</span><span className="tabular-nums">{e.sparse_score.toFixed(2)}</span></div>}
                  <div className="text-xs"><span className="mr-2 text-slate-500">final</span><span className="tabular-nums">{e.score.toFixed(4)}</span></div>
                </div>
                <div className="mt-2 flex gap-3 text-xs">
                  <button type="button" className={cx(!expanded && 'font-semibold text-indigo-600')} onClick={() => setShowContext({ ...showContext, [e.chunk_id]: false })}>Matched text</button>
                  <button type="button" className={cx(expanded && 'font-semibold text-indigo-600')} onClick={() => setShowContext({ ...showContext, [e.chunk_id]: true })}>Context sent to the LLM</button>
                </div>
                <pre className="mt-1 max-h-60 overflow-auto whitespace-pre-wrap break-words rounded bg-slate-50 p-2 font-mono text-xs dark:bg-slate-800">{expanded ? e.context : e.matched_text}</pre>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
