import { create } from 'zustand'
import type { MeResponse } from '@/types/api'

const SESSION_KEY = 'gymos.session'

export type SessionProfile = {
  id: string
  fullName: string
  email: string
  gymId: string | null
  role: string
  isSuperAdmin: boolean
}

export type AuthStatus = 'checking' | 'authenticated' | 'anonymous' | 'expired' | 'error'

type AuthState = {
  token: string | null
  profile: SessionProfile | null
  status: AuthStatus
  sessionError: string | null
  setPendingToken: (token: string) => void
  setAuthenticated: (token: string, profile: SessionProfile) => void
  setAnonymous: () => void
  setExpired: () => void
  setSessionError: (message: string) => void
  clearSession: () => void
}

function readToken() {
  if (typeof sessionStorage === 'undefined') return null
  try {
    return sessionStorage.getItem(SESSION_KEY)
  } catch {
    return null
  }
}

function storeToken(token: string | null) {
  if (typeof sessionStorage === 'undefined') return
  try {
    if (token) sessionStorage.setItem(SESSION_KEY, token)
    else sessionStorage.removeItem(SESSION_KEY)
  } catch {
    // A browser with blocked storage can still use an in-memory session.
  }
}

export function toSessionProfile(me: MeResponse): SessionProfile {
  return {
    id: me.id,
    fullName: me.full_name,
    email: me.email,
    gymId: me.gym_id,
    role: me.role,
    isSuperAdmin: me.is_super_admin,
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  token: readToken(),
  profile: null,
  status: readToken() ? 'checking' : 'anonymous',
  sessionError: null,
  setPendingToken: (token) => {
    storeToken(token)
    set({ token, profile: null, status: 'checking', sessionError: null })
  },
  setAuthenticated: (token, profile) => {
    storeToken(token)
    set({ token, profile, status: 'authenticated', sessionError: null })
  },
  setAnonymous: () => {
    storeToken(null)
    set({ token: null, profile: null, status: 'anonymous', sessionError: null })
  },
  setExpired: () => {
    storeToken(null)
    set({ token: null, profile: null, status: 'expired', sessionError: null })
  },
  setSessionError: (message) => set({ status: 'error', sessionError: message }),
  clearSession: () => {
    storeToken(null)
    set({ token: null, profile: null, status: 'anonymous', sessionError: null })
  },
}))
