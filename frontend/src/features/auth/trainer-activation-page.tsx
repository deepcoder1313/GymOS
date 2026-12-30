import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Field, Input } from '@/components/ui/field'
import { establishSession } from '@/features/auth/establish-session'
import { getErrorMessage } from '@/lib/errors'
import { api } from '@/lib/api'
import { usePageTitle } from '@/hooks/use-page-title'

type OTPRequestResponse = { message: string; provider: 'email' | 'msg91'; expires_in_minutes: number }
type ActivationResponse = { access_token: string; token_type: string; role: 'trainer' }

const RESEND_COOLDOWN_SECONDS = 60

export function TrainerActivationPage() {
  usePageTitle('Activate Trainer account')
  const { gymId = '', token = '' } = useParams()
  const navigate = useNavigate()
  const [otp, setOtp] = useState('')
  const [requested, setRequested] = useState(false)
  const [sending, setSending] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [cooldownSeconds, setCooldownSeconds] = useState(0)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (cooldownSeconds <= 0) return
    const timer = window.setInterval(() => {
      setCooldownSeconds((current) => (current <= 1 ? 0 : current - 1))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [cooldownSeconds])

  async function requestCode() {
    setSending(true)
    setError(null)
    try {
      const { data } = await api.post<OTPRequestResponse>(`/trainer-onboarding/${gymId}/${token}/send-otp`)
      setRequested(true)
      setCooldownSeconds(RESEND_COOLDOWN_SECONDS)
      toast.success(data.message)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSending(false)
    }
  }

  async function verifyCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!/^\d{6}$/.test(otp)) {
      setError('Enter the six-digit verification code.')
      return
    }
    setVerifying(true)
    setError(null)
    try {
      const { data } = await api.post<ActivationResponse>(`/trainer-onboarding/${gymId}/${token}/verify`, { otp })
      const profile = await establishSession(data.access_token)
      if (profile.role !== 'trainer') throw new Error('The activated account does not have the Trainer role.')
      toast.success('Your Trainer account is active.')
      navigate('/app', { replace: true })
    } catch (verifyError) {
      setError(getErrorMessage(verifyError))
    } finally {
      setVerifying(false)
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-zinc-50 px-4 py-10">
      <Card className="w-full max-w-md border-zinc-200 shadow-sm">
        <CardContent className="space-y-5 p-6 sm:p-8">
          <div>
            <p className="text-sm font-semibold text-emerald-700">GymOS · Trainer onboarding</p>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight text-zinc-950">Activate your account</h1>
            <p className="mt-2 text-sm leading-6 text-zinc-600">Verify the email address or phone number registered by your Gym Admin. This invitation can only be used once and expires after 15 minutes.</p>
          </div>
          {error ? <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p> : null}
          {!requested ? (
            <Button className="w-full" onClick={() => void requestCode()} disabled={sending || !gymId || !token}>{sending ? 'Sending code…' : 'Send verification code'}</Button>
          ) : (
            <form className="space-y-4" onSubmit={(event) => void verifyCode(event)}>
              <Field label="Six-digit verification code" htmlFor="trainer-otp" hint="The code expires in five minutes.">
                <Input id="trainer-otp" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={otp} onChange={(event) => setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))} />
              </Field>
              <Button className="w-full" type="submit" disabled={verifying || otp.length !== 6}>{verifying ? 'Verifying…' : 'Verify and activate'}</Button>
              <Button type="button" className="w-full" variant="secondary" onClick={() => void requestCode()} disabled={sending || cooldownSeconds > 0}>
                {sending ? 'Sending…' : cooldownSeconds > 0 ? `Resend code (${cooldownSeconds}s)` : 'Resend code'}
              </Button>
            </form>
          )}
          <p className="text-center text-xs text-zinc-500">Already activated? <Link to="/login" className="font-medium text-emerald-700 hover:underline">Sign in</Link></p>
        </CardContent>
      </Card>
    </main>
  )
}
