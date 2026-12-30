import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { queryClient } from '@/lib/query-client'
import { decodeAccessToken } from '@/lib/jwt'
import { useAuthStore } from '@/stores/auth-store'

type RequestConfig = InternalAxiosRequestConfig & {
  skipAuthRedirect?: boolean
}

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api'

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    Accept: 'application/json',
  },
})

function expireSession() {
  useAuthStore.getState().setExpired()
  queryClient.clear()
}

api.interceptors.request.use((config) => {
  const request = config as RequestConfig
  const url = request.url ?? ''
  const isCredentialExchange = url.includes('/auth/login') || url.includes('/auth/register')
  const isPublicTrainerActivation = url.includes('/trainer-onboarding/') && (url.endsWith('/send-otp') || url.endsWith('/verify'))
  const token = useAuthStore.getState().token

  if (token && !isCredentialExchange && !isPublicTrainerActivation) {
    const claims = decodeAccessToken(token)
    if (!claims || claims.exp * 1000 <= Date.now()) {
      expireSession()
      return Promise.reject(new Error('Session expired'))
    }
    request.headers.set('Authorization', `Bearer ${token}`)
  }

  return request
})

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    const config = error.config as RequestConfig | undefined
    const status = error.response?.status
    const hadAuthorization = Boolean(config?.headers?.get?.('Authorization') ?? config?.headers?.Authorization)
    if (status === 401 && hadAuthorization && !config?.skipAuthRedirect) {
      expireSession()
    }
    return Promise.reject(error)
  },
)
