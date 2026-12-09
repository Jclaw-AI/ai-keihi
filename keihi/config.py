"""Settings, read from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_BASE_URL = "https://apirouter.jp/v1"
DEFAULT_MODEL = "gpt-4.1-mini"


def load_dotenv(path: Path) -> None:
    """Minimal .env loader: KEY=VALUE lines, existing environment wins."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    base_url: str
    api_key: str
    model: str
    password: str
    max_upload_mb: int = 10

    @property
    def ai_enabled(self) -> bool:
        return bool(self.api_key)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "keihi.db"

    @property
    def receipts_dir(self) -> Path:
        return self.data_dir / "receipts"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=Path(os.environ.get("KEIHI_DATA_DIR", "./data")).expanduser(),
            base_url=(os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL).rstrip("/"),
            api_key=os.environ.get("OPENAI_API_KEY", "").strip(),
            model=os.environ.get("KEIHI_VISION_MODEL", "").strip() or DEFAULT_MODEL,
            password=os.environ.get("KEIHI_PASSWORD", ""),
            max_upload_mb=int(os.environ.get("KEIHI_MAX_UPLOAD_MB", "10") or 10),
        )
