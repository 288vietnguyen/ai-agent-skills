from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../../.env"), extra="ignore")

    pgbouncer_host: str = "localhost"
    pgbouncer_port: int = 6432
    postgres_db: str = "dso"
    db_supervisor_user: str = "svc_supervisor"
    db_supervisor_password: str = "supervisor_svc_2026"

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = "dso_redis_2026"

    auth_service_url: str = "http://localhost:8001"
    user_control_service_url: str = "http://localhost:8004"
    jwt_issuer: str = "dso-mcp-controller"

    # LLM
    llm_provider: str = "anthropic"          # "anthropic" | "bedrock"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"
    bedrock_region: str = "us-east-1"
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"

    # Memory palace
    memory_palace_dir: str = "./memory"

    app_port: int = 8002
    cors_origins: list[str] = ["http://localhost:3000"]
    log_level: str = "INFO"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_supervisor_user}:{self.db_supervisor_password}"
            f"@{self.pgbouncer_host}:{self.pgbouncer_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"


settings = Settings()
