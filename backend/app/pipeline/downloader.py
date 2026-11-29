"""YouTube downloader via yt-dlp with a strict allow-list.

- Only youtube.com / www.youtube.com / youtu.be, validated in security.py
- No cookies, no logins, no DRM/CAPTCHA/premium bypass of any kind
- Any blocked, private, age-restricted or DRM-protected video surfaces the
  exact spec-required message to the user, and nothing else is attempted.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional, Tuple

from .. import config

log = logging.getLogger("stream2shorts.downloader")

# Error fragments that mean "YouTube refused / restricted" -> spec message.
_BLOCKED_FRAGMENTS = (
    "sign in", "sign-in", "login", "log in", "age", "confirm your age",
    "private video", "members-only", "premium", " DRM", "drm", "bot",
    "captcha", "unavailable", "removed", "terms of service", "blocked",
    "not a bot", "cookies",
)


def is_blocked_error(stderr: str) -> bool:
    s = (stderr or "").lower()
    return any(frag in s for frag in _BLOCKED_FRAGMENTS)


def download_youtube(url: str, out_dir: Path, max_height: int = 1080,
                     progress_cb=None) -> Tuple[Path, str]:
    """Download a public YouTube video. Returns (path, title).

    Raises RuntimeError(DOWNLOAD_BLOCKED_MSG) whenever YouTube does not allow
    the download (per spec, the fallback is: upload an authorized video file).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    import yt_dlp  # local import: keep startup light

    def hook(d):
        if progress_cb:
            try:
                if d.get("status") == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                    done = d.get("downloaded_bytes") or 0
                    pct = (done / total) if total else None
                    progress_cb("downloading", pct, f"Downloading {done/1e6:.0f} MB")
                elif d.get("status") == "finished":
                    progress_cb("downloading", 1.0, "Download finished")
            except Exception:
                pass

    opts = {
        "outtmpl": str(out_dir / "%(id)s.%(ext)s"),
        "format": f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/best[height<={max_height}]/best",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": [hook],
        "retries": 3,
        "socket_timeout": 30,
        # SECURITY: never touch cookies, logins, or any bypass mechanism.
        "cookiefile": None,
        "no_check_certificate": False,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            path = Path(ydl.prepare_filename(info))
            if not path.exists():
                alt = out_dir / f"{info.get('id')}.mp4"
                path = alt if alt.exists() else path
            return path, info.get("title") or "youtube-video"
    except Exception as exc:
        stderr = str(exc)
        log.warning("Download failed: %s", stderr[:300])
        if is_blocked_error(stderr):
            # Spec: YouTube refusal -> exact fixed message, upload instead.
            raise RuntimeError(config.DOWNLOAD_BLOCKED_MSG) from exc
        raise RuntimeError(
            "The video could not be downloaded (network or yt-dlp issue). "
            "Try updating yt-dlp (pip install -U yt-dlp) or upload the video file instead. "
            f"Detail: {stderr[:180]}"
        ) from exc


def probe_title(url: str) -> Optional[str]:
    try:
        import yt_dlp
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True,
                               "extract_flat": True}) as ydl:
            info = ydl.extract_info(url, download=False)
            return info.get("title")
    except Exception:
        return None
