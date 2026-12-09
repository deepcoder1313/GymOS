import { parseISO } from 'date-fns'
import type { MemberMembership } from '@/types/api'

const WEEK_MS = 7 * 24 * 60 * 60 * 1000

export type MembershipTone = 'active' | 'expiring' | 'expired' | 'cancelled' | 'other'

export function presentMembership(membership: MemberMembership, now = new Date()) {
  if (membership.status === 'cancelled') {
    return { tone: 'cancelled' as const, label: 'Cancelled' }
  }

  const end = parseISO(membership.end_date)
  if (Number.isNaN(end.getTime())) {
    return { tone: 'other' as const, label: membership.status }
  }

  if (membership.status === 'active' && end.getTime() < now.getTime()) {
    return { tone: 'expired' as const, label: 'Expired' }
  }

  if (membership.status === 'active' && end.getTime() <= now.getTime() + WEEK_MS) {
    return { tone: 'expiring' as const, label: 'Expiring' }
  }

  if (membership.status === 'active') {
    return { tone: 'active' as const, label: 'Active' }
  }

  return { tone: 'other' as const, label: membership.status }
}

export type MembershipToneName = MembershipTone
