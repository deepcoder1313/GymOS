import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useSession } from '@/hooks/use-session'
import {
  getMember,
  getFinancialReport,
  getPayment,
  listAttendance,
  listAuditLogs,
  listExpenses,
  listMembers,
  listMemberships,
  listNotifications,
  listPayments,
  listPlans,
  createMember,
  deactivateMember,
  updateMember,
} from '@/services/gym-api'
import type { ExpenseQuery, MemberPayload, MemberUpdatePayload } from '@/types/api'

export function useMembers() {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['members', gymId],
    enabled: Boolean(gymId),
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

export function usePlans() {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['plans', gymId],
    enabled: Boolean(gymId),
    queryFn: listPlans,
  })
}

export function useMemberships() {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['memberships', gymId],
    enabled: Boolean(gymId),
    queryFn: listMemberships,
  })
}

export function useAttendance() {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['attendance', gymId],
    enabled: Boolean(gymId),
    queryFn: listAttendance,
  })
}

export function usePayments() {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['payments', gymId],
    enabled: Boolean(gymId),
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

export function useExpenses(query: ExpenseQuery, enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['expenses', gymId, query],
    enabled: Boolean(gymId) && enabled,
    queryFn: () => listExpenses(query),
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

export function useAuditLogs(page: number, pageSize: number, enabled = true) {
  const { gymId } = useSession()
  return useQuery({
    queryKey: ['audit', gymId, page, pageSize],
    enabled: Boolean(gymId) && enabled,
    queryFn: () => listAuditLogs(pageSize, page * pageSize),
    placeholderData: keepPreviousData,
  })
}
