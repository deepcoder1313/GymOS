import { zodResolver } from '@hookform/resolvers/zod'
import { Eye, LogIn, LogOut, Plus, Search } from 'lucide-react'
import type { FormEvent } from 'react'
import { useMemo, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { toast } from 'sonner'
import { EmptyState, ErrorState, LoadingState } from '@/components/app-states'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Field, Input, Textarea } from '@/components/ui/field'
import {
  useAttendance,
  useAttendanceRecord,
  useCheckInMember,
  useCheckOutMember,
  useCreatePayment,
  useMembers,
  useMemberships,
  usePlans,
  usePayment,
  usePayments,
  useRefundPayment,
  useUpdatePayment,
} from '@/hooks/queries'
import { getErrorMessage } from '@/lib/errors'
import { formatDate, formatDateTime, formatMoney, formatTime, toDateInput, todayInputValue } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth-store'
import { usePageTitle } from '@/hooks/use-page-title'
import { paymentOperationalEditSchema, paymentSchema, type PaymentOperationalEditValues, type PaymentValues } from '@/schemas/forms'
import type { AttendanceRecord, Member, Payment, PaymentUpdatePayload } from '@/types/api'
import { ConfirmDialog, PageHeading, StatusPill, TableBody, TableCell, TableFrame, TableHead } from './shared'

const selectClass = 'h-10 w-full rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-800 shadow-sm'
type PaymentFilter = 'all' | 'completed' | 'pending' | 'failed' | 'refunded'

function PaymentCreateDialog({ members, onClose, onSave, saving }: {
  members: Member[]
  onClose: () => void
  onSave: (values: PaymentValues) => Promise<void>
  saving: boolean
}) {
  const [serverError, setServerError] = useState<string | null>(null)
  const membershipsQuery = useMemberships()
  const form = useForm<PaymentValues>({ resolver: zodResolver(paymentSchema), defaultValues: { member_id: '', membership_id: '', amount: '', payment_method: 'cash', transaction_reference: '', notes: '' } })
  const selectedMemberId = useWatch({ control: form.control, name: 'member_id' })
  const errors = form.formState.errors
  const memberships = (membershipsQuery.data ?? []).filter((item) => item.member_id === selectedMemberId && item.status === 'active')
  async function submit(values: PaymentValues) { setServerError(null); try { await onSave(values); onClose() } catch (error) { setServerError(getErrorMessage(error)) } }
  return <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}><DialogContent className="max-w-xl"><DialogHeader><DialogTitle>Record payment</DialogTitle><DialogDescription>Payments are recorded as completed by the backend. Select the related member and, when applicable, their membership.</DialogDescription></DialogHeader>{serverError ? <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p> : null}{membershipsQuery.isError ? <p role="alert" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">Membership choices could not be loaded. You can still record a payment without linking a membership.</p> : null}<form className="space-y-4" noValidate onSubmit={form.handleSubmit(submit)}><Field label="Member" htmlFor="payment-member" error={errors.member_id?.message}><select id="payment-member" className={selectClass} {...form.register('member_id')}><option value="">Choose a member</option>{members.filter((member) => member.is_active).map((member) => <option key={member.id} value={member.id}>{member.full_name} · {member.phone}</option>)}</select></Field><Field label="Membership (optional)" htmlFor="payment-membership" error={errors.membership_id?.message}><select id="payment-membership" className={selectClass} {...form.register('membership_id')}><option value="">No linked membership</option>{memberships.map((membership) => <option key={membership.id} value={membership.id}>Ends {formatDate(membership.end_date)}{membership.price !== undefined ? ` · ${formatMoney(membership.price)}` : ''}</option>)}</select></Field><div className="grid gap-4 sm:grid-cols-2"><Field label="Amount (INR)" htmlFor="payment-amount" error={errors.amount?.message}><Input id="payment-amount" inputMode="decimal" {...form.register('amount')} /></Field><Field label="Payment method" htmlFor="payment-method" error={errors.payment_method?.message}><select id="payment-method" className={selectClass} {...form.register('payment_method')}><option value="cash">Cash</option><option value="upi">UPI</option></select></Field></div><Field label="Transaction reference" htmlFor="payment-reference" error={errors.transaction_reference?.message}><Input id="payment-reference" maxLength={150} {...form.register('transaction_reference')} /></Field><Field label="Notes" htmlFor="payment-notes" error={errors.notes?.message}><Textarea id="payment-notes" {...form.register('notes')} /></Field><div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving || members.length === 0}>{saving ? 'Saving…' : 'Record payment'}</Button></div></form></DialogContent></Dialog>
}

function PaymentEditDialog({ payment, owner, onClose, onSave, saving }: {
  payment: Payment
  owner: boolean
  onClose: () => void
  onSave: (values: PaymentOperationalEditValues) => Promise<void>
  saving: boolean
}) {
  const [serverError, setServerError] = useState<string | null>(null)
  const canEditFinancialFields = owner && payment.status === 'pending'
  const canEditOperationalFields = payment.status === 'pending'
  const form = useForm<PaymentOperationalEditValues>({
    resolver: zodResolver(paymentOperationalEditSchema),
    defaultValues: {
      amount: canEditFinancialFields ? String(payment.amount) : undefined,
      payment_method: canEditOperationalFields ? (payment.payment_method === 'upi' ? 'upi' : 'cash') : undefined,
      transaction_reference: canEditOperationalFields ? payment.transaction_reference ?? '' : undefined,
      status: canEditFinancialFields && ['completed', 'pending', 'failed'].includes(payment.status) ? payment.status as 'completed' | 'pending' | 'failed' : undefined,
      notes: payment.notes ?? '',
    },
  })
  const errors = form.formState.errors
  async function submit(values: PaymentOperationalEditValues) { setServerError(null); try { await onSave(values); onClose() } catch (error) { setServerError(getErrorMessage(error)) } }
  return <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}><DialogContent className="max-w-xl"><DialogHeader><DialogTitle>Edit payment</DialogTitle><DialogDescription>{payment.status === 'pending' ? 'The backend restricts Managers to operational fields on pending records; Owners can edit permitted financial fields.' : 'This payment is financially protected. Only the note field can be edited here.'}</DialogDescription></DialogHeader>{serverError ? <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p> : null}<form className="space-y-4" noValidate onSubmit={form.handleSubmit(submit)}>{canEditFinancialFields ? <div className="grid gap-4 sm:grid-cols-2"><Field label="Amount (INR)" htmlFor="payment-edit-amount" error={errors.amount?.message}><Input id="payment-edit-amount" inputMode="decimal" {...form.register('amount')} /></Field><Field label="Status" htmlFor="payment-edit-status" error={errors.status?.message}><select id="payment-edit-status" className={selectClass} {...form.register('status')}><option value="pending">Pending</option><option value="completed">Completed</option><option value="failed">Failed</option></select></Field></div> : null}{canEditOperationalFields ? <><Field label="Payment method" htmlFor="payment-edit-method" error={errors.payment_method?.message}><select id="payment-edit-method" className={selectClass} {...form.register('payment_method')}><option value="cash">Cash</option><option value="upi">UPI</option></select></Field><Field label="Transaction reference" htmlFor="payment-edit-reference" error={errors.transaction_reference?.message}><Input id="payment-edit-reference" maxLength={150} {...form.register('transaction_reference')} /></Field></> : null}<Field label="Notes" htmlFor="payment-edit-notes" error={errors.notes?.message}><Textarea id="payment-edit-notes" {...form.register('notes')} /></Field><div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</Button></div></form></DialogContent></Dialog>
}

export function PaymentsPage() {
  usePageTitle('Payments')
  const profile = useAuthStore((state) => state.profile)
  const query = usePayments()
  const membersQuery = useMembers()
  const membershipsQuery = useMemberships()
  const plansQuery = usePlans()
  const create = useCreatePayment()
  const update = useUpdatePayment()
  const refund = useRefundPayment()
  const canCreate = can(profile?.role, 'payments:create')
  const canUpdate = can(profile?.role, 'payments:update_operational')
  const isOwner = profile?.role === 'owner'
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<PaymentFilter>('all')
  const [createOpen, setCreateOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<Payment | null>(null)
  const [detailId, setDetailId] = useState<string | undefined>()
  const [refundTarget, setRefundTarget] = useState<Payment | null>(null)
  const detailQuery = usePayment(detailId)
  const members = useMemo(() => membersQuery.data ?? [], [membersQuery.data])
  const memberships = useMemo(() => membershipsQuery.data ?? [], [membershipsQuery.data])
  const plans = useMemo(() => plansQuery.data ?? [], [plansQuery.data])
  const memberById = useMemo(() => new Map(members.map((member) => [member.id, member])), [members])
  const membershipById = useMemo(() => new Map(memberships.map((item) => [item.id, item])), [memberships])
  const planById = useMemo(() => new Map(plans.map((plan) => [plan.id, plan])), [plans])
  const visible = useMemo(() => {
    const term = search.trim().toLocaleLowerCase()
    return (query.data ?? []).filter((item) => (filter === 'all' || item.status === filter) && (!term || `${memberById.get(item.member_id)?.full_name ?? ''} ${item.transaction_reference ?? ''} ${item.payment_method} ${item.status}`.toLocaleLowerCase().includes(term)))
  }, [query.data, search, filter, memberById])
  async function createPayment(values: PaymentValues) {
    await create.mutateAsync({ member_id: values.member_id, membership_id: values.membership_id || null, amount: values.amount, payment_method: values.payment_method, transaction_reference: values.transaction_reference || null, notes: values.notes || null })
    toast.success('Payment recorded.')
  }
  async function updatePayment(values: PaymentOperationalEditValues) {
    if (!editTarget) return
    const payload: PaymentUpdatePayload = {
      ...(values.amount !== undefined ? { amount: values.amount } : {}),
      ...(values.payment_method !== undefined ? { payment_method: values.payment_method } : {}),
      ...(values.transaction_reference !== undefined ? { transaction_reference: values.transaction_reference } : {}),
      ...(values.status !== undefined ? { status: values.status } : {}),
      ...(values.notes !== undefined ? { notes: values.notes } : {}),
    }
    await update.mutateAsync({ paymentId: editTarget.id, payload })
    toast.success('Payment updated.')
  }
  if (query.isPending || membersQuery.isPending) return <LoadingState label="Loading payments…" />
  const errorQuery = query.isError ? query : membersQuery
  if (errorQuery.isError && errorQuery.data === undefined) return <ErrorState title="Payments could not be loaded" message={getErrorMessage(errorQuery.error)} onRetry={() => { void query.refetch(); void membersQuery.refetch() }} />
  const payments = query.data ?? []
  return <div className="space-y-6"><PageHeading title="Payments" description="Review gym payment records and record authorized payments." action={canCreate ? <Button onClick={() => setCreateOpen(true)}><Plus size={16} /> Record payment</Button> : undefined} />{query.isError || membersQuery.isError || membershipsQuery.isError || plansQuery.isError ? <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-zinc-900">Some payment or related membership data could not be refreshed. Previously loaded records remain visible where available.</p> : null}<Card><CardContent className="space-y-4 p-4 sm:p-5"><div className="flex flex-col gap-3 sm:flex-row"><label className="relative min-w-0 flex-1"><span className="sr-only">Search payments</span><Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" aria-hidden="true" /><Input className="pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search member, reference or method" /></label><label className="w-full sm:w-44"><span className="sr-only">Filter payment status</span><select className={selectClass} value={filter} onChange={(event) => setFilter(event.target.value as PaymentFilter)}><option value="all">All statuses</option><option value="completed">Completed</option><option value="pending">Pending</option><option value="failed">Failed</option><option value="refunded">Refunded</option></select></label></div><p className="text-xs text-zinc-500">Showing {visible.length} of {payments.length} records</p>{payments.length === 0 ? <EmptyState title="No payments recorded" description="Payments will appear here when a gym user records one." action={canCreate ? <Button onClick={() => setCreateOpen(true)}><Plus size={16} /> Record payment</Button> : undefined} className="min-h-56" /> : visible.length === 0 ? <EmptyState title="No matching payments" description="Try another search or status filter." className="min-h-56" /> : <TableFrame minWidth="940px"><TableHead><tr><th scope="col" className="px-4 py-3">Member</th><th scope="col" className="px-4 py-3">Paid</th><th scope="col" className="px-4 py-3">Method</th><th scope="col" className="px-4 py-3">Amount</th><th scope="col" className="px-4 py-3">Status</th><th scope="col" className="px-4 py-3 text-right">Actions</th></tr></TableHead><TableBody>{visible.map((payment) => <tr key={payment.id} className="hover:bg-zinc-50/70"><TableCell><span className="font-medium text-zinc-900">{memberById.get(payment.member_id)?.full_name ?? 'Member record'}</span><p className="text-xs text-zinc-500">{payment.transaction_reference || payment.member_id}</p></TableCell><TableCell className="whitespace-nowrap">{formatDateTime(payment.paid_at)}</TableCell><TableCell className="capitalize">{payment.payment_method}</TableCell><TableCell className="whitespace-nowrap font-medium text-zinc-900">{formatMoney(payment.amount)}</TableCell><TableCell><StatusPill value={payment.status} /></TableCell><TableCell className="text-right"><div className="flex justify-end gap-1"><Button variant="ghost" size="sm" onClick={() => setDetailId(payment.id)} aria-label="View payment details"><Eye size={15} /><span className="hidden sm:inline">Details</span></Button>{canUpdate && (payment.status === 'pending' || isOwner) ? <Button variant="ghost" size="sm" onClick={() => setEditTarget(payment)}>Edit</Button> : null}{isOwner && can(profile?.role, 'payments:refund') && payment.status === 'completed' ? <Button variant="ghost" size="sm" onClick={() => setRefundTarget(payment)}>Refund</Button> : null}</div></TableCell></tr>)}</TableBody></TableFrame>}</CardContent></Card>
    {createOpen ? <PaymentCreateDialog members={members} onClose={() => setCreateOpen(false)} onSave={createPayment} saving={create.isPending} /> : null}
    {editTarget ? <PaymentEditDialog payment={editTarget} owner={isOwner} onClose={() => setEditTarget(null)} onSave={updatePayment} saving={update.isPending} /> : null}
    <Dialog open={Boolean(detailId)} onOpenChange={(open) => { if (!open) setDetailId(undefined) }}><DialogContent><DialogHeader><DialogTitle>Payment details</DialogTitle><DialogDescription>Payment record returned by the gym API.</DialogDescription></DialogHeader>{detailQuery.isPending ? <LoadingState label="Loading payment details…" /> : detailQuery.isError ? <ErrorState title="Payment could not be loaded" message={getErrorMessage(detailQuery.error)} onRetry={() => void detailQuery.refetch()} /> : detailQuery.data ? <dl className="grid gap-4 sm:grid-cols-2"><div><dt className="text-xs text-zinc-500">Member</dt><dd className="mt-1 font-medium">{memberById.get(detailQuery.data.member_id)?.full_name ?? detailQuery.data.member_id}</dd></div><div><dt className="text-xs text-zinc-500">Membership</dt><dd className="mt-1">{detailQuery.data.membership_id ? `${planById.get(membershipById.get(detailQuery.data.membership_id)?.plan_id ?? '')?.name ?? 'Membership record'} · ${detailQuery.data.membership_id}` : 'No linked membership'}</dd></div><div><dt className="text-xs text-zinc-500">Amount</dt><dd className="mt-1">{formatMoney(detailQuery.data.amount)}</dd></div><div><dt className="text-xs text-zinc-500">Status</dt><dd className="mt-1"><StatusPill value={detailQuery.data.status} /></dd></div><div><dt className="text-xs text-zinc-500">Method</dt><dd className="mt-1 capitalize">{detailQuery.data.payment_method}</dd></div><div><dt className="text-xs text-zinc-500">Paid at</dt><dd className="mt-1">{formatDateTime(detailQuery.data.paid_at)}</dd></div><div><dt className="text-xs text-zinc-500">Transaction reference</dt><dd className="mt-1 break-all">{detailQuery.data.transaction_reference || '—'}</dd></div><div className="sm:col-span-2"><dt className="text-xs text-zinc-500">Notes</dt><dd className="mt-1 whitespace-pre-wrap">{detailQuery.data.notes || '—'}</dd></div></dl> : null}</DialogContent></Dialog>
    <ConfirmDialog open={Boolean(refundTarget)} title="Refund this payment?" description="The backend will change this completed payment to refunded. This action is recorded and cannot be reversed from this screen." actionLabel="Refund payment" pending={refund.isPending} onOpenChange={(open) => { if (!open) setRefundTarget(null) }} onConfirm={async () => { if (!refundTarget) return; try { await refund.mutateAsync(refundTarget.id); toast.success('Payment marked refunded.'); setRefundTarget(null) } catch (error) { toast.error(getErrorMessage(error)) } }} />
  </div>
}

type AttendanceFilter = { from: string; to: string }
export function AttendancePage() {
  usePageTitle('Attendance')
  const profile = useAuthStore((state) => state.profile)
  const canManageAttendance = can(profile?.role, 'attendance:manage')
  const query = useAttendance()
  const membersQuery = useMembers()
  const checkIn = useCheckInMember()
  const checkOut = useCheckOutMember()
  const [search, setSearch] = useState('')
  const [dateFilter, setDateFilter] = useState<AttendanceFilter>(() => ({ from: todayInputValue(), to: todayInputValue() }))
  const [checkInOpen, setCheckInOpen] = useState(false)
  const [checkInMemberId, setCheckInMemberId] = useState('')
  const [checkInError, setCheckInError] = useState<string | null>(null)
  const [detailId, setDetailId] = useState<string | undefined>()
  const detailQuery = useAttendanceRecord(detailId)
  const members = useMemo(() => membersQuery.data ?? [], [membersQuery.data])
  const memberById = useMemo(() => new Map(members.map((member) => [member.id, member])), [members])
  const activeByMember = useMemo(() => new Map((query.data ?? []).filter((item) => !item.check_out).map((item) => [item.member_id, item])), [query.data])
  const visible = useMemo(() => {
    const term = search.trim().toLocaleLowerCase()
    return (query.data ?? []).filter((item) => {
      const day = toDateInput(item.check_in)
      const dateMatches = (!dateFilter.from || day >= dateFilter.from) && (!dateFilter.to || day <= dateFilter.to)
      const member = memberById.get(item.member_id)
      return dateMatches && (!term || `${member?.full_name ?? ''} ${member?.phone ?? ''}`.toLocaleLowerCase().includes(term))
    })
  }, [query.data, dateFilter, search, memberById])
  const availableMembers = members.filter((member) => member.is_active && !activeByMember.has(member.id))
  async function submitCheckIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!checkInMemberId) { setCheckInError('Choose a member to check in.'); return }
    setCheckInError(null)
    try { await checkIn.mutateAsync(checkInMemberId); toast.success('Member checked in.'); setCheckInOpen(false); setCheckInMemberId('') } catch (error) { setCheckInError(getErrorMessage(error)) }
  }
  async function submitCheckOut(record: AttendanceRecord) {
    try { await checkOut.mutateAsync(record.member_id); toast.success('Member checked out.') } catch (error) { toast.error(getErrorMessage(error)) }
  }
  if (query.isPending || membersQuery.isPending) return <LoadingState label="Loading attendance…" />
  const errorQuery = query.isError ? query : membersQuery
  if (errorQuery.isError && errorQuery.data === undefined) return <ErrorState title="Attendance could not be loaded" message={getErrorMessage(errorQuery.error)} onRetry={() => { void query.refetch(); void membersQuery.refetch() }} />
  const records = query.data ?? []
  const stillHere = records.filter((item) => !item.check_out).length
  return <div className="space-y-6"><PageHeading title="Attendance" description={canManageAttendance ? 'Check members in and out, then review their attendance for a selected date range.' : 'Review attendance records for your assigned members in read-only mode.'} action={canManageAttendance ? <Button onClick={() => { setCheckInError(null); setCheckInOpen(true) }} disabled={!availableMembers.length}><LogIn size={16} /> Check in member</Button> : undefined} />{query.isError || membersQuery.isError ? <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">Some attendance data could not be refreshed.</p> : null}<div className="grid gap-3 sm:grid-cols-3"><Card><CardContent className="p-4"><p className="text-xs text-zinc-500">Records in range</p><p className="mt-1 text-2xl font-semibold">{visible.length}</p></CardContent></Card><Card><CardContent className="p-4"><p className="text-xs text-zinc-500">Currently checked in</p><p className="mt-1 text-2xl font-semibold">{stillHere}</p></CardContent></Card><Card><CardContent className="p-4"><p className="text-xs text-zinc-500">All-time records</p><p className="mt-1 text-2xl font-semibold">{records.length}</p></CardContent></Card></div><Card><CardContent className="space-y-4 p-4 sm:p-5"><div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_180px_180px]"><label className="relative"><span className="sr-only">Search attendance</span><Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" aria-hidden="true" /><Input className="pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search member or phone" /></label><label><span className="mb-1 block text-xs text-zinc-500">From</span><Input type="date" value={dateFilter.from} onChange={(event) => setDateFilter((value) => ({ ...value, from: event.target.value }))} /></label><label><span className="mb-1 block text-xs text-zinc-500">To</span><Input type="date" value={dateFilter.to} onChange={(event) => setDateFilter((value) => ({ ...value, to: event.target.value }))} /></label></div><p className="text-xs text-zinc-500">Date and member filters are applied to the attendance list returned by the backend.</p>{records.length === 0 ? <EmptyState title="No attendance records" description={canManageAttendance ? 'Check in an active member to start a visit record.' : 'Attendance records for your assigned members will appear here.'} className="min-h-56" /> : visible.length === 0 ? <EmptyState title="No attendance in this range" description="Change the date range or search term to see other records." className="min-h-56" /> : <TableFrame minWidth="820px"><TableHead><tr><th scope="col" className="px-4 py-3">Member</th><th scope="col" className="px-4 py-3">Check in</th><th scope="col" className="px-4 py-3">Check out</th><th scope="col" className="px-4 py-3">Status</th><th scope="col" className="px-4 py-3 text-right">Actions</th></tr></TableHead><TableBody>{visible.map((record) => <tr key={record.id} className="hover:bg-zinc-50/70"><TableCell><span className="font-medium text-zinc-900">{memberById.get(record.member_id)?.full_name ?? 'Member record'}</span><p className="text-xs text-zinc-500">{memberById.get(record.member_id)?.phone ?? record.member_id}</p></TableCell><TableCell className="whitespace-nowrap">{formatDate(record.check_in)} · {formatTime(record.check_in)}</TableCell><TableCell className="whitespace-nowrap">{record.check_out ? `${formatDate(record.check_out)} · ${formatTime(record.check_out)}` : '—'}</TableCell><TableCell><StatusPill value={record.check_out ? 'checked_out' : 'checked_in'} /></TableCell><TableCell className="text-right"><Button variant="ghost" size="sm" onClick={() => setDetailId(record.id)}><Eye size={15} /><span className="hidden sm:inline">Details</span></Button>{canManageAttendance && !record.check_out ? <Button variant="ghost" size="sm" onClick={() => void submitCheckOut(record)} disabled={checkOut.isPending}><LogOut size={15} /><span className="hidden sm:inline">Check out</span></Button> : null}</TableCell></tr>)}</TableBody></TableFrame>}</CardContent></Card>
    {canManageAttendance ? <Dialog open={checkInOpen} onOpenChange={(open) => { if (!open && !checkIn.isPending) setCheckInOpen(false) }}><DialogContent><DialogHeader><DialogTitle>Check in a member</DialogTitle><DialogDescription>Only active members without an open attendance record are available.</DialogDescription></DialogHeader><form className="space-y-4" onSubmit={(event) => void submitCheckIn(event)}>{checkInError ? <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{checkInError}</p> : null}<Field label="Member" htmlFor="attendance-check-in-member"><select id="attendance-check-in-member" className={selectClass} value={checkInMemberId} onChange={(event) => setCheckInMemberId(event.target.value)}><option value="">Choose a member</option>{availableMembers.map((member) => <option key={member.id} value={member.id}>{member.full_name} · {member.phone}</option>)}</select></Field>{availableMembers.length === 0 ? <p className="text-sm text-zinc-500">All active members already have an open check-in, or there are no active members.</p> : null}<div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={() => setCheckInOpen(false)} disabled={checkIn.isPending}>Cancel</Button><Button type="submit" disabled={checkIn.isPending || !checkInMemberId}>{checkIn.isPending ? 'Checking in…' : 'Check in'}</Button></div></form></DialogContent></Dialog> : null}
    <Dialog open={Boolean(detailId)} onOpenChange={(open) => { if (!open) setDetailId(undefined) }}><DialogContent><DialogHeader><DialogTitle>Attendance details</DialogTitle><DialogDescription>Attendance record returned by the gym API.</DialogDescription></DialogHeader>{detailQuery.isPending ? <LoadingState label="Loading attendance record…" /> : detailQuery.isError ? <ErrorState title="Attendance record could not be loaded" message={getErrorMessage(detailQuery.error)} onRetry={() => void detailQuery.refetch()} /> : detailQuery.data ? <dl className="grid gap-4 sm:grid-cols-2"><div><dt className="text-xs text-zinc-500">Member</dt><dd className="mt-1 font-medium">{memberById.get(detailQuery.data.member_id)?.full_name ?? detailQuery.data.member_id}</dd></div><div><dt className="text-xs text-zinc-500">Status</dt><dd className="mt-1"><StatusPill value={detailQuery.data.status} /></dd></div><div><dt className="text-xs text-zinc-500">Check in</dt><dd className="mt-1">{formatDateTime(detailQuery.data.check_in)}</dd></div><div><dt className="text-xs text-zinc-500">Check out</dt><dd className="mt-1">{formatDateTime(detailQuery.data.check_out)}</dd></div></dl> : null}</DialogContent></Dialog>
  </div>
}
