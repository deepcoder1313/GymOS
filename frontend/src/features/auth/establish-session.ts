import axios from 'axios'
import { queryClient } from '@/lib/query-client'
import { decodeAccessToken } from '@/lib/jwt'
import { isAppRole } from '@/lib/permissions'
import { getErrorMessage } from '@/lib/errors'
import { fetchMe } from '@/services/gym-api'
import { toSessionProfile, useAuthStore } from '@/stores/auth-store'

export async function establishSession(token: string) {
  const claims = decodeAccessToken(token)
  if (!claims) throw new Error('The server returned an invalid access token.')
  if (claims.exp * 1000 <= Date.now()) throw new Error('The access token has expired. Sign in again.')

  queryClient.clear()
  useAuthStore.getState().setPendingToken(token)
  try {
    const me = await fetchMe()
    if (claims.sub !== me.id) throw new Error('The access token and authenticated profile do not match.')
    if (me.is_super_admin) {
      if (me.gym_id || claims.gym_id) throw new Error('The platform session unexpectedly includes a gym scope.')
      if (me.role !== 'super_admin') throw new Error('The platform profile has an invalid role.')
    } else {
      if (!isAppRole(me.role) || !me.gym_id) throw new Error('The account is missing a valid gym role or gym assignment.')
      if (claims.gym_id && claims.gym_id !== me.gym_id) throw new Error('The token gym does not match the authenticated profile.')
    }
    const profile = toSessionProfile(me)
    useAuthStore.getState().setAuthenticated(token, profile)
    return profile
  } catch (error) {
    const status = (error as { response?: { status?: number } })?.response?.status
    if (status === 401 || status === 403 || !axios.isAxiosError(error)) {
      useAuthStore.getState().setExpired()
    } else {
      useAuthStore.getState().setSessionError(getErrorMessage(error))
    }
    throw error
  }
}
