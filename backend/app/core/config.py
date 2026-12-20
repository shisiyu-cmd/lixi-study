from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "理析学情 · 初高中数理化生智能诊断平台"
    APP_ENV: str = "production"
    SECRET_KEY: str = "dev-secret-key-change-in-production"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    DATABASE_URL: str = "sqlite:///./data/study_diag.db"
    UPLOAD_DIR: str = "./uploads"

    # Pluggable OpenAI-compatible Vision LLM settings
    VISION_MONTHLY_LIMIT: int = 0
    VISION_API_KEY: str = ""
    VISION_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    VISION_MODEL: str = "qwen3-vl-plus"
    VISION_FALLBACK_DEMO: bool = False

    # Optional pluggable local OCR / Formula sidecar (PaddleOCR PP-StructureV3 / Pix2Text / MinerU)
    LOCAL_OCR_URL: str = ""
    LOCAL_OCR_TOKEN: str = ""
    LOCAL_OCR_PROVIDER: str = "rapidocr"  # rapidocr | pix2text | auto

    # Optional OpenAI-compatible Embedding model for hybrid dense retrieval
    EMBEDDING_MODEL: str = ""
    REDIS_URL: str = ""

    # Phase-5 two-stage exam parsing (layout block segmentation + per-question concurrent VLM anchoring)
    TWO_STAGE_PARSE: bool = True
    TWO_STAGE_CONCURRENCY: int = 4
    TWO_STAGE_MAX_BLOCKS_PER_PAGE: int = 16

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def backend_root(self) -> Path:
        return Path(__file__).resolve().parents[2]

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        if not p.is_absolute():
            p = self.backend_root / p
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
