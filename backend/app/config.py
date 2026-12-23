import logging
import secrets
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

MIN_JWT_SECRET_LENGTH = 32
KNOWN_WEAK_SECRETS = {"development-only-change-me"}


class Settings(BaseSettings):
    app_name: str = "Sistema Barbearia API"
    environment: str = "development"
    database_url: str = "postgresql+asyncpg://barbearia:barbearia@localhost:5433/barbearia"
    frontend_origin: str = "http://localhost:5173"
    frontend_origins: str = "http://localhost:5173,http://localhost:5174"
    barbershop_timezone: str = "America/Fortaleza"
    jwt_secret_key: str = ""
    jwt_access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30
    refresh_cookie_secure: bool = False
    resend_api_key: str | None = None
    resend_from_email: str = "Barbearia <noreply@example.com>"
    app_base_url: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    @property
    def is_development(self) -> bool:
        return self.environment.strip().lower() in {"development", "test"}

    @model_validator(mode="after")
    def require_safe_secrets(self) -> "Settings":
        weak = len(self.jwt_secret_key) < MIN_JWT_SECRET_LENGTH or self.jwt_secret_key in KNOWN_WEAK_SECRETS
        if weak and not self.is_development:
            raise ValueError(f"defina JWT_SECRET_KEY com pelo menos {MIN_JWT_SECRET_LENGTH} caracteres aleatórios")
        if weak:
            # Nunca cair em um segredo público: em desenvolvimento, cada processo gera o seu.
            logger.warning("JWT_SECRET_KEY ausente ou fraca; usando um segredo temporário neste processo")
            self.jwt_secret_key = secrets.token_urlsafe(48)
        if not self.is_development:
            self.refresh_cookie_secure = True
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
