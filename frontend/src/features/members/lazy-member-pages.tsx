import { lazy, Suspense } from 'react'
import { LoadingState } from '@/components/app-states'

const MembersPage = lazy(() => import('@/features/members/members-page').then((module) => ({ default: module.MembersPage })))
const MemberDetailPage = lazy(() => import('@/features/members/member-detail-page').then((module) => ({ default: module.MemberDetailPage })))

export function MembersRoutePage() {
  return <Suspense fallback={<LoadingState label="Loading member management…" />}><MembersPage /></Suspense>
}

export function MemberDetailRoutePage() {
  return <Suspense fallback={<LoadingState label="Loading member details…" />}><MemberDetailPage /></Suspense>
}
