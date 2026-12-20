from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_TEST_ENVS = frozenset({"development", "dev", "test", "testing"})
_INSECURE_JWT_PLACEHOLDERS = frozenset(
    {
        "dev-only-secret-change-in-production",
        "change-me-in-production-use-64-byte-random-secret",
        "secret",
        "changeme",
    }
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    app_name: str = Field(default="NuoiHeoMo CRM")
    app_debug: bool = Field(default=True)
    default_timezone: str = Field(default="Asia/Ho_Chi_Minh")

    database_url: str = Field(
        default="postgresql+psycopg://nuoiheomo:nuoiheomo_dev_password@localhost:5432/nuoiheomo"
    )
    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_broker_url: str = Field(default="redis://localhost:6379/1")
    celery_result_backend: str = Field(default="redis://localhost:6379/2")

    jwt_secret_key: str = Field(default="dev-only-secret-change-in-production")
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_minutes: int = Field(default=30)
    jwt_refresh_token_expire_days: int = Field(default=7)
    allow_local_auth: bool = Field(default=True)
    seed_dev_users: bool = Field(default=True)

    entra_auth_mode: str = Field(default="mock")  # "mock" | "oidc"
    entra_tenant_id: str = Field(default="")
    entra_client_id: str = Field(default="")
    entra_client_secret: str = Field(default="")
    entra_redirect_uri: str = Field(default="http://localhost:5173/auth/entra/callback")
    allowed_company_domains: str = Field(default="vietdelta.com.vn")

    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    @property
    def is_dev_or_test(self) -> bool:
        return self.app_env.strip().lower() in _DEV_TEST_ENVS

    @property
    def entra_oidc_configured(self) -> bool:
        return all(
            bool(v and v.strip())
            for v in (
                self.entra_tenant_id,
                self.entra_client_id,
                self.entra_client_secret,
                self.entra_redirect_uri,
            )
        )

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if not self.is_dev_or_test:
            if self.entra_auth_mode.strip().lower() == "mock":
                raise ValueError(
                    "ENTRA_AUTH_MODE=mock bị cấm trong môi trường ngoài development/testing."
                )
            if self.entra_tenant_id.strip().lower() in {"common", "consumers", "organizations"}:
                raise ValueError(
                    "ENTRA_TENANT_ID phải trỏ về Single-Tenant của công ty (cấm common/consumers/organizations ở production)."
                )
            if self.app_debug:
                raise ValueError("APP_DEBUG=true bị cấm trong môi trường ngoài development/testing.")
            if self.seed_dev_users:
                raise ValueError(
                    "SEED_DEV_USERS=true bị cấm trong môi trường ngoài development/testing."
                )
            secret = self.jwt_secret_key.strip()
            if secret in _INSECURE_JWT_PLACEHOLDERS or len(secret) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY phải là chuỗi ngẫu nhiên tối thiểu 32 ký tự và không dùng giá trị mặc định."
                )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_company_domain_list(self) -> set[str]:
        return {
            d.strip().lower()
            for d in self.allowed_company_domains.split(",")
            if d.strip()
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
