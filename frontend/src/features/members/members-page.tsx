import { Search, UserPlus } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { EmptyState, ErrorState, LoadingState } from '@/components/app-states'
import { StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/field'
import { useCreateMember, useMembers, useStaff, useUpdateMember } from '@/hooks/queries'
import { getErrorMessage } from '@/lib/errors'
import { formatDate } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth-store'
import { usePageTitle } from '@/hooks/use-page-title'
import type { Member } from '@/types/api'
import { MemberFormDialog } from './member-form-dialog'
import { memberFormPayload } from './member-form-data'
import type { MemberValues } from '@/schemas/forms'

type MemberFilter = 'all' | 'active' | 'inactive'

export function MembersPage() {
  usePageTitle('Members')
  const profile = useAuthStore((state) => state.profile)
  const canWrite = can(profile?.role, 'members:write')
  const canManageTrainer = profile?.role === 'owner' && can(profile?.role, 'staff:read')
  const isTrainer = profile?.role === 'trainer'
  const membersQuery = useMembers()
  const staffQuery = useStaff(canManageTrainer)
  const createMutation = useCreateMember()
  const updateMutation = useUpdateMember()
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<MemberFilter>('all')
  const [formTarget, setFormTarget] = useState<Member | 'create' | null>(null)
  const trainerNames = useMemo(
    () => new Map((staffQuery.data ?? []).filter((item) => item.role === 'trainer').map((item) => [item.user_id, item.full_name])),
    [staffQuery.data],
  )

  const visibleMembers = useMemo(() => {
    const normalized = search.trim().toLocaleLowerCase()
    return (membersQuery.data ?? []).filter((member) => {
      const matchesStatus = statusFilter === 'all' || (statusFilter === 'active' ? member.is_active : !member.is_active)
      const searchable = [member.full_name, member.email ?? '', member.phone].join(' ').toLocaleLowerCase()
      return matchesStatus && (!normalized || searchable.includes(normalized))
    })
  }, [membersQuery.data, search, statusFilter])

  async function saveMember(values: MemberValues) {
    const payload = memberFormPayload(values)
    if (formTarget && formTarget !== 'create') {
      await updateMutation.mutateAsync({ memberId: formTarget.id, payload })
      toast.success('Member details updated.')
      return
    }
    await createMutation.mutateAsync(payload)
    toast.success('Member added.')
  }

  if (membersQuery.isPending) return <LoadingState label="Loading members…" />
  if (membersQuery.isError && membersQuery.data === undefined) {
    return <ErrorState title="Members could not be loaded" message={getErrorMessage(membersQuery.error)} onRetry={() => void membersQuery.refetch()} />
  }

  const members = membersQuery.data ?? []
  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-accent">GYMOS WORKSPACE</p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-zinc-950 sm:text-3xl">Members</h1>
          <p className="mt-2 text-sm text-zinc-500">{isTrainer ? 'View members assigned to you.' : 'Search and manage member records for this gym.'}</p>
        </div>
        {canWrite ? <Button onClick={() => setFormTarget('create')}><UserPlus size={16} /> Add member</Button> : null}
      </div>

      {membersQuery.isError ? <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">The refresh failed. Previously loaded member records are shown.</p> : null}

      <Card>
        <CardContent className="space-y-4 p-4 sm:p-5">
          <div className="flex flex-col gap-3 sm:flex-row">
            <label className="relative min-w-0 flex-1">
              <span className="sr-only">Search members</span>
              <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" aria-hidden="true" />
              <Input className="pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search name, email or phone" />
            </label>
            <label className="w-full sm:w-44">
              <span className="sr-only">Filter by member status</span>
              <select className="h-10 w-full rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-800 shadow-sm" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as MemberFilter)}>
                <option value="all">All statuses</option>
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
              </select>
            </label>
          </div>
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>{visibleMembers.length.toLocaleString()} of {members.length.toLocaleString()} members</span>
            {search || statusFilter !== 'all' ? <button className="font-medium text-accent hover:underline" onClick={() => { setSearch(''); setStatusFilter('all') }}>Clear filters</button> : null}
          </div>

          {members.length === 0 ? (
            <EmptyState title="No members yet" description="Add a member to start building your gym's member list." action={canWrite ? <Button onClick={() => setFormTarget('create')}><UserPlus size={16} /> Add member</Button> : undefined} className="min-h-56" />
          ) : visibleMembers.length === 0 ? (
            <EmptyState title="No matching members" description="Try a different search or status filter." className="min-h-56" />
          ) : (
            <div className="overflow-x-auto rounded-lg border border-zinc-200">
              <table className="w-full min-w-[720px] border-collapse text-left text-sm">
                <thead className="bg-zinc-50 text-xs font-medium uppercase tracking-wide text-zinc-500">
                  <tr>
                    <th scope="col" className="px-4 py-3">Member</th>
                    <th scope="col" className="px-4 py-3">Phone</th>
                    {canManageTrainer ? <th scope="col" className="px-4 py-3">Trainer</th> : null}
                    <th scope="col" className="px-4 py-3">Joined</th>
                    <th scope="col" className="px-4 py-3">Status</th>
                    <th scope="col" className="px-4 py-3 text-right">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100 bg-white">
                  {visibleMembers.map((member) => (
                    <tr key={member.id} className="hover:bg-zinc-50/70">
                      <td className="px-4 py-3.5">
                        <Link to={`/app/members/${member.id}`} className="font-medium text-zinc-900 hover:text-accent hover:underline">{member.full_name}</Link>
                        <p className="mt-0.5 max-w-64 truncate text-xs text-zinc-500">{member.email || 'No email provided'}</p>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3.5 text-zinc-600">{member.phone}</td>
                      {canManageTrainer ? <td className="whitespace-nowrap px-4 py-3.5 text-zinc-600">{member.trainer_user_id ? trainerNames.get(member.trainer_user_id) ?? 'Assigned' : 'Unassigned'}</td> : null}
                      <td className="whitespace-nowrap px-4 py-3.5 text-zinc-600">{formatDate(member.joined_at)}</td>
                      <td className="px-4 py-3.5"><StatusBadge tone={member.is_active ? 'positive' : 'neutral'}>{member.is_active ? 'Active' : 'Inactive'}</StatusBadge></td>
                      <td className="px-4 py-3.5 text-right"><Button asChild variant="ghost" size="sm"><Link to={`/app/members/${member.id}`}>View</Link></Button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {formTarget !== null ? (
        <MemberFormDialog
          key={formTarget === 'create' ? 'create-member' : formTarget.id}
          member={formTarget === 'create' ? undefined : formTarget}
          onOpenChange={(open) => { if (!open) setFormTarget(null) }}
          onSave={async (values) => {
            await saveMember(values)
            setFormTarget(null)
          }}
          saving={createMutation.isPending || updateMutation.isPending}
        />
      ) : null}
    </div>
  )
}
