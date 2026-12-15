import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Badge, Button, Card, ErrorBox, PageHeader, Spinner, cx, inputCls } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate } from '../lib/format'
import type { AuditEntry, Role, User } from '../lib/types'

function Users() {
  const { user: me } = useAuth()
  const queryClient = useQueryClient()
  const [form, setForm] = useState({ email: '', password: '', role: 'viewer' as Role })
  const users = useQuery({ queryKey: ['users'], queryFn: () => api<User[]>('/admin/users') })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['users'] })
  const create = useMutation({
    mutationFn: () => api('/admin/users', { method: 'POST', json: form }),
    onSuccess: () => { setForm({ email: '', password: '', role: 'viewer' }); refresh() },
  })
  const update = useMutation({
    mutationFn: ({ id, body }: { id: string; body: { role?: Role; is_active?: boolean } }) => api(`/admin/users/${id}`, { method: 'PATCH', json: body }),
    onSuccess: refresh,
  })
  function submit(e: FormEvent) { e.preventDefault(); create.mutate() }

  return (
    <div className="space-y-4">
      <Card>
        <h2 className="mb-3 font-semibold">Add a user</h2>
        <form onSubmit={submit} className="flex flex-wrap gap-2">
          <input className={cx(inputCls, 'max-w-xs')} type="email" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
          <input className={cx(inputCls, 'max-w-xs')} type="password" placeholder="Temporary password (10+ chars)" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required minLength={10} />
          <select className={cx(inputCls, 'w-auto')} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
            <option>viewer</option><option>engineer</option><option>admin</option></select>
          <Button type="submit" disabled={create.isPending}>Add</Button>
        </form>
        <div className="mt-2 text-xs text-slate-500">viewer: read and ask · engineer: upload, index, investigate, approve · admin: everything, including users and deletion.</div>
        <div className="mt-2"><ErrorBox error={create.error ?? update.error} /></div>
      </Card>
      <Card className="overflow-x-auto p-0">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-700"><tr><th className="p-3">Email</th><th>Role</th><th>Status</th><th /></tr></thead>
          <tbody>
            {users.isLoading && <tr><td className="p-4" colSpan={4}><Spinner /></td></tr>}
            {users.data?.map((u) => (
              <tr key={u.id} className="border-b border-slate-100 dark:border-slate-800">
                <td className="p-3">{u.email}{u.id === me?.id && <Badge tone="blue">you</Badge>}</td>
                <td><select className={cx(inputCls, 'w-auto py-1')} value={u.role} disabled={u.id === me?.id}
                  onChange={(e) => update.mutate({ id: u.id, body: { role: e.target.value as Role } })}><option>viewer</option><option>engineer</option><option>admin</option></select></td>
                <td><Badge tone={u.is_active ? 'green' : 'red'}>{u.is_active ? 'active' : 'disabled'}</Badge></td>
                <td className="pr-3 text-right">{u.id !== me?.id && <Button variant="secondary" onClick={() => update.mutate({ id: u.id, body: { is_active: !u.is_active } })}>{u.is_active ? 'Disable' : 'Enable'}</Button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

function Audit() {
  const [action, setAction] = useState('')
  const log = useQuery({
    queryKey: ['audit', action],
    queryFn: () => api<AuditEntry[]>(`/admin/audit?limit=100${action ? `&action=${action}` : ''}`),
  })
  return (
    <div className="space-y-3">
      <select className={cx(inputCls, 'w-auto')} value={action} onChange={(e) => setAction(e.target.value)}>
        <option value="">all actions</option>
        {['login', 'login_failed', 'signup', 'document_uploaded', 'document_ingest_queued', 'document_deleted', 'investigation_started', 'action_decision', 'user_created', 'user_updated'].map((a) => <option key={a}>{a}</option>)}
      </select>
      <ErrorBox error={log.error} />
      <Card className="overflow-x-auto p-0">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 uppercase text-slate-500 dark:border-slate-700"><tr><th className="p-3">When</th><th>User</th><th>Action</th><th>Resource</th><th>IP</th><th>Detail</th></tr></thead>
          <tbody>
            {log.isLoading && <tr><td className="p-4" colSpan={6}><Spinner /></td></tr>}
            {log.data?.map((e) => (
              <tr key={e.id} className="border-b border-slate-100 align-top dark:border-slate-800">
                <td className="whitespace-nowrap p-3">{fmtDate(e.created_at)}</td><td>{e.user_email ?? '—'}</td>
                <td><Badge tone={e.action === 'login_failed' ? 'red' : 'gray'}>{e.action}</Badge></td>
                <td>{e.resource_type ?? ''} <span className="text-slate-400">{e.resource_id?.slice(0, 8)}</span></td><td>{e.ip}</td>
                <td className="max-w-xs truncate font-mono" title={JSON.stringify(e.detail)}>{JSON.stringify(e.detail)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

export default function Admin() {
  const [tab, setTab] = useState<'users' | 'audit'>('users')
  return (
    <div>
      <PageHeader title="Admin" subtitle="Users, roles and the audit trail for your organization." />
      <div className="mb-4 flex gap-1">
        {(['users', 'audit'] as const).map((t) => (
          <Button key={t} variant={tab === t ? 'primary' : 'secondary'} onClick={() => setTab(t)}>{t === 'users' ? 'Users' : 'Audit log'}</Button>
        ))}
      </div>
      {tab === 'users' ? <Users /> : <Audit />}
    </div>
  )
}
