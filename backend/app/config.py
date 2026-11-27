from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mineru_api_token: str = ""
    parser_default: str = "mineru"
    storage_dir: str = "./data"
    qdrant_path: str = "./data/qdrant"
    qdrant_url: str = ""

    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"

    rerank_base_url: str = ""
    rerank_api_key: str = ""
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_score_threshold: float = 0.0
    jev_base_url: str = ""
    jev_api_key: str = ""
    jev_model: str = "jev-preview"
    jev_batch_tokens: int = 30000

    minicpm_api_url: str = ""
    minicpm_api_key: str = ""
    minicpm_model_name: str = "minicpm-ocr"
    minicpm_layout_device: str = "cpu"

    s3_endpoint: str = ""
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "rag-documents"
    s3_public_url: str = ""
    cors_origins: str = "*"
    service_public_url: str = "http://localhost:8000"
    mcp_api_key: str = ""

    child_chunk_tokens: int = 400
    parent_chunk_tokens: int = 1200
    chunk_overlap_tokens: int = 60
    vector_top_k: int = 20
    bm25_top_k: int = 20
    final_top_k: int = 8


@lru_cache
def get_settings() -> Settings:
    return Settings()
