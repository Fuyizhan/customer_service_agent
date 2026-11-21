# src/customer_service_agent/config.py
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # 大模型配置
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com"
    LLM_MODEL: str = "deepseek-chat"

    # 百炼 Embedding
    EMBEDDING_API_KEY: str = ""
    EMBEDDING_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    EMBEDDING_MODEL: str = "text-embedding-v3"

    # Cross-Encoder 精排
    RERANKER_MODEL_NAME: str = "BAAI/bge-reranker-base"
    RERANKER_SCORE_THRESHOLD: float = Field(default=0.3, ge=0.0, le=1.0)
    RERANKER_DEVICE: str = "cpu"
    RERANKER_BATCH_SIZE: int = Field(default=8, gt=0)

    # 数据库配置 (默认连本地 5433 端口)
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5433/ecommerce_db"

    # 告诉 Pydantic 去读根目录的 .env
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
