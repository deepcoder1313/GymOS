import axios from 'axios'

type ValidationIssue = {
  msg?: string
  loc?: Array<string | number>
}

function validationMessage(detail: ValidationIssue[]) {
  const messages = detail
    .map((issue) => issue.msg?.trim())
    .filter((message): message is string => Boolean(message))
  return messages.join(' ')
}

export function getErrorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    if (error.code === 'ERR_CANCELED') return 'The request was cancelled.'
    if (!error.response) {
      return 'Cannot reach the GymOS API. Check that the backend is running.'
    }

    const status = error.response.status
    const detail = (error.response.data as { detail?: unknown } | undefined)?.detail

    if (status >= 500) {
      return 'The server could not complete this request. Please try again.'
    }
    if (status === 429) return 'Too many requests. Wait a moment and try again.'
    if (typeof detail === 'string' && detail.trim()) return detail
    if (Array.isArray(detail)) {
      const message = validationMessage(detail as ValidationIssue[])
      if (message) return message
    }
    if (status === 401) return 'Your session is no longer valid. Sign in again.'
    if (status === 403) return "You don't have permission to do that."
    if (status === 404) return 'That record was not found.'
    return 'The request could not be completed.'
  }

  if (error instanceof Error && error.message) return error.message
  return 'Something went wrong. Please try again.'
}
