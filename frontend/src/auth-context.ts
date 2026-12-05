import { createContext, useContext } from 'react'
import type { createApiClient } from './api'
import type { UserProfile } from './auth-types'

export interface Session {
  profile: UserProfile
  api: ReturnType<typeof createApiClient>
}

interface AuthContextValue {
  session: Session | null
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('AuthProvider is required.')
  return context
}
