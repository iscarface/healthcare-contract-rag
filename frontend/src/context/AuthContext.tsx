import { createContext, useContext, useState, useCallback, type ReactNode } from 'react'
import client from '../api/client'
import type { TokenResponse } from '../types/api'

interface AuthUser {
  token: string
  email: string
}

interface AuthContextValue {
  user: AuthUser | null
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(() => {
    const token = localStorage.getItem('token')
    const email = localStorage.getItem('email')
    return token && email ? { token, email } : null
  })

  const login = useCallback(async (email: string, password: string) => {
    const { data } = await client.post<TokenResponse>('/auth/login', { email, password })
    localStorage.setItem('token', data.access_token)
    localStorage.setItem('email', email)
    setUser({ token: data.access_token, email })
  }, [])

  const register = useCallback(async (email: string, password: string) => {
    const { data } = await client.post<TokenResponse>('/auth/register', { email, password })
    localStorage.setItem('token', data.access_token)
    localStorage.setItem('email', email)
    setUser({ token: data.access_token, email })
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem('token')
    localStorage.removeItem('email')
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
