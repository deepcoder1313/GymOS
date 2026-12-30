import { zodResolver } from '@hookform/resolvers/zod'
import { Eye, Pencil, Plus, Search, ToggleLeft, ToggleRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { toast } from 'sonner'
import { EmptyState, ErrorState, LoadingState } from '@/components/app-states'
import { StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Field, Input, Textarea } from '@/components/ui/field'
import { useCancelMembership, useCreateMembership, useCreatePlan, useDeactivatePlan, useMembership, useMemberships, useMembers, usePlan, usePlans, useUpdateMembership, useUpdatePlan } from '@/hooks/queries'
import { getErrorMessage } from '@/lib/errors'
import { dateInputToIso, formatDate, formatMoney, toDateInput, todayInputValue } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth-store'
import { usePageTitle } from '@/hooks/use-page-title'
import { assignMembershipSchema, membershipEditSchema, planSchema, type AssignMembershipValues, type MembershipEditValues, type PlanValues } from '@/schemas/forms'
import type { Member, MemberMembership, MembershipPlan, PlanPayload, PlanUpdatePayload } from '@/types/api'
import { ConfirmDialog, PageHeading, StatusPill, TableBody, TableCell, TableFrame, TableHead } from './shared'

const selectClass = 'h-10 w-full rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-800 shadow-sm'
type PlanFilter = 'all' | 'active' | 'inactive'

function PlanFormDialog({ plan, onClose, onSave, saving }: {
  plan?: MembershipPlan
  onClose: () => void
  onSave: (values: PlanValues) => Promise<void>
  saving: boolean
}) {
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<PlanValues>({
    resolver: zodResolver(planSchema),
    defaultValues: {
      name: plan?.name ?? '',
      duration_days: String(plan?.duration_days ?? ''),
      price: String(plan?.price ?? ''),
      description: plan?.description ?? '',
      is_active: plan?.is_active ?? true,
    },
  })
  const errors = form.formState.errors
  async function submit(values: PlanValues) {
    setServerError(null)
    try { await onSave(values); onClose() } catch (error) { setServerError(getErrorMessage(error)) }
  }
  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}>
      <DialogContent className="max-w-xl">
        <DialogHeader><DialogTitle>{plan ? 'Edit membership plan' : 'Create membership plan'}</DialogTitle><DialogDescription>Set the duration and price used when assigning this plan.</DialogDescription></DialogHeader>
        <form className="space-y-4" noValidate onSubmit={form.handleSubmit(submit)}>
          {serverError ? <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p> : null}
          <Field label="Plan name" htmlFor="plan-name" error={errors.name?.message}><Input id="plan-name" maxLength={100} {...form.register('name')} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Duration (days)" htmlFor="plan-duration" error={errors.duration_days?.message}><Input id="plan-duration" type="number" min="1" max="3650" step="1" {...form.register('duration_days')} /></Field>
            <Field label="Price (INR)" htmlFor="plan-price" error={errors.price?.message}><Input id="plan-price" inputMode="decimal" placeholder="0.00" {...form.register('price')} /></Field>
          </div>
          <Field label="Description" htmlFor="plan-description" error={errors.description?.message}><Textarea id="plan-description" {...form.register('description')} /></Field>
          {plan ? <label className="flex items-center gap-2 text-sm text-zinc-700"><input type="checkbox" className="rounded border-zinc-300" {...form.register('is_active')} /> Plan is active</label> : null}
          <div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? 'Saving…' : plan ? 'Save changes' : 'Create plan'}</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function PlansPage() {
  usePageTitle('Membership plans')
  const profile = useAuthStore((state) => state.profile)
  const query = usePlans()
  const create = useCreatePlan()
  const update = useUpdatePlan()
  const deactivate = useDeactivatePlan()
  const canManage = can(profile?.role, 'plans:manage')
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<PlanFilter>('all')
  const [formTarget, setFormTarget] = useState<MembershipPlan | 'create' | null>(null)
  const [detailId, setDetailId] = useState<string | undefined>()
  const [pendingPlan, setPendingPlan] = useState<MembershipPlan | null>(null)
  const detailQuery = usePlan(detailId)
  const visible = useMemo(() => {
    const term = search.trim().toLocaleLowerCase()
    return (query.data ?? []).filter((plan) => (filter === 'all' || (filter === 'active' ? plan.is_active : !plan.is_active)) && (!term || `${plan.name} ${plan.description ?? ''}`.toLocaleLowerCase().includes(term)))
  }, [query.data, search, filter])

  async function savePlan(values: PlanValues) {
    const payload: PlanPayload = { name: values.name.trim(), duration_days: Number(values.duration_days), price: values.price, description: values.description.trim() || null }
    if (formTarget && formTarget !== 'create') {
      const updatePayload: PlanUpdatePayload = { ...payload, is_active: values.is_active }
      await update.mutateAsync({ planId: formTarget.id, payload: updatePayload })
      toast.success('Membership plan updated.')
    } else {
      await create.mutateAsync(payload)
      toast.success('Membership plan created.')
    }
  }

  if (query.isPending) return <LoadingState label="Loading membership plans…" />
  if (query.isError && query.data === undefined) return <ErrorState title="Plans could not be loaded" message={getErrorMessage(query.error)} onRetry={() => void query.refetch()} />
  const plans = query.data ?? []
  return (
    <div className="space-y-6">
      <PageHeading title="Membership plans" description="Manage the prices and durations available when members join or renew." action={canManage ? <Button onClick={() => setFormTarget('create')}><Plus size={16} /> New plan</Button> : undefined} />
      {query.isError ? <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">The refresh failed. Previously loaded plans are shown.</p> : null}
      <Card><CardContent className="space-y-4 p-4 sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row">
          <label className="relative min-w-0 flex-1"><span className="sr-only">Search plans</span><Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" aria-hidden="true" /><Input className="pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search plan name or description" /></label>
          <label className="w-full sm:w-44"><span className="sr-only">Filter plans by status</span><select className={selectClass} value={filter} onChange={(event) => setFilter(event.target.value as PlanFilter)}><option value="all">All plans</option><option value="active">Active</option><option value="inactive">Inactive</option></select></label>
        </div>
        <p className="text-xs text-zinc-500">Showing {visible.length} of {plans.length} plans</p>
        {plans.length === 0 ? <EmptyState title="No membership plans" description="Create a plan to make it available for member assignments." action={canManage ? <Button onClick={() => setFormTarget('create')}><Plus size={16} /> Create plan</Button> : undefined} className="min-h-56" /> : visible.length === 0 ? <EmptyState title="No matching plans" description="Try another search or status filter." className="min-h-56" /> : (
          <TableFrame minWidth="780px"><TableHead><tr><th scope="col" className="px-4 py-3">Plan</th><th scope="col" className="px-4 py-3">Duration</th><th scope="col" className="px-4 py-3">Price</th><th scope="col" className="px-4 py-3">Status</th><th scope="col" className="px-4 py-3 text-right">Actions</th></tr></TableHead><TableBody>{visible.map((plan) => <tr key={plan.id} className="hover:bg-zinc-50/70"><TableCell><span className="font-medium text-zinc-900">{plan.name}</span><p className="mt-0.5 max-w-80 truncate text-xs text-zinc-500">{plan.description || 'No description'}</p></TableCell><TableCell>{plan.duration_days} days</TableCell><TableCell className="whitespace-nowrap font-medium text-zinc-900">{formatMoney(plan.price)}</TableCell><TableCell><StatusBadge tone={plan.is_active ? 'positive' : 'neutral'}>{plan.is_active ? 'Active' : 'Inactive'}</StatusBadge></TableCell><TableCell className="text-right"><div className="flex justify-end gap-1"><Button variant="ghost" size="sm" onClick={() => setDetailId(plan.id)} aria-label={`View ${plan.name} details`}><Eye size={15} /><span className="hidden sm:inline">Details</span></Button>{canManage ? <><Button variant="ghost" size="sm" onClick={() => setFormTarget(plan)} aria-label={`Edit ${plan.name}`}><Pencil size={15} /><span className="hidden sm:inline">Edit</span></Button><Button variant="ghost" size="sm" onClick={() => setPendingPlan(plan)} aria-label={`${plan.is_active ? 'Deactivate' : 'Reactivate'} ${plan.name}`}>{plan.is_active ? <ToggleLeft size={16} /> : <ToggleRight size={16} />}<span className="hidden sm:inline">{plan.is_active ? 'Deactivate' : 'Activate'}</span></Button></> : null}</div></TableCell></tr>)}</TableBody></TableFrame>
        )}
      </CardContent></Card>
      {formTarget ? <PlanFormDialog plan={formTarget === 'create' ? undefined : formTarget} onClose={() => setFormTarget(null)} onSave={savePlan} saving={create.isPending || update.isPending} /> : null}
      <Dialog open={Boolean(detailId)} onOpenChange={(open) => { if (!open) setDetailId(undefined) }}><DialogContent><DialogHeader><DialogTitle>Plan details</DialogTitle><DialogDescription>Details returned by the gym’s membership plan API.</DialogDescription></DialogHeader>{detailQuery.isPending ? <LoadingState label="Loading plan details…" /> : detailQuery.isError ? <ErrorState title="Plan details could not be loaded" message={getErrorMessage(detailQuery.error)} onRetry={() => void detailQuery.refetch()} /> : detailQuery.data ? <dl className="grid gap-4 sm:grid-cols-2"><div><dt className="text-xs text-zinc-500">Name</dt><dd className="mt-1 font-medium">{detailQuery.data.name}</dd></div><div><dt className="text-xs text-zinc-500">Status</dt><dd className="mt-1"><StatusBadge tone={detailQuery.data.is_active ? 'positive' : 'neutral'}>{detailQuery.data.is_active ? 'Active' : 'Inactive'}</StatusBadge></dd></div><div><dt className="text-xs text-zinc-500">Duration</dt><dd className="mt-1">{detailQuery.data.duration_days} days</dd></div><div><dt className="text-xs text-zinc-500">Price</dt><dd className="mt-1">{formatMoney(detailQuery.data.price)}</dd></div><div className="sm:col-span-2"><dt className="text-xs text-zinc-500">Description</dt><dd className="mt-1 whitespace-pre-wrap">{detailQuery.data.description || 'No description'}</dd></div><div><dt className="text-xs text-zinc-500">Created</dt><dd className="mt-1">{formatDate(detailQuery.data.created_at)}</dd></div></dl> : null}</DialogContent></Dialog>
      <ConfirmDialog open={Boolean(pendingPlan)} title={pendingPlan?.is_active ? 'Deactivate this plan?' : 'Reactivate this plan?'} description={pendingPlan?.is_active ? 'The plan will stop appearing in new membership assignments. Existing memberships remain unchanged.' : 'This plan will become available for new membership assignments.'} actionLabel={pendingPlan?.is_active ? 'Deactivate plan' : 'Reactivate plan'} pending={deactivate.isPending || update.isPending} onOpenChange={(open) => { if (!open) setPendingPlan(null) }} onConfirm={async () => { if (!pendingPlan) return; try { if (pendingPlan.is_active) { await deactivate.mutateAsync(pendingPlan.id); toast.success('Plan deactivated.') } else { await update.mutateAsync({ planId: pendingPlan.id, payload: { is_active: true } }); toast.success('Plan reactivated.') } setPendingPlan(null) } catch (error) { toast.error(getErrorMessage(error)) } }} />
    </div>
  )
}

type MembershipFilter = 'all' | 'active' | 'expired' | 'cancelled'
function statusForMembership(item: MemberMembership, today: string) {
  if (item.status === 'active' && toDateInput(item.end_date) < today) return 'expired'
  return item.status
}

function MembershipFormDialog({ membership, initial, members, plans, onClose, onCreate, onUpdate, saving }: {
  membership?: MemberMembership
  initial?: Partial<AssignMembershipValues>
  members: Member[]
  plans: MembershipPlan[]
  onClose: () => void
  onCreate: (values: AssignMembershipValues) => Promise<void>
  onUpdate: (values: MembershipEditValues) => Promise<void>
  saving: boolean
}) {
  const [serverError, setServerError] = useState<string | null>(null)
  const assignForm = useForm<AssignMembershipValues>({
    resolver: zodResolver(assignMembershipSchema),
    defaultValues: { member_id: initial?.member_id ?? '', plan_id: initial?.plan_id ?? '', start_date: initial?.start_date ?? todayInputValue(), price: initial?.price ?? '' },
  })
  const editForm = useForm<MembershipEditValues>({
    resolver: zodResolver(membershipEditSchema),
    defaultValues: { start_date: toDateInput(membership?.start_date), end_date: toDateInput(membership?.end_date), price: String(membership?.price ?? '') },
  })
  const selectedPlanId = useWatch({ control: assignForm.control, name: 'plan_id' })
  const selectedPlan = plans.find((plan) => plan.id === selectedPlanId)
  async function submitCreate(values: AssignMembershipValues) { setServerError(null); try { await onCreate(values); onClose() } catch (error) { setServerError(getErrorMessage(error)) } }
  async function submitEdit(values: MembershipEditValues) { setServerError(null); try { await onUpdate(values); onClose() } catch (error) { setServerError(getErrorMessage(error)) } }
  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}><DialogContent className="max-w-xl"><DialogHeader><DialogTitle>{membership ? 'Edit membership' : initial?.member_id ? 'Renew membership' : 'Assign membership'}</DialogTitle><DialogDescription>{membership ? 'Adjust this record’s dates or price. Use the cancel action to end a membership.' : 'Choose an active member and plan. The backend calculates the end date from the plan duration.'}</DialogDescription></DialogHeader>
      {serverError ? <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p> : null}
      {membership ? <form className="space-y-4" noValidate onSubmit={editForm.handleSubmit(submitEdit)}><div className="grid gap-4 sm:grid-cols-2"><Field label="Start date" htmlFor="membership-edit-start" error={editForm.formState.errors.start_date?.message}><Input id="membership-edit-start" type="date" {...editForm.register('start_date')} /></Field><Field label="End date" htmlFor="membership-edit-end" error={editForm.formState.errors.end_date?.message}><Input id="membership-edit-end" type="date" {...editForm.register('end_date')} /></Field></div><Field label="Price (INR)" htmlFor="membership-edit-price" error={editForm.formState.errors.price?.message}><Input id="membership-edit-price" inputMode="decimal" {...editForm.register('price')} /></Field><div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</Button></div></form> : <form className="space-y-4" noValidate onSubmit={assignForm.handleSubmit(submitCreate)}><Field label="Member" htmlFor="membership-member" error={assignForm.formState.errors.member_id?.message}><select id="membership-member" className={selectClass} {...assignForm.register('member_id')}><option value="">Choose a member</option>{members.filter((member) => member.is_active).map((member) => <option key={member.id} value={member.id}>{member.full_name}</option>)}</select></Field><Field label="Plan" htmlFor="membership-plan" error={assignForm.formState.errors.plan_id?.message}><select id="membership-plan" className={selectClass} {...assignForm.register('plan_id')}><option value="">Choose an active plan</option>{plans.filter((plan) => plan.is_active).map((plan) => <option key={plan.id} value={plan.id}>{plan.name} · {plan.duration_days} days</option>)}</select></Field><div className="grid gap-4 sm:grid-cols-2"><Field label="Start date" htmlFor="membership-start" error={assignForm.formState.errors.start_date?.message}><Input id="membership-start" type="date" {...assignForm.register('start_date')} /></Field><Field label="Price (INR)" htmlFor="membership-price" error={assignForm.formState.errors.price?.message}><Input id="membership-price" inputMode="decimal" {...assignForm.register('price')} onFocus={(event) => { if (!event.currentTarget.value && selectedPlan) assignForm.setValue('price', String(selectedPlan.price)) }} /></Field></div><p className="text-xs text-zinc-500">{selectedPlan ? `Plan duration: ${selectedPlan.duration_days} days. Default price follows the selected plan and can be adjusted.` : 'Choose a plan to see its duration and default price.'}</p><div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving || !members.length || !plans.some((plan) => plan.is_active)}>{saving ? 'Saving…' : initial?.member_id ? 'Create renewal' : 'Assign membership'}</Button></div></form>}
    </DialogContent></Dialog>
  )
}

export function MembershipsPage() {
  usePageTitle('Memberships')
  const profile = useAuthStore((state) => state.profile)
  const canReadPlans = can(profile?.role, 'plans:read')
  const isTrainer = profile?.role === 'trainer'
  const membershipsQuery = useMemberships()
  const membersQuery = useMembers()
  const plansQuery = usePlans(canReadPlans)
  const create = useCreateMembership()
  const update = useUpdateMembership()
  const cancel = useCancelMembership()
  const canCreate = can(profile?.role, 'memberships:create')
  const canManage = can(profile?.role, 'memberships:manage')
  const [today] = useState<string>(() => todayInputValue())
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<MembershipFilter>('all')
  const [formTarget, setFormTarget] = useState<{ membership?: MemberMembership; initial?: Partial<AssignMembershipValues> } | null>(null)
  const [detailId, setDetailId] = useState<string | undefined>()
  const [cancelTarget, setCancelTarget] = useState<MemberMembership | null>(null)
  const detailQuery = useMembership(detailId)
  const members = useMemo(() => membersQuery.data ?? [], [membersQuery.data])
  const plans = useMemo(() => plansQuery.data ?? [], [plansQuery.data])
  const memberById = useMemo(() => new Map(members.map((member) => [member.id, member])), [members])
  const planById = useMemo(() => new Map(plans.map((plan) => [plan.id, plan])), [plans])
  const visible = useMemo(() => {
    const term = search.trim().toLocaleLowerCase()
    return (membershipsQuery.data ?? []).filter((item) => {
      const status = statusForMembership(item, today ?? '0000-00-00')
      const memberName = memberById.get(item.member_id)?.full_name ?? item.member_id
      const planName = planById.get(item.plan_id)?.name ?? item.plan_id
      return (filter === 'all' || status === filter) && (!term || `${memberName} ${planName} ${status}`.toLocaleLowerCase().includes(term))
    })
  }, [membershipsQuery.data, today, search, filter, memberById, planById])

  async function createMembership(values: AssignMembershipValues) {
    const startDate = dateInputToIso(values.start_date)
    if (!startDate) throw new Error('Choose a valid start date.')
    await create.mutateAsync({ member_id: values.member_id, plan_id: values.plan_id, start_date: startDate, price: values.price })
    toast.success('Membership assigned.')
  }
  async function updateMembership(values: MembershipEditValues) {
    if (!formTarget?.membership) return
    const startDate = dateInputToIso(values.start_date)
    const endDate = dateInputToIso(values.end_date)
    if (!startDate || !endDate) throw new Error('Choose valid membership dates.')
    await update.mutateAsync({ membershipId: formTarget.membership.id, payload: { start_date: startDate, end_date: endDate, price: values.price } })
    toast.success('Membership updated.')
  }

  if (membershipsQuery.isPending || membersQuery.isPending || (canReadPlans && plansQuery.isPending)) return <LoadingState label="Loading memberships…" />
  const failure = membershipsQuery.isError ? membershipsQuery : membersQuery.isError ? membersQuery : canReadPlans && plansQuery.isError ? plansQuery : null
  if (failure && failure.isError && failure.data === undefined) return <ErrorState title="Membership data could not be loaded" message={getErrorMessage(failure.error)} onRetry={() => { void membershipsQuery.refetch(); void membersQuery.refetch(); if (canReadPlans) void plansQuery.refetch() }} />
  const items = membershipsQuery.data ?? []
  return (
    <div className="space-y-6">
      <PageHeading title="Memberships" description={isTrainer ? 'Review membership status and dates for your assigned members.' : 'Assign plans, review current and past memberships, and create renewals.'} action={canCreate ? <Button onClick={() => setFormTarget({})}><Plus size={16} /> Assign membership</Button> : undefined} />
      <div className="grid gap-3 sm:grid-cols-3"><Card><CardContent className="p-4"><p className="text-xs text-zinc-500">Active</p><p className="mt-1 text-2xl font-semibold">{items.filter((item) => statusForMembership(item, today ?? '0000-00-00') === 'active').length}</p></CardContent></Card><Card><CardContent className="p-4"><p className="text-xs text-zinc-500">Expired</p><p className="mt-1 text-2xl font-semibold">{items.filter((item) => statusForMembership(item, today ?? '0000-00-00') === 'expired').length}</p></CardContent></Card><Card><CardContent className="p-4"><p className="text-xs text-zinc-500">Total records</p><p className="mt-1 text-2xl font-semibold">{items.length}</p></CardContent></Card></div>
      <Card><CardContent className="space-y-4 p-4 sm:p-5"><div className="flex flex-col gap-3 sm:flex-row"><label className="relative min-w-0 flex-1"><span className="sr-only">Search memberships</span><Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" aria-hidden="true" /><Input className="pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search member or plan" /></label><label className="w-full sm:w-48"><span className="sr-only">Filter membership status</span><select className={selectClass} value={filter} onChange={(event) => setFilter(event.target.value as MembershipFilter)}><option value="all">All statuses</option><option value="active">Active</option><option value="expired">Expired</option><option value="cancelled">Cancelled</option></select></label></div><p className="text-xs text-zinc-500">Showing {visible.length} of {items.length} memberships</p>
        {items.length === 0 ? <EmptyState title="No memberships yet" description="Assign an active plan to a member to create the first membership." action={canCreate ? <Button onClick={() => setFormTarget({})}><Plus size={16} /> Assign membership</Button> : undefined} className="min-h-56" /> : visible.length === 0 ? <EmptyState title="No matching memberships" description="Try another search or status filter." className="min-h-56" /> : <TableFrame minWidth="900px"><TableHead><tr><th scope="col" className="px-4 py-3">Member</th><th scope="col" className="px-4 py-3">Plan</th><th scope="col" className="px-4 py-3">Start</th><th scope="col" className="px-4 py-3">End</th>{!isTrainer ? <th scope="col" className="px-4 py-3">Price</th> : null}<th scope="col" className="px-4 py-3">Status</th><th scope="col" className="px-4 py-3 text-right">Actions</th></tr></TableHead><TableBody>{visible.map((item) => { const status = statusForMembership(item, today ?? '0000-00-00'); const member = memberById.get(item.member_id); const plan = planById.get(item.plan_id); return <tr key={item.id} className="hover:bg-zinc-50/70"><TableCell><span className="font-medium text-zinc-900">{member?.full_name ?? 'Member record'}</span><p className="text-xs text-zinc-500">{member?.phone ?? item.member_id}</p></TableCell><TableCell>{plan?.name ?? 'Membership plan'}<p className="text-xs text-zinc-500">{plan?.duration_days ? `${plan.duration_days} days` : canReadPlans ? item.plan_id : 'Assigned plan'}</p></TableCell><TableCell className="whitespace-nowrap">{formatDate(item.start_date)}</TableCell><TableCell className="whitespace-nowrap">{formatDate(item.end_date)}</TableCell>{!isTrainer ? <TableCell className="whitespace-nowrap">{item.price !== undefined ? formatMoney(item.price) : '—'}</TableCell> : null}<TableCell><StatusPill value={status} /></TableCell><TableCell className="text-right"><div className="flex justify-end gap-1"><Button variant="ghost" size="sm" onClick={() => setDetailId(item.id)} aria-label="View membership details"><Eye size={15} /><span className="hidden sm:inline">Details</span></Button>{canManage ? <><Button variant="ghost" size="sm" onClick={() => setFormTarget({ membership: item })} aria-label="Edit membership"><Pencil size={15} /><span className="hidden sm:inline">Edit</span></Button>{item.status === 'active' ? <Button variant="ghost" size="sm" onClick={() => setCancelTarget(item)}>Cancel</Button> : canCreate && status === 'expired' && member?.is_active && plan?.is_active ? <Button variant="ghost" size="sm" onClick={() => setFormTarget({ initial: { member_id: item.member_id, plan_id: item.plan_id, price: item.price !== undefined ? String(item.price) : '', start_date: todayInputValue() } })}>Renew</Button> : null}</> : canCreate && status === 'expired' && member?.is_active && plan?.is_active ? <Button variant="ghost" size="sm" onClick={() => setFormTarget({ initial: { member_id: item.member_id, plan_id: item.plan_id, price: item.price !== undefined ? String(item.price) : '', start_date: todayInputValue() } })}>Renew</Button> : null}</div></TableCell></tr> })}</TableBody></TableFrame>}
      </CardContent></Card>
      {formTarget ? <MembershipFormDialog membership={formTarget.membership} initial={formTarget.initial} members={members} plans={plans} onClose={() => setFormTarget(null)} onCreate={createMembership} onUpdate={updateMembership} saving={create.isPending || update.isPending} /> : null}
      <Dialog open={Boolean(detailId)} onOpenChange={(open) => { if (!open) setDetailId(undefined) }}><DialogContent><DialogHeader><DialogTitle>Membership details</DialogTitle><DialogDescription>Membership record from the gym API.</DialogDescription></DialogHeader>{detailQuery.isPending ? <LoadingState label="Loading membership…" /> : detailQuery.isError ? <ErrorState title="Membership could not be loaded" message={getErrorMessage(detailQuery.error)} onRetry={() => void detailQuery.refetch()} /> : detailQuery.data ? <dl className="grid gap-4 sm:grid-cols-2"><div><dt className="text-xs text-zinc-500">Member</dt><dd className="mt-1 font-medium">{memberById.get(detailQuery.data.member_id)?.full_name ?? detailQuery.data.member_id}</dd></div><div><dt className="text-xs text-zinc-500">Plan</dt><dd className="mt-1">{planById.get(detailQuery.data.plan_id)?.name ?? (canReadPlans ? detailQuery.data.plan_id : 'Membership plan')}</dd></div><div><dt className="text-xs text-zinc-500">Status</dt><dd className="mt-1"><StatusPill value={statusForMembership(detailQuery.data, today ?? '0000-00-00')} /></dd></div>{!isTrainer && detailQuery.data.price !== undefined ? <div><dt className="text-xs text-zinc-500">Price</dt><dd className="mt-1">{formatMoney(detailQuery.data.price)}</dd></div> : null}<div><dt className="text-xs text-zinc-500">Start date</dt><dd className="mt-1">{formatDate(detailQuery.data.start_date)}</dd></div><div><dt className="text-xs text-zinc-500">End date</dt><dd className="mt-1">{formatDate(detailQuery.data.end_date)}</dd></div><div><dt className="text-xs text-zinc-500">Created</dt><dd className="mt-1">{formatDate(detailQuery.data.created_at)}</dd></div></dl> : null}</DialogContent></Dialog>
      <ConfirmDialog open={Boolean(cancelTarget)} title="Cancel this membership?" description="This uses the backend membership cancellation action. The membership will remain in its history with a cancelled status." actionLabel="Cancel membership" pending={cancel.isPending} onOpenChange={(open) => { if (!open) setCancelTarget(null) }} onConfirm={async () => { if (!cancelTarget) return; try { await cancel.mutateAsync(cancelTarget.id); toast.success('Membership cancelled.'); setCancelTarget(null) } catch (error) { toast.error(getErrorMessage(error)) } }} />
    </div>
  )
}
