"""Optional B-roll system. 100% graceful: if there is no key, no network, no
result, or the user never uploaded anything, every function returns None and
the renderer simply continues without B-roll. Source clips are always
preferred; third-party clips are clearly labelled.
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Optional

import requests

from .. import config
from .media_probe import probe

log = logging.getLogger("stream2shorts.broll")

PEXELS_SEARCH = "https://api.pexels.com/videos/search"


def _query_from_events(events: list[str], game: str | None) -> str:
    """Only generic, license-safe search terms."""
    mapping = {
        "chase": "night city traffic", "crash": "car driving fast",
        "explosion": "smoke abstract", "fight": "neon lights motion",
        "win": "confetti celebration", "fail": "rain window",
        "funny": "colorful abstract motion", "escape": "dark tunnel",
        "stunt": "skateboard slow motion",
    }
    for e in events or []:
        if e in mapping:
            return mapping[e]
    return "neon abstract motion"


def fetch_pexels(query: str, api_key: str, timeout_s: int = 15) -> Optional[list]:
    if not api_key:
        return None
    try:
        r = requests.get(
            PEXELS_SEARCH,
            params={"query": query, "orientation": "portrait", "per_page": 8},
            headers={"Authorization": api_key},
            timeout=timeout_s,
        )
        r.raise_for_status()
        videos = r.json().get("videos") or []
        out = []
        for v in videos:
            for f in v.get("video_files") or []:
                if (f.get("width") or 0) >= 720 and (f.get("height") or 0) >= (f.get("width") or 1):
                    out.append({
                        "url": f.get("link"),
                        "duration": v.get("duration"),
                        "user": (v.get("user") or {}).get("name", "Pexels"),
                    })
                    break
        return out or None
    except Exception as exc:
        log.warning("Pexels fetch failed (continuing without B-roll): %s", exc)
        return None


def download_clip(url: str, out_path: Path, max_mb: int | None = None) -> Optional[Path]:
    max_mb = max_mb or config.MAX_BROLL_MB
    try:
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with open(out_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 16):
                    written += len(chunk)
                    if written > max_mb * 1024 * 1024:
                        f.close()
                        out_path.unlink(missing_ok=True)
                        return None
                    f.write(chunk)
        info = probe(out_path)
        if info.duration > 30:
            out_path.unlink(missing_ok=True)
            return None
        return out_path
    except Exception as exc:
        log.warning("B-roll download failed (continuing without): %s", exc)
        out_path.unlink(missing_ok=True)
        return None


def cut_source_broll(source: Path, start: float, end: float, out_path: Path) -> Optional[Path]:
    """'source' B-roll = a replay of the last 2 seconds of the chosen moment,
    slowed down - built from the user's own video, so it is always safe."""
    s = max(0.0, end - 2.0)
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            config.FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
            "-ss", f"{s:.3f}", "-i", str(source), "-t", "2.0",
            "-vf", "setpts=2.0*PTS", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p", str(out_path),
        ]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
        if p.returncode == 0 and out_path.exists():
            return out_path
    except Exception as exc:
        log.warning("source b-roll failed: %s", exc)
    out_path.unlink(missing_ok=True)
    return None


def prepare_broll(candidate: dict, project: dict, project_dir: Path,
                  pexels_key: str | None) -> Optional[dict]:
    """Returns {path, label, credit} or None. Never raises."""
    mode = (project.get("settings") or {}).get("broll_mode", "none")
    if mode in ("none", "pip", "split"):
        if mode in ("pip", "split"):
            mode = "upload"  # pip/split need SOME second input; try uploads, else None
        else:
            return None
    src = Path(project.get("source_path") or "")
    work = project_dir / "broll"
    work.mkdir(parents=True, exist_ok=True)

    if mode == "upload":
        existing = sorted(work.glob("uploaded_*"))
        if existing:
            try:
                info = probe(existing[0])
                if info.duration >= 2:
                    return {"path": str(existing[0]), "label": "broll",
                            "credit": "User B-roll"}
            except Exception:
                pass
        return None

    if mode == "source" and src.exists():
        out = cut_source_broll(src, candidate["start"], candidate["end"],
                               work / f"replay_{candidate['id']}.mp4")
        if out:
            return {"path": str(out), "label": "broll",
                    "credit": "Replay from source video"}

    if mode == "pexels":
        clips = fetch_pexels(
            _query_from_events(candidate.get("events") or [], project.get("game")),
            pexels_key or config.PEXELS_API_KEY,
        )
        for clip in clips or []:
            out = download_clip(clip["url"], work / f"pexels_{candidate['id']}.mp4")
            if out:
                return {"path": str(out), "label": "broll",
                        "credit": f"B-roll: Pexels / {clip.get('user', 'Pexels')}"}
    return None
