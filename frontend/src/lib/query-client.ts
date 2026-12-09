import { QueryClient } from '@tanstack/react-query'
import axios from 'axios'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      staleTime: 30_000,
      retry: (failureCount, error) => {
        if (axios.isAxiosError(error) && error.response) {
          const status = error.response.status
          if (status < 500 && status !== 429) return false
        }
        return failureCount < 1
      },
    },
  },
})
