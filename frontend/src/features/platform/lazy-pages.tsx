import { lazy, Suspense } from 'react'
import type { ReactNode } from 'react'
import { LoadingState } from '@/components/app-states'

const PlatformGyms = lazy(() => import('./platform-pages').then((module) => ({ default: module.PlatformGymsPage })))
const PlatformGymDetail = lazy(() => import('./platform-pages').then((module) => ({ default: module.PlatformGymDetailPage })))

function RouteLoading({ children }: { children: ReactNode }) {
  return <Suspense fallback={<LoadingState label="Loading platform module…" />}>{children}</Suspense>
}

export function PlatformGymsRoutePage() { return <RouteLoading><PlatformGyms /></RouteLoading> }
export function PlatformGymDetailRoutePage() { return <RouteLoading><PlatformGymDetail /></RouteLoading> }
