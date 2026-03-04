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

    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "vbc-contracts"

    max_upload_size_mb: int = 10
    enable_reranking: bool = False

    minio_endpoint: str = "http://localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "documents"

    redis_url: str = "redis://localhost:6379/0"

    admin_email: str = "pochechyev@gmail.com"


@lru_cache
def get_settings() -> Settings:
    return Settings()
