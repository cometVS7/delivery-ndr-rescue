from pathlib import Path

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=tuple(
            Path(__file__).resolve().parents[2] / name
            for name in (".env", ".env.local")
        ),
        env_file_encoding="utf-8-sig",
        extra="ignore",
        hide_input_in_errors=True,
        env_ignore_empty=True,
    )
    database_url: SecretStr
    database_url_unpooled: SecretStr | None = None
    evaluator_enabled: bool = False
    workers_enabled: bool = False
    poll_interval_seconds: int = Field(default=300, ge=30)
    idle_seconds: int = Field(default=1800, gt=0)
    cors_origins: list[AnyHttpUrl] = []
    ops_bootstrap_user: str | None = None
    ops_bootstrap_password: SecretStr | None = None
    ops_bootstrap_tms_key: SecretStr | None = None
    ops_onboarding_enabled: bool = False
    session_cookie_secure: bool = False
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field(
        default="gemini-flash-lite-latest", min_length=1, max_length=128
    )
    gemini_timeout_seconds: float = Field(default=4.0, gt=0.0, le=10.0)
    gemini_base_url: AnyHttpUrl = Field(
        default="https://generativelanguage.googleapis.com"  # type: ignore[arg-type]
    )

    @field_validator("database_url", "database_url_unpooled")
    @classmethod
    def check_driver(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        try:
            url = make_url(value.get_secret_value())
            valid = (
                url.drivername in {"postgresql", "postgres", "postgresql+asyncpg"}
                and url.host
                and url.database
            )
        except Exception:
            valid = False
        if not valid:
            raise ValueError("Expected an async PostgreSQL database URL")
        return value

    @field_validator("cors_origins")
    @classmethod
    def check_origins(cls, values: list[AnyHttpUrl]) -> list[AnyHttpUrl]:
        for url in values:
            if (
                url.username
                or url.password
                or url.query
                or url.fragment
                or url.path != "/"
                or "*" in str(url)
            ):
                raise ValueError("Expected explicit HTTP origins")
        return values
