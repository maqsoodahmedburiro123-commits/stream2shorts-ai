"""Chunked processing of very long videos.

The full video is never loaded into memory: we cut fixed-size chunks to disk
(default 15 minutes, 5/10/15/30/60 configurable), analyze them one by one and
persist each completed chunk so a cancelled or crashed job can resume from the
last completed chunk.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import List, Sequence, Tuple

from .. import config
from .media_probe import probe as _probe  # noqa: F401  (used by duration check)


def plan_chunks(duration_s: float, chunk_minutes: int = 15) -> List[Tuple[float, float]]:
    """Return [(start, end), ...] covering [0, duration]."""
    chunk_minutes = max(1, int(chunk_minutes))
    size = chunk_minutes * 60.0
    plan: List[Tuple[float, float]] = []
    t = 0.0
    while t < duration_s - 0.5:
        plan.append((t, min(t + size, duration_s)))
        t += size
    return plan


def resume_plan(duration_s: float, chunk_minutes: int, done_idx: Sequence[int]) -> List[Tuple[float, float]]:
    """Full plan minus completed chunk indices (used when resuming a job)."""
    return [p for i, p in enumerate(plan_chunks(duration_s, chunk_minutes)) if i not in set(done_idx)]


def split_chunk(source: Path, start: float, end: float, out_path: Path) -> Path:
    """Cut [start, end) into out_path.

    Tries a fast stream-copy first, then VERIFIES the produced duration. Stream
    copy seeks to keyframes, which can shift boundaries by seconds - that would
    silently desync every transcript timestamp. So whenever the copy is not
    within tolerance of the requested length, the chunk is re-encoded with an
    accurate input seek (analysis chunks only; rendering always re-seeks the
    original source).
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.5, end - start)
    base = [
        config.FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
        "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{dur:.3f}",
        "-map", "0:v:0", "-map", "0:a:0?",
    ]
    copy_cmd = base + ["-c", "copy", "-avoid_negative_ts", "make_zero", str(out_path)]
    encode_cmd = base + [
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-vf", "scale='min(1280,iw)':-2",
        "-c:a", "aac", "-b:a", "128k", str(out_path),
    ]

    def _duration_ok() -> bool:
        if not out_path.exists() or out_path.stat().st_size < 10_240:
            return False
        try:
            info = _probe(out_path)
            return abs(info.duration - dur) <= 1.2
        except Exception:
            return False

    subprocess.run(copy_cmd, capture_output=True, text=True, timeout=3600, check=False)
    if not _duration_ok():
        # accurate fallback (also handles odd containers copy cannot serve)
        subprocess.run(encode_cmd, capture_output=True, text=True, timeout=7200, check=False)
        if not _duration_ok():
            raise RuntimeError(
                f"Chunk split failed: expected ~{dur:.1f}s, got "
                f"{out_path.stat().st_size if out_path.exists() else 'no'} file"
            )
    return out_path


def extract_audio_pcm(media_path: Path, sr: int = 16000, start: float = 0.0,
                      duration: float | None = None) -> "bytes":
    """Decode audio to mono 16-bit PCM bytes (streamed, bounded memory by chunk size)."""
    cmd = [config.FFMPEG, "-hide_banner", "-loglevel", "error", "-i", str(media_path)]
    if start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    if duration:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-map", "0:a:0?", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    p = subprocess.run(cmd, capture_output=True, timeout=7200, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"Audio decode failed: {p.stderr.decode(errors='ignore')[-300:]}")
    return p.stdout


def cleanup_chunks(project_dir: Path) -> int:
    """Delete chunk intermediates (only called after explicit user confirmation)."""
    n = 0
    if project_dir.exists():
        for f in project_dir.glob("chunk_*.*"):
            f.unlink(missing_ok=True)
            n += 1
    return n
