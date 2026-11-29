"""Security primitives: YouTube URL whitelist, SSRF guards, upload validation,
path-traversal protection, ffmpeg filter escaping and a simple rate limiter."""
from __future__ import annotations

import ipaddress
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import config


class SecurityError(ValueError):
    """Raised for any input the app refuses to process."""


YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

# Private / loopback ranges are never fetchable through this app (SSRF guard).
_PRIVATE_NETS = [
    ipaddress.ip_network(n)
    for n in (
        "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
        "172.16.0.0/12", "192.0.0.0/24", "192.168.0.0/16", "198.18.0.0/15",
        "224.0.0.0/4", "240.0.0.0/4", "::1/128", "fc00::/7", "fe80::/10",
    )
]


# --------------------------------------------------------------------------- URL
def validate_youtube_url(url: str) -> str:
    """Return the 11-char video id, or raise SecurityError.

    Only https/http on youtube.com / www.youtube.com / youtu.be is accepted.
    No cookies, no logins, no DRM bypass - restricted videos simply fail with
    config.DOWNLOAD_BLOCKED_MSG later in the pipeline.
    """
    if not url or not isinstance(url, str):
        raise SecurityError("A YouTube URL is required.")
    url = url.strip()
    try:
        p = urlparse(url)
    except Exception as exc:  # malformed
        raise SecurityError("That does not look like a valid URL.") from exc

    if p.scheme not in ("http", "https"):
        raise SecurityError("Only http(s) YouTube URLs are supported.")
    host = (p.hostname or "").lower().lstrip(".")
    if host not in config.ALLOWED_YOUTUBE_HOSTS:
        raise SecurityError(
            "Only youtube.com, www.youtube.com and youtu.be URLs are supported."
        )

    # Block literal-IP tricks even if the hostname matched.
    try:
        ip = ipaddress.ip_address(host)
        if any(ip in net for net in _PRIVATE_NETS) or ip.is_global is False:
            raise SecurityError("That URL is not allowed.")
    except ValueError:
        pass  # normal hostname, fine

    vid: str | None = None
    if host == "youtu.be":
        vid = p.path.lstrip("/").split("/")[0]
    else:
        vid = (parse_qs(p.query).get("v") or [None])[0]
        if not vid:
            m = re.match(r"^/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})", p.path)
            if m:
                vid = m.group(1)
    if not vid or not YOUTUBE_ID_RE.match(vid):
        raise SecurityError("Could not find a valid YouTube video id in that URL.")
    return vid


# ------------------------------------------------------------------------ uploads
def sniff_video_magic(head: bytes) -> str | None:
    """Detect container type from magic bytes. Returns 'mp4'|'mov'|'webm'|'mkv'."""
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        return "mov" if brand in (b"qt  ", b"isom", b"mp42") or True else "mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        # EBML: webm vs mkv - both accepted, treated as matroska family
        return "webm"
    if head.startswith(b"RIFF") and head[8:12] == b"AVI ":
        return None  # avi not in the allowed list
    return None


def validate_upload(filename: str, size_bytes: int, head: bytes) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in config.ALLOWED_UPLOAD_EXT:
        raise SecurityError(
            "Unsupported file type. Allowed: " + ", ".join(sorted(config.ALLOWED_UPLOAD_EXT))
        )
    if size_bytes <= 0:
        raise SecurityError("Empty upload.")
    if size_bytes > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise SecurityError(
            f"Upload is larger than the configured limit of {config.MAX_UPLOAD_MB} MB."
        )
    kind = sniff_video_magic(head)
    if kind not in ("mp4", "mov", "webm", "mkv"):
        raise SecurityError("This file does not look like a supported video (mp4/mov/webm/mkv).")
    return ext


def validate_duration(duration_s: float) -> None:
    if duration_s < config.MIN_DURATION_S:
        raise SecurityError(
            f"Video is too short. Stream2Shorts targets long videos (minimum "
            f"{int(config.MIN_DURATION_S // 60)} minutes)."
        )
    if duration_s > config.MAX_DURATION_S:
        raise SecurityError(
            f"Video is longer than the configured limit of {config.MAX_DURATION_H:g} hours."
        )


# --------------------------------------------------------------------------- paths
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_SAFE_REL_RE = re.compile(r"^[A-Za-z0-9._/-]+$")


def safe_filename(name: str) -> str:
    name = Path(name).name
    name = name.replace(" ", "_")
    if not name or not _SAFE_NAME_RE.match(name):
        raise SecurityError("Unsafe filename.")
    return name


def safe_join(base: Path, rel: str) -> Path:
    """Join and verify the result stays inside base (path-traversal guard)."""
    rel = (rel or "").strip()
    if rel.startswith("/"):
        raise SecurityError("Unsafe path.")
    rel = rel.lstrip("/")
    if not rel or not _SAFE_REL_RE.match(rel) or ".." in rel.split("/"):
        raise SecurityError("Unsafe path.")
    p = (base / rel).resolve()
    if base.resolve() not in p.parents and p.parent != base.resolve():
        raise SecurityError("Path escapes the storage directory.")
    return p


# -------------------------------------------------------------------- ffmpeg text
def ff_filter_path(p: str | Path) -> str:
    """Escape a filesystem path for use inside an ffmpeg filter argument."""
    s = str(p).replace("\\", "/")
    s = s.replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")
    return s


def ff_drawtext(text: str) -> str:
    """Escape free text for drawtext (also strips control chars)."""
    text = "".join(ch for ch in text if ch.isprintable())
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
    )


# --------------------------------------------------------------------- rate limit
class RateLimiter:
    """Tiny in-memory token bucket, per key (client IP + bucket)."""

    def __init__(self, per_minute: int):
        self.per_minute = max(1, per_minute)
        self._buckets: dict[str, tuple[float, float]] = {}  # key -> (tokens, last)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        rate = self.per_minute / 60.0
        tokens, last = self._buckets.get(key, (float(self.per_minute), now))
        tokens = min(float(self.per_minute), tokens + (now - last) * rate)
        if tokens < 1.0:
            self._buckets[key] = (tokens, now)
            return False
        self._buckets[key] = (tokens - 1.0, now)
        return True
