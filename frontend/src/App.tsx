import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import type { ReactNode } from 'react'
import { AuthProvider, useAuth } from './lib/auth'
import type { Role } from './lib/types'
import Layout from './components/Layout'
import Login from './pages/Login'
import Chat from './pages/Chat'
import Documents from './pages/Documents'
import Inspector from './pages/Inspector'
import Investigations from './pages/Investigations'
import InvestigationDetail from './pages/InvestigationDetail'
import Admin from './pages/Admin'

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
})

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="p-8 text-sm text-slate-500">Loading…</div>
  return user ? <>{children}</> : <Navigate to="/login" replace />
}

function RequireRole({ min, children }: { min: Role; children: ReactNode }) {
  const { hasRole } = useAuth()
  return hasRole(min) ? <>{children}</> : <div className="p-8 text-sm text-slate-500">You don't have access to this page.</div>
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route element={<RequireAuth><Layout /></RequireAuth>}>
              <Route index element={<Navigate to="/chat" replace />} />
              <Route path="chat" element={<Chat />} />
              <Route path="documents" element={<Documents />} />
              <Route path="inspector" element={<Inspector />} />
              <Route path="investigations" element={<Investigations />} />
              <Route path="investigations/:id" element={<InvestigationDetail />} />
              <Route path="admin" element={<RequireRole min="admin"><Admin /></RequireRole>} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  )
}
