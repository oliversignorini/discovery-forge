import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { apiClient } from '@/lib/api-client'
import { auth } from '@/lib/auth'
import type { components } from '@/api/schema'

type Role = components['schemas']['RolesEnum']

interface AuthContextValue {
  isAuthenticated: boolean
  username: string | null
  /** Roles for the current user, or null while still loading after a fresh login/refresh. */
  roles: Role[] | null
  hasRole: (...roles: Role[]) => boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [isAuthenticated, setIsAuthenticated] = useState(() => auth.isAuthenticated())
  const [roles, setRoles] = useState<Role[] | null>(null)

  useEffect(() => {
    if (!isAuthenticated) {
      setRoles(null)
      return
    }
    let cancelled = false
    apiClient.GET('/api/auth/me/', {}).then(({ data }) => {
      if (!cancelled) setRoles((data?.roles as Role[] | undefined) ?? [])
    })
    return () => {
      cancelled = true
    }
  }, [isAuthenticated])

  const login = useCallback(async (username: string, password: string) => {
    const { data, error } = await apiClient.POST('/api/auth/token/', {
      body: { username, password },
    })
    if (error || !data) {
      throw new Error('Invalid username or password')
    }
    auth.setTokens(data.access, data.refresh)
    setIsAuthenticated(true)
  }, [])

  const logout = useCallback(() => {
    auth.clear()
    setIsAuthenticated(false)
    setRoles(null)
  }, [])

  const hasRole = useCallback((...check: Role[]) => (roles ?? []).some((r) => check.includes(r)), [roles])

  const value = useMemo<AuthContextValue>(
    () => ({
      isAuthenticated,
      username: auth.currentUser()?.username ?? null,
      roles,
      hasRole,
      login,
      logout,
    }),
    [isAuthenticated, roles, hasRole, login, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
