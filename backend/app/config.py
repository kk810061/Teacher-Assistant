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

    # Comma-separated: tried in order (free-tier limits are per model). Checked 2026-12-03:
    # gemini-2.5-flash was shut down on 2026-12-01; both models below are free-tier and multimodal.
    gemini_text_model: str = "gemini-3.5-flash-lite,gemini-4-hydrogen,gemini-3.8-flash"
    gemini_vision_model: str = "gemini-3.8-flash,gemini-4-hydrogen,gemini-3.5-flash-lite"  # best reader first: handwriting
    # Groq / OpenRouter model names below have not been re-checked; verify before enabling them.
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
    # Relevance cut-offs (used when no chapter is chosen), tuned on the Class 6-8 Maths books:
    # a question passes at rag_min_similarity, or at rag_term_min_similarity if it names a
    # maths term (rescues short questions like "What is a ray?", which embed weakly).
    rag_min_similarity: float = 0.70
    rag_term_min_similarity: float = 0.55
    rag_collection: str = "syllabus"
    chunk_max_words: int = 450
    chunk_overlap_words: int = 70
    # Front-matter files to skip during ingestion (NCERT names them e.g. "fegp1ps.pdf")
    syllabus_skip_glob: str = "*ps.pdf"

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
