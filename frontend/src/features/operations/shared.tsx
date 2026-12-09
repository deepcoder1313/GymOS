import type { ReactNode } from 'react'
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from '@/components/ui/alert-dialog'
import { StatusBadge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'

export function PageHeading({
  eyebrow = 'GYMOS WORKSPACE',
  title,
  description,
  action,
}: {
  eyebrow?: string
  title: string
  description: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <p className="text-sm font-medium text-accent">{eyebrow}</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-zinc-950 sm:text-3xl">{title}</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-zinc-500">{description}</p>
      </div>
      {action ? <div className="flex shrink-0 flex-wrap gap-2">{action}</div> : null}
    </div>
  )
}

export function StatusPill({ value }: { value: string }) {
  const status = value.trim().toLowerCase()
  const tone = ['active', 'approved', 'completed', 'present', 'read'].includes(status)
    ? 'positive'
    : ['pending', 'unread'].includes(status)
      ? 'warning'
      : ['rejected', 'failed', 'refunded', 'cancelled', 'inactive', 'absent', 'expired'].includes(status)
        ? 'danger'
        : 'neutral'
  return <StatusBadge tone={tone}>{value.replaceAll('_', ' ')}</StatusBadge>
}

export function TableFrame({ children, minWidth = '720px' }: { children: ReactNode; minWidth?: string }) {
  return <div className="overflow-x-auto rounded-lg border border-zinc-200"><table className="w-full border-collapse text-left text-sm" style={{ minWidth }}><tbody>{children}</tbody></table></div>
}

export function TableHead({ children }: { children: ReactNode }) {
  return <thead className="bg-zinc-50 text-xs font-medium uppercase tracking-wide text-zinc-500">{children}</thead>
}

export function TableBody({ children }: { children: ReactNode }) {
  return <tbody className="divide-y divide-zinc-100 bg-white">{children}</tbody>
}

export function TableCell({ children, className }: { children: ReactNode; className?: string }) {
  return <td className={cn('px-4 py-3.5 align-middle text-zinc-700', className)}>{children}</td>
}

export function ConfirmDialog({
  open,
  title,
  description,
  actionLabel,
  pending = false,
  onOpenChange,
  onConfirm,
}: {
  open: boolean
  title: string
  description: string
  actionLabel: string
  pending?: boolean
  onOpenChange: (open: boolean) => void
  onConfirm: () => void | Promise<void>
}) {
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{title}</AlertDialogTitle>
          <AlertDialogDescription>{description}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending}>Cancel</AlertDialogCancel>
          <AlertDialogAction disabled={pending} onClick={(event) => {
            event.preventDefault()
            void onConfirm()
          }}>{pending ? 'Working…' : actionLabel}</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
