import { api } from '@/lib/api'
import type {
  AppNotification,
  AttendanceRecord,
  AuditLog,
  Expense,
  ExpensePayload,
  ExpenseUpdatePayload,
  ExpenseQuery,
  FinancialReport,
  MeResponse,
  Member,
  MemberMembership,
  MemberPayload,
  MemberUpdatePayload,
  MembershipPayload,
  MembershipPlan,
  MembershipUpdatePayload,
  MessageResponse,
  NotificationPayload,
  Payment,
  PaymentPayload,
  PaymentUpdatePayload,
  PlanPayload,
  PlanUpdatePayload,
  PlatformGym,
  StaffCreatePayload,
  StaffMember,
  StaffUpdatePayload,
  TokenResponse,
  TrainerInvitation,
  TrainerInvitationCreatePayload,
  TrainerInvitationCreated,
} from '@/types/api'

export async function login(email: string, password: string) {
  const body = new URLSearchParams()
  body.set('username', email.trim().toLowerCase())
  body.set('password', password)
  const { data } = await api.post<TokenResponse>('/auth/login', body, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  })
  return data
}

export async function registerAccount(payload: {
  gym_name: string
  full_name: string
  email: string
  password: string
}) {
  const { data } = await api.post<TokenResponse>('/auth/register', {
    ...payload,
    email: payload.email.trim().toLowerCase(),
  })
  return data
}

export async function fetchMe() {
  const { data } = await api.get<MeResponse>('/auth/me', { skipAuthRedirect: true })
  return data
}

export async function fetchHealth() {
  const { data } = await api.get<{ status: string }>('/health')
  return data
}

export async function listMembers() {
  const { data } = await api.get<Member[]>('/members/')
  return data
}

export async function getMember(memberId: string) {
  const { data } = await api.get<Member>(`/members/${memberId}`)
  return data
}

export async function createMember(payload: MemberPayload) {
  const { data } = await api.post<Member>('/members/', payload)
  return data
}

export async function updateMember(memberId: string, payload: MemberUpdatePayload) {
  const { data } = await api.patch<Member>(`/members/${memberId}`, payload)
  return data
}

export async function deactivateMember(memberId: string) {
  const { data } = await api.delete<MessageResponse>(`/members/${memberId}`)
  return data
}

export async function listPlans() {
  const { data } = await api.get<MembershipPlan[]>('/membership-plans/')
  return data
}

export async function getPlan(planId: string) {
  const { data } = await api.get<MembershipPlan>(`/membership-plans/${planId}`)
  return data
}

export async function createPlan(payload: PlanPayload) {
  const { data } = await api.post<MembershipPlan>('/membership-plans/', payload)
  return data
}

export async function updatePlan(planId: string, payload: PlanUpdatePayload) {
  const { data } = await api.patch<MembershipPlan>(`/membership-plans/${planId}`, payload)
  return data
}

export async function deactivatePlan(planId: string) {
  const { data } = await api.delete<MessageResponse>(`/membership-plans/${planId}`)
  return data
}

export async function listMemberships() {
  const { data } = await api.get<MemberMembership[]>('/member-memberships/')
  return data
}

export async function getMembership(membershipId: string) {
  const { data } = await api.get<MemberMembership>(`/member-memberships/${membershipId}`)
  return data
}

export async function createMembership(payload: MembershipPayload) {
  const { data } = await api.post<MemberMembership>('/member-memberships/', payload)
  return data
}

export async function updateMembership(membershipId: string, payload: MembershipUpdatePayload) {
  const { data } = await api.patch<MemberMembership>(`/member-memberships/${membershipId}`, payload)
  return data
}

export async function cancelMembership(membershipId: string) {
  const { data } = await api.delete<MessageResponse>(`/member-memberships/${membershipId}`)
  return data
}

export async function listAttendance() {
  const { data } = await api.get<AttendanceRecord[]>('/attendance/')
  return data
}

export async function getAttendance(attendanceId: string) {
  const { data } = await api.get<AttendanceRecord>(`/attendance/${attendanceId}`)
  return data
}

export async function checkInMember(memberId: string) {
  const { data } = await api.post<AttendanceRecord>(`/attendance/check-in/${memberId}`)
  return data
}

export async function checkOutMember(memberId: string) {
  const { data } = await api.post<AttendanceRecord>(`/attendance/check-out/${memberId}`)
  return data
}

export async function listPayments() {
  const { data } = await api.get<Payment[]>('/payments/')
  return data
}

export async function getFinancialReport() {
  const { data } = await api.get<FinancialReport>('/reports/financial')
  return data
}

export async function getPayment(paymentId: string) {
  const { data } = await api.get<Payment>(`/payments/${paymentId}`)
  return data
}

export async function createPayment(payload: PaymentPayload) {
  const { data } = await api.post<Payment>('/payments/', payload)
  return data
}

export async function updatePayment(paymentId: string, payload: PaymentUpdatePayload) {
  const { data } = await api.patch<Payment>(`/payments/${paymentId}`, payload)
  return data
}

export async function refundPayment(paymentId: string) {
  const { data } = await api.post<Payment>(`/payments/${paymentId}/refund`)
  return data
}

export async function listExpenses(query: ExpenseQuery = {}) {
  const { data } = await api.get<Expense[]>('/expenses/', {
    params: {
      category: query.category || undefined,
      start_date: query.start_date || undefined,
      end_date: query.end_date || undefined,
    },
  })
  return data
}

export async function createExpense(payload: ExpensePayload) {
  const { data } = await api.post<Expense>('/expenses/', payload)
  return data
}

export async function getExpense(expenseId: string) {
  const { data } = await api.get<Expense>(`/expenses/${expenseId}`)
  return data
}

export async function updateExpense(expenseId: string, payload: ExpenseUpdatePayload) {
  const { data } = await api.patch<Expense>(`/expenses/${expenseId}`, payload)
  return data
}

export async function approveExpense(expenseId: string) {
  const { data } = await api.post<Expense>(`/expenses/${expenseId}/approve`)
  return data
}

export async function rejectExpense(expenseId: string) {
  const { data } = await api.post<Expense>(`/expenses/${expenseId}/reject`)
  return data
}

export async function softDeleteExpense(expenseId: string) {
  const { data } = await api.delete<MessageResponse>(`/expenses/${expenseId}`)
  return data
}

export async function listStaff() {
  const { data } = await api.get<StaffMember[]>('/staff/')
  return data
}

export async function getStaffMember(staffId: string) {
  const { data } = await api.get<StaffMember>(`/staff/${staffId}`)
  return data
}

export async function createStaffMember(payload: StaffCreatePayload) {
  const { data } = await api.post<StaffMember>('/staff/', payload)
  return data
}

export async function updateStaffMember(staffId: string, payload: StaffUpdatePayload) {
  const { data } = await api.patch<StaffMember>(`/staff/${staffId}`, payload)
  return data
}

export async function listTrainerInvitations() {
  const { data } = await api.get<TrainerInvitation[]>('/trainer-onboarding/invitations')
  return data
}

export async function createTrainerInvitation(payload: TrainerInvitationCreatePayload) {
  const { data } = await api.post<TrainerInvitationCreated>('/trainer-onboarding/invitations', payload)
  return data
}

export async function revokeTrainerInvitation(invitationId: string) {
  await api.delete(`/trainer-onboarding/invitations/${invitationId}`)
}

export async function listNotifications() {
  const { data } = await api.get<AppNotification[]>('/notifications/')
  return data
}

export async function createNotification(payload: NotificationPayload) {
  const { data } = await api.post<AppNotification>('/notifications/', payload)
  return data
}

export async function markNotificationRead(notificationId: string) {
  const { data } = await api.patch<AppNotification>(`/notifications/${notificationId}/read`)
  return data
}

export async function listAuditLogs(limit: number, offset: number) {
  const { data } = await api.get<AuditLog[]>('/audit-logs/', {
    params: { limit, offset },
  })
  return data
}

export async function listPlatformGyms() {
  const { data } = await api.get<PlatformGym[]>('/admin/gyms')
  return data
}

export async function getPlatformGym(gymId: string) {
  const { data } = await api.get<PlatformGym>(`/admin/gyms/${gymId}`)
  return data
}

export async function updatePlatformGymStatus(gymId: string, isActive: boolean) {
  const { data } = await api.patch<PlatformGym>(`/admin/gyms/${gymId}/status`, { is_active: isActive })
  return data
}
