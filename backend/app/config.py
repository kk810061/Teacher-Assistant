"""Application settings loaded from environment / .env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(PROJECT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Provider keys (empty = provider disabled)
    gemini_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    provider_order: str = "gemini,groq,openrouter"

    gemini_text_model: str = "gemini-2.5-flash"
    gemini_vision_model: str = "gemini-2.5-flash"
    groq_text_model: str = "llama-3.3-70b-versatile"
    groq_vision_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    openrouter_text_model: str = "meta-llama/llama-3.3-70b-instruct:free"
    openrouter_vision_model: str = "qwen/qwen2.5-vl-72b-instruct:free"

    # Fallback behaviour
    llm_timeout_s: float = 60.0
    llm_retries_per_provider: int = 2
    llm_cooldown_s: float = 60.0
    llm_cache_enabled: bool = True

    # RAG
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    rag_top_k: int = 5
    rag_min_similarity: float = 0.45
    rag_collection: str = "syllabus"
    chunk_max_words: int = 450
    chunk_overlap_words: int = 70
    # Regex for unit headings, e.g. "UNIT 3", "Unit-III", "Module 2"
    unit_heading_regex: str = r"^\s*(?:unit|module)\s*[-–:.]?\s*([0-9]+|[ivxlc]+)\b"

    # Paths
    data_dir: Path = BACKEND_DIR / "data"
    syllabus_dir: Path = BACKEND_DIR / "data" / "syllabus"
    chroma_dir: Path = BACKEND_DIR / "data" / "chroma"
    cache_dir: Path = BACKEND_DIR / "data" / "cache"
    template_path: Path = BACKEND_DIR / "templates" / "question_paper.docx"

    @property
    def providers(self) -> list[str]:
        return [p.strip().lower() for p in self.provider_order.split(",") if p.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
