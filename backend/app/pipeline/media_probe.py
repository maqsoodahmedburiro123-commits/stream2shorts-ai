"""ffprobe media inspection + disk space pre-check.

Long videos (10 min - 30 h) are never loaded fully into memory; we only read
metadata here and let ffmpeg stream the rest.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path

from .. import config


class ProbeError(RuntimeError):
    pass


@dataclass
class MediaInfo:
    path: str
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
    video_codec: str
    audio_codec: str
    bitrate_bps: int
    size_bytes: int

    def as_dict(self) -> dict:
        return asdict(self)


def probe(path: str | Path) -> MediaInfo:
    path = Path(path)
    if not path.exists():
        raise ProbeError(f"File not found: {path}")
    cmd = [
        config.FFPROBE, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    except FileNotFoundError as exc:
        raise ProbeError("ffprobe not found. Install FFmpeg and make sure it is on PATH.") from exc
    if out.returncode != 0:
        raise ProbeError(f"ffprobe failed: {out.stderr.strip()[:300]}")
    data = json.loads(out.stdout or "{}")

    fmt = data.get("format", {})
    duration = float(fmt.get("duration") or 0.0)
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        raise ProbeError("No video stream found in this file.")

    fps_raw = v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1"
    try:
        num, den = fps_raw.split("/")
        fps = float(num) / float(den) if float(den) else 30.0
    except Exception:
        fps = 30.0
    if not (1.0 <= fps <= 240.0):
        fps = 30.0

    return MediaInfo(
        path=str(path),
        duration=duration,
        width=int(v.get("width") or 0),
        height=int(v.get("height") or 0),
        fps=round(fps, 3),
        has_audio=a is not None,
        video_codec=v.get("codec_name") or "unknown",
        audio_codec=(a.get("codec_name") if a else "") or "",
        bitrate_bps=int(fmt.get("bit_rate") or v.get("bit_rate") or 0),
        size_bytes=int(fmt.get("size") or path.stat().st_size),
    )


def disk_precheck(duration_s: float, bitrate_bps: int) -> dict:
    """Estimate space needed for source copy + chunks + exports and compare with free disk.

    Returns {ok, needed_gb, free_gb, message}.
    """
    needed = 0.0
    if bitrate_bps > 0:
        needed += duration_s * bitrate_bps / 8 / 1024**3        # chunked copies of the source
        needed += duration_s * min(bitrate_bps, 4_000_000) / 8 / 1024**3  # re-encoded exports est.
    else:
        needed += duration_s * 6_000_000 / 8 / 1024**3
    needed += 0.5  # whisper models + temp
    usage = shutil.disk_usage(config.DATA_DIR)
    free = usage.free / 1024**3
    ok = free - needed >= config.DISK_HEADROOM_GB
    msg = (
        f"Needs about {needed:.1f} GB, {free:.1f} GB free"
        + ("" if ok else f" - below the {config.DISK_HEADROOM_GB:g} GB head-room. Free up disk space.")
    )
    return {"ok": ok, "needed_gb": round(needed, 2), "free_gb": round(free, 2), "message": msg}
