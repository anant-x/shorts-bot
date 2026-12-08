"""Configuration loaded from environment variables."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
YOUTUBE_CLIENT_SECRET_PATH: str = os.getenv(
    "YOUTUBE_CLIENT_SECRET_PATH", str(BASE_DIR / "client_secret.json")
)
UPLOAD_PRIVACY: str = os.getenv("UPLOAD_PRIVACY", "public")
WHISPER_MODEL: str = os.getenv("WHISPER_MODEL", "base")
WHISPER_WORD_TIMESTAMPS: bool = os.getenv(
    "WHISPER_WORD_TIMESTAMPS", "false"
).lower() in {"1", "true", "yes", "on"}
OUTPUT_DIR: Path = Path(os.getenv("OUTPUT_DIR", str(BASE_DIR / "output")))
DOWNLOADS_DIR: Path = Path(os.getenv("DOWNLOADS_DIR", str(BASE_DIR / "downloads")))

YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_PATH = BASE_DIR / "token.json"

CLIP_MIN_DURATION = 20.0
CLIP_MAX_DURATION = 30.0
CLIP_COUNT_MIN = 6
CLIP_COUNT_MAX = 7
SHORTS_WIDTH = 1080
SHORTS_HEIGHT = 1920
FADE_DURATION = 0.3
SUBTITLE_FONT_SIZE = 72


def ensure_dirs() -> None:
    """Create downloads and output directories if they do not exist."""
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def validate_config(*, require_upload: bool = True) -> None:
    """Validate required configuration before running the pipeline."""
    if not GEMINI_API_KEY:
        raise ValueError(
            "GEMINI_API_KEY is not set. Add it to your .env file."
        )
    if not require_upload:
        return
    if UPLOAD_PRIVACY not in {"public", "unlisted", "private"}:
        raise ValueError("UPLOAD_PRIVACY must be public, unlisted, or private.")
    secret_path = Path(YOUTUBE_CLIENT_SECRET_PATH)
    if not secret_path.is_file() and not TOKEN_PATH.is_file():
        raise FileNotFoundError(
            f"YouTube client secret not found at {secret_path}. "
            "Download client_secret.json from Google Cloud Console and set "
            "YOUTUBE_CLIENT_SECRET_PATH in .env."
        )
