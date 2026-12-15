import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { Badge, Button, cx } from './ui'

const items = [
  { to: '/chat', label: 'Ask OpsMind', icon: '💬' },
  { to: '/documents', label: 'Documents', icon: '📄' },
  { to: '/inspector', label: 'Retrieval Inspector', icon: '🔎' },
  { to: '/investigations', label: 'Investigations', icon: '🕵️' },
]

export default function Layout() {
  const { user, logout, hasRole } = useAuth()
  const navigate = useNavigate()
  const nav = hasRole('admin') ? [...items, { to: '/admin', label: 'Admin', icon: '⚙️' }] : items

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="flex shrink-0 flex-col border-b border-slate-200 bg-white p-4 md:w-60 md:border-b-0 md:border-r dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-4 text-lg font-bold text-indigo-600">◆ OpsMind AI</div>
        <nav className="flex gap-1 overflow-x-auto md:flex-col">
          {nav.map((n) => (
            <NavLink key={n.to} to={n.to}
              className={({ isActive }) => cx('whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium',
                isActive ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300'
                         : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800')}>
              <span className="mr-2">{n.icon}</span>{n.label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-4 border-t border-slate-200 pt-4 text-sm md:mt-auto dark:border-slate-800">
          <div className="truncate font-medium" title={user?.email}>{user?.email}</div>
          <div className="mt-1 flex items-center gap-2 text-xs text-slate-500">
            <Badge tone="blue">{user?.role}</Badge><span className="truncate">{user?.org_name}</span>
          </div>
          <Button variant="secondary" className="mt-3 w-full" onClick={async () => { await logout(); navigate('/login') }}>Sign out</Button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-6"><Outlet /></main>
    </div>
  )
}
