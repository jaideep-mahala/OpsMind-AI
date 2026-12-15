import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { AuthedImage } from '../components/AuthedImage'
import { Badge, Button, Card, ErrorBox, PageHeader, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { confidenceTone, fmtDate, modalityLabel, riskTone, statusTone } from '../lib/format'
import type { EvidenceItem, Investigation, TraceEvent } from '../lib/types'

function traceText(e: TraceEvent): string {
  switch (e.node) {
    case 'triage': return `Initial search · ${e.tool}("${e.query}") → ${e.found?.length ? e.found.join(', ') : 'nothing relevant'}`
    case 'investigate': return `${e.hypothesis ?? ''} ${e.tool}("${e.query}") → ${e.found?.length ? e.found.join(', ') : 'nothing relevant'}`
    case 'hypothesize': return `Hypotheses: ${e.hypotheses?.map((h) => `${h.id} ${h.statement}`).join(' · ')}`
    case 'evaluate': return `Evaluated: ${e.results?.map((r) => `${r.id}=${r.status}`).join(', ')}`
    case 'report': return 'Drafted the report'
    case 'guard': return `Verified citations and risk levels${e.warnings?.length ? ` · ${e.warnings.join(', ')}` : ''}`
    default: return e.node
  }
}

function EvidenceCard({ id, e }: { id: string; e: EvidenceItem }) {
  const visual = e.doc_type === 'screenshot' || e.doc_type === 'diagram'
  const modality = modalityLabel(e.meta.modality)
  return (
    <div className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-700">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded bg-slate-700 px-1.5 font-bold text-white">{id}</span>
        <span className="font-medium break-all">{e.filename}</span><Badge>{e.doc_type}</Badge>
        {modality && <Badge tone="violet">{modality}</Badge>}
      </div>
      {e.heading && <div className="mt-1 text-slate-500">{e.heading}</div>}
      {visual && <AuthedImage documentId={e.document_id} alt={e.filename} className="mt-2 max-h-40 rounded border border-slate-200 dark:border-slate-700" />}
      <p className="mt-1 line-clamp-3 text-slate-600 dark:text-slate-400">{e.text}</p>
    </div>
  )
}

export default function InvestigationDetail() {
  const { id = '' } = useParams()
  const { hasRole } = useAuth()
  const queryClient = useQueryClient()
  const key = ['investigation', id]

  const inv = useQuery({
    queryKey: key,
    queryFn: () => api<Investigation>(`/investigations/${id}`),
    refetchInterval: (q) => (q.state.data && ['queued', 'running'].includes(q.state.data.status) ? 2000 : false),
  })
  const decide = useMutation({
    mutationFn: ({ index, decision }: { index: number; decision: 'approved' | 'rejected' }) =>
      api(`/investigations/${id}/actions/${index}/decision`, { method: 'POST', json: { decision } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  })

  if (inv.isLoading) return <Spinner />
  if (inv.error || !inv.data) return <ErrorBox error={inv.error ?? 'Not found'} />
  const d = inv.data
  const r = d.report
  const running = d.status === 'queued' || d.status === 'running'
  const hypotheses = r?.hypotheses ?? d.hypotheses
  const decisionFor = (i: number) => d.decisions.find((x) => x.action_index === i)

  return (
    <div className="space-y-5">
      <Link to="/investigations" className="text-sm text-indigo-600">← All investigations</Link>
      <PageHeader title={d.alert.title}
        subtitle={[d.alert.description, d.alert.service, d.alert.severity].filter(Boolean).join(' · ')}
        actions={<Badge tone={statusTone(d.status)}>{running && <Spinner />}&nbsp;{d.status}</Badge>} />
      {d.error && <ErrorBox error={d.error} />}

      <Card>
        <h2 className="mb-2 font-semibold">Agent trace</h2>
        {d.trace.length === 0 && <p className="text-sm text-slate-500">Waiting for the agent worker to pick this up…</p>}
        <ol className="space-y-1 text-sm">
          {d.trace.map((e, i) => (
            <li key={i} className="flex gap-3"><span className="w-12 shrink-0 text-right text-xs tabular-nums text-slate-400">{e.t !== undefined ? `${Math.round(e.t)}s` : ''}</span><span>{traceText(e)}</span></li>
          ))}
          {running && <li className="flex items-center gap-2 text-slate-500"><Spinner /> working…</li>}
        </ol>
      </Card>

      {hypotheses.length > 0 && (
        <div>
          <h2 className="mb-2 font-semibold">Hypotheses</h2>
          <div className="grid gap-3 md:grid-cols-3">
            {hypotheses.map((h) => (
              <Card key={h.id}>
                <div className="mb-1 flex items-center gap-2"><Badge>{h.id}</Badge><Badge tone={statusTone(h.status)}>{h.status}</Badge></div>
                <p className="text-sm font-medium">{h.statement}</p>
                {h.reasoning && <p className="mt-1 text-xs text-slate-500">{h.reasoning}</p>}
                {h.supporting?.length > 0 && <div className="mt-2 flex flex-wrap gap-1">{h.supporting.map((s) => <Badge key={s} tone="green">{s}</Badge>)}</div>}
              </Card>
            ))}
          </div>
        </div>
      )}

      {r && (
        <>
          <Card>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <h2 className="font-semibold">{r.undetermined ? 'Root cause undetermined' : 'Root cause'}</h2>
              {!r.undetermined && <Badge tone={confidenceTone(r.root_cause.confidence)}>{r.root_cause.confidence} confidence</Badge>}
              {r.warnings.map((w) => <Badge key={w} tone="amber">{w}</Badge>)}
              <span className="ml-auto text-xs text-slate-500">stopped: {r.stop_reason}</span>
            </div>
            <p className="text-sm">{r.root_cause.statement ?? 'No hypothesis was supported by the evidence found.'}</p>
            {r.root_cause.evidence_ids.length > 0 && <div className="mt-2 flex flex-wrap gap-1 text-xs">Evidence: {r.root_cause.evidence_ids.map((e) => <Badge key={e} tone="green">{e}</Badge>)}</div>}
            {r.summary && <p className="mt-3 whitespace-pre-wrap text-sm text-slate-600 dark:text-slate-400">{r.summary}</p>}
            {r.contributing_factors.length > 0 && <ul className="mt-2 list-disc pl-5 text-sm">{r.contributing_factors.map((c, i) => <li key={i}>{c}</li>)}</ul>}
          </Card>

          <Card>
            <h2 className="mb-1 font-semibold">Recommended actions</h2>
            <p className="mb-3 text-xs text-slate-500">Nothing here is executed. Approve or reject records your decision for the team.</p>
            {r.recommended_actions.length === 0 && <p className="text-sm text-slate-500">No actions were proposed.</p>}
            <div className="space-y-2">
              {r.recommended_actions.map((a) => {
                const dec = decisionFor(a.index)
                return (
                  <div key={a.index} className="flex flex-wrap items-start gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
                    <span className="text-sm font-bold text-slate-400">{a.index + 1}</span>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm">{a.description}</p>
                      <div className="mt-1 flex flex-wrap items-center gap-1 text-xs">
                        <Badge tone={riskTone(a.risk)}>{a.risk} risk</Badge>
                        {a.evidence_ids.map((e) => <Badge key={e}>{e}</Badge>)}
                        {dec && <Badge tone={statusTone(dec.decision)}>{dec.decision} by {dec.decided_by}</Badge>}
                      </div>
                    </div>
                    {hasRole('engineer') && (
                      <div className="flex gap-1">
                        <Button variant="secondary" disabled={decide.isPending} onClick={() => decide.mutate({ index: a.index, decision: 'approved' })}>Approve</Button>
                        <Button variant="ghost" disabled={decide.isPending} onClick={() => decide.mutate({ index: a.index, decision: 'rejected' })}>Reject</Button>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
            <ErrorBox error={decide.error} />
          </Card>

          {r.open_questions.length > 0 && (
            <Card><h2 className="mb-1 font-semibold">Open questions</h2><ul className="list-disc pl-5 text-sm">{r.open_questions.map((q, i) => <li key={i}>{q}</li>)}</ul></Card>
          )}
          {Object.keys(r.evidence).length > 0 && (
            <div>
              <h2 className="mb-2 font-semibold">Evidence</h2>
              <div className="grid gap-2 md:grid-cols-2">{Object.entries(r.evidence).map(([eid, e]) => <EvidenceCard key={eid} id={eid} e={e} />)}</div>
            </div>
          )}
        </>
      )}

      <p className="text-xs text-slate-500">
        {d.model && `model ${d.model} · `}{d.metrics.llm_calls ?? 0} LLM calls · {d.metrics.tool_calls ?? 0} searches · started {fmtDate(d.started_at)}
      </p>
    </div>
  )
}
