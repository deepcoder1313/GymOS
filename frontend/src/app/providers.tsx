import { QueryClientProvider } from '@tanstack/react-query'
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Toaster } from 'sonner'
import { AuthContext } from '@/app/auth-context'
import { establishSession } from '@/features/auth/establish-session'
import { getErrorMessage } from '@/lib/errors'
import { decodeAccessToken } from '@/lib/jwt'
import { queryClient } from '@/lib/query-client'
import { useAuthStore } from '@/stores/auth-store'

function AuthProvider({ children }: { children: ReactNode }) {
  const [initialToken] = useState(() => {
    const state = useAuthStore.getState()
    return state.status === 'checking' ? state.token : null
  })
  const [retryKey, setRetryKey] = useState(0)
  const sessionToken = useAuthStore((state) => state.token)
  const sessionStatus = useAuthStore((state) => state.status)
  const retrySessionCheck = useCallback(() => setRetryKey((value) => value + 1), [])

  useEffect(() => {
    if (!initialToken) return
    let active = true
    const token = initialToken
    const claims = decodeAccessToken(token)
    if (!claims || claims.exp * 1000 <= Date.now()) {
      useAuthStore.getState().setExpired()
      queryClient.clear()
      return
    }

    useAuthStore.getState().setPendingToken(token)
    establishSession(token)
      .catch((error: unknown) => {
        if (!active) return
        const status = (error as { response?: { status?: number } })?.response?.status
        if (status === 401 || status === 403) {
          useAuthStore.getState().setExpired()
          queryClient.clear()
          return
        }
        useAuthStore.getState().setSessionError(getErrorMessage(error))
      })

    return () => { active = false }
  }, [initialToken, retryKey])

  useEffect(() => {
    const state = useAuthStore.getState()
    if (!state.token || state.status !== 'authenticated') return
    const claims = decodeAccessToken(state.token)
    if (!claims) {
      state.setExpired()
      queryClient.clear()
      return
    }
    const delay = claims.exp * 1000 - Date.now()
    if (delay <= 0) {
      state.setExpired()
      queryClient.clear()
      return
    }
    const timer = window.setTimeout(() => {
      useAuthStore.getState().setExpired()
      queryClient.clear()
    }, Math.min(delay, 2_147_000_000))
    return () => window.clearTimeout(timer)
  }, [sessionToken, sessionStatus])

  return <AuthContext.Provider value={{ retrySessionCheck }}>{children}</AuthContext.Provider>
}

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        {children}
        <Toaster position="top-right" richColors closeButton />
      </AuthProvider>
    </QueryClientProvider>
  )
}
