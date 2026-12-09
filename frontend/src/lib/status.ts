export type StatusTone = 'positive' | 'warning' | 'neutral' | 'danger' | 'info'

export function statusTone(status: string): StatusTone {
  if (['active', 'completed', 'present', 'recorded'].includes(status)) return 'positive'
  if (['pending', 'expiring'].includes(status)) return 'warning'
  if (['failed', 'expired', 'inactive'].includes(status)) return 'danger'
  if (['cancelled', 'refunded'].includes(status)) return 'neutral'
  return 'info'
}
