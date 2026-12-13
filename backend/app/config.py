from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    allowed_origins: str = "http://localhost:3000"
    data_dir: Path = ROOT / "data"
    storage_dir: Path = ROOT / "backend" / "storage"
    silence_ms: int = 900
    whisper_model: str = "base"
    decision_prompt_mode: str = "checklist"  # checklist | vague
    # Per question: keep probing incomplete answers at least min times, never more than max
    follow_up_min: int = 2
    follow_up_max: int = 5

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()
settings.storage_dir.mkdir(parents=True, exist_ok=True)
