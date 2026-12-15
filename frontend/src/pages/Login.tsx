import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { Button, Card, ErrorBox, Spinner, cx, inputCls } from '../components/ui'
import { useAuth } from '../lib/auth'

export default function Login() {
  const { user, login, signup } = useAuth()
  const navigate = useNavigate()
  const [mode, setMode] = useState<'login' | 'signup'>('login')
  const [orgName, setOrgName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  if (user) return <Navigate to="/" replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (mode === 'login') await login(email, password)
      else await signup(orgName, email, password)
      navigate('/')
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <div className="mb-1 text-xl font-bold text-indigo-600">◆ OpsMind AI</div>
        <p className="mb-4 text-sm text-slate-500">Incident intelligence for your runbooks, logs and dashboards.</p>
        <div className="mb-4 grid grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1 text-sm dark:bg-slate-800">
          {(['login', 'signup'] as const).map((m) => (
            <button key={m} type="button" onClick={() => setMode(m)}
              className={cx('rounded-md py-1.5 font-medium', mode === m ? 'bg-white shadow dark:bg-slate-700' : 'text-slate-500')}>
              {m === 'login' ? 'Sign in' : 'Create organization'}
            </button>
          ))}
        </div>
        <form onSubmit={submit} className="space-y-3">
          {mode === 'signup' && <input className={inputCls} placeholder="Organization name" value={orgName} onChange={(e) => setOrgName(e.target.value)} required minLength={2} />}
          <input className={inputCls} type="email" placeholder="Email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <input className={inputCls} type="password" placeholder={mode === 'signup' ? 'Password (10+ characters)' : 'Password'}
            autoComplete={mode === 'signup' ? 'new-password' : 'current-password'} value={password} onChange={(e) => setPassword(e.target.value)} required minLength={mode === 'signup' ? 10 : 1} />
          <ErrorBox error={error} />
          <Button type="submit" className="w-full" disabled={busy}>{busy && <Spinner />}{mode === 'login' ? 'Sign in' : 'Create and sign in'}</Button>
        </form>
      </Card>
    </div>
  )
}
