from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


ROOT = Path(__file__).resolve().parents[2]
_load_dotenv(ROOT / ".env")


def _default_data_cache_dir() -> Path:
    configured = os.environ.get("DATA_CACHE_DIR")
    if configured:
        return Path(configured)
    if os.environ.get("VERCEL"):
        return Path("/tmp/transparent-dcf-ai")
    return Path("data_cache")


@dataclass(frozen=True)
class Settings:
    app_name: str = "Transparent DCF AI"
    default_projection_years: int = 5
    default_equity_risk_premium: float = 0.05
    default_risk_free_rate: float = 0.0425
    data_cache_dir: Path = _default_data_cache_dir()
    alpha_vantage_api_key: str | None = os.environ.get("ALPHA_VANTAGE_API_KEY") or None
    alpha_vantage_enabled: bool = (os.environ.get("ALPHA_VANTAGE_ENABLED") or "").strip().lower() in {"1", "true", "yes"}
    openai_api_key: str | None = os.environ.get("OPENAI_API_KEY") or None
    openai_chat_model: str = os.environ.get("OPENAI_CHAT_MODEL") or "gpt-5-mini"


settings = Settings()
