import { useState, type FormEvent } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { Badge, Button, Card, ErrorBox, PageHeader, Spinner, cx, inputCls } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { confidenceTone, fmtDate, statusTone } from '../lib/format'
import type { Investigation } from '../lib/types'

const toIso = (v: string) => (v ? new Date(v).toISOString() : null)

export default function Investigations() {
  const { hasRole } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ title: '', description: '', service: '', severity: '', from: '', to: '' })

  const list = useQuery({
    queryKey: ['investigations'],
    queryFn: () => api<Investigation[]>('/investigations?limit=50'),
    refetchInterval: (q) => (q.state.data?.some((i) => i.status === 'queued' || i.status === 'running') ? 3000 : false),
  })
  const create = useMutation({
    mutationFn: () => api<Investigation>('/investigations', {
      method: 'POST',
      json: { title: form.title, description: form.description, service: form.service || null,
              severity: form.severity || null, time_from: toIso(form.from), time_to: toIso(form.to) },
    }),
    onSuccess: (inv) => navigate(`/investigations/${inv.id}`),
  })
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })
  function submit(e: FormEvent) { e.preventDefault(); create.mutate() }

  return (
    <div>
      <PageHeader title="Investigations" subtitle="Start from an alert. The agent forms hypotheses, gathers evidence and reports a root cause. It never executes anything."
        actions={hasRole('engineer') && <Button onClick={() => setOpen(!open)}>{open ? 'Cancel' : 'New investigation'}</Button>} />

      {open && (
        <Card className="mb-5">
          <form onSubmit={submit} className="grid gap-3 md:grid-cols-2">
            <input className={cx(inputCls, 'md:col-span-2')} placeholder="Alert title, e.g. payment-service HTTP 503 error rate above 5%" value={form.title} onChange={set('title')} required minLength={5} />
            <textarea className={cx(inputCls, 'md:col-span-2')} rows={3} placeholder="What's happening? Symptoms, affected users, recent changes…" value={form.description} onChange={set('description')} />
            <input className={inputCls} placeholder="Service (optional)" value={form.service} onChange={set('service')} />
            <select className={inputCls} value={form.severity} onChange={set('severity')}>
              <option value="">Severity (optional)</option>{['SEV-1', 'SEV-2', 'SEV-3', 'SEV-4'].map((s) => <option key={s}>{s}</option>)}
            </select>
            <label className="text-sm">From (local time)<input type="datetime-local" className={cx(inputCls, 'mt-1')} value={form.from} onChange={set('from')} /></label>
            <label className="text-sm">To (local time)<input type="datetime-local" className={cx(inputCls, 'mt-1')} value={form.to} onChange={set('to')} /></label>
            <div className="md:col-span-2"><ErrorBox error={create.error} /></div>
            <div className="md:col-span-2 flex items-center gap-3">
              <Button type="submit" disabled={create.isPending}>{create.isPending && <Spinner />}Start investigation</Button>
              <span className="text-xs text-slate-500">A time window lets the agent search logs from that period. It can take several minutes on a local model.</span>
            </div>
          </form>
        </Card>
      )}

      <ErrorBox error={list.error} />
      <div className="space-y-2">
        {list.data?.length === 0 && <Card className="text-center text-sm text-slate-500">No investigations yet.</Card>}
        {list.data?.map((inv) => (
          <Link key={inv.id} to={`/investigations/${inv.id}`}>
            <Card className="mb-2 transition hover:border-indigo-400">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{inv.alert.title}</span>
                <Badge tone={statusTone(inv.status)}>{(inv.status === 'running' || inv.status === 'queued') && <Spinner />}&nbsp;{inv.status}</Badge>
                {inv.report && !inv.report.undetermined && <Badge tone={confidenceTone(inv.report.root_cause.confidence)}>{inv.report.root_cause.confidence} confidence</Badge>}
                {inv.report?.undetermined && <Badge tone="amber">undetermined</Badge>}
                <span className="ml-auto text-xs text-slate-500">{fmtDate(inv.created_at)}</span>
              </div>
              {inv.report?.root_cause.statement && <p className="mt-1 line-clamp-2 text-sm text-slate-600 dark:text-slate-400">{inv.report.root_cause.statement}</p>}
            </Card>
          </Link>
        ))}
      </div>
    </div>
  )
}
