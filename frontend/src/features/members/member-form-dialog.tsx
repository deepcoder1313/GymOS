import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { format } from 'date-fns'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Field, Input, Textarea } from '@/components/ui/field'
import { getErrorMessage } from '@/lib/errors'
import { memberSchema, type MemberValues } from '@/schemas/forms'
import type { Member } from '@/types/api'

function dateForInput(value: string | null | undefined) {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : format(date, 'yyyy-MM-dd')
}

function memberFormValues(member?: Member): MemberValues {
  return {
    full_name: member?.full_name ?? '',
    phone: member?.phone ?? '',
    email: member?.email ?? '',
    gender: member?.gender ?? '',
    date_of_birth: dateForInput(member?.date_of_birth),
    address: member?.address ?? '',
    emergency_contact: member?.emergency_contact ?? '',
  }
}

export function MemberFormDialog({
  member,
  onOpenChange,
  onSave,
  saving,
}: {
  member?: Member
  onOpenChange: (open: boolean) => void
  onSave: (values: MemberValues) => Promise<void>
  saving: boolean
}) {
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<MemberValues>({
    resolver: zodResolver(memberSchema),
    defaultValues: memberFormValues(member),
  })

  async function submit(values: MemberValues) {
    setServerError(null)
    try {
      await onSave(values)
      onOpenChange(false)
    } catch (error) {
      setServerError(getErrorMessage(error))
    }
  }

  const errors = form.formState.errors
  const editing = Boolean(member)
  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{editing ? 'Edit member' : 'Add member'}</DialogTitle>
          <DialogDescription>{editing ? 'Update this member’s contact and profile details.' : 'Create a member record for this gym.'}</DialogDescription>
        </DialogHeader>
        <form className="space-y-5" onSubmit={form.handleSubmit(submit)} noValidate>
          {serverError ? <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p> : null}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Full name" htmlFor="member-full-name" error={errors.full_name?.message}>
              <Input id="member-full-name" autoComplete="name" aria-invalid={Boolean(errors.full_name)} {...form.register('full_name')} />
            </Field>
            <Field label="Phone" htmlFor="member-phone" error={errors.phone?.message}>
              <Input id="member-phone" type="tel" autoComplete="tel" aria-invalid={Boolean(errors.phone)} {...form.register('phone')} />
            </Field>
            <Field label="Email" htmlFor="member-email" error={errors.email?.message}>
              <Input id="member-email" type="email" autoComplete="email" aria-invalid={Boolean(errors.email)} {...form.register('email')} />
            </Field>
            <Field label="Gender" htmlFor="member-gender" error={errors.gender?.message}>
              <Input id="member-gender" maxLength={20} {...form.register('gender')} />
            </Field>
            <Field label="Date of birth" htmlFor="member-date-of-birth" error={errors.date_of_birth?.message}>
              <Input id="member-date-of-birth" type="date" {...form.register('date_of_birth')} />
            </Field>
            <Field label="Emergency contact" htmlFor="member-emergency-contact" error={errors.emergency_contact?.message}>
              <Input id="member-emergency-contact" type="tel" maxLength={20} {...form.register('emergency_contact')} />
            </Field>
          </div>
          <Field label="Address" htmlFor="member-address" error={errors.address?.message}>
            <Textarea id="member-address" {...form.register('address')} />
          </Field>
          <div className="flex flex-col-reverse justify-end gap-2 border-t border-zinc-100 pt-4 sm:flex-row">
            <Button variant="secondary" onClick={() => onOpenChange(false)} disabled={saving}>Cancel</Button>
            <Button type="submit" disabled={saving}>{saving ? 'Saving…' : editing ? 'Save changes' : 'Add member'}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
