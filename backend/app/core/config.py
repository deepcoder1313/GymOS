import sys
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.db.safety import (
    get_in_memory_test_signing_values,
    get_test_database_context_signing_key,
    get_test_signing_key,
    is_database_test_authorized,
)

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):

    SECRET_KEY: str
    DATABASE_CONTEXT_SIGNING_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Trainer onboarding OTP transport. Email is the development default;
    # production can switch to MSG91 without changing onboarding logic.
    OTP_PROVIDER: Literal["email", "msg91"] = "email"
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM_EMAIL: str | None = None
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    MSG91_AUTH_KEY: str | None = None
    MSG91_TEMPLATE_ID: str | None = None
    GYMOS_PUBLIC_URL: str | None = None

    @field_validator("DATABASE_CONTEXT_SIGNING_KEY")
    @classmethod
    def validate_database_context_signing_key(cls, value: str) -> str:
        if len(value.encode("utf-8")) < 32:
            raise ValueError("DATABASE_CONTEXT_SIGNING_KEY must contain at least 32 bytes")
        return value

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
        extra="ignore",
    )


if "pytest" in sys.modules:
    # Unit tests use process-local keys; explicitly authorized DB tests use
    # the validated test keys. Neither path loads backend/.env.
    if is_database_test_authorized():
        _test_secret_key = get_test_signing_key()
        _test_context_key = get_test_database_context_signing_key()
    else:
        _test_secret_key, _test_context_key = get_in_memory_test_signing_values()
    settings = Settings(
        SECRET_KEY=_test_secret_key,
        DATABASE_CONTEXT_SIGNING_KEY=_test_context_key,
        _env_file=None,
    )
else:
    settings = Settings()
