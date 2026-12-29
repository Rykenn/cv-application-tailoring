from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

AVAILABLE_GEMINI_MODELS: tuple[str, ...] = (
    "gemini-4-neon",
    "gemini-helium",
    "gemini-3.5-flash-lite",
)

AVAILABLE_CV_FONTS: tuple[str, ...] = (
    "Arial",
    "Calibri",
    "Inter",
    "System Sans",
)

AVAILABLE_PAGE_SIZES: tuple[str, ...] = (
    "A4",
    "Letter",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model_tailor: str = "gemini-4-neon"
    gemini_model_fast: str = "gemini-helium"
    chrome_path: str = ""

    data_dir: Path = BASE_DIR / "data"
    templates_dir: Path = BASE_DIR / "templates"
    static_dir: Path = BASE_DIR / "static"

    @property
    def demo_dir(self) -> Path:
        return self.data_dir / "demo"

    @property
    def private_dir(self) -> Path:
        return self.data_dir / "private"

    @property
    def private_db_path(self) -> Path:
        return self.private_dir / "private.db"

    @property
    def demo_db_path(self) -> Path:
        return self.private_dir / "demo.db"

    @property
    def private_master_cv_path(self) -> Path:
        return self.private_dir / "master_cv.json"

    @property
    def private_evidence_path(self) -> Path:
        return self.private_dir / "extended_evidence.md"

    @property
    def demo_master_cv_path(self) -> Path:
        return self.demo_dir / "master_cv.json"

    @property
    def demo_evidence_path(self) -> Path:
        return self.demo_dir / "extended_evidence.md"

    @property
    def demo_seed_path(self) -> Path:
        return self.demo_dir / "seed_demo.json"

    @property
    def has_gemini_api_key(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.strip())


settings = Settings()
