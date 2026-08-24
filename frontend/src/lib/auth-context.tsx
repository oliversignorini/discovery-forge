import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { apiClient } from '@/lib/api-client'
import { auth } from '@/lib/auth'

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
