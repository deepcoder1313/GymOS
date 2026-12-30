import { ArrowLeft, CalendarDays, Mail, MapPin, Pencil, Phone, UserCheck, UserRound } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { EmptyState, ErrorState, LoadingState } from '@/components/app-states'
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from '@/components/ui/alert-dialog'
import { StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { useAttendance, useDeactivateMember, useMember, useMemberships, usePayments, usePlans, useStaff, useUpdateMember } from '@/hooks/queries'
import { getErrorMessage } from '@/lib/errors'
import { formatDate, formatDateTime, formatMoney } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth-store'
import { usePageTitle } from '@/hooks/use-page-title'
import { MemberFormDialog } from './member-form-dialog'
import { memberFormPayload } from './member-form-data'
import type { MemberValues } from '@/schemas/forms'

function HistoryPanel({
  title,
  description,
  loading,
  error,
  hasData,
  empty,
  onRetry,
  children,
}: {
  title: string
  description: string
  loading: boolean
  error: unknown
  hasData: boolean
  empty: boolean
  onRetry: () => void
  children: ReactNode
}) {
  return (
    <Card>
      <CardContent className="p-5">
        <div className="mb-4">
          <h2 className="text-sm font-semibold text-zinc-950">{title}</h2>
          <p className="mt-1 text-xs text-zinc-500">{description}</p>
        </div>
        {loading && !hasData ? <LoadingState label={`Loading ${title.toLowerCase()}…`} /> : error && !hasData ? (
          <ErrorState title={`${title} unavailable`} message={getErrorMessage(error)} onRetry={onRetry} />
        ) : empty ? (
          <EmptyState title={`No ${title.toLowerCase()} yet`} description="Records returned for this member will appear here." className="min-h-40" />
        ) : (
          <>
            {error ? <p role="status" className="mb-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">Refresh failed; cached records are shown.</p> : null}
            {children}
          </>
        )}
      </CardContent>
    </Card>
  )
}

export function MemberDetailPage() {
  const { memberId } = useParams()
  const profile = useAuthStore((state) => state.profile)
  const canWrite = can(profile?.role, 'members:write')
  const canDeactivate = can(profile?.role, 'members:deactivate')
  const canReadMemberships = can(profile?.role, 'memberships:read')
  const canReadPlans = can(profile?.role, 'plans:read')
  const canReadPayments = can(profile?.role, 'payments:read')
  const canReadAttendance = can(profile?.role, 'attendance:read') || can(profile?.role, 'attendance:manage')
  const canManageTrainer = profile?.role === 'owner' && can(profile?.role, 'staff:read')
  const isTrainer = profile?.role === 'trainer'

  const memberQuery = useMember(memberId)
  const membershipsQuery = useMemberships(canReadMemberships)
  const plansQuery = usePlans(canReadPlans)
  const paymentsQuery = usePayments(canReadPayments)
  const attendanceQuery = useAttendance(canReadAttendance)
  const staffQuery = useStaff(canManageTrainer)
  const updateMutation = useUpdateMember()
  const deactivateMutation = useDeactivateMember()
  const [formOpen, setFormOpen] = useState(false)
  const [confirmDeactivate, setConfirmDeactivate] = useState(false)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [trainerDraft, setTrainerDraft] = useState<{ memberId: string; trainerUserId: string } | null>(null)
  const member = memberQuery.data
  usePageTitle(member ? member.full_name : 'Member details')

  async function saveMember(values: MemberValues) {
    if (!memberId) return
    await updateMutation.mutateAsync({ memberId, payload: memberFormPayload(values) })
    toast.success('Member details updated.')
  }

  async function deactivate() {
    if (!memberId) return
    setStatusError(null)
    try {
      await deactivateMutation.mutateAsync(memberId)
      setConfirmDeactivate(false)
      toast.success('Member deactivated.')
    } catch (error) {
      setStatusError(getErrorMessage(error))
    }
  }

  async function reactivate() {
    if (!memberId) return
    setStatusError(null)
    try {
      await updateMutation.mutateAsync({ memberId, payload: { is_active: true } })
      toast.success('Member reactivated.')
    } catch (error) {
      setStatusError(getErrorMessage(error))
    }
  }

  async function saveTrainerAssignment(nextTrainerUserId: string) {
    if (!memberId) return
    setStatusError(null)
    try {
      await updateMutation.mutateAsync({
        memberId,
        payload: { trainer_user_id: nextTrainerUserId || null },
      })
      setTrainerDraft(null)
      toast.success(nextTrainerUserId ? 'Trainer assigned to member.' : 'Trainer unassigned from member.')
    } catch (error) {
      setStatusError(getErrorMessage(error))
    }
  }

  if (!memberId) return <EmptyState title="Member not found" description="This route is missing a member ID." />
  if (memberQuery.isPending) return <LoadingState label="Loading member details…" />
  if (memberQuery.isError || !member) {
    return <ErrorState title="Member could not be loaded" message={memberQuery.isError ? getErrorMessage(memberQuery.error) : 'The member endpoint returned no record.'} onRetry={() => void memberQuery.refetch()} />
  }

  const memberMemberships = (membershipsQuery.data ?? []).filter((membership) => membership.member_id === memberId)
  const memberPayments = (paymentsQuery.data ?? []).filter((payment) => payment.member_id === memberId)
  const memberAttendance = (attendanceQuery.data ?? []).filter((record) => record.member_id === memberId)
  const planNames = new Map((plansQuery.data ?? []).map((plan) => [plan.id, plan.name]))
  const trainers = (staffQuery.data ?? []).filter((item) => item.role === 'trainer')
  const assignedTrainer = trainers.find((item) => item.user_id === member.trainer_user_id)
  const activeTrainerValue = (trainerDraft?.memberId === member.id ? trainerDraft.trainerUserId : null) ?? (member.trainer_user_id ?? '')
  const assignmentChanged = activeTrainerValue !== (member.trainer_user_id ?? '')

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
        <div className="min-w-0">
          <Button asChild variant="ghost" size="sm" className="-ml-2 mb-3"><Link to="/app/members"><ArrowLeft size={16} /> Members</Link></Button>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 sm:text-3xl">{member.full_name}</h1>
            <StatusBadge tone={member.is_active ? 'positive' : 'neutral'}>{member.is_active ? 'Active' : 'Inactive'}</StatusBadge>
          </div>
          <p className="mt-2 text-sm text-zinc-500">Member since {formatDate(member.joined_at)}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canWrite ? <Button variant="secondary" onClick={() => setFormOpen(true)}><Pencil size={15} /> Edit member</Button> : null}
          {member.is_active && canDeactivate ? <Button variant="danger" onClick={() => setConfirmDeactivate(true)}>Deactivate</Button> : null}
          {!member.is_active && canWrite ? <Button variant="secondary" disabled={updateMutation.isPending} onClick={() => void reactivate()}>{updateMutation.isPending ? 'Reactivating…' : 'Reactivate'}</Button> : null}
        </div>
      </div>

      {statusError ? <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{statusError}</p> : null}

      <Card>
        <CardContent className="grid gap-5 p-5 sm:grid-cols-2 xl:grid-cols-4 sm:p-6">
          <DetailValue icon={Phone} label="Phone" value={member.phone} />
          <DetailValue icon={Mail} label="Email" value={member.email || 'Not provided'} />
          <DetailValue icon={UserRound} label="Gender" value={member.gender || 'Not provided'} />
          <DetailValue icon={CalendarDays} label="Date of birth" value={formatDate(member.date_of_birth)} />
          <DetailValue icon={Phone} label="Emergency contact" value={member.emergency_contact || 'Not provided'} />
          {isTrainer ? <DetailValue icon={UserCheck} label="Assigned trainer" value={profile?.fullName || 'You'} /> : canManageTrainer ? <DetailValue icon={UserCheck} label="Assigned trainer" value={assignedTrainer ? assignedTrainer.full_name : member.trainer_user_id ? 'Assigned trainer' : 'Unassigned'} /> : null}
          <DetailValue icon={MapPin} label="Address" value={member.address || 'Not provided'} wide />
        </CardContent>
      </Card>

      {canManageTrainer ? (
        <Card>
          <CardContent className="flex flex-col gap-4 p-5 sm:flex-row sm:items-end sm:justify-between sm:p-6">
            <div className="min-w-0 flex-1 space-y-1">
              <label htmlFor="member-trainer-select" className="block text-sm font-semibold text-zinc-950">Trainer assignment</label>
              <p className="text-xs text-zinc-500">Assign at most one active Trainer to this member, reassign to another Trainer, or unassign.</p>
              <select
                id="member-trainer-select"
                className="mt-2 h-10 w-full max-w-md rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-800 shadow-sm"
                value={activeTrainerValue}
                disabled={staffQuery.isPending || updateMutation.isPending}
                onChange={(event) => setTrainerDraft({ memberId: member.id, trainerUserId: event.target.value })}
              >
                <option value="">Unassigned</option>
                {trainers
                  .filter((trainer) => trainer.is_active || trainer.user_id === member.trainer_user_id)
                  .map((trainer) => (
                    <option key={trainer.user_id} value={trainer.user_id}>
                      {trainer.full_name} ({trainer.email}){trainer.is_active ? '' : ' · Inactive'}
                    </option>
                  ))}
              </select>
            </div>
            <Button
              variant="secondary"
              disabled={!assignmentChanged || updateMutation.isPending}
              onClick={() => void saveTrainerAssignment(activeTrainerValue)}
            >
              {updateMutation.isPending ? 'Saving…' : 'Save assignment'}
            </Button>
          </CardContent>
        </Card>
      ) : null}

      <section className={canReadPayments ? 'grid gap-4 xl:grid-cols-3' : 'grid gap-4 xl:grid-cols-2'} aria-label="Member history">
        <HistoryPanel title="Membership history" description="Membership records returned for this member." loading={membershipsQuery.isPending} error={membershipsQuery.error} hasData={membershipsQuery.data !== undefined} empty={memberMemberships.length === 0} onRetry={() => void membershipsQuery.refetch()}>
          <div className="space-y-3">
            {canReadPlans && plansQuery.isError ? <p role="status" className="mb-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">Plan names are unavailable. <button className="font-medium underline" onClick={() => void plansQuery.refetch()}>Retry</button></p> : null}
            <div className="max-h-96 space-y-3 overflow-y-auto pr-1">
              {memberMemberships.map((membership) => (
                <div key={membership.id} className="rounded-lg border border-zinc-100 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium text-zinc-900">
                      {!canReadPlans ? 'Membership plan' : plansQuery.isPending ? 'Loading plan…' : planNames.get(membership.plan_id) ?? 'Plan details unavailable'}
                    </span>
                    <StatusBadge tone={membership.status === 'active' ? 'positive' : 'neutral'}>{membership.status}</StatusBadge>
                  </div>
                  {!isTrainer && membership.price !== undefined ? <p className="mt-1 text-xs text-zinc-500">{formatMoney(membership.price)}</p> : null}
                  <p className="mt-1 text-xs text-zinc-500">{formatDate(membership.start_date)} – {formatDate(membership.end_date)}</p>
                </div>
              ))}
            </div>
          </div>
        </HistoryPanel>

        {canReadPayments ? (
          <HistoryPanel title="Payment history" description="Payment records returned for this member." loading={paymentsQuery.isPending} error={paymentsQuery.error} hasData={paymentsQuery.data !== undefined} empty={memberPayments.length === 0} onRetry={() => void paymentsQuery.refetch()}>
            <div className="max-h-96 space-y-3 overflow-y-auto pr-1">
              {memberPayments.map((payment) => (
                <div key={payment.id} className="flex items-start justify-between gap-3 rounded-lg border border-zinc-100 p-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium capitalize text-zinc-900">{payment.status}</p>
                    <p className="mt-1 text-xs capitalize text-zinc-500">{payment.payment_method} · {formatDateTime(payment.paid_at)}</p>
                  </div>
                  <span className="shrink-0 text-sm font-semibold text-zinc-900">{formatMoney(payment.amount)}</span>
                </div>
              ))}
            </div>
          </HistoryPanel>
        ) : null}

        <HistoryPanel title="Attendance history" description="Attendance records returned for this member." loading={attendanceQuery.isPending} error={attendanceQuery.error} hasData={attendanceQuery.data !== undefined} empty={memberAttendance.length === 0} onRetry={() => void attendanceQuery.refetch()}>
          <div className="max-h-96 space-y-3 overflow-y-auto pr-1">
            {memberAttendance.map((record) => (
              <div key={record.id} className="flex items-start justify-between gap-3 rounded-lg border border-zinc-100 p-3">
                <div>
                  <p className="text-sm font-medium capitalize text-zinc-900">{record.status.replaceAll('_', ' ')}</p>
                  <p className="mt-1 text-xs text-zinc-500">In {formatDateTime(record.check_in)}</p>
                  {record.check_out ? <p className="mt-0.5 text-xs text-zinc-500">Out {formatDateTime(record.check_out)}</p> : null}
                </div>
              </div>
            ))}
          </div>
        </HistoryPanel>
      </section>

      {formOpen ? <MemberFormDialog key={member.id} member={member} onOpenChange={setFormOpen} onSave={saveMember} saving={updateMutation.isPending} /> : null}

      <AlertDialog open={confirmDeactivate} onOpenChange={setConfirmDeactivate}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Deactivate this member?</AlertDialogTitle>
            <AlertDialogDescription>{member.full_name} will be marked inactive. Their historical membership, payment, and attendance records will remain available.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deactivateMutation.isPending}>Cancel</AlertDialogCancel>
            <AlertDialogAction disabled={deactivateMutation.isPending} onClick={(event) => { event.preventDefault(); void deactivate() }}>{deactivateMutation.isPending ? 'Deactivating…' : 'Deactivate member'}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

function DetailValue({ icon: Icon, label, value, wide = false }: { icon: LucideIcon; label: string; value: string; wide?: boolean }) {
  return (
    <div className={wide ? 'sm:col-span-2 xl:col-span-4' : ''}>
      <div className="flex items-center gap-2 text-xs font-medium text-zinc-500"><Icon size={14} aria-hidden="true" />{label}</div>
      <p className="mt-2 break-words text-sm text-zinc-900">{value}</p>
    </div>
  )
}
