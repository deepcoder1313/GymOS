import { createContext, useContext } from 'react'

export type AuthContextValue = { retrySessionCheck: () => void }
export const AuthContext = createContext<AuthContextValue>({ retrySessionCheck: () => undefined })

export function useAuthContext() {
  return useContext(AuthContext)
}
