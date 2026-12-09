import { createBrowserRouter, Navigate } from 'react-router-dom'
import { GymWorkspace, PlatformWorkspace, RequireAbility, RootRedirect } from '@/app/route-elements'
import { LoginPage, RegisterPage } from '@/features/auth/auth-pages'
import { ModulePage, NotFoundPage, OverviewPage, PlatformGymsPage, SessionExpiredPage, UnauthorizedPage } from '@/features/dashboard/pages'
import { MemberDetailRoutePage, MembersRoutePage } from '@/features/members/lazy-member-pages'

export const router = createBrowserRouter([
  { path: '/', element: <RootRedirect /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/session-expired', element: <SessionExpiredPage /> },
  { path: '/unauthorized', element: <UnauthorizedPage /> },
  {
    path: '/app', element: <GymWorkspace />, children: [
      { index: true, element: <OverviewPage /> },
      { path: 'members', element: <RequireAbility ability="members:read"><MembersRoutePage /></RequireAbility> },
      { path: 'members/:memberId', element: <RequireAbility ability="members:read"><MemberDetailRoutePage /></RequireAbility> },
      { path: 'plans', element: <RequireAbility ability="plans:read"><ModulePage title="Membership plans" description="Plan definitions and pricing." /></RequireAbility> },
      { path: 'memberships', element: <RequireAbility ability="memberships:read"><ModulePage title="Memberships" description="Membership assignment and status." /></RequireAbility> },
      { path: 'attendance', element: <RequireAbility ability="attendance:manage"><ModulePage title="Attendance" description="Member check-in and attendance history." /></RequireAbility> },
      { path: 'payments', element: <RequireAbility ability="payments:read"><ModulePage title="Payments" description="Payment records and permitted operations." /></RequireAbility> },
      { path: 'expenses', element: <RequireAbility ability="expenses:read"><ModulePage title="Expenses" description="Expense records. Manager access follows the approved view, create, and edit limits." /></RequireAbility> },
      { path: 'reports', element: <RequireAbility ability="reports:financial_unrestricted"><ModulePage title="Financial reports" description="Financial reporting for authorized gym owners." /></RequireAbility> },
      { path: 'staff', element: <RequireAbility ability="staff:read"><ModulePage title="Staff" description="Gym staff access and role assignments." /></RequireAbility> },
      { path: 'audit', element: <RequireAbility ability="audit_logs:read"><ModulePage title="Audit log" description="Recorded activity for this gym." /></RequireAbility> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  {
    path: '/platform', element: <PlatformWorkspace />, children: [
      { index: true, element: <Navigate to="/platform/gyms" replace /> },
      { path: 'gyms', element: <PlatformGymsPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
])
