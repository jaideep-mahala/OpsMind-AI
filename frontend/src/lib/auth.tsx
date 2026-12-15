import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, refreshSession, setAccessToken, setAuthLostHandler } from './api'
import { ROLE_ORDER, type Role, type TokenResponse, type User } from './types'

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  signup: (orgName: string, email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  hasRole: (min: Role) => boolean
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setAuthLostHandler(() => { queryClient.clear(); setUser(null) })
    refreshSession().then((data) => { if (data) setUser(data.user) }).finally(() => setLoading(false))
    return () => setAuthLostHandler(null)
  }, [queryClient])

  const start = useCallback((data: TokenResponse) => {
    queryClient.clear()                       // never show one user's cached data to the next
    setAccessToken(data.access_token)
    setUser(data.user)
  }, [queryClient])

  const login = useCallback(async (email: string, password: string) => {
    start(await api<TokenResponse>('/auth/login', { method: 'POST', json: { email, password } }))
  }, [start])

  const signup = useCallback(async (orgName: string, email: string, password: string) => {
    start(await api<TokenResponse>('/auth/signup', { method: 'POST', json: { org_name: orgName, email, password } }))
  }, [start])

  const logout = useCallback(async () => {
    try { await api('/auth/logout', { method: 'POST' }) } finally {
      setAccessToken(null)
      queryClient.clear()
      setUser(null)
    }
  }, [queryClient])

  const value = useMemo<AuthState>(() => ({
    user, loading, login, signup, logout,
    hasRole: (min) => !!user && ROLE_ORDER[user.role] >= ROLE_ORDER[min],
  }), [user, loading, login, signup, logout])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
