export type MissingEndpoint = {
  method: string
  path: string
  reason: string
}

/** Backend gaps confirmed by route and schema inspection. Keep this list factual; it is not used as mock data. */
export const missingEndpoints: MissingEndpoint[] = [
  { method: 'POST', path: '/auth/forgot-password', reason: 'Password reset is not implemented.' },
  { method: 'POST', path: '/auth/refresh', reason: 'There is no refresh-token endpoint; access tokens expire and require a new sign-in.' },
  { method: 'GET/PATCH', path: '/gyms/current', reason: 'Gym settings and profile details cannot be loaded or saved through a gym-scoped endpoint.' },
  { method: 'PATCH', path: '/account', reason: 'There is no endpoint for changing account profile information or credentials.' },
  { method: 'PATCH', path: '/staff/{staff_id}', reason: 'The existing endpoint changes role and active state only; staff name, email, and password cannot be edited.' },
  { method: 'GET', path: '/notifications/{notification_id}', reason: 'Notification detail is shown from the gym-scoped list response; no dedicated detail route exists.' },
  { method: 'GET', path: '/reports/memberships', reason: 'Membership totals, renewals, and growth reports are not provided.' },
  { method: 'GET', path: '/reports/attendance', reason: 'Attendance aggregates and date-filtered reporting are not provided.' },
  { method: 'GET', path: '/reports/expenses', reason: 'There is no dedicated expense report or export endpoint.' },
  { method: 'POST', path: '/member-memberships/{membership_id}/renew', reason: 'There is no renewal route; the UI creates a new membership using the supported assignment endpoint.' },
  { method: 'GET', path: '/admin/platform-users', reason: 'Platform-level user management is not exposed.' },
  { method: 'POST', path: '/admin/gyms', reason: 'Super Admin gym creation is not exposed; only listing, detail, and status changes are available.' },
  { method: 'GET/PATCH', path: '/admin/subscriptions', reason: 'Platform subscription and configuration APIs are not exposed.' },
  { method: 'GET', path: '/admin/system-health', reason: 'No admin health or security-event feed is exposed. The root /health endpoint reports only a basic API status.' },
  { method: 'GET', path: '/exports/*', reason: 'No export endpoint is provided. Frontend export is omitted where a reliable, permission-checked export flow is unavailable.' },
]
