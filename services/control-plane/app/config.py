"""Configuration for Monggo Simpan Control Plane."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Monggo Simpan Control Plane"
    app_version: str = "1.0.0"
    environment: str = "development"

    database_url: str = "sqlite+aiosqlite:///./monggo_simpan.db"
    jwt_secret_key: str = "dev-only-jwt-secret-key-min-32-chars-labskj"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    storage_backend: str = "memory"
    s3_internal_endpoint: str = "http://minio1:9000"
    s3_public_endpoint: str = "https://s3.labskj.internal"
    minio_root_user: str = "skj-s3-admin"
    minio_root_password: str = "dev-only-change-in-env-9981"
    s3_verify_ssl: bool = False
    vault_addr: str = "http://vault:8200"

    rate_limit_per_minute: int = Field(default=300, ge=10)
    allowed_origins: str = "http://localhost:3000,https://s3.labskj.internal,https://localhost"

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


settings = Settings()
