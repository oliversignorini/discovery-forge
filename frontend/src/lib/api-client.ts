import createClient, { type Middleware } from 'openapi-fetch'
import type { paths } from '@/api/schema'
import { auth } from '@/lib/auth'

let refreshPromise: Promise<string | null> | null = null

async function refreshAccessToken(): Promise<string | null> {
  const refresh = auth.getRefreshToken()
  if (!refresh) return null

  if (!refreshPromise) {
    refreshPromise = fetch('/api/auth/token/refresh/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh }),
    })
      .then(async (res) => {
        if (!res.ok) return null
        const data = (await res.json()) as { access: string }
        auth.setAccessToken(data.access)
        return data.access
      })
      .catch(() => null)
      .finally(() => {
        refreshPromise = null
      })
  }

  return refreshPromise
}

const authMiddleware: Middleware = {
  async onRequest({ request }) {
    const token = auth.getAccessToken()
    if (token) {
      request.headers.set('Authorization', `Bearer ${token}`)
    }
    return request
  },
  async onResponse({ request, response }) {
    if (response.status !== 401) return response

    const newToken = await refreshAccessToken()
    if (!newToken) {
      auth.clear()
      return response
    }

    const retryRequest = request.clone()
    retryRequest.headers.set('Authorization', `Bearer ${newToken}`)
    return fetch(retryRequest)
  },
}

export const apiClient = createClient<paths>({ baseUrl: '' })
apiClient.use(authMiddleware)

/** Plain fetch wrapper for endpoints not yet in the generated schema — see docs/plans/2026-08-24-frontend-shell-report.md. */
export async function authedFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const token = auth.getAccessToken()
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  headers.set('Content-Type', 'application/json')

  let response = await fetch(input, { ...init, headers })
  if (response.status === 401) {
    const newToken = await refreshAccessToken()
    if (newToken) {
      headers.set('Authorization', `Bearer ${newToken}`)
      response = await fetch(input, { ...init, headers })
    }
  }
  return response
}
