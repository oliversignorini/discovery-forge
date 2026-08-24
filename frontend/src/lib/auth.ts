const ACCESS_TOKEN_KEY = 'df.accessToken'
const REFRESH_TOKEN_KEY = 'df.refreshToken'

export interface JwtPayload {
  user_id?: number
  username?: string
  exp?: number
  [key: string]: unknown
}

function decodeJwt(token: string): JwtPayload | null {
  try {
    const [, payload] = token.split('.')
    if (!payload) return null
    const json = atob(payload.replace(/-/g, '+').replace(/_/g, '/'))
    return JSON.parse(json) as JwtPayload
  } catch {
    return null
  }
}

export const auth = {
  getAccessToken(): string | null {
    return localStorage.getItem(ACCESS_TOKEN_KEY)
  },
  getRefreshToken(): string | null {
    return localStorage.getItem(REFRESH_TOKEN_KEY)
  },
  setTokens(access: string, refresh: string) {
    localStorage.setItem(ACCESS_TOKEN_KEY, access)
    localStorage.setItem(REFRESH_TOKEN_KEY, refresh)
  },
  setAccessToken(access: string) {
    localStorage.setItem(ACCESS_TOKEN_KEY, access)
  },
  clear() {
    localStorage.removeItem(ACCESS_TOKEN_KEY)
    localStorage.removeItem(REFRESH_TOKEN_KEY)
  },
  isAuthenticated(): boolean {
    const token = auth.getAccessToken()
    if (!token) return false
    const payload = decodeJwt(token)
    if (!payload?.exp) return true
    return payload.exp * 1000 > Date.now()
  },
  currentUser(): JwtPayload | null {
    const token = auth.getAccessToken()
    return token ? decodeJwt(token) : null
  },
}
