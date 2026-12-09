export type MissingEndpoint = {
  method: string
  path: string
  reason: string
}

export const missingEndpoints: MissingEndpoint[] = [
  {
    method: 'GET',
    path: '/auth/me',
    reason: 'Profile exists, but only gym_owner can call it. Managers and receptionists have no profile endpoint.',
  },
  {
    method: 'POST',
    path: '/auth/forgot-password',
    reason: 'Password reset is not implemented. The login screen does not offer it.',
  },
  {
    method: 'POST',
    path: '/auth/refresh',
    reason: 'There is no refresh token. Access tokens expire and the user signs in again.',
  },
  {
    method: 'GET',
    path: '/gyms/current',
    reason: 'Gym name, phone, address, and logo cannot be loaded after login.',
  },
  {
    method: 'PATCH',
    path: '/gyms/current',
    reason: 'Gym settings cannot be saved.',
  },
  {
    method: 'PATCH',
    path: '/account',
    reason: 'Account name and password cannot be updated.',
  },
  {
    method: 'GET',
    path: '/staff',
    reason: 'Staff accounts cannot be listed, created, or deactivated.',
  },
  {
    method: 'GET',
    path: '/platform/*',
    reason: 'No super-admin role or platform gym, user, subscription, or monitoring routes exist.',
  },
  {
    method: 'GET',
    path: '/dashboard',
    reason: 'No aggregate dashboard endpoint. Overview numbers are calculated from the full list endpoints.',
  },
  {
    method: 'GET',
    path: '/reports',
    reason: 'No report endpoint. Reports use the same list payloads and say so on the page.',
  },
  {
    method: 'POST',
    path: '/payments/{id}/refund',
    reason: 'Payments cannot be refunded or deleted. Completed amounts cannot be changed.',
  },
  {
    method: 'DELETE',
    path: '/expenses/{id}',
    reason: 'Expenses cannot be deleted, approved, or given a receipt. There is no approval field.',
  },
  {
    method: 'POST',
    path: '/member-memberships/{id}/renew',
    reason: 'Renewal creates a new membership with the existing assign endpoint.',
  },
]
