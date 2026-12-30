import { z } from 'zod'

const optionalEmail = z
  .string()
  .trim()
  .refine((value) => value === '' || z.string().email().safeParse(value).success, 'Enter a valid email')

const money = z
  .string()
  .trim()
  .regex(/^\d+(\.\d{1,2})?$/, 'Enter an amount with up to 2 decimal places')

export const loginSchema = z.object({
  email: z.string().trim().email('Enter a valid email'),
  password: z.string().min(1, 'Enter your password'),
})

export const registerSchema = z
  .object({
    gym_name: z.string().trim().min(2, 'Use at least 2 characters').max(150, 'Use at most 150 characters'),
    full_name: z.string().trim().min(2, 'Use at least 2 characters').max(150, 'Use at most 150 characters'),
    email: z.string().trim().email('Enter a valid email'),
    password: z.string().min(8, 'Use at least 8 characters').max(72, 'Use at most 72 characters'),
    confirm_password: z.string(),
  })
  .refine((values) => values.password === values.confirm_password, {
    message: 'Passwords do not match',
    path: ['confirm_password'],
  })

export const memberSchema = z.object({
  full_name: z.string().trim().min(2, 'Use at least 2 characters').max(150, 'Use at most 150 characters'),
  phone: z.string().trim().min(7, 'Use at least 7 characters').max(20, 'Use at most 20 characters'),
  email: optionalEmail,
  gender: z.string().trim().max(20, 'Use at most 20 characters'),
  date_of_birth: z.string(),
  address: z.string().trim(),
  emergency_contact: z.string().trim().max(20, 'Use at most 20 characters'),
})

export const planSchema = z.object({
  name: z.string().trim().min(2, 'Use at least 2 characters').max(100, 'Use at most 100 characters'),
  duration_days: z
    .string()
    .trim()
    .regex(/^\d+$/, 'Enter a whole number of days')
    .refine((value) => {
      const days = Number(value)
      return days >= 1 && days <= 3650
    }, 'Duration must be between 1 and 3650 days'),
  price: money,
  description: z.string().trim(),
  is_active: z.boolean(),
})

export const assignMembershipSchema = z.object({
  member_id: z.string().uuid('Choose a member'),
  plan_id: z.string().uuid('Choose a plan'),
  start_date: z.string().min(1, 'Choose a start date'),
  price: money,
})

export const membershipEditSchema = z.object({
  start_date: z.string().min(1, 'Choose a start date'),
  end_date: z.string().min(1, 'Choose an end date'),
  price: money,
}).refine((values) => values.end_date >= values.start_date, {
  message: 'End date must be on or after the start date',
  path: ['end_date'],
})

export const paymentSchema = z.object({
  member_id: z.string().uuid('Choose a member'),
  membership_id: z.string(),
  amount: money.refine((value) => Number(value) > 0, 'Enter an amount greater than 0'),
  payment_method: z.enum(['cash', 'upi']),
  transaction_reference: z.string().trim().max(150, 'Use at most 150 characters'),
  notes: z.string().trim(),
})

export const paymentNotesSchema = z.object({
  notes: z.string().trim(),
})

export const paymentEditSchema = paymentSchema.omit({ member_id: true, membership_id: true }).extend({
  status: z.enum(['completed', 'pending', 'failed']),
})

export const paymentOperationalEditSchema = z.object({
  amount: money.optional(),
  payment_method: z.enum(['cash', 'upi']).optional(),
  transaction_reference: z.string().trim().max(150, 'Use at most 150 characters').optional(),
  status: z.enum(['completed', 'pending', 'failed']).optional(),
  notes: z.string().trim().optional(),
}).refine((values) => Object.values(values).some((value) => value !== undefined), {
  message: 'Change at least one payment field',
})

export const expenseSchema = z.object({
  title: z.string().trim().min(2, 'Use at least 2 characters').max(150, 'Use at most 150 characters'),
  category: z.string().trim().min(2, 'Use at least 2 characters').max(100, 'Use at most 100 characters'),
  amount: money.refine((value) => Number(value) > 0, 'Enter an amount greater than 0'),
  description: z.string().trim(),
  expense_date: z.string().min(1, 'Choose a date'),
})

export const notificationSchema = z.object({
  title: z.string().trim().min(1, 'Enter a title').max(150, 'Use at most 150 characters'),
  message: z.string().trim().min(1, 'Enter a message'),
  notification_type: z.string().trim().min(1, 'Enter a type').max(50, 'Use at most 50 characters'),
  user_id: z
    .string()
    .trim()
    .refine((value) => value === '' || z.string().uuid().safeParse(value).success, 'Enter a valid user id or leave it empty'),
})

export const staffCreateSchema = z.object({
  full_name: z.string().trim().min(2, 'Use at least 2 characters').max(150, 'Use at most 150 characters'),
  email: z.string().trim().email('Enter a valid email'),
  password: z.string().min(8, 'Use at least 8 characters').max(72, 'Use at most 72 characters'),
  role: z.enum(['manager', 'receptionist']),
})

export const staffUpdateSchema = z.object({
  role: z.enum(['manager', 'receptionist', 'trainer']),
  is_active: z.boolean(),
})

export type LoginValues = z.infer<typeof loginSchema>
export type RegisterValues = z.infer<typeof registerSchema>
export type MemberValues = z.infer<typeof memberSchema>
export type PlanValues = z.infer<typeof planSchema>
export type AssignMembershipValues = z.infer<typeof assignMembershipSchema>
export type MembershipEditValues = z.infer<typeof membershipEditSchema>
export type PaymentValues = z.infer<typeof paymentSchema>
export type PaymentNotesValues = z.infer<typeof paymentNotesSchema>
export type PaymentEditValues = z.infer<typeof paymentEditSchema>
export type PaymentOperationalEditValues = z.infer<typeof paymentOperationalEditSchema>
export type ExpenseValues = z.infer<typeof expenseSchema>
export type NotificationValues = z.infer<typeof notificationSchema>
export type StaffCreateValues = z.infer<typeof staffCreateSchema>
export type StaffUpdateValues = z.infer<typeof staffUpdateSchema>
