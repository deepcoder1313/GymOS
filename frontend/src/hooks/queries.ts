import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useSession } from '@/hooks/use-session'
import {
  getMember,
  getFinancialReport,
  getAttendance,
  getExpense,
  getPayment,
  getMembership,
  getPlan,
  getPlatformGym,
  getStaffMember,
  listAttendance,
  listAuditLogs,
  listExpenses,
  listMembers,
  listMemberships,
  listNotifications,
  listPayments,
  listPlans,
  listStaff,
  listTrainerInvitations,
  listPlatformGyms,
  createPlan,
  updatePlan,
  deactivatePlan,
  createMembership,
  updateMembership,
  cancelMembership,
  createPayment,
  updatePayment,
  createExpense,
  updateExpense,
  approveExpense,
  rejectExpense,
  softDeleteExpense,
  createStaffMember,
  updateStaffMember,
  createTrainerInvitation,
  revokeTrainerInvitation,
  checkInMember,
  checkOutMember,
  markNotificationRead,
  createNotification,
  refundPayment,
  updatePlatformGymStatus,
  fetchHealth,
  createMember,
  deactivateMember,
  updateMember,
} from '@/services/gym-api'
import type {
  ExpensePayload,
  ExpenseQuery,
  ExpenseUpdatePayload,
  MemberPayload,
  MemberUpdatePayload,
  MembershipPayload,
  MembershipUpdatePayload,
  PaymentPayload,
  PaymentUpdatePayload,
  PlanPayload,
  PlanUpdatePayload,
  StaffCreatePayload,
  StaffUpdatePayload,
  TrainerInvitationCreatePayload,
  NotificationPayload,
} from '@/types/api'

export function useMembers(enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['members', gymId],
    enabled: Boolean(gymId) && enabled,
    queryFn: listMembers,
  })
}

export function useCreateMember() {
  const { gymId } = useSession()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: MemberPayload) => createMember(payload),
    onSuccess: async () => queryClient.invalidateQueries({ queryKey: ['members', gymId] }),
  })
}

export function useUpdateMember() {
  const { gymId } = useSession()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ memberId, payload }: { memberId: string; payload: MemberUpdatePayload }) => updateMember(memberId, payload),
    onSuccess: async () => queryClient.invalidateQueries({ queryKey: ['members', gymId] }),
  })
}

export function useDeactivateMember() {
  const { gymId } = useSession()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (memberId: string) => deactivateMember(memberId),
    onSuccess: async () => queryClient.invalidateQueries({ queryKey: ['members', gymId] }),
  })
}

export function useMember(memberId: string | undefined) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['members', gymId, memberId],
    enabled: Boolean(gymId && memberId),
    queryFn: () => getMember(memberId ?? ''),
  })
}

export function usePlans(enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['plans', gymId],
    enabled: Boolean(gymId) && enabled,
    queryFn: listPlans,
  })
}

export function usePlan(planId: string | undefined) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['plans', gymId, planId],
    enabled: Boolean(gymId && planId),
    queryFn: () => getPlan(planId ?? ''),
  })
}

export function useCreatePlan() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (payload: PlanPayload) => createPlan(payload),
    onSuccess: async () => client.invalidateQueries({ queryKey: ['plans', gymId] }),
  })
}

export function useUpdatePlan() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ planId, payload }: { planId: string; payload: PlanUpdatePayload }) => updatePlan(planId, payload),
    onSuccess: async () => client.invalidateQueries({ queryKey: ['plans', gymId] }),
  })
}

export function useDeactivatePlan() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (planId: string) => deactivatePlan(planId),
    onSuccess: async () => client.invalidateQueries({ queryKey: ['plans', gymId] }),
  })
}

export function useMemberships(enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['memberships', gymId],
    enabled: Boolean(gymId) && enabled,
    queryFn: listMemberships,
  })
}

export function useMembership(membershipId: string | undefined) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['memberships', gymId, membershipId],
    enabled: Boolean(gymId && membershipId),
    queryFn: () => getMembership(membershipId ?? ''),
  })
}

export function useCreateMembership() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (payload: MembershipPayload) => createMembership(payload),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['memberships', gymId] }),
      client.invalidateQueries({ queryKey: ['payments', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useUpdateMembership() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ membershipId, payload }: { membershipId: string; payload: MembershipUpdatePayload }) => updateMembership(membershipId, payload),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['memberships', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useCancelMembership() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (membershipId: string) => cancelMembership(membershipId),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['memberships', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useAttendance(enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['attendance', gymId],
    enabled: Boolean(gymId) && enabled,
    queryFn: listAttendance,
  })
}

export function useAttendanceRecord(attendanceId: string | undefined) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['attendance', gymId, attendanceId],
    enabled: Boolean(gymId && attendanceId),
    queryFn: () => getAttendance(attendanceId ?? ''),
  })
}

export function useCheckInMember() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (memberId: string) => checkInMember(memberId),
    onSuccess: async () => client.invalidateQueries({ queryKey: ['attendance', gymId] }),
  })
}

export function useCheckOutMember() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (memberId: string) => checkOutMember(memberId),
    onSuccess: async () => client.invalidateQueries({ queryKey: ['attendance', gymId] }),
  })
}

export function usePayments(enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['payments', gymId],
    enabled: Boolean(gymId) && enabled,
    queryFn: listPayments,
  })
}

export function useFinancialReport(enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['reports', 'financial', gymId],
    enabled: Boolean(gymId) && enabled,
    queryFn: getFinancialReport,
  })
}

export function usePayment(paymentId: string | undefined) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['payments', gymId, paymentId],
    enabled: Boolean(gymId && paymentId),
    queryFn: () => getPayment(paymentId ?? ''),
  })
}

export function useCreatePayment() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (payload: PaymentPayload) => createPayment(payload),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['payments', gymId] }),
      client.invalidateQueries({ queryKey: ['reports', 'financial', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useUpdatePayment() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ paymentId, payload }: { paymentId: string; payload: PaymentUpdatePayload }) => updatePayment(paymentId, payload),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['payments', gymId] }),
      client.invalidateQueries({ queryKey: ['reports', 'financial', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useRefundPayment() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (paymentId: string) => refundPayment(paymentId),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['payments', gymId] }),
      client.invalidateQueries({ queryKey: ['reports', 'financial', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useExpenses(query: ExpenseQuery, enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['expenses', gymId, query],
    enabled: Boolean(gymId) && enabled,
    queryFn: () => listExpenses(query),
  })
}

export function useExpense(expenseId: string | undefined) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['expenses', gymId, 'detail', expenseId],
    enabled: Boolean(gymId && expenseId),
    queryFn: () => getExpense(expenseId ?? ''),
  })
}

function useExpenseMutation<TVariables>(mutationFn: (variables: TVariables) => Promise<unknown>) {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['expenses', gymId] }),
      client.invalidateQueries({ queryKey: ['reports', 'financial', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useCreateExpense() {
  return useExpenseMutation((payload: ExpensePayload) => createExpense(payload))
}

export function useUpdateExpense() {
  return useExpenseMutation(({ expenseId, payload }: { expenseId: string; payload: ExpenseUpdatePayload }) => updateExpense(expenseId, payload))
}

export function useApproveExpense() {
  return useExpenseMutation((expenseId: string) => approveExpense(expenseId))
}

export function useRejectExpense() {
  return useExpenseMutation((expenseId: string) => rejectExpense(expenseId))
}

export function useSoftDeleteExpense() {
  return useExpenseMutation((expenseId: string) => softDeleteExpense(expenseId))
}

export function useStaff(enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['staff', gymId],
    enabled: Boolean(gymId) && enabled,
    queryFn: listStaff,
  })
}

export function useStaffMember(staffId: string | undefined) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['staff', gymId, staffId],
    enabled: Boolean(gymId && staffId),
    queryFn: () => getStaffMember(staffId ?? ''),
  })
}

export function useCreateStaffMember() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (payload: StaffCreatePayload) => createStaffMember(payload),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['staff', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useUpdateStaffMember() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ staffId, payload }: { staffId: string; payload: StaffUpdatePayload }) => updateStaffMember(staffId, payload),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['staff', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useTrainerInvitations(enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['trainer-invitations', gymId],
    enabled: Boolean(gymId) && enabled,
    queryFn: listTrainerInvitations,
  })
}

export function useCreateTrainerInvitation() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (payload: TrainerInvitationCreatePayload) => createTrainerInvitation(payload),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['trainer-invitations', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useRevokeTrainerInvitation() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (invitationId: string) => revokeTrainerInvitation(invitationId),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['trainer-invitations', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useNotifications() {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['notifications', gymId],
    enabled: Boolean(gymId),
    queryFn: listNotifications,
    refetchInterval: 60_000,
  })
}

export function useMarkNotificationRead() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (notificationId: string) => markNotificationRead(notificationId),
    onSuccess: async () => client.invalidateQueries({ queryKey: ['notifications', gymId] }),
  })
}

export function useCreateNotification() {
  const { gymId } = useSession()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (payload: NotificationPayload) => createNotification(payload),
    onSuccess: async () => Promise.all([
      client.invalidateQueries({ queryKey: ['notifications', gymId] }),
      client.invalidateQueries({ queryKey: ['audit', gymId] }),
    ]),
  })
}

export function useAuditLogs(page: number, pageSize: number, enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['audit', gymId, page, pageSize],
    enabled: Boolean(gymId) && enabled,
    queryFn: () => listAuditLogs(pageSize, page * pageSize),
    placeholderData: keepPreviousData,
  })
}

export function usePlatformGyms() {
  return useQuery({
    queryKey: ['platform', 'gyms'],
    queryFn: listPlatformGyms,
  })
}

export function usePlatformHealth() {
  return useQuery({
    queryKey: ['platform', 'health'],
    queryFn: fetchHealth,
    refetchInterval: 60_000,
  })
}

export function usePlatformGym(gymId: string | undefined) {
  return useQuery({
    queryKey: ['platform', 'gyms', gymId],
    enabled: Boolean(gymId),
    queryFn: () => getPlatformGym(gymId ?? ''),
  })
}

export function useUpdatePlatformGymStatus() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ gymId, isActive }: { gymId: string; isActive: boolean }) => updatePlatformGymStatus(gymId, isActive),
    onSuccess: async (gym) => Promise.all([
      client.invalidateQueries({ queryKey: ['platform', 'gyms'] }),
      client.setQueryData(['platform', 'gyms', gym.id], gym),
    ]),
  })
}
