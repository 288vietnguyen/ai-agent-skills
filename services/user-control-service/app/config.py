from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../../.env"), extra="ignore")

    pgbouncer_host: str = "localhost"
    pgbouncer_port: int = 6432
    postgres_db: str = "dso"
    db_user_user: str = "svc_user"
    db_user_password: str = "user_svc_2026"

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = "dso_redis_2026"

    auth_service_url: str = "http://localhost:8001"
    jwt_issuer: str = "dso-mcp-controller"

    token_encryption_key: str = "dso-mcp-token-encrypt-key-2026!!"

    app_port: int = 8004
    cors_origins: list[str] = ["http://localhost:3000"]
    log_level: str = "INFO"

    @property
    def fernet_key(self) -> bytes:
        import base64
        raw = self.token_encryption_key.encode()
        key_bytes = (raw * 4)[:32]
        return base64.urlsafe_b64encode(key_bytes)

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user_user}:{self.db_user_password}"
            f"@{self.pgbouncer_host}:{self.pgbouncer_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"


settings = Settings()
