from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database (connect via PgBouncer)
    pgbouncer_host: str = "localhost"
    pgbouncer_port: int = 6432
    postgres_db: str = "dso"
    db_auth_user: str = "svc_auth"
    db_auth_password: str = "auth_svc_2026"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = "dso_redis_2026"

    # JWT RS256
    jwt_private_key_path: str = "./keys/private.pem"
    jwt_public_key_path: str = "./keys/public.pem"
    jwt_access_expiry_minutes: int = 15
    jwt_refresh_expiry_days: int = 7
    jwt_issuer: str = "dso-mcp-controller"

    # App
    app_port: int = 8001
    cors_origins: list[str] = ["http://localhost:3000"]
    log_level: str = "INFO"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_auth_user}:{self.db_auth_password}"
            f"@{self.pgbouncer_host}:{self.pgbouncer_port}/{self.postgres_db}"
        )

    @property
    def private_key(self) -> str:
        return Path(self.jwt_private_key_path).read_text()

    @property
    def public_key(self) -> str:
        return Path(self.jwt_public_key_path).read_text()


settings = Settings()
