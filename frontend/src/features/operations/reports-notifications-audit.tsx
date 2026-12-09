import { zodResolver } from '@hookform/resolvers/zod'
import { Check, ChevronLeft, ChevronRight, Eye, Plus, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { EmptyState, ErrorState, LoadingState } from '@/components/app-states'
import { StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Field, Input, Textarea } from '@/components/ui/field'
import { useAuditLogs, useCreateNotification, useFinancialReport, useMarkNotificationRead, useNotifications } from '@/hooks/queries'
import { getErrorMessage } from '@/lib/errors'
import { formatDateTime, formatMoney } from '@/lib/format'
import { notificationSchema, type NotificationValues } from '@/schemas/forms'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth-store'
import { usePageTitle } from '@/hooks/use-page-title'
import type { AppNotification, AuditLog, NotificationPayload } from '@/types/api'
import { PageHeading, StatusPill, TableBody, TableCell, TableFrame, TableHead } from './shared'

function ReportCard({ label, value, note }: { label: string; value: string; note?: string }) {
  return <Card><CardContent className="p-5"><p className="text-sm text-zinc-500">{label}</p><p className="mt-2 text-2xl font-semibold tracking-tight text-zinc-950">{value}</p>{note ? <p className="mt-1 text-xs text-zinc-500">{note}</p> : null}</CardContent></Card>
}

export function ReportsPage() {
  usePageTitle('Financial reports')
  const reportQuery = useFinancialReport()
  if (reportQuery.isPending) return <LoadingState label="Loading financial report…" />
  if (reportQuery.isError) return <ErrorState title="Financial report could not be loaded" message={getErrorMessage(reportQuery.error)} onRetry={() => void reportQuery.refetch()} />
  const report = reportQuery.data
  if (!report) return <EmptyState title="Financial report unavailable" description="The backend did not return a report." />
  return <div className="space-y-6"><PageHeading title="Financial reports" description="Financial totals returned by the Owner-authorized backend report endpoint." /><p className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900">These totals come from the current financial report response. The backend does not provide date filters, membership growth, attendance analytics, exports, or a trend series.</p><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3"><ReportCard label="Completed payments" value={formatMoney(report.total_completed_payments)} /><ReportCard label="Refunded payments" value={formatMoney(report.total_refunded_payments)} /><ReportCard label="Approved expenses" value={formatMoney(report.total_approved_expenses)} /><ReportCard label="Pending expenses" value={formatMoney(report.total_pending_expenses)} note="Soft-deleted expenses are excluded by the backend." /><ReportCard label="Net cashflow" value={formatMoney(report.net_cashflow)} note="Completed less refunded payments and approved expenses." /></div></div>
}

function NotificationFormDialog({ onClose, onSave, saving }: { onClose: () => void; onSave: (values: NotificationValues) => Promise<void>; saving: boolean }) {
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<NotificationValues>({ resolver: zodResolver(notificationSchema), defaultValues: { title: '', message: '', notification_type: 'announcement', user_id: '' } })
  const errors = form.formState.errors
  async function submit(values: NotificationValues) { setServerError(null); try { await onSave(values); onClose() } catch (error) { setServerError(getErrorMessage(error)) } }
  return <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}><DialogContent className="max-w-xl"><DialogHeader><DialogTitle>Send a gym notice</DialogTitle><DialogDescription>This backend create action supports gym-wide notices. Individual user targeting is omitted unless a staff recipient workflow is available.</DialogDescription></DialogHeader><form className="space-y-4" noValidate onSubmit={form.handleSubmit(submit)}>{serverError ? <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p> : null}<Field label="Title" htmlFor="notification-title" error={errors.title?.message}><Input id="notification-title" maxLength={150} {...form.register('title')} /></Field><Field label="Type" htmlFor="notification-type" error={errors.notification_type?.message}><Input id="notification-type" maxLength={50} {...form.register('notification_type')} /></Field><Field label="Message" htmlFor="notification-message" error={errors.message?.message}><Textarea id="notification-message" {...form.register('message')} /></Field><div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row"><Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? 'Sending…' : 'Send notice'}</Button></div></form></DialogContent></Dialog>
}

export function NotificationsPage() {
  usePageTitle('Notifications')
  const profile = useAuthStore((state) => state.profile)
  const query = useNotifications()
  const create = useCreateNotification()
  const markRead = useMarkNotificationRead()
  const canCreate = can(profile?.role, 'notifications:create')
  const [filter, setFilter] = useState<'all' | 'unread'>('all')
  const [search, setSearch] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [detail, setDetail] = useState<AppNotification | null>(null)
  const visible = useMemo(() => { const term = search.trim().toLocaleLowerCase(); return (query.data ?? []).filter((item) => (filter === 'all' || !item.is_read) && (!term || `${item.title} ${item.message} ${item.notification_type}`.toLocaleLowerCase().includes(term))) }, [query.data, search, filter])
  async function createNotice(values: NotificationValues) { const payload: NotificationPayload = { title: values.title.trim(), message: values.message.trim(), notification_type: values.notification_type.trim(), user_id: null }; await create.mutateAsync(payload); toast.success('Gym notice sent.') }
  async function markNotificationRead(item: AppNotification) { try { await markRead.mutateAsync(item.id); toast.success('Notification marked as read.'); setDetail((current) => current?.id === item.id ? { ...current, is_read: true } : current) } catch (error) { toast.error(getErrorMessage(error)) } }
  if (query.isPending) return <LoadingState label="Loading notifications…" />
  if (query.isError && query.data === undefined) return <ErrorState title="Notifications could not be loaded" message={getErrorMessage(query.error)} onRetry={() => void query.refetch()} />
  const notifications = query.data ?? []
  return <div className="space-y-6"><PageHeading title="Notifications" description="Review notices delivered to your account or shared with this gym." action={canCreate ? <Button onClick={() => setCreateOpen(true)}><Plus size={16} /> Send notice</Button> : undefined} />{query.isError ? <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">The refresh failed. Previously loaded notifications are shown.</p> : null}<Card><CardContent className="space-y-4 p-4 sm:p-5"><div className="flex flex-col gap-3 sm:flex-row"><label className="relative min-w-0 flex-1"><span className="sr-only">Search notifications</span><Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" aria-hidden="true" /><Input className="pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search notification title or message" /></label><label className="w-full sm:w-44"><span className="sr-only">Filter notifications</span><select className="h-10 w-full rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-800 shadow-sm" value={filter} onChange={(event) => setFilter(event.target.value as typeof filter)}><option value="all">All notifications</option><option value="unread">Unread only</option></select></label></div><p className="text-xs text-zinc-500">{notifications.filter((item) => !item.is_read).length} unread of {notifications.length}</p>{notifications.length === 0 ? <EmptyState title="No notifications" description="Gym notices addressed to you or shared across the gym will appear here." className="min-h-56" /> : visible.length === 0 ? <EmptyState title="No matching notifications" description="Try another search or show all notifications." className="min-h-56" /> : <div className="divide-y divide-zinc-100 rounded-lg border border-zinc-200 bg-white">{visible.map((item) => <article key={item.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-start sm:justify-between"><button className="min-w-0 flex-1 text-left" onClick={() => setDetail(item)}><div className="flex flex-wrap items-center gap-2"><h2 className="font-medium text-zinc-900">{item.title}</h2><StatusBadge tone={item.is_read ? 'neutral' : 'info'}>{item.is_read ? 'Read' : 'Unread'}</StatusBadge><span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs capitalize text-zinc-600">{item.notification_type}</span></div><p className="mt-1 line-clamp-2 text-sm text-zinc-600">{item.message}</p><p className="mt-2 text-xs text-zinc-500">{formatDateTime(item.created_at)}</p></button><div className="flex shrink-0 gap-1"><Button variant="ghost" size="sm" onClick={() => setDetail(item)}><Eye size={15} /><span className="hidden sm:inline">Details</span></Button>{!item.is_read ? <Button variant="ghost" size="sm" onClick={() => void markNotificationRead(item)} disabled={markRead.isPending}><Check size={15} /><span className="hidden sm:inline">Mark read</span></Button> : null}</div></article>)}</div>}</CardContent></Card>
    {createOpen ? <NotificationFormDialog onClose={() => setCreateOpen(false)} onSave={createNotice} saving={create.isPending} /> : null}
    <Dialog open={Boolean(detail)} onOpenChange={(open) => { if (!open) setDetail(null) }}><DialogContent><DialogHeader><DialogTitle>{detail?.title ?? 'Notification'}</DialogTitle><DialogDescription>{detail ? `${detail.notification_type} · ${formatDateTime(detail.created_at)}` : ''}</DialogDescription></DialogHeader><p className="whitespace-pre-wrap text-sm leading-6 text-zinc-700">{detail?.message}</p><div className="flex justify-between border-t border-zinc-100 pt-4"><StatusPill value={detail?.is_read ? 'read' : 'unread'} />{detail && !detail.is_read ? <Button onClick={() => void markNotificationRead(detail)} disabled={markRead.isPending}><Check size={15} /> Mark read</Button> : null}</div></DialogContent></Dialog>
  </div>
}

const PAGE_SIZE = 25
export function AuditLogsPage() {
  usePageTitle('Audit log')
  const [page, setPage] = useState(0)
  const [search, setSearch] = useState('')
  const [detail, setDetail] = useState<AuditLog | null>(null)
  const query = useAuditLogs(page, PAGE_SIZE)
  const visible = useMemo(() => { const term = search.trim().toLocaleLowerCase(); return (query.data ?? []).filter((item) => !term || `${item.action} ${item.entity_type} ${item.entity_id ?? ''} ${item.user_id ?? ''} ${item.description ?? ''}`.toLocaleLowerCase().includes(term)) }, [query.data, search])
  if (query.isPending) return <LoadingState label="Loading audit log…" />
  if (query.isError && query.data === undefined) return <ErrorState title="Audit log could not be loaded" message={getErrorMessage(query.error)} onRetry={() => void query.refetch()} />
  const entries = query.data ?? []
  const hasNext = entries.length === PAGE_SIZE
  return <div className="space-y-6"><PageHeading title="Audit log" description="Owner-only history of recorded changes for this gym. Actor identity is returned as a user reference by the API." /><Card><CardContent className="space-y-4 p-4 sm:p-5"><label className="relative block max-w-lg"><span className="sr-only">Search this audit page</span><Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" aria-hidden="true" /><Input className="pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search action, entity, actor or description" /></label>{query.isError ? <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">The page refresh failed. Previously loaded entries remain visible.</p> : null}{entries.length === 0 ? page === 0 ? <EmptyState title="No audit entries" description="The backend has not returned any audit records for this gym." className="min-h-56" /> : <EmptyState title="No more audit entries" description="There are no entries on this page." className="min-h-56" /> : visible.length === 0 ? <EmptyState title="No matching audit entries" description="Search applies to the current page. Clear the search or browse another page." className="min-h-56" /> : <TableFrame minWidth="880px"><TableHead><tr><th scope="col" className="px-4 py-3">Action</th><th scope="col" className="px-4 py-3">Entity</th><th scope="col" className="px-4 py-3">Actor reference</th><th scope="col" className="px-4 py-3">Timestamp</th><th scope="col" className="px-4 py-3 text-right">Details</th></tr></TableHead><TableBody>{visible.map((entry) => <tr key={entry.id} className="hover:bg-zinc-50/70"><TableCell><span className="font-medium text-zinc-900">{entry.action.replaceAll('_', ' ')}</span><p className="mt-0.5 max-w-96 truncate text-xs text-zinc-500">{entry.description || '—'}</p></TableCell><TableCell><span className="capitalize">{entry.entity_type.replaceAll('_', ' ')}</span><p className="break-all font-mono text-[11px] text-zinc-500">{entry.entity_id ?? '—'}</p></TableCell><TableCell className="max-w-48 break-all font-mono text-xs">{entry.user_id ?? 'System / unavailable'}</TableCell><TableCell className="whitespace-nowrap">{formatDateTime(entry.created_at)}</TableCell><TableCell className="text-right"><Button variant="ghost" size="sm" onClick={() => setDetail(entry)}><Eye size={15} /><span className="hidden sm:inline">View changes</span></Button></TableCell></tr>)}</TableBody></TableFrame>}<div className="flex items-center justify-between border-t border-zinc-100 pt-4"><p className="text-xs text-zinc-500">Page {page + 1} · {entries.length} records</p><div className="flex gap-2"><Button variant="secondary" size="sm" disabled={page === 0 || query.isFetching} onClick={() => setPage((value) => Math.max(0, value - 1))}><ChevronLeft size={15} /> Previous</Button><Button variant="secondary" size="sm" disabled={!hasNext || query.isFetching} onClick={() => setPage((value) => value + 1)}>Next <ChevronRight size={15} /></Button></div></div></CardContent></Card>
    <Dialog open={Boolean(detail)} onOpenChange={(open) => { if (!open) setDetail(null) }}><DialogContent className="max-w-2xl"><DialogHeader><DialogTitle>{detail?.action.replaceAll('_', ' ') ?? 'Audit detail'}</DialogTitle><DialogDescription>{detail ? `${detail.entity_type} · ${formatDateTime(detail.created_at)}` : ''}</DialogDescription></DialogHeader>{detail ? <div className="space-y-4"><p className="text-sm text-zinc-700">{detail.description || 'No description supplied.'}</p><dl className="grid gap-3 text-sm sm:grid-cols-2"><div><dt className="text-xs text-zinc-500">Actor user ID</dt><dd className="mt-1 break-all font-mono text-xs">{detail.user_id ?? 'Unavailable'}</dd></div><div><dt className="text-xs text-zinc-500">Entity ID</dt><dd className="mt-1 break-all font-mono text-xs">{detail.entity_id ?? 'Unavailable'}</dd></div></dl><div><h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Recorded changes</h3><pre className="mt-2 max-h-72 overflow-auto rounded-lg bg-zinc-950 p-4 text-xs text-zinc-100">{detail.changes ? JSON.stringify(detail.changes, null, 2) : 'No change map supplied by the API.'}</pre></div></div> : null}</DialogContent></Dialog>
  </div>
}
