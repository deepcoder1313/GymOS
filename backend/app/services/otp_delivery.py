"""Provider-neutral OTP delivery for Trainer onboarding.

The application generates and verifies OTPs locally. Providers are transport
only: email for development, MSG91 SMS for production. Never log OTP values.
"""
from __future__ import annotations

import json
import smtplib
import ssl
from email.message import EmailMessage
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import settings


OTPProvider = Literal["email", "msg91"]


class OTPDeliveryError(RuntimeError):
    """Raised when the configured OTP transport cannot deliver a message."""


def _send_email_otp(destination: str, code: str) -> None:
    required = {
        "SMTP_HOST": settings.SMTP_HOST,
        "SMTP_PORT": settings.SMTP_PORT,
        "SMTP_USERNAME": settings.SMTP_USERNAME,
        "SMTP_PASSWORD": settings.SMTP_PASSWORD,
        "SMTP_FROM_EMAIL": settings.SMTP_FROM_EMAIL,
    }
    missing = [name for name, value in required.items() if value in (None, "")]
    if missing:
        raise OTPDeliveryError(
            "Email OTP is selected but SMTP settings are missing: " + ", ".join(missing)
        )

    message = EmailMessage()
    message["Subject"] = "Your GymOS Trainer verification code"
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = destination
    message.set_content(
        f"Your GymOS Trainer verification code is {code}. "
        "It expires in 5 minutes. If you did not request this code, ignore this email."
    )

    try:
        if settings.SMTP_USE_SSL:
            with smtplib.SMTP_SSL(
                settings.SMTP_HOST,
                settings.SMTP_PORT,
                context=ssl.create_default_context(),
                timeout=15,
            ) as client:
                client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                client.send_message(message)
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as client:
                client.ehlo()
                if settings.SMTP_USE_TLS:
                    client.starttls(context=ssl.create_default_context())
                    client.ehlo()
                client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                client.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise OTPDeliveryError("Email OTP delivery failed") from exc


def _send_msg91_otp(destination: str, code: str) -> None:
    if not settings.MSG91_AUTH_KEY or not settings.MSG91_TEMPLATE_ID:
        raise OTPDeliveryError(
            "MSG91 is selected but MSG91_AUTH_KEY or MSG91_TEMPLATE_ID is missing"
        )

    # MSG91 expects an international mobile number without a leading '+'.
    mobile = "".join(character for character in destination if character.isdigit())
    if len(mobile) == 10:
        mobile = "91" + mobile
    elif not mobile.startswith("91"):
        mobile = "91" + mobile.lstrip("0")

    payload = {
        "template_id": settings.MSG91_TEMPLATE_ID,
        "mobile": mobile,
        "otp": code,
        "otp_expiry": 5,
    }
    request = Request(
        "https://control.msg91.com/api/v5/otp",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "authkey": settings.MSG91_AUTH_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            if not 200 <= response.status < 300:
                raise OTPDeliveryError("MSG91 rejected the OTP delivery request")
            response.read()
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise OTPDeliveryError("MSG91 OTP delivery failed") from exc


def send_otp(destination: str, code: str) -> OTPProvider:
    """Deliver an already-generated OTP using the selected transport."""
    provider = settings.OTP_PROVIDER
    if provider == "email":
        _send_email_otp(destination, code)
    elif provider == "msg91":
        _send_msg91_otp(destination, code)
    else:  # Defensive guard for environment/configuration mistakes.
        raise OTPDeliveryError("Unsupported OTP_PROVIDER; choose 'email' or 'msg91'")
    return provider
