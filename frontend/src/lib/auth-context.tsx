import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { apiClient } from '@/lib/api-client'
import { auth } from '@/lib/auth'
import type { components } from '@/api/schema'

interface AuthContextValue {
  isAuthenticated: boolean
  username: string | null
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [isAuthenticated, setIsAuthenticated] = useState(() => auth.isAuthenticated())

  const login = useCallback(async (username: string, password: string) => {
    // TokenObtainPair's generated schema marks `access`/`refresh` as required
    // because drf-spectacular reuses the same serializer for the response;
    // the request body only ever needs username/password.
    const { data, error } = await apiClient.POST('/api/auth/token/', {
      body: { username, password } as unknown as components['schemas']['TokenObtainPair'],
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
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      isAuthenticated,
      username: auth.currentUser()?.username ?? null,
      login,
      logout,
    }),
    [isAuthenticated, login, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
