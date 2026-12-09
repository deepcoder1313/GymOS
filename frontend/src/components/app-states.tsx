import { AlertCircle, LoaderCircle, SearchX } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

export function LoadingState({ label = 'Loading your workspace…' }: { label?: string }) {
  return (
    <div className="flex min-h-56 flex-col items-center justify-center gap-3 text-sm text-zinc-500" role="status">
      <LoaderCircle className="h-6 w-6 animate-spin text-accent" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}

export function ErrorState({ title = 'Something went wrong', message, onRetry }: { title?: string; message: string; onRetry?: () => void }) {
  return (
    <div className="flex min-h-64 flex-col items-center justify-center gap-3 rounded-xl border border-red-100 bg-red-50/60 px-6 text-center">
      <AlertCircle className="h-6 w-6 text-red-600" aria-hidden="true" />
      <h2 className="text-sm font-semibold text-zinc-900">{title}</h2>
      <p className="max-w-md text-sm text-zinc-600">{message}</p>
      {onRetry ? <Button variant="secondary" onClick={onRetry}>Try again</Button> : null}
    </div>
  )
}

export function EmptyState({ title, description, action, className }: { title: string; description: string; action?: ReactNode; className?: string }) {
  return (
    <div className={cn('flex min-h-64 flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-zinc-300 bg-white px-6 text-center', className)}>
      <SearchX className="h-6 w-6 text-zinc-400" aria-hidden="true" />
      <h2 className="text-sm font-semibold text-zinc-900">{title}</h2>
      <p className="max-w-md text-sm text-zinc-500">{description}</p>
      {action}
    </div>
  )
}
