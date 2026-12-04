import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { api } from './api'

// The backend has no tokens: login just returns the user. The demo keeps that user in
// localStorage and passes its id to the history/search endpoints.
export interface SessionUser {
  id: string
  email: string
}

interface AuthContextValue {
  user: SessionUser | null
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string) => Promise<void>
  logout: () => void
}

const STORAGE_KEY = 'sas_user'
const AuthContext = createContext<AuthContextValue | null>(null)

function loadUser(): SessionUser | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return raw ? (JSON.parse(raw) as SessionUser) : null
  } catch {
    return null
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(loadUser)

  const save = useCallback((next: SessionUser | null) => {
    if (next) localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
    else localStorage.removeItem(STORAGE_KEY)
    setUser(next)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      login: async (email, password) => {
        const u = await api.login(email, password)
        save({ id: u.id, email: u.email })
      },
      register: async (email, password) => {
        const u = await api.register(email, password)
        save({ id: u.id, email: u.email })
      },
      logout: () => save(null),
    }),
    [user, save],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
