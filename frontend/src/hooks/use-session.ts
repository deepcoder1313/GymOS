import { useAuthStore } from '@/stores/auth-store'
import { can, type Ability } from '@/lib/permissions'

export function useSession() {
  const token = useAuthStore((state) => state.token)
  const profile = useAuthStore((state) => state.profile)
  const status = useAuthStore((state) => state.status)
  return {
    token,
    profile,
    status,
    role: profile?.role ?? null,
    rawRole: profile?.role ?? null,
    gymId: profile?.gymId ?? null,
    userId: profile?.id ?? null,
    isSuperAdmin: profile?.isSuperAdmin ?? false,
  }
}

export function useAbility(ability: Ability) {
  const { role, isSuperAdmin } = useSession()
  return !isSuperAdmin && can(role, ability)
}
