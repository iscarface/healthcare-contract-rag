from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    openai_api_key: str = ""
    jwt_secret_key: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30

    database_url: str = "postgresql+asyncpg://vbc:vbc@localhost:5432/vbc"
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection: str = "vbc_contracts"
    qdrant_summary_collection: str = "vbc_doc_summaries"
    similarity_threshold: float = 0.3
    summary_score_spread_threshold: float = 0.15

    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "vbc-contracts"
    langsmith_hub_owner: str = ""
    classification_prompt_name: str = "vbc-classification"
    extraction_prompt_name: str = "vbc-extraction"
    chat_prompt_name: str = "vbc-chat"

    # Per-task model configuration
    embedding_model: str = "text-embedding-3-small"
    classification_model: str = "gpt-4o-mini"
    extraction_model: str = "gpt-4o-mini"
    chat_model: str = "gpt-4o-mini"

    enable_online_evaluation: bool = False

    max_upload_size_mb: int = 10
    enable_reranking: bool = False

    minio_endpoint: str = "http://localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "documents"

    redis_url: str = "redis://localhost:6379/0"

    sentry_dsn: str = ""
    docs_password: str = ""

    admin_email: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
