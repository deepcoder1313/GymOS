# Trainer QR / OTP onboarding configuration

Trainer invitations are one-time activation links. The raw invitation token is returned only when an owner creates an invitation; only its SHA-256 digest is stored. Invitations expire after 15 minutes. OTPs expire after 5 minutes, are limited to five verification attempts and three sends, and have a 60-second resend cooldown. Successful verification consumes the invitation and returns a 30-minute GymOS Trainer session token.

## Development: Email OTP

Set these environment variables in the backend runtime (do not commit credentials):

```dotenv
OTP_PROVIDER=email
GYMOS_PUBLIC_URL=https://your-frontend-host.example
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=your-smtp-user
SMTP_PASSWORD=your-smtp-password
SMTP_FROM_EMAIL=no-reply@example.com
SMTP_USE_TLS=true
SMTP_USE_SSL=false
```

Use a dedicated SMTP account or provider API credential. Do not use a personal mailbox password.

## Production: MSG91 SMS OTP

```dotenv
OTP_PROVIDER=msg91
GYMOS_PUBLIC_URL=https://your-frontend-host.example
MSG91_AUTH_KEY=your-msg91-auth-key
MSG91_TEMPLATE_ID=your-approved-dlt-template-id
```

The MSG91 template must be approved for the GymOS OTP message and contain the OTP variable. The configured phone number is sent as an Indian mobile number (country code 91 is added when absent). MSG91 delivery is chargeable according to the account's plan and DLT configuration.

Switching providers requires changing only `OTP_PROVIDER` and the corresponding provider settings; invitation records and OTP verification remain provider-neutral. Do not configure a development mail sink in production. Do not log invitation URLs, OTP values, or provider credentials.

## API flow

1. An authenticated Owner calls `POST /trainer-onboarding/invitations` with `full_name`, `email`, and `phone`.
2. GymOS returns an activation URL. The GymOS frontend renders it locally as an SVG QR code with `qrcode.react`; the bearer URL is not sent to a third-party QR image API.
3. The Trainer opens the URL and calls `POST /trainer-onboarding/{gym_id}/{token}/send-otp` (executed via the narrowly scoped `gymos_platform_admin` role and signed `gymos_private.prepare_trainer_otp_send` function; OTP state is committed before external delivery).
4. The Trainer submits the six-digit code to `POST /trainer-onboarding/{gym_id}/{token}/verify` (executed atomically via `gymos_private.verify_trainer_otp_and_activate`).
5. GymOS creates the Trainer identity and returns a short-lived access token for that browser session.
6. An Owner can list invitations with `GET /trainer-onboarding/invitations` and revoke an unused invitation with `DELETE /trainer-onboarding/invitations/{invitation_id}`.

The database migration `d4e5f6a7b8c9` (revising `c3d4e5e6f6a8`) must be applied before enabling these endpoints. It has intentionally not been executed as part of this source-only change.

## Frontend dependency

`qrcode.react` is listed in `frontend/package.json`. From `frontend/`, run `npm install` once to refresh `package-lock.json` and install the QR renderer if not already installed.
