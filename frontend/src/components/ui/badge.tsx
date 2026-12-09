import type { ReactNode } from 'react'
import type { StatusTone } from '@/lib/status'
import { cn } from '@/lib/utils'

const tones: Record<StatusTone, string> = {
  positive: 'bg-emerald-50 text-emerald-800 ring-emerald-600/15',
  warning: 'bg-amber-50 text-amber-800 ring-amber-600/15',
  neutral: 'bg-zinc-100 text-zinc-700 ring-zinc-500/10',
  danger: 'bg-red-50 text-red-700 ring-red-600/15',
  info: 'bg-sky-50 text-sky-800 ring-sky-600/15',
}

export function StatusBadge({ tone, children }: { tone: StatusTone; children: ReactNode }) {
  return (
    <span className={cn('inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset', tones[tone])}>
      {children}
    </span>
  )
}
