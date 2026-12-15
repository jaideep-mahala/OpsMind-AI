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
    minio_endpoint: str = "localhost:9000"
    minio_root_user: str = "minioadmin"
    minio_root_password: str = "change_me_too"
    minio_bucket: str = "opsmind-documents"
    celery_broker_url: str = "redis://localhost:6379/1"   # db 1, separate from cache on db 0
    embedding_model: str = "BAAI/bge-small-en-v1.5"       # 384-dim, fast on CPU
    embedding_device: str | None = None                   # None = auto-detect GPU
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3.5:9b"            # use the exact tag from `ollama list`
    llm_num_ctx: int = 8192
    llm_timeout_seconds: float = 180.0       # raise to 600 on a CPU-only machine
    rag_top_k: int = 5
    rag_candidate_k: int = 20
    rag_min_score: float = 0.35              # calibrate in Step 3.10
    rag_max_context_chars: int = 12000
    retrieval_mode: str = "hybrid"                 # dense | sparse | hybrid
    rrf_k: int = 60
    rerank_enabled: bool = True
    rerank_model: str = "BAAI/bge-reranker-base"
    rerank_candidates: int = 30
    rag_min_rerank_score: float = 0.05             # calibrate in Step 4.9
    agent_max_iterations: int = 2
    agent_max_tool_calls: int = 12
    agent_max_seconds: int = 900
    agent_min_score: float = 0.72                   # strict floor when gathering confirming evidence
    agent_triage_min_score: float = 0.67            # looser floor for the first-pass lead search

    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool = False          # True behind HTTPS (Stage 10)
    allow_signup: bool = True            # False once your organizations exist, in production
    rate_limit_enabled: bool = True

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def sqlalchemy_url(self) -> str:
        from sqlalchemy.engine import URL
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user, password=self.postgres_password,
            host=self.postgres_host, port=self.postgres_port, database=self.postgres_db,
        ).render_as_string(hide_password=False)


settings = Settings()