from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database (connect via PgBouncer as svc_general)
    pgbouncer_host: str = "localhost"
    pgbouncer_port: int = 6432
    postgres_db: str = "dso"
    db_general_ctrl_user: str = "svc_general"
    db_general_ctrl_password: str = "general_svc_2026"

    # Redisformat
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = "dso_redis_2026"

    # Auth service (for JWKS fetch)
    auth_service_url: str = "http://localhost:8001"
    jwt_issuer: str = "dso-mcp-controller"

    # App
    app_port: int = 8003
    cors_origins: list[str] = ["http://localhost:3000"]
    log_level: str = "INFO"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_general_ctrl_user}:{self.db_general_ctrl_password}"
            f"@{self.pgbouncer_host}:{self.pgbouncer_port}/{self.postgres_db}"
        )


settings = Settings()
