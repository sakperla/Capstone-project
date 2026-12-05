import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { createApiClient } from './api'
import { AuthContext } from './auth-context'
import type { Session } from './auth-context'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const active = useRef<AbortController | null>(null)

  const logout = useCallback(() => {
    const previous = active.current
    active.current = null
    previous?.abort()
    setSession(null)
  }, [])

  useEffect(() => () => {
    active.current?.abort()
    active.current = null
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    try {
      const token = await createApiClient(undefined, controller.signal).login(username, password)
      const api = createApiClient(token, controller.signal, () => {
        if (active.current === controller) logout()
      })
      const profile = await api.getProfile()
      if (active.current === controller && !controller.signal.aborted) setSession({ profile, api })
    } catch (error) {
      if (active.current === controller) {
        active.current = null
        controller.abort()
      }
      throw error
    }
  }, [logout])

  return <AuthContext.Provider value={{ session, login, logout }}>{children}</AuthContext.Provider>
}
