import { Activity, CalendarCheck2, Clock3, CreditCard, LockKeyhole, ShieldCheck, Users, Wallet } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { EmptyState, ErrorState, LoadingState } from '@/components/app-states'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { useAttendance, useAuditLogs, useFinancialReport, useMembers, useMemberships, usePayments } from '@/hooks/queries'
import { getErrorMessage } from '@/lib/errors'
import { formatDateTime, formatMoney } from '@/lib/format'
import { can, roleLabel } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth-store'
import type { AttendanceRecord, Member, MemberMembership, Payment } from '@/types/api'
import { usePageTitle } from '@/hooks/use-page-title'

type ActivityRow = { id: string; title: string; detail: string; happenedAt: string }

function MetricCard({ title, value, detail, icon: Icon, footer }: {
  title: string
  value: string
  detail: string
  icon: LucideIcon
  footer?: ReactNode
}) {
  return (
    <Card className="min-w-0">
      <CardContent className="p-4 sm:p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="truncate text-sm font-medium text-zinc-500">{title}</p>
            <p className="mt-3 truncate text-2xl font-semibold tracking-tight text-zinc-950 sm:text-[28px]">{value}</p>
          </div>
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-emerald-50 text-accent"><Icon size={19} aria-hidden="true" /></span>
        </div>
        <p className="mt-2 min-h-5 text-xs text-zinc-500">{detail}</p>
        {footer}
      </CardContent>
    </Card>
  )
}

function MetricSkeleton({ title }: { title: string }) {
  return <MetricCard title={title} value="—" detail="Loading current data…" icon={Activity} />
}

function getRecentOperationalActivity(
  members: Member[],
  memberships: MemberMembership[],
  attendance: AttendanceRecord[],
  payments: Payment[],
): ActivityRow[] {
  const memberNames = new Map(members.map((member) => [member.id, member.full_name]))
  return [
    ...members.map((member) => ({ id: `member-${member.id}`, title: 'Member registered', detail: member.full_name, happenedAt: member.joined_at })),
    ...memberships.map((membership) => ({
      id: `membership-${membership.id}`,
      title: 'Membership assigned',
      detail: memberNames.get(membership.member_id) ?? 'Member record',
      happenedAt: membership.created_at,
    })),
    ...attendance.map((record) => ({
      id: `attendance-${record.id}`,
      title: 'Attendance recorded',
      detail: memberNames.get(record.member_id) ?? 'Member record',
      happenedAt: record.check_in,
    })),
    ...payments.map((payment) => ({
      id: `payment-${payment.id}`,
      title: `Payment ${payment.status.replaceAll('_', ' ')}`,
      detail: memberNames.get(payment.member_id) ?? 'Member record',
      happenedAt: payment.paid_at,
    })),
  ].sort((left, right) => new Date(right.happenedAt).getTime() - new Date(left.happenedAt).getTime()).slice(0, 8)
}

function OverviewHeader({ fullName, role, isSuperAdmin }: { fullName: string; role: string | undefined; isSuperAdmin: boolean }) {
  return (
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <p className="text-sm font-medium text-accent">GYMOS WORKSPACE</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-zinc-950 sm:text-3xl">Welcome, {fullName.split(' ')[0]}</h1>
        <p className="mt-2 text-sm text-zinc-500">Your gym's current operational overview.</p>
      </div>
      <span className="inline-flex w-fit items-center gap-2 rounded-full border border-emerald-100 bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-800"><ShieldCheck size={15} />{roleLabel(role, isSuperAdmin)}</span>
    </div>
  )
}

export function OperationalOverviewPage() {
  usePageTitle('Overview')
  const profile = useAuthStore((state) => state.profile)
  const canViewMembers = can(profile?.role, 'members:read')
  const canViewMemberships = can(profile?.role, 'memberships:read')
  const canViewAttendance = can(profile?.role, 'attendance:read') || can(profile?.role, 'attendance:manage')
  const canViewPayments = can(profile?.role, 'payments:read')
  const canViewFinancialReport = can(profile?.role, 'reports:financial_unrestricted')
  const canViewAuditLog = can(profile?.role, 'audit_logs:read')
  const isTrainer = profile?.role === 'trainer'

  const membersQuery = useMembers(canViewMembers)
  const membershipsQuery = useMemberships(canViewMemberships)
  const attendanceQuery = useAttendance(canViewAttendance)
  const paymentsQuery = usePayments(canViewPayments)
  const financialQuery = useFinancialReport(canViewFinancialReport)
  const auditQuery = useAuditLogs(0, 8, canViewAuditLog)
  const [clock, setClock] = useState<number | null>(null)

  useEffect(() => {
    const initialTick = window.setTimeout(() => setClock(Date.now()), 0)
    const timer = window.setInterval(() => setClock(Date.now()), 60_000)
    return () => {
      window.clearTimeout(initialTick)
      window.clearInterval(timer)
    }
  }, [])

  const coreQueries = [
    ...(canViewMembers ? [membersQuery] : []),
    ...(canViewMemberships ? [membershipsQuery] : []),
    ...(canViewAttendance ? [attendanceQuery] : []),
    ...(canViewPayments ? [paymentsQuery] : []),
  ]
  const retryCoreQueries = () => {
    void Promise.all(coreQueries.map((query) => query.refetch()))
  }
  const unavailableCoreQuery = coreQueries.find((query) => query.isError && query.data === undefined)

  if (coreQueries.some((query) => query.isPending)) return <LoadingState label="Loading your operational overview…" />
  if (unavailableCoreQuery) {
    return (
      <div className="space-y-6">
        <OverviewHeader fullName={profile?.fullName ?? ''} role={profile?.role} isSuperAdmin={profile?.isSuperAdmin ?? false} />
        <ErrorState title="Dashboard data is unavailable" message={getErrorMessage(unavailableCoreQuery.error)} onRetry={retryCoreQueries} />
      </div>
    )
  }

  const members = membersQuery.data ?? []
  const memberships = membershipsQuery.data ?? []
  const attendance = attendanceQuery.data ?? []
  const payments = paymentsQuery.data ?? []
  const now = clock === null ? null : new Date(clock)
  const activeMembers = members.filter((member) => member.is_active).length
  const currentMemberships = now
    ? memberships.filter((membership) => {
      const start = new Date(membership.start_date).getTime()
      const end = new Date(membership.end_date).getTime()
      return membership.status === 'active' && Number.isFinite(start) && Number.isFinite(end) && start <= now.getTime() && end >= now.getTime()
    })
    : null
  const expiringMemberships = now
    ? memberships.filter((membership) => {
      const start = new Date(membership.start_date).getTime()
      const end = new Date(membership.end_date).getTime()
      return membership.status === 'active'
        && Number.isFinite(start) && Number.isFinite(end)
        && start <= now.getTime() && end >= now.getTime()
        && end <= now.getTime() + 7 * 24 * 60 * 60 * 1000
    })
    : []
  const todayAttendance = now
    ? attendance.filter((record) => {
      const checkIn = new Date(record.check_in)
      return Number.isFinite(checkIn.getTime()) && checkIn.toDateString() === now.toDateString()
    }).sort((left, right) => new Date(right.check_in).getTime() - new Date(left.check_in).getTime())
    : null
  const memberNames = new Map(members.map((member) => [member.id, member.full_name]))
  const operationalActivity = getRecentOperationalActivity(members, memberships, attendance, payments)
  const auditActivity: ActivityRow[] = (auditQuery.data ?? []).map((entry) => ({
    id: entry.id,
    title: entry.description || entry.action.replaceAll('_', ' ').toLowerCase(),
    detail: `${entry.entity_type} · ${entry.action.replaceAll('_', ' ').toLowerCase()}`,
    happenedAt: entry.created_at,
  }))
  const recentActivity = canViewAuditLog ? auditActivity : operationalActivity
  const revenueCollected = financialQuery.data?.total_completed_payments
  const revenueAmount = revenueCollected === undefined ? null : finiteAmount(revenueCollected)

  return (
    <div className="space-y-7">
      <OverviewHeader fullName={profile?.fullName ?? ''} role={profile?.role} isSuperAdmin={profile?.isSuperAdmin ?? false} />

      {coreQueries.some((query) => query.isError && query.data !== undefined) ? (
        <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">Some dashboard data could not refresh. Previously loaded values are shown where available.</p>
      ) : null}

      <section className={isTrainer ? 'grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3' : 'grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4'} aria-label="Operational key metrics">
        <MetricCard title={isTrainer ? 'Assigned members' : 'Members'} value={members.length.toLocaleString()} detail={`${activeMembers.toLocaleString()} active member records`} icon={Users} />
        {currentMemberships === null ? <MetricSkeleton title="Active memberships" /> : <MetricCard title="Active memberships" value={currentMemberships.length.toLocaleString()} detail="Active status within the plan dates" icon={CreditCard} />}
        {todayAttendance === null ? <MetricSkeleton title="Today's attendance" /> : <MetricCard title="Today's attendance" value={todayAttendance.length.toLocaleString()} detail="Check-ins recorded in your local day" icon={CalendarCheck2} />}
        {isTrainer ? null : !canViewFinancialReport ? (
          <MetricCard title="Revenue collected" value="Restricted" detail="Financial summary is available to gym owners." icon={LockKeyhole} />
        ) : financialQuery.isPending ? <MetricSkeleton title="Revenue collected" /> : financialQuery.isError ? (
          <MetricCard title="Revenue collected" value="Unavailable" detail={getErrorMessage(financialQuery.error)} icon={Wallet} footer={<Button className="mt-2 h-8 px-2 text-xs" variant="secondary" onClick={() => void financialQuery.refetch()}>Retry report</Button>} />
        ) : revenueAmount === null ? (
          <MetricCard title="Revenue collected" value="Unavailable" detail="The financial report returned an invalid amount." icon={Wallet} />
        ) : (
          <MetricCard title="Revenue collected" value={formatMoney(revenueAmount)} detail="Completed payments · all time" icon={Wallet} />
        )}
      </section>

      <section className="grid gap-5 xl:grid-cols-[1.15fr_0.85fr]">
        <Card>
          <CardContent className="p-5 sm:p-6">
            <div className="mb-5 flex items-start justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-zinc-950">Today's check-ins</h2>
                <p className="mt-1 text-sm text-zinc-500">Recent attendance records from the current local day.</p>
              </div>
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-zinc-100 text-zinc-600"><Clock3 size={17} /></span>
            </div>
            {todayAttendance === null ? <LoadingState label="Checking today's attendance…" /> : todayAttendance.length === 0 ? (
              <EmptyState title="No check-ins recorded today" description="New attendance records will appear here when members check in." className="min-h-48" />
            ) : (
              <div className="divide-y divide-zinc-100">
                {todayAttendance.slice(0, 6).map((record) => (
                  <div key={record.id} className="flex items-center justify-between gap-4 py-3 first:pt-0 last:pb-0">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-zinc-900">{memberNames.get(record.member_id) ?? 'Member record'}</p>
                      <p className="mt-0.5 text-xs capitalize text-zinc-500">{record.status.replaceAll('_', ' ')}</p>
                    </div>
                    <time className="shrink-0 text-xs text-zinc-500">{formatDateTime(record.check_in)}</time>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5 sm:p-6">
            <div className="mb-5 flex items-start justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-zinc-950">Membership watch</h2>
                <p className="mt-1 text-sm text-zinc-500">Active memberships ending in the next seven days.</p>
              </div>
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-amber-50 text-amber-700"><CalendarCheck2 size={17} /></span>
            </div>
            {currentMemberships === null ? <LoadingState label="Checking membership dates…" /> : expiringMemberships.length === 0 ? (
              <EmptyState title="No upcoming expirations" description="There are no active memberships ending within the next seven days." className="min-h-48" />
            ) : (
              <div className="divide-y divide-zinc-100">
                {expiringMemberships.slice(0, 6).map((membership) => (
                  <div key={membership.id} className="flex items-center justify-between gap-4 py-3 first:pt-0 last:pb-0">
                    <p className="truncate text-sm font-medium text-zinc-900">{memberNames.get(membership.member_id) ?? 'Member record'}</p>
                    <time className="shrink-0 text-xs text-amber-700">Ends {formatDateTime(membership.end_date)}</time>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </section>

      <Card>
        <CardContent className="p-5 sm:p-6">
          <div className="mb-5">
            <h2 className="text-base font-semibold text-zinc-950">Recent activity</h2>
            <p className="mt-1 text-sm text-zinc-500">{canViewAuditLog ? 'Recent audit events for this gym.' : canViewPayments ? 'Recent member, membership, attendance and payment records.' : 'Recent assigned member, membership, and attendance records.'}</p>
          </div>
          {canViewAuditLog && auditQuery.isPending ? <LoadingState label="Loading audit activity…" /> : canViewAuditLog && auditQuery.isError ? (
            <ErrorState title="Audit activity is unavailable" message={getErrorMessage(auditQuery.error)} onRetry={() => void auditQuery.refetch()} />
          ) : recentActivity.length === 0 ? (
            <EmptyState title="No recent activity" description="New activity recorded by GymOS will appear here." className="min-h-48" />
          ) : (
            <div className="divide-y divide-zinc-100">
              {recentActivity.map((activity) => (
                <div key={activity.id} className="flex items-start justify-between gap-4 py-3 first:pt-0 last:pb-0">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-zinc-900">{activity.title}</p>
                    <p className="mt-0.5 truncate text-xs capitalize text-zinc-500">{activity.detail}</p>
                  </div>
                  <time className="shrink-0 text-xs text-zinc-500">{formatDateTime(activity.happenedAt)}</time>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

function finiteAmount(value: string | number) {
  const amount = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(amount) ? amount : null
}
