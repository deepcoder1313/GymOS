import { dateInputToIso } from '@/lib/format'
import type { MemberPayload } from '@/types/api'
import type { MemberValues } from '@/schemas/forms'

export function memberFormPayload(values: MemberValues): MemberPayload {
  return {
    full_name: values.full_name.trim(),
    phone: values.phone.trim(),
    email: values.email.trim() || null,
    gender: values.gender.trim() || null,
    date_of_birth: dateInputToIso(values.date_of_birth),
    address: values.address.trim() || null,
    emergency_contact: values.emergency_contact.trim() || null,
  }
}
