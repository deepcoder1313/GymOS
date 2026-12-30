import { Navigate, useLocation } from 'react-router-dom'
import type { ReactNode } from 'react'
import { useAuthContext } from '@/app/auth-context'
import { AppShell } from '@/components/app-shell'
import { ErrorState, LoadingState } from '@/components/app-states'
import { Button } from '@/components/ui/button'
import { can, type Ability } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth-store'

export function RootRedirect() {
  const status = useAuthStore((state) => state.status)
  const profile = useAuthStore((state) => state.profile)
  if (status === 'checking') return <LoadingState label="Opening GymOS…" />
  if (status === 'error') return <Navigate to="/login" replace />
  if (status === 'expired') return <Navigate to="/session-expired" replace />
  if (status === 'authenticated' && profile) return <Navigate to={profile.isSuperAdmin ? '/platform/gyms' : '/app'} replace />
  return <Navigate to="/login" replace />
}

function SessionFailure() {
  const { retrySessionCheck } = useAuthContext()
  const clearSession = useAuthStore((state) => state.clearSession)
  const sessionError = useAuthStore((state) => state.sessionError)
  return (
    <div className="mx-auto max-w-2xl space-y-4 py-8">
      <ErrorState title="Could not validate your session" message={sessionError ?? 'The GymOS API could not verify your account.'} onRetry={retrySessionCheck} />
      <div className="text-center"><Button variant="ghost" onClick={clearSession}>Sign out</Button></div>
    </div>
  )
}

export function GymWorkspace() {
  const status = useAuthStore((state) => state.status)
  const profile = useAuthStore((state) => state.profile)
  const location = useLocation()
  if (status === 'checking') return <LoadingState />
  if (status === 'error') return <SessionFailure />
  if (status === 'expired') return <Navigate to="/session-expired" state={{ from: location }} replace />
  if (status !== 'authenticated' || !profile) return <Navigate to="/login" state={{ from: location }} replace />
  if (profile.isSuperAdmin) return <Navigate to="/platform/gyms" replace />
  if (!profile.gymId) return <Navigate to="/unauthorized" replace />
  return <AppShell />
}

export function PlatformWorkspace() {
  const status = useAuthStore((state) => state.status)
  const profile = useAuthStore((state) => state.profile)
  const location = useLocation()
  if (status === 'checking') return <LoadingState />
  if (status === 'error') return <SessionFailure />
  if (status === 'expired') return <Navigate to="/session-expired" replace />
  if (status !== 'authenticated' || !profile) return <Navigate to="/login" state={{ from: location }} replace />
  if (!profile.isSuperAdmin || profile.gymId) return <Navigate to="/unauthorized" replace />
  return <AppShell platform />
}

export function RequireAbility({ ability, children }: { ability: Ability; children: ReactNode }) {
  const profile = useAuthStore((state) => state.profile)
  return profile && can(profile.role, ability) ? children : <Navigate to="/unauthorized" replace />
}

export function RequireAnyAbility({ abilities, children }: { abilities: readonly Ability[]; children: ReactNode }) {
  const profile = useAuthStore((state) => state.profile)
  return profile && abilities.some((ability) => can(profile.role, ability)) ? children : <Navigate to="/unauthorized" replace />
}

