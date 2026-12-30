export const APP_ROLES = ['owner', 'manager', 'receptionist', 'trainer'] as const
export type AppRole = (typeof APP_ROLES)[number]

/** Permission identifiers mirror backend/app/core/permissions.py. They only shape UI; the API remains authoritative. */
export const PERMISSIONS_BY_ROLE = {
  owner: [
    'members:read', 'members:write', 'members:deactivate', 'attendance:manage',
    'plans:read', 'plans:manage', 'memberships:read', 'memberships:create', 'memberships:manage',
    'payments:read', 'payments:create', 'payments:update_operational', 'payments:update_financial', 'payments:refund',
    'expenses:read', 'expenses:create', 'expenses:update', 'expenses:delete', 'expenses:approve',
    'staff:read', 'staff:create', 'staff:update', 'reports:financial_unrestricted',
    'audit_logs:read', 'notifications:create',
  ],
  manager: [
    'members:read', 'members:write', 'members:deactivate', 'attendance:manage',
    'plans:read', 'plans:manage', 'memberships:read', 'memberships:create', 'memberships:manage',
    'payments:read', 'payments:create', 'payments:update_operational',
    'expenses:read', 'expenses:create', 'expenses:update', 'notifications:create',
  ],
  receptionist: [
    'members:read', 'members:write', 'attendance:manage', 'plans:read',
    'memberships:read', 'memberships:create', 'payments:read', 'payments:create',
  ],
  trainer: [
    'members:read', 'memberships:read', 'attendance:read',
  ],
} as const

export type Ability = (typeof PERMISSIONS_BY_ROLE)[AppRole][number]

export function isAppRole(role: string): role is AppRole {
  return (APP_ROLES as readonly string[]).includes(role)
}

export function can(role: string | null | undefined, ability: Ability) {
  return Boolean(role && isAppRole(role) && (PERMISSIONS_BY_ROLE[role] as readonly string[]).includes(ability))
}

export function roleLabel(role: string | null | undefined, isSuperAdmin = false) {
  if (isSuperAdmin) return 'Super Admin'
  switch (role) {
    case 'owner': return 'Gym Owner'
    case 'manager': return 'Manager'
    case 'receptionist': return 'Receptionist'
    case 'trainer': return 'Trainer'
    default: return 'Unknown role'
  }
}
