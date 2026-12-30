import { zodResolver } from '@hookform/resolvers/zod'
import { Check, Eye, Pencil, Plus, Search, UserRoundPlus, X } from 'lucide-react'
import { useMemo, useState, type FormEvent } from 'react'
import { useForm } from 'react-hook-form'
import { QRCodeSVG } from 'qrcode.react'
import { toast } from 'sonner'
import { EmptyState, ErrorState, LoadingState } from '@/components/app-states'
import { StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Field, Input, Textarea } from '@/components/ui/field'
import {
  useApproveExpense,
  useCreateExpense,
  useCreateStaffMember,
  useCreateTrainerInvitation,
  useExpense,
  useExpenses,
  useRejectExpense,
  useRevokeTrainerInvitation,
  useSoftDeleteExpense,
  useStaff,
  useStaffMember,
  useTrainerInvitations,
  useUpdateExpense,
  useUpdateStaffMember,
} from '@/hooks/queries'
import { getErrorMessage } from '@/lib/errors'
import { dateInputToIso, endOfDayIso, formatDate, formatDateTime, formatMoney, startOfDayIso, toDateInput, todayInputValue } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth-store'
import { usePageTitle } from '@/hooks/use-page-title'
import { expenseSchema, staffCreateSchema, staffUpdateSchema, type ExpenseValues, type StaffCreateValues, type StaffUpdateValues } from '@/schemas/forms'
import type { Expense, ExpensePayload, ExpenseQuery, StaffCreatePayload, StaffMember, StaffUpdatePayload, TrainerInvitation } from '@/types/api'
import { ConfirmDialog, PageHeading, StatusPill, TableBody, TableCell, TableFrame, TableHead } from './shared'

const selectClass = 'h-10 w-full rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-800 shadow-sm'
type ExpenseStatus = 'all' | 'pending' | 'approved' | 'rejected'

function ExpenseFormDialog({ expense, onClose, onSave, saving }: {
  expense?: Expense
  onClose: () => void
  onSave: (values: ExpenseValues) => Promise<void>
  saving: boolean
}) {
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<ExpenseValues>({ resolver: zodResolver(expenseSchema), defaultValues: { title: expense?.title ?? '', category: expense?.category ?? '', amount: String(expense?.amount ?? ''), description: expense?.description ?? '', expense_date: toDateInput(expense?.expense_date) || todayInputValue() } })
  const errors = form.formState.errors
  async function submit(values: ExpenseValues) { setServerError(null); try { await onSave(values); onClose() } catch (error) { setServerError(getErrorMessage(error)) } }
  return <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}><DialogContent className="max-w-xl"><DialogHeader><DialogTitle>{expense ? 'Edit expense' : 'Record expense'}</DialogTitle><DialogDescription>Enter the business fields accepted by the expense API. Approval and deletion metadata are controlled by backend actions.</DialogDescription></DialogHeader><form className="space-y-4" noValidate onSubmit={form.handleSubmit(submit)}>{serverError ? <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p> : null}<div className="grid gap-4 sm:grid-cols-2"><Field label="Title" htmlFor="expense-title" error={errors.title?.message}><Input id="expense-title" maxLength={150} {...form.register('title')} /></Field><Field label="Category" htmlFor="expense-category" error={errors.category?.message}><Input id="expense-category" maxLength={100} {...form.register('category')} /></Field><Field label="Amount (INR)" htmlFor="expense-amount" error={errors.amount?.message}><Input id="expense-amount" inputMode="decimal" {...form.register('amount')} /></Field><Field label="Expense date" htmlFor="expense-date" error={errors.expense_date?.message}><Input id="expense-date" type="date" {...form.register('expense_date')} /></Field></div><Field label="Description" htmlFor="expense-description" error={errors.description?.message}><Textarea id="expense-description" {...form.register('description')} /></Field><div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? 'Saving…' : expense ? 'Save changes' : 'Record expense'}</Button></div></form></DialogContent></Dialog>
}

export function ExpensesPage() {
  usePageTitle('Expenses')
  const profile = useAuthStore((state) => state.profile)
  const canCreate = can(profile?.role, 'expenses:create')
  const canUpdate = can(profile?.role, 'expenses:update')
  const canApprove = can(profile?.role, 'expenses:approve') && profile?.role === 'owner'
  const canDelete = can(profile?.role, 'expenses:delete')
  const [category, setCategory] = useState('')
  const [dateRange, setDateRange] = useState({ from: '', to: '' })
  const [queryInput, setQueryInput] = useState<ExpenseQuery>({})
  const [filterError, setFilterError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<ExpenseStatus>('all')
  const [formTarget, setFormTarget] = useState<Expense | 'create' | null>(null)
  const [detailId, setDetailId] = useState<string | undefined>()
  const [actionTarget, setActionTarget] = useState<{ expense: Expense; action: 'approve' | 'reject' | 'delete' } | null>(null)
  const query = useExpenses(queryInput)
  const create = useCreateExpense()
  const update = useUpdateExpense()
  const approve = useApproveExpense()
  const reject = useRejectExpense()
  const remove = useSoftDeleteExpense()
  const detailQuery = useExpense(detailId)
  const visible = useMemo(() => {
    const term = search.trim().toLocaleLowerCase()
    return (query.data ?? []).filter((expense) => (status === 'all' || expense.status === status) && (!term || `${expense.title} ${expense.category} ${expense.description ?? ''}`.toLocaleLowerCase().includes(term)))
  }, [query.data, search, status])
  async function saveExpense(values: ExpenseValues) {
    const expenseDate = dateInputToIso(values.expense_date)
    if (!expenseDate) throw new Error('Choose a valid expense date.')
    const payload: ExpensePayload = { title: values.title.trim(), category: values.category.trim(), amount: values.amount, description: values.description.trim() || null, expense_date: expenseDate }
    if (formTarget && formTarget !== 'create') {
      await update.mutateAsync({ expenseId: formTarget.id, payload })
      toast.success('Expense updated.')
    } else {
      await create.mutateAsync(payload)
      toast.success('Expense recorded and awaiting owner review.')
    }
  }
  function applyFilters() {
    if (dateRange.from && dateRange.to && dateRange.from > dateRange.to) {
      setFilterError('The start date must be on or before the end date.')
      return
    }
    setFilterError(null)
    setQueryInput({ category: category.trim() || undefined, start_date: dateRange.from ? startOfDayIso(dateRange.from) : undefined, end_date: dateRange.to ? endOfDayIso(dateRange.to) : undefined })
  }
  function clearFilters() {
    setCategory('')
    setDateRange({ from: '', to: '' })
    setQueryInput({})
    setFilterError(null)
  }
  async function confirmExpenseAction() {
    if (!actionTarget) return
    try {
      if (actionTarget.action === 'approve') { await approve.mutateAsync(actionTarget.expense.id); toast.success('Expense approved.') }
      if (actionTarget.action === 'reject') { await reject.mutateAsync(actionTarget.expense.id); toast.success('Expense rejected.') }
      if (actionTarget.action === 'delete') { await remove.mutateAsync(actionTarget.expense.id); toast.success('Expense soft-deleted.') }
      setActionTarget(null)
    } catch (error) { toast.error(getErrorMessage(error)) }
  }
  if (query.isPending) return <LoadingState label="Loading expenses…" />
  if (query.isError && query.data === undefined) return <ErrorState title="Expenses could not be loaded" message={getErrorMessage(query.error)} onRetry={() => void query.refetch()} />
  const expenses = query.data ?? []
  const actionPending = approve.isPending || reject.isPending || remove.isPending
  const actionInfo = actionTarget?.action === 'approve' ? { title: 'Approve this expense?', description: 'The status will move from pending to approved and the backend will record the actor and time.', label: 'Approve expense' } : actionTarget?.action === 'reject' ? { title: 'Reject this expense?', description: 'The status will move from pending to rejected. This decision cannot be reversed through this workflow.', label: 'Reject expense' } : { title: 'Remove this expense?', description: 'This uses the backend soft-delete action. The record will leave normal expense lists and remain in its audit trail.', label: 'Soft-delete expense' }
  return <div className="space-y-6"><PageHeading title="Expenses" description="Record and review gym expenses. Owners control approval, rejection, and soft deletion." action={canCreate ? <Button onClick={() => setFormTarget('create')}><Plus size={16} /> Record expense</Button> : undefined} />{query.isError ? <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">The refresh failed. Previously loaded expenses are shown.</p> : null}<Card><CardContent className="space-y-4 p-4 sm:p-5"><div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_160px_180px_180px]"><label className="relative"><span className="sr-only">Search expenses</span><Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" aria-hidden="true" /><Input className="pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search title or category" /></label><label><span className="mb-1 block text-xs text-zinc-500">Status</span><select className={selectClass} value={status} onChange={(event) => setStatus(event.target.value as ExpenseStatus)}><option value="all">All statuses</option><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option></select></label><label><span className="mb-1 block text-xs text-zinc-500">From date</span><Input type="date" value={dateRange.from} onChange={(event) => setDateRange((value) => ({ ...value, from: event.target.value }))} /></label><label><span className="mb-1 block text-xs text-zinc-500">To date</span><Input type="date" value={dateRange.to} onChange={(event) => setDateRange((value) => ({ ...value, to: event.target.value }))} /></label></div><div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between"><label className="block w-full max-w-xs"><span className="mb-1 block text-xs text-zinc-500">Exact category filter (backend)</span><Input value={category} onChange={(event) => setCategory(event.target.value)} placeholder="e.g. Utilities" /></label><div className="flex gap-2"><Button variant="secondary" onClick={clearFilters}>Clear filters</Button><Button onClick={applyFilters}>Apply filters</Button></div></div>{filterError ? <p role="alert" className="text-sm text-red-700">{filterError}</p> : null}<p className="text-xs text-zinc-500">Showing {visible.length} of {expenses.length} non-deleted records returned by the API.</p>{expenses.length === 0 ? <EmptyState title="No expenses recorded" description="New expenses are created as pending and wait for Owner review." action={canCreate ? <Button onClick={() => setFormTarget('create')}><Plus size={16} /> Record expense</Button> : undefined} className="min-h-56" /> : visible.length === 0 ? <EmptyState title="No matching expenses" description="Change the search, status, category or date filters." className="min-h-56" /> : <TableFrame minWidth="980px"><TableHead><tr><th scope="col" className="px-4 py-3">Expense</th><th scope="col" className="px-4 py-3">Date</th><th scope="col" className="px-4 py-3">Amount</th><th scope="col" className="px-4 py-3">Status</th><th scope="col" className="px-4 py-3 text-right">Actions</th></tr></TableHead><TableBody>{visible.map((expense) => { const managerCanEdit = canUpdate && (profile?.role !== 'manager' || expense.status !== 'approved'); return <tr key={expense.id} className="hover:bg-zinc-50/70"><TableCell><span className="font-medium text-zinc-900">{expense.title}</span><p className="text-xs text-zinc-500">{expense.category}</p></TableCell><TableCell className="whitespace-nowrap">{formatDate(expense.expense_date)}</TableCell><TableCell className="whitespace-nowrap font-medium text-zinc-900">{formatMoney(expense.amount)}</TableCell><TableCell><StatusPill value={expense.status} /></TableCell><TableCell className="text-right"><div className="flex justify-end gap-1"><Button variant="ghost" size="sm" onClick={() => setDetailId(expense.id)} aria-label="View expense details"><Eye size={15} /><span className="hidden sm:inline">Details</span></Button>{managerCanEdit ? <Button variant="ghost" size="sm" onClick={() => setFormTarget(expense)} aria-label="Edit expense"><Pencil size={15} /><span className="hidden sm:inline">Edit</span></Button> : null}{canApprove && expense.status === 'pending' ? <><Button variant="ghost" size="sm" onClick={() => setActionTarget({ expense, action: 'approve' })} aria-label="Approve expense"><Check size={15} /><span className="hidden sm:inline">Approve</span></Button><Button variant="ghost" size="sm" onClick={() => setActionTarget({ expense, action: 'reject' })} aria-label="Reject expense"><X size={15} /><span className="hidden sm:inline">Reject</span></Button></> : null}{canDelete ? <Button variant="ghost" size="sm" onClick={() => setActionTarget({ expense, action: 'delete' })}>Delete</Button> : null}</div></TableCell></tr>})}</TableBody></TableFrame>}</CardContent></Card>
    {formTarget ? <ExpenseFormDialog expense={formTarget === 'create' ? undefined : formTarget} onClose={() => setFormTarget(null)} onSave={saveExpense} saving={create.isPending || update.isPending} /> : null}
    <Dialog open={Boolean(detailId)} onOpenChange={(open) => { if (!open) setDetailId(undefined) }}><DialogContent><DialogHeader><DialogTitle>Expense details</DialogTitle><DialogDescription>Expense record returned by the API, including workflow metadata.</DialogDescription></DialogHeader>{detailQuery.isPending ? <LoadingState label="Loading expense details…" /> : detailQuery.isError ? <ErrorState title="Expense could not be loaded" message={getErrorMessage(detailQuery.error)} onRetry={() => void detailQuery.refetch()} /> : detailQuery.data ? <dl className="grid gap-4 sm:grid-cols-2"><div><dt className="text-xs text-zinc-500">Title</dt><dd className="mt-1 font-medium">{detailQuery.data.title}</dd></div><div><dt className="text-xs text-zinc-500">Category</dt><dd className="mt-1">{detailQuery.data.category}</dd></div><div><dt className="text-xs text-zinc-500">Amount</dt><dd className="mt-1">{formatMoney(detailQuery.data.amount)}</dd></div><div><dt className="text-xs text-zinc-500">Status</dt><dd className="mt-1"><StatusPill value={detailQuery.data.status} /></dd></div><div><dt className="text-xs text-zinc-500">Expense date</dt><dd className="mt-1">{formatDate(detailQuery.data.expense_date)}</dd></div><div><dt className="text-xs text-zinc-500">Created</dt><dd className="mt-1">{formatDateTime(detailQuery.data.created_at)}</dd></div><div><dt className="text-xs text-zinc-500">Created by</dt><dd className="mt-1 break-all">{detailQuery.data.created_by ?? 'Unavailable'}</dd></div><div><dt className="text-xs text-zinc-500">Approved by / at</dt><dd className="mt-1 break-all">{detailQuery.data.approved_by ? `${detailQuery.data.approved_by} · ${formatDateTime(detailQuery.data.approved_at)}` : 'Not approved'}</dd></div><div className="sm:col-span-2"><dt className="text-xs text-zinc-500">Description</dt><dd className="mt-1 whitespace-pre-wrap">{detailQuery.data.description || '—'}</dd></div></dl> : null}</DialogContent></Dialog>
    <ConfirmDialog open={Boolean(actionTarget)} title={actionInfo.title} description={actionInfo.description} actionLabel={actionInfo.label} pending={actionPending} onOpenChange={(open) => { if (!open) setActionTarget(null) }} onConfirm={confirmExpenseAction} />
  </div>
}

function StaffFormDialog({ staff, onClose, onCreate, onUpdate, saving }: {
  staff?: StaffMember
  onClose: () => void
  onCreate: (values: StaffCreateValues) => Promise<void>
  onUpdate: (values: StaffUpdateValues) => Promise<void>
  saving: boolean
}) {
  const [serverError, setServerError] = useState<string | null>(null)
  const createForm = useForm<StaffCreateValues>({ resolver: zodResolver(staffCreateSchema), defaultValues: { full_name: '', email: '', password: '', role: 'receptionist' } })
  const updateForm = useForm<StaffUpdateValues>({ resolver: zodResolver(staffUpdateSchema), defaultValues: { role: staff?.role === 'trainer' ? 'trainer' : staff?.role === 'manager' ? 'manager' : 'receptionist', is_active: staff?.is_active ?? true } })
  async function submitCreate(values: StaffCreateValues) { setServerError(null); try { await onCreate(values); onClose() } catch (error) { setServerError(getErrorMessage(error)) } }
  async function submitUpdate(values: StaffUpdateValues) { setServerError(null); try { await onUpdate(values); onClose() } catch (error) { setServerError(getErrorMessage(error)) } }
  return <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}><DialogContent className="max-w-xl"><DialogHeader><DialogTitle>{staff ? 'Edit staff access' : 'Create staff account'}</DialogTitle><DialogDescription>{staff ? 'Only the role and active state are editable through this staff endpoint.' : 'Create a Manager or Receptionist account for this gym. Owner and Super Admin roles are not assignable here.'}</DialogDescription></DialogHeader>{serverError ? <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p> : null}{staff ? <form className="space-y-4" noValidate onSubmit={updateForm.handleSubmit(submitUpdate)}><Field label="Role" htmlFor="staff-edit-role" error={updateForm.formState.errors.role?.message}><select id="staff-edit-role" className={selectClass} disabled={staff.role === 'trainer'} {...updateForm.register('role')}><option value="manager">Manager</option><option value="receptionist">Receptionist</option>{staff.role === 'trainer' ? <option value="trainer">Trainer</option> : null}</select></Field><label className="flex items-center gap-2 text-sm text-zinc-700"><input type="checkbox" className="rounded border-zinc-300" {...updateForm.register('is_active')} /> Account is active</label><div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save access'}</Button></div></form> : <form className="space-y-4" noValidate onSubmit={createForm.handleSubmit(submitCreate)}><div className="grid gap-4 sm:grid-cols-2"><Field label="Full name" htmlFor="staff-full-name" error={createForm.formState.errors.full_name?.message}><Input id="staff-full-name" autoComplete="name" maxLength={150} {...createForm.register('full_name')} /></Field><Field label="Email" htmlFor="staff-email" error={createForm.formState.errors.email?.message}><Input id="staff-email" type="email" autoComplete="email" {...createForm.register('email')} /></Field></div><Field label="Initial password" htmlFor="staff-password" hint="At least 8 characters. Share it with the staff member using your normal secure process." error={createForm.formState.errors.password?.message}><Input id="staff-password" type="password" autoComplete="new-password" maxLength={72} {...createForm.register('password')} /></Field><Field label="Role" htmlFor="staff-role" error={createForm.formState.errors.role?.message}><select id="staff-role" className={selectClass} {...createForm.register('role')}><option value="manager">Manager</option><option value="receptionist">Receptionist</option></select></Field><div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? 'Creating…' : 'Create staff account'}</Button></div></form>}</DialogContent></Dialog>
}

function TrainerInviteDialog({ onClose }: { onClose: () => void }) {
  const createInvite = useCreateTrainerInvitation()
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [activationUrl, setActivationUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    try {
      const data = await createInvite.mutateAsync({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        phone: phone.trim(),
      })
      setActivationUrl(data.activation_url)
      toast.success('Trainer invitation created. It expires in 15 minutes.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function copyLink() {
    if (!activationUrl) return
    try {
      await navigator.clipboard.writeText(activationUrl)
      toast.success('Activation link copied.')
    } catch {
      setError('Clipboard access was blocked. Select and copy the activation link manually.')
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !createInvite.isPending) onClose() }}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Invite a Trainer</DialogTitle>
          <DialogDescription>Create a one-time activation invitation. The Trainer will verify using the configured email or SMS OTP provider.</DialogDescription>
        </DialogHeader>
        {error ? <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p> : null}
        {activationUrl ? (
          <div className="space-y-3">
            <p className="text-sm text-zinc-700">Ask the Trainer to scan this private QR code. It expires in 15 minutes and must not be posted publicly.</p>
            <div className="flex justify-center rounded-xl border border-zinc-200 bg-white p-4"><QRCodeSVG value={activationUrl} size={220} level="H" includeMargin /></div>
            <textarea readOnly value={activationUrl} rows={3} className="w-full rounded-lg border border-zinc-200 bg-zinc-50 p-3 text-xs break-all" />
            <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Close</Button><Button onClick={() => void copyLink()}>Copy activation link</Button></div>
          </div>
        ) : (
          <form className="space-y-4" onSubmit={(event) => void submit(event)}>
            <Field label="Full name" htmlFor="trainer-invite-name"><Input id="trainer-invite-name" value={fullName} onChange={(event) => setFullName(event.target.value)} minLength={2} maxLength={150} required /></Field>
            <Field label="Email address" htmlFor="trainer-invite-email"><Input id="trainer-invite-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></Field>
            <Field label="Phone number" htmlFor="trainer-invite-phone" hint="Include the country code if needed, e.g. +91."><Input id="trainer-invite-phone" type="tel" value={phone} onChange={(event) => setPhone(event.target.value)} minLength={10} maxLength={16} pattern="\+?[0-9]{10,15}" required /></Field>
            <div className="flex justify-end gap-2 border-t border-zinc-100 pt-4"><Button variant="secondary" onClick={onClose} disabled={createInvite.isPending}>Cancel</Button><Button type="submit" disabled={createInvite.isPending}>{createInvite.isPending ? 'Creating…' : 'Create invitation'}</Button></div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}

export function StaffPage() {
  usePageTitle('Staff')
  const profile = useAuthStore((state) => state.profile)
  const canCreate = can(profile?.role, 'staff:create')
  const canUpdate = can(profile?.role, 'staff:update')
  const query = useStaff(can(profile?.role, 'staff:read'))
  const invitationsQuery = useTrainerInvitations(can(profile?.role, 'staff:read'))
  const create = useCreateStaffMember()
  const update = useUpdateStaffMember()
  const revokeInvite = useRevokeTrainerInvitation()
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState<'all' | 'manager' | 'receptionist' | 'trainer'>('all')
  const [formTarget, setFormTarget] = useState<StaffMember | 'create' | null>(null)
  const [detailId, setDetailId] = useState<string | undefined>()
  const [trainerInviteOpen, setTrainerInviteOpen] = useState(false)
  const [revokeTarget, setRevokeTarget] = useState<TrainerInvitation | null>(null)
  const detailQuery = useStaffMember(detailId)
  const visible = useMemo(() => { const term = search.trim().toLocaleLowerCase(); return (query.data ?? []).filter((staff) => (roleFilter === 'all' || staff.role === roleFilter) && (!term || `${staff.full_name} ${staff.email} ${staff.role}`.toLocaleLowerCase().includes(term))) }, [query.data, search, roleFilter])
  async function createStaff(values: StaffCreateValues) { const payload: StaffCreatePayload = { ...values, full_name: values.full_name.trim(), email: values.email.trim().toLowerCase() }; await create.mutateAsync(payload); toast.success('Staff account created.') }
  async function updateStaff(values: StaffUpdateValues) { if (!formTarget || formTarget === 'create') return; const payload: StaffUpdatePayload = { ...(formTarget.role !== 'trainer' ? { role: values.role } : {}), is_active: values.is_active }; await update.mutateAsync({ staffId: formTarget.id, payload }); toast.success('Staff access updated.') }
  if (query.isPending) return <LoadingState label="Loading staff…" />
  if (query.isError && query.data === undefined) return <ErrorState title="Staff could not be loaded" message={getErrorMessage(query.error)} onRetry={() => void query.refetch()} />
  const staff = query.data ?? []
  const invitations = invitationsQuery.data ?? []
  return <div className="space-y-6"><PageHeading title="Staff" description="Manage gym staff and invite Trainers through one-time QR/OTP activation." action={canCreate ? <div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => setTrainerInviteOpen(true)}>Invite Trainer</Button><Button onClick={() => setFormTarget('create')}><UserRoundPlus size={16} /> Add staff</Button></div> : undefined} />{query.isError ? <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">The refresh failed. Previously loaded staff records are shown.</p> : null}<Card><CardContent className="space-y-4 p-4 sm:p-5"><div className="flex flex-col gap-3 sm:flex-row"><label className="relative min-w-0 flex-1"><span className="sr-only">Search staff</span><Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" aria-hidden="true" /><Input className="pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search name, email or role" /></label><label className="w-full sm:w-48"><span className="sr-only">Filter staff role</span><select className={selectClass} value={roleFilter} onChange={(event) => setRoleFilter(event.target.value as typeof roleFilter)}><option value="all">All roles</option><option value="manager">Managers</option><option value="receptionist">Receptionists</option><option value="trainer">Trainers</option></select></label></div><p className="text-xs text-zinc-500">{visible.length} of {staff.length} staff memberships</p>{staff.length === 0 ? <EmptyState title="No staff accounts" description="Invite a Trainer or create a Manager or Receptionist account to delegate gym operations." action={canCreate ? <Button onClick={() => setFormTarget('create')}><UserRoundPlus size={16} /> Add staff</Button> : undefined} className="min-h-56" /> : visible.length === 0 ? <EmptyState title="No matching staff" description="Try a different name or role filter." className="min-h-56" /> : <TableFrame minWidth="800px"><TableHead><tr><th scope="col" className="px-4 py-3">Staff member</th><th scope="col" className="px-4 py-3">Role</th><th scope="col" className="px-4 py-3">Status</th><th scope="col" className="px-4 py-3">Added</th><th scope="col" className="px-4 py-3 text-right">Actions</th></tr></TableHead><TableBody>{visible.map((item) => <tr key={item.id} className="hover:bg-zinc-50/70"><TableCell><span className="font-medium text-zinc-900">{item.full_name}</span><p className="text-xs text-zinc-500">{item.email}</p></TableCell><TableCell className="capitalize">{item.role}</TableCell><TableCell><StatusBadge tone={item.is_active ? 'positive' : 'neutral'}>{item.is_active ? 'Active' : 'Inactive'}</StatusBadge></TableCell><TableCell className="whitespace-nowrap">{formatDate(item.created_at)}</TableCell><TableCell className="text-right"><div className="flex justify-end gap-1"><Button variant="ghost" size="sm" onClick={() => setDetailId(item.id)}><Eye size={15} /><span className="hidden sm:inline">Details</span></Button>{canUpdate && item.role !== 'owner' && item.user_id !== profile?.id ? <Button variant="ghost" size="sm" onClick={() => setFormTarget(item)}><Pencil size={15} /><span className="hidden sm:inline">Edit</span></Button> : null}</div></TableCell></tr>)}</TableBody></TableFrame>}</CardContent></Card>
    <Card><CardContent className="space-y-4 p-4 sm:p-5"><div className="flex items-center justify-between gap-3"><div><h2 className="text-base font-semibold text-zinc-950">Trainer invitations</h2><p className="mt-1 text-xs text-zinc-500">One-time QR/OTP invitations expire after 15 minutes. Pending invitations can be revoked here.</p></div></div>{invitationsQuery.isPending ? <LoadingState label="Loading Trainer invitations…" /> : invitationsQuery.isError ? <ErrorState title="Trainer invitations could not be loaded" message={getErrorMessage(invitationsQuery.error)} onRetry={() => void invitationsQuery.refetch()} /> : invitations.length === 0 ? <EmptyState title="No Trainer invitations" description="Invite a Trainer to generate a one-time activation QR code." className="min-h-40" /> : <TableFrame minWidth="800px"><TableHead><tr><th scope="col" className="px-4 py-3">Trainer</th><th scope="col" className="px-4 py-3">Phone</th><th scope="col" className="px-4 py-3">Status</th><th scope="col" className="px-4 py-3">Expires</th><th scope="col" className="px-4 py-3 text-right">Actions</th></tr></TableHead><TableBody>{invitations.map((invite) => <tr key={invite.id} className="hover:bg-zinc-50/70"><TableCell><span className="font-medium text-zinc-900">{invite.full_name}</span><p className="text-xs text-zinc-500">{invite.email}</p></TableCell><TableCell className="whitespace-nowrap">{invite.phone}</TableCell><TableCell><StatusBadge tone={invite.status === 'pending' ? 'info' : invite.status === 'consumed' ? 'positive' : 'neutral'}>{invite.status}</StatusBadge></TableCell><TableCell className="whitespace-nowrap">{formatDateTime(invite.expires_at)}</TableCell><TableCell className="text-right">{canCreate && invite.status === 'pending' ? <Button variant="ghost" size="sm" onClick={() => setRevokeTarget(invite)}>Revoke</Button> : null}</TableCell></tr>)}</TableBody></TableFrame>}</CardContent></Card>
    {trainerInviteOpen ? <TrainerInviteDialog onClose={() => setTrainerInviteOpen(false)} /> : null}
    <ConfirmDialog open={Boolean(revokeTarget)} title="Revoke this Trainer invitation?" description={revokeTarget ? `The activation link and any OTP codes for ${revokeTarget.full_name} (${revokeTarget.email}) will immediately stop working.` : ''} actionLabel="Revoke invitation" pending={revokeInvite.isPending} onOpenChange={(open) => { if (!open) setRevokeTarget(null) }} onConfirm={async () => { if (!revokeTarget) return; try { await revokeInvite.mutateAsync(revokeTarget.id); toast.success('Trainer invitation revoked.'); setRevokeTarget(null) } catch (error) { toast.error(getErrorMessage(error)) } }} />
    {formTarget ? <StaffFormDialog staff={formTarget === 'create' ? undefined : formTarget} onClose={() => setFormTarget(null)} onCreate={createStaff} onUpdate={updateStaff} saving={create.isPending || update.isPending} /> : null}
    <Dialog open={Boolean(detailId)} onOpenChange={(open) => { if (!open) setDetailId(undefined) }}><DialogContent><DialogHeader><DialogTitle>Staff details</DialogTitle><DialogDescription>Staff membership and account information returned for this gym.</DialogDescription></DialogHeader>{detailQuery.isPending ? <LoadingState label="Loading staff details…" /> : detailQuery.isError ? <ErrorState title="Staff details could not be loaded" message={getErrorMessage(detailQuery.error)} onRetry={() => void detailQuery.refetch()} /> : detailQuery.data ? <dl className="grid gap-4 sm:grid-cols-2"><div><dt className="text-xs text-zinc-500">Name</dt><dd className="mt-1 font-medium">{detailQuery.data.full_name}</dd></div><div><dt className="text-xs text-zinc-500">Email</dt><dd className="mt-1 break-all">{detailQuery.data.email}</dd></div><div><dt className="text-xs text-zinc-500">Role</dt><dd className="mt-1 capitalize">{detailQuery.data.role}</dd></div><div><dt className="text-xs text-zinc-500">Status</dt><dd className="mt-1"><StatusPill value={detailQuery.data.is_active ? 'active' : 'inactive'} /></dd></div><div><dt className="text-xs text-zinc-500">Created</dt><dd className="mt-1">{formatDateTime(detailQuery.data.created_at)}</dd></div><div><dt className="text-xs text-zinc-500">Last updated</dt><dd className="mt-1">{formatDateTime(detailQuery.data.updated_at)}</dd></div><div className="sm:col-span-2"><dt className="text-xs text-zinc-500">User reference</dt><dd className="mt-1 break-all font-mono text-xs">{detailQuery.data.user_id}</dd></div></dl> : null}</DialogContent></Dialog>
  </div>
}
