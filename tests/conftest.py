"""Test configuration. Environment must be prepared BEFORE any app import so
config picks up the test data dir and small limits."""
import os
import shutil
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="s2s_test_"))

os.environ["S2S_DATA_DIR"] = str(_TMP)
os.environ["S2S_MIN_DURATION_S"] = "10"      # synthetic videos are short
os.environ["S2S_MAX_UPLOAD_MB"] = "64"
os.environ["S2S_MAX_DURATION_H"] = "1"
os.environ["S2S_DISK_HEADROOM_GB"] = "0.1"
os.environ["S2S_CHUNK_MINUTES"] = "1"

import pytest  # noqa: E402

from app import config  # noqa: E402
from app.job_store import JobStore  # noqa: E402

config.ensure_dirs()


@pytest.fixture()
def store() -> JobStore:
    """A JobStore bound to the SAME database file the FastAPI app uses, so API
    tests can poll worker progress through it. Never deletes the file (the app
    singleton and workers share it)."""
    yield JobStore()


@pytest.fixture(scope="session")
def synth_video() -> Path:
    """A 40-second synthetic 'stream': color video + audio with two loud bursts,
    so audio analysis has something real to find. Requires ffmpeg (CI has it)."""
    import subprocess

    out = _TMP / "synth_stream.mp4"
    if out.exists():
        return out
    # two bursts at t=10s and t=25s (loud volume), quiet speech-ish sine elsewhere
    audio = (
        "sine=frequency=220:duration=40:beep_factor=4,"
        "volume='if(lt(mod(t,15),10),0.05,0.6)':eval=frame"
    )
    cmd = [
        config.FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=40",
        "-f", "lavfi", "-i", audio,
        "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
        str(out),
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
    if p.returncode != 0:
        pytest.skip(f"ffmpeg synthetic video failed: {p.stderr[-200:]}")
    return out


def _mk_project(store, title="Test run", **settings_overrides):
    settings = {
        "chunk_minutes": 1,
        "preferred_clip_count": 4,
        "min_clip_seconds": 12,
        "max_clip_seconds": 30,
        "pacing": "fast",
        "language": "auto",
        "caption_language": "en",
        "caption_style": "karaoke",
        "resolution": "1080x1920",
        "crop_mode": "smart",
        "broll_mode": "none",
        "sfx": True,
        "music": False,
        "denoise": False,
        "normalize_audio": True,
    }
    settings.update(settings_overrides)
    p = store.create_project(title, "upload", settings)
    return p


@pytest.fixture()
def project(store):
    return _mk_project(store)


def cleanup_tmp():
    shutil.rmtree(_TMP, ignore_errors=True)


import atexit  # noqa: E402

atexit.register(cleanup_tmp)
