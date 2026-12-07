
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Reads ../../.env when you run from apps/backend; real env vars override it
    model_config = SettingsConfigDict(env_file="../../.env", extra="ignore")

    postgres_user: str = "opsmind"
    postgres_password: str = "change_me"
    postgres_db: str = "opsmind"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    qdrant_url: str = "http://localhost:6333"
    redis_url: str = "redis://localhost:6379/0"

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()