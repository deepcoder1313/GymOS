import { createBrowserRouter, Navigate } from 'react-router-dom'
import { GymWorkspace, PlatformWorkspace, RequireAbility, RequireAnyAbility, RootRedirect } from '@/app/route-elements'
import { LoginPage, RegisterPage } from '@/features/auth/auth-pages'
import { TrainerActivationPage } from '@/features/auth/trainer-activation-page'
import { NotFoundPage, OverviewPage, SessionExpiredPage, UnauthorizedPage } from '@/features/dashboard/pages'
import { MemberDetailRoutePage, MembersRoutePage } from '@/features/members/lazy-member-pages'
import {
  AttendanceRoutePage,
  AuditLogsRoutePage,
  ExpensesRoutePage,
  MembershipsRoutePage,
  NotificationsRoutePage,
  PaymentsRoutePage,
  PlansRoutePage,
  ReportsRoutePage,
  StaffRoutePage,
} from '@/features/operations/lazy-pages'
import { PlatformGymDetailRoutePage, PlatformGymsRoutePage } from '@/features/platform/lazy-pages'

export const router = createBrowserRouter([
  { path: '/', element: <RootRedirect /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/trainer/activate/:gymId/:token', element: <TrainerActivationPage /> },
  { path: '/session-expired', element: <SessionExpiredPage /> },
  { path: '/unauthorized', element: <UnauthorizedPage /> },
  {
    path: '/app', element: <GymWorkspace />, children: [
      { index: true, element: <OverviewPage /> },
      { path: 'members', element: <RequireAbility ability="members:read"><MembersRoutePage /></RequireAbility> },
      { path: 'members/:memberId', element: <RequireAbility ability="members:read"><MemberDetailRoutePage /></RequireAbility> },
      { path: 'plans', element: <RequireAbility ability="plans:read"><PlansRoutePage /></RequireAbility> },
      { path: 'memberships', element: <RequireAbility ability="memberships:read"><MembershipsRoutePage /></RequireAbility> },
      { path: 'attendance', element: <RequireAnyAbility abilities={['attendance:read', 'attendance:manage']}><AttendanceRoutePage /></RequireAnyAbility> },
      { path: 'payments', element: <RequireAbility ability="payments:read"><PaymentsRoutePage /></RequireAbility> },
      { path: 'expenses', element: <RequireAbility ability="expenses:read"><ExpensesRoutePage /></RequireAbility> },
      { path: 'reports', element: <RequireAbility ability="reports:financial_unrestricted"><ReportsRoutePage /></RequireAbility> },
      { path: 'staff', element: <RequireAbility ability="staff:read"><StaffRoutePage /></RequireAbility> },
      { path: 'audit', element: <RequireAbility ability="audit_logs:read"><AuditLogsRoutePage /></RequireAbility> },
      { path: 'notifications', element: <NotificationsRoutePage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  {
    path: '/platform', element: <PlatformWorkspace />, children: [
      { index: true, element: <Navigate to="/platform/gyms" replace /> },
      { path: 'gyms', element: <PlatformGymsRoutePage /> },
      { path: 'gyms/:gymId', element: <PlatformGymDetailRoutePage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
])
