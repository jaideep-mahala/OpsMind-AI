import type { TokenResponse } from './types'

let accessToken: string | null = null
let refreshPromise: Promise<TokenResponse | null> | null = null
let onAuthLost: (() => void) | null = null

export function setAccessToken(token: string | null) { accessToken = token }
export function setAuthLostHandler(fn: (() => void) | null) { onAuthLost = fn }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function parseError(res: Response): Promise<ApiError> {
  let message = res.statusText || `HTTP ${res.status}`
  try {
    const body = await res.json()
    message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body)
  } catch { /* body was not JSON */ }
  return new ApiError(res.status, message)
}

/** One refresh at a time: concurrent callers share the same request. */
export function refreshSession(): Promise<TokenResponse | null> {
  if (!refreshPromise) {
    refreshPromise = fetch('/api/v1/auth/refresh', { method: 'POST', credentials: 'include' })
      .then(async (res) => {
        if (!res.ok) return null
        const data = (await res.json()) as TokenResponse
        accessToken = data.access_token
        return data
      })
      .catch(() => null)
      .finally(() => { refreshPromise = null })
  }
  return refreshPromise
}

function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers)
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  return fetch(`/api/v1${path}`, { ...init, headers, credentials: 'include' })
}

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  let res = await send(path, init)
  if (res.status === 401 && !path.startsWith('/auth/')) {
    const refreshed = await refreshSession()
    if (refreshed) {
      res = await send(path, init)
    } else {
      accessToken = null
      onAuthLost?.()
    }
  }
  return res
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init
  const headers = new Headers(rest.headers)
  let body = rest.body
  if (json !== undefined) {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(json)
  }
  const res = await apiFetch(path, { ...rest, headers, body })
  if (!res.ok) throw await parseError(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}
