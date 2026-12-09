import { useState, type ChangeEvent, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Field, Input } from '@/components/ui/field'
import { LoadingState } from '@/components/app-states'
import { establishSession } from '@/features/auth/establish-session'
import { getErrorMessage } from '@/lib/errors'
import { loginSchema, registerSchema } from '@/schemas/forms'
import { login, registerAccount } from '@/services/gym-api'
import { useAuthStore } from '@/stores/auth-store'
import { usePageTitle } from '@/hooks/use-page-title'

function postLoginPath(profile: { isSuperAdmin: boolean }, requestedPath: unknown) {
  if (profile.isSuperAdmin) return '/platform/gyms'
  if (typeof requestedPath === 'string' && requestedPath.startsWith('/') && !requestedPath.startsWith('//')) return requestedPath
  return '/app'
}

function AuthFrame({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return (
    <main className="grid min-h-screen bg-[#f5f6f8] lg:grid-cols-[1fr_0.9fr]">
      <section className="hidden flex-col justify-between bg-[#111318] p-12 text-white lg:flex">
        <Link to="/login" className="flex items-center gap-3 text-xl font-semibold"><span className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-500 font-black">G</span> GymOS</Link>
        <div className="max-w-lg pb-8">
          <p className="text-sm font-semibold tracking-[0.2em] text-emerald-400">GYM OPERATIONS, IN FOCUS</p>
          <h1 className="mt-5 text-4xl font-semibold leading-tight">A clearer view of your gym, every day.</h1>
          <p className="mt-4 text-base leading-7 text-zinc-400">Manage your workspace with access shaped by your role and verified by the GymOS API.</p>
        </div>
        <p className="text-xs text-zinc-600">GymOS · Secure workspace access</p>
      </section>
      <section className="flex items-center justify-center px-4 py-12 sm:px-8">
        <div className="w-full max-w-md">
          <Link to="/login" className="mb-10 flex items-center gap-3 text-lg font-semibold text-zinc-950 lg:hidden"><span className="grid h-9 w-9 place-items-center rounded-xl bg-emerald-600 text-white">G</span> GymOS</Link>
          <Card className="border-zinc-200/80 shadow-[0_12px_40px_rgba(16,24,40,0.06)]">
            <CardContent className="p-6 sm:p-8">
              <div className="mb-7">
                <h2 className="text-2xl font-semibold tracking-tight text-zinc-950">{title}</h2>
                <p className="mt-2 text-sm leading-6 text-zinc-500">{description}</p>
              </div>
              {children}
            </CardContent>
          </Card>
          <p className="mt-6 text-center text-xs text-zinc-400">Access permissions are enforced by your GymOS server.</p>
        </div>
      </section>
    </main>
  )
}

function PublicAuthRedirect() {
  const status = useAuthStore((state) => state.status)
  const profile = useAuthStore((state) => state.profile)
  if (status === 'checking') return <LoadingState label="Checking your session…" />
  if (status === 'authenticated' && profile) return <Navigate to={profile.isSuperAdmin ? '/platform/gyms' : '/app'} replace />
  return null
}

export function LoginPage() {
  usePageTitle('Sign in')
  const status = useAuthStore((state) => state.status)
  const location = useLocation()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const sessionError = useAuthStore((state) => state.sessionError)
  if (status === 'checking' || status === 'authenticated') return <PublicAuthRedirect />

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const parsed = loginSchema.safeParse({ email, password })
    if (!parsed.success) {
      toast.error(parsed.error.issues[0]?.message ?? 'Check your sign-in details.')
      return
    }
    setSubmitting(true)
    try {
      const result = await login(parsed.data.email, parsed.data.password)
      const profile = await establishSession(result.access_token)
      toast.success('Signed in successfully.')
      navigate(postLoginPath(profile, (location.state as { from?: { pathname?: unknown } } | null)?.from?.pathname), { replace: true })
    } catch (error) {
      toast.error(getErrorMessage(error))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthFrame title="Welcome back" description="Sign in with your GymOS account to continue.">
      <form className="space-y-5" onSubmit={handleSubmit}>
        <Field label="Email address" htmlFor="email"><Input id="email" type="email" autoComplete="username" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></Field>
        <Field label="Password" htmlFor="password"><Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" /></Field>
        {status === 'error' ? <p role="status" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">{sessionError}</p> : null}
        <Button className="w-full" type="submit" disabled={submitting}>{submitting ? 'Signing in…' : 'Sign in'}</Button>
      </form>
      <p className="mt-6 text-center text-sm text-zinc-500">New to GymOS? <Link className="font-medium text-accent hover:underline" to="/register">Create a gym account</Link></p>
    </AuthFrame>
  )
}

export function RegisterPage() {
  usePageTitle('Create account')
  const status = useAuthStore((state) => state.status)
  const navigate = useNavigate()
  const [values, setValues] = useState({ gym_name: '', full_name: '', email: '', password: '', confirm_password: '' })
  const [submitting, setSubmitting] = useState(false)
  if (status === 'checking' || status === 'authenticated') return <PublicAuthRedirect />
  const update = (key: keyof typeof values) => (event: ChangeEvent<HTMLInputElement>) => setValues((current) => ({ ...current, [key]: event.target.value }))

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const parsed = registerSchema.safeParse(values)
    if (!parsed.success) {
      toast.error(parsed.error.issues[0]?.message ?? 'Check the information entered.')
      return
    }
    setSubmitting(true)
    try {
      const payload = {
        gym_name: parsed.data.gym_name,
        full_name: parsed.data.full_name,
        email: parsed.data.email,
        password: parsed.data.password,
      }
      const result = await registerAccount(payload)
      const profile = await establishSession(result.access_token)
      toast.success('Your gym workspace is ready.')
      navigate(profile.isSuperAdmin ? '/platform/gyms' : '/app', { replace: true })
    } catch (error) {
      toast.error(getErrorMessage(error))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthFrame title="Create your workspace" description="Register your gym and owner account.">
      <form className="space-y-4" onSubmit={handleSubmit}>
        <Field label="Gym name" htmlFor="gym-name"><Input id="gym-name" autoComplete="organization" required value={values.gym_name} onChange={update('gym_name')} /></Field>
        <Field label="Your name" htmlFor="full-name"><Input id="full-name" autoComplete="name" required value={values.full_name} onChange={update('full_name')} /></Field>
        <Field label="Email address" htmlFor="register-email"><Input id="register-email" type="email" autoComplete="email" required value={values.email} onChange={update('email')} /></Field>
        <Field label="Password" htmlFor="register-password" hint="Use at least 8 characters."><Input id="register-password" type="password" autoComplete="new-password" required value={values.password} onChange={update('password')} /></Field>
        <Field label="Confirm password" htmlFor="confirm-password"><Input id="confirm-password" type="password" autoComplete="new-password" required value={values.confirm_password} onChange={update('confirm_password')} /></Field>
        <Button className="w-full" type="submit" disabled={submitting}>{submitting ? 'Creating workspace…' : 'Create account'}</Button>
      </form>
      <p className="mt-6 text-center text-sm text-zinc-500">Already have an account? <Link className="font-medium text-accent hover:underline" to="/login">Sign in</Link></p>
    </AuthFrame>
  )
}
