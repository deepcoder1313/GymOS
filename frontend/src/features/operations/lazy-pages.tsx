import { lazy, Suspense } from 'react'
import type { ReactNode } from 'react'
import { LoadingState } from '@/components/app-states'

const PlansPageComponent = lazy(() => import('./plans-memberships').then((module) => ({ default: module.PlansPage })))
const MembershipsPageComponent = lazy(() => import('./plans-memberships').then((module) => ({ default: module.MembershipsPage })))
const PaymentsPageComponent = lazy(() => import('./payments-attendance').then((module) => ({ default: module.PaymentsPage })))
const AttendancePageComponent = lazy(() => import('./payments-attendance').then((module) => ({ default: module.AttendancePage })))
const ExpensesPageComponent = lazy(() => import('./expenses-staff').then((module) => ({ default: module.ExpensesPage })))
const StaffPageComponent = lazy(() => import('./expenses-staff').then((module) => ({ default: module.StaffPage })))
const ReportsPageComponent = lazy(() => import('./reports-notifications-audit').then((module) => ({ default: module.ReportsPage })))
const NotificationsPageComponent = lazy(() => import('./reports-notifications-audit').then((module) => ({ default: module.NotificationsPage })))
const AuditLogsPageComponent = lazy(() => import('./reports-notifications-audit').then((module) => ({ default: module.AuditLogsPage })))

function RouteLoading({ children }: { children: ReactNode }) {
  return <Suspense fallback={<LoadingState label="Loading workspace module…" />}>{children}</Suspense>
}

export function PlansRoutePage() { return <RouteLoading><PlansPageComponent /></RouteLoading> }
export function MembershipsRoutePage() { return <RouteLoading><MembershipsPageComponent /></RouteLoading> }
export function PaymentsRoutePage() { return <RouteLoading><PaymentsPageComponent /></RouteLoading> }
export function AttendanceRoutePage() { return <RouteLoading><AttendancePageComponent /></RouteLoading> }
export function ExpensesRoutePage() { return <RouteLoading><ExpensesPageComponent /></RouteLoading> }
export function StaffRoutePage() { return <RouteLoading><StaffPageComponent /></RouteLoading> }
export function ReportsRoutePage() { return <RouteLoading><ReportsPageComponent /></RouteLoading> }
export function NotificationsRoutePage() { return <RouteLoading><NotificationsPageComponent /></RouteLoading> }
export function AuditLogsRoutePage() { return <RouteLoading><AuditLogsPageComponent /></RouteLoading> }
