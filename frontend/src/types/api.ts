export type TokenResponse = {
  access_token: string
  token_type: string
}

export type MeResponse = {
  id: string
  full_name: string
  email: string
  gym_id: string | null
  role: string
  is_super_admin: boolean
}

export type Member = {
  id: string
  gym_id: string
  trainer_user_id: string | null
  full_name: string
  email: string | null
  phone: string
  gender: string | null
  date_of_birth: string | null
  address: string | null
  emergency_contact: string | null
  is_active: boolean
  joined_at: string
}

export type MemberPayload = {
  full_name: string
  phone: string
  email?: string | null
  gender?: string | null
  date_of_birth?: string | null
  address?: string | null
  emergency_contact?: string | null
  trainer_user_id?: string | null
  is_active?: boolean
}

export type MemberUpdatePayload = Partial<MemberPayload>

export type MembershipPlan = {
  id: string
  gym_id: string
  name: string
  duration_days: number
  price: string | number
  description: string | null
  is_active: boolean
  created_at: string
}

export type PlanPayload = {
  name: string
  duration_days: number
  price: string
  description?: string | null
}

export type PlanUpdatePayload = Partial<PlanPayload> & {
  is_active?: boolean
}

export type MemberMembership = {
  id: string
  gym_id: string
  member_id: string
  plan_id: string
  start_date: string
  end_date: string
  price?: string | number
  status: string
  created_at: string
}

export type MembershipPayload = {
  member_id: string
  plan_id: string
  start_date: string
  price: string
}

export type MembershipUpdatePayload = {
  start_date?: string
  end_date?: string
  price?: string
}

export type Payment = {
  id: string
  gym_id: string
  member_id: string
  membership_id: string | null
  amount: string | number
  payment_method: string
  transaction_reference: string | null
  status: string
  notes: string | null
  paid_at: string
  created_at: string
}

export type FinancialReport = {
  gym_id: string
  total_completed_payments: string | number
  total_refunded_payments: string | number
  total_approved_expenses: string | number
  total_pending_expenses: string | number
  net_cashflow: string | number
}

export type PaymentPayload = {
  member_id: string
  membership_id?: string | null
  amount: string
  payment_method: 'cash' | 'upi'
  transaction_reference?: string | null
  notes?: string | null
}

export type PaymentUpdatePayload = {
  amount?: string
  payment_method?: 'cash' | 'upi'
  transaction_reference?: string | null
  status?: 'completed' | 'pending' | 'failed'
  notes?: string | null
}

export type AttendanceRecord = {
  id: string
  gym_id: string
  member_id: string
  check_in: string
  check_out: string | null
  status: string
}

export type Expense = {
  id: string
  gym_id: string
  title: string
  category: string
  amount: string | number
  description: string | null
  expense_date: string
  status: string
  created_by: string | null
  approved_by: string | null
  approved_at: string | null
  is_deleted: boolean
  deleted_by: string | null
  deleted_at: string | null
  created_at: string
}

export type ExpensePayload = {
  title: string
  category: string
  amount: string
  description?: string | null
  expense_date: string
}

export type ExpenseUpdatePayload = Partial<ExpensePayload>

export type ExpenseQuery = {
  category?: string
  start_date?: string
  end_date?: string
}

export type AppNotification = {
  id: string
  gym_id: string
  user_id: string | null
  title: string
  message: string
  notification_type: string
  is_read: boolean
  created_at: string
}

export type NotificationPayload = {
  title: string
  message: string
  notification_type: string
  user_id?: string | null
}

export type AuditLog = {
  id: string
  gym_id: string
  user_id: string | null
  action: string
  entity_type: string
  entity_id: string | null
  description: string | null
  changes: Record<string, unknown> | null
  created_at: string
}

export type StaffMember = {
  id: string
  gym_id: string
  user_id: string
  full_name: string
  email: string
  role: 'owner' | 'manager' | 'receptionist' | 'trainer' | string
  is_active: boolean
  created_at: string
  updated_at: string
}

export type StaffCreatePayload = {
  full_name: string
  email: string
  password: string
  role: 'manager' | 'receptionist'
}

export type StaffUpdatePayload = {
  role?: 'manager' | 'receptionist' | 'trainer'
  is_active?: boolean
}

export type TrainerInvitation = {
  id: string
  gym_id: string
  full_name: string
  email: string
  phone: string
  status: 'pending' | 'consumed' | 'revoked' | 'expired'
  expires_at: string
  consumed_at: string | null
  revoked_at: string | null
  otp_sent_at: string | null
  otp_send_count: number
  created_at: string
}

export type TrainerInvitationCreatePayload = {
  full_name: string
  email: string
  phone: string
}

export type TrainerInvitationCreated = {
  id: string
  activation_url: string
  expires_in_minutes: number
}

export type PlatformGym = {
  id: string
  name: string
  email: string
  phone: string | null
  is_active: boolean
  created_at: string
}

export type MessageResponse = {
  message: string
}
