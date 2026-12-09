import { ShieldCheck } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { Link } from 'react-router-dom'
import { EmptyState, LoadingState } from '@/components/app-states'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/use-page-title'

const OperationalOverviewPage = lazy(() => import('@/features/dashboard/operational-overview').then((module) => ({ default: module.OperationalOverviewPage })))

export function OverviewPage() {
  return <Suspense fallback={<LoadingState label="Loading dashboard…" />}><OperationalOverviewPage /></Suspense>
}

export function SessionExpiredPage() {
  usePageTitle('Session expired')
  return (
    <div className="grid min-h-screen place-items-center bg-[#f5f6f8] p-4">
      <div className="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-8 text-center shadow-sm">
        <div className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-amber-50 text-amber-700"><ShieldCheck size={22} /></div>
        <h1 className="mt-5 text-xl font-semibold text-zinc-950">Your session has expired</h1>
        <p className="mt-2 text-sm leading-6 text-zinc-500">Sign in again to continue. GymOS has cleared the expired token and cached workspace data.</p>
        <Button className="mt-6" asChild><Link to="/login">Return to sign in</Link></Button>
      </div>
    </div>
  )
}

export function UnauthorizedPage() {
  usePageTitle('Access denied')
  return (
    <div className="grid min-h-screen place-items-center bg-[#f5f6f8] p-4">
      <div className="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-8 text-center shadow-sm">
        <h1 className="text-xl font-semibold text-zinc-950">This area is not available to your role</h1>
        <p className="mt-2 text-sm leading-6 text-zinc-500">Your GymOS API remains the authorization authority. Return to the workspace areas enabled for your account.</p>
        <Button className="mt-6" asChild variant="secondary"><Link to="/app">Back to workspace</Link></Button>
      </div>
    </div>
  )
}

export function NotFoundPage() {
  usePageTitle('Page not found')
  return <div className="grid min-h-screen place-items-center bg-[#f5f6f8] p-4"><EmptyState title="Page not found" description="That GymOS page does not exist or is not available." action={<Button asChild variant="secondary"><Link to="/">Go to home</Link></Button>} /></div>
}
