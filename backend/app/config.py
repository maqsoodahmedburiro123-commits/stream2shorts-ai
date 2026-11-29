"""Central configuration. Everything tunable lives here or in environment variables.

Optional API keys are NEVER hardcoded: GOOGLE_API_KEY / PEXELS_API_KEY arrive via
environment (.env, loaded by docker/uvicorn) or the /api/keys endpoint (stored in the
local SQLite database only). The app works fully without them.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

APP_NAME = "Stream2Shorts AI"
VERSION = "1.0.0"

# --- Verbatim legal notices required by the project spec -----------------------
COPYRIGHT_NOTICE = (
    "Only process videos that you own or have permission to edit and publish. "
    "This tool does not bypass DRM, CAPTCHA, private-video restrictions, "
    "login restrictions, Premium restrictions, or copyright protection."
)

DOWNLOAD_BLOCKED_MSG = (
    "YouTube did not allow this download. Upload an authorized video file instead."
)

# --- Paths ----------------------------------------------------------------------
def _env_path(name: str, default: Path) -> Path:
    v = os.getenv(name)
    return Path(v).expanduser().resolve() if v else default


REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = _env_path("S2S_DATA_DIR", REPO_ROOT / "data")
UPLOADS_DIR = DATA_DIR / "uploads"      # user uploaded videos + uploaded b-roll
SOURCES_DIR = DATA_DIR / "sources"      # downloaded YouTube source files
WORK_DIR = DATA_DIR / "work"            # per-project chunk files / intermediates
EXPORTS_DIR = DATA_DIR / "exports"      # rendered clips, srt, thumbs, zips
MUSIC_DIR = DATA_DIR / "music"          # optional user-provided background music
DB_PATH = DATA_DIR / "stream2shorts.db"
TMP_DIR = DATA_DIR / "tmp"


def ensure_dirs() -> None:
    for d in (DATA_DIR, UPLOADS_DIR, SOURCES_DIR, WORK_DIR, EXPORTS_DIR, MUSIC_DIR, TMP_DIR):
        d.mkdir(parents=True, exist_ok=True)


# --- Limits (env configurable per spec) -----------------------------------------
MAX_UPLOAD_MB = int(os.getenv("S2S_MAX_UPLOAD_MB", "2048"))
MAX_DURATION_H = float(os.getenv("S2S_MAX_DURATION_H", "12"))
MIN_DURATION_S = float(os.getenv("S2S_MIN_DURATION_S", "600"))   # spec: 10 min minimum
MAX_DURATION_S = MAX_DURATION_H * 3600.0
MAX_BROLL_MB = int(os.getenv("S2S_MAX_BROLL_MB", "200"))

CHUNK_CHOICES_MIN = [5, 10, 15, 30, 60]
DEFAULT_CHUNK_MINUTES = int(os.getenv("S2S_CHUNK_MINUTES", "15"))

# Free disk head-room the pipeline keeps before starting a big job.
DISK_HEADROOM_GB = float(os.getenv("S2S_DISK_HEADROOM_GB", "2.0"))

# --- Transcription / analysis ----------------------------------------------------
WHISPER_MODEL = os.getenv("S2S_WHISPER_MODEL", "small")
WHISPER_DEVICE = os.getenv("S2S_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("S2S_COMPUTE_TYPE", "int8")

# --- Output ----------------------------------------------------------------------
OUTPUT_WIDTH = int(os.getenv("S2S_OUTPUT_WIDTH", "1080"))
OUTPUT_HEIGHT = int(os.getenv("S2S_OUTPUT_HEIGHT", "1920"))
FALLBACK_WIDTH = 720
FALLBACK_HEIGHT = 1280
VIDEO_CRF = int(os.getenv("S2S_CRF", "20"))
VIDEO_PRESET = os.getenv("S2S_X264_PRESET", "veryfast")
AUDIO_BITRATE = os.getenv("S2S_AUDIO_BITRATE", "160k")
MAX_RENDER_SECONDS = 90.0

# --- Networking ------------------------------------------------------------------
ALLOWED_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "youtu.be"}
ALLOWED_UPLOAD_EXT = {".mp4", ".mov", ".webm", ".mkv"}
CORS_ORIGINS = [o.strip() for o in os.getenv("S2S_CORS_ORIGINS", "*").split(",") if o.strip()]
RATE_LIMIT_PER_MIN = int(os.getenv("S2S_RATE_LIMIT_PER_MIN", "30"))

# --- Optional external AI ---------------------------------------------------------
# Keys may come from env OR from /api/keys (stored locally in SQLite). Env wins.
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")
GEMINI_MODEL = os.getenv("S2S_GEMINI_MODEL", "gemini-1.5-flash")

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


def resolution_tuple(resolution: str) -> tuple[int, int]:
    if resolution == "720x1280":
        return FALLBACK_WIDTH, FALLBACK_HEIGHT
    return OUTPUT_WIDTH, OUTPUT_HEIGHT
