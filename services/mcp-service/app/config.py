from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    pgbouncer_host: str = "localhost"
    pgbouncer_port: int = 6432
    postgres_db: str = "dso"
    db_mcp_user: str = "svc_mcp"
    db_mcp_password: str = "mcp_svc_2026"

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = "dso_redis_2026"

    auth_service_url: str = "http://localhost:8001"
    jwt_issuer: str = "dso-mcp-controller"

    app_port: int = 8005
    cors_origins: list[str] = ["http://localhost:3000"]
    log_level: str = "INFO"

    # DSO Vault MCP inspector service
    vault_mcp_url: str = "http://localhost:8090"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_mcp_user}:{self.db_mcp_password}"
            f"@{self.pgbouncer_host}:{self.pgbouncer_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"


settings = Settings()
