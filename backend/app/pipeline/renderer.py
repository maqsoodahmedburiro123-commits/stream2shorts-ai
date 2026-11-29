"""FFmpeg renderer: assembles one vertical clip end-to-end.

Pipeline per clip: precise seek -> reframe (7 modes) -> burned-in ASS captions
-> B-roll overlay + credit -> audio chain (normalize/duck/SFX) -> H.264/AAC MP4
with faststart, matching the source frame rate (capped at 60).

Running processes are tracked per project so a job cancel also kills the
current ffmpeg encode.
"""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from typing import Optional

from .. import config
from . import audio_mixer
from .media_probe import MediaInfo
from .vertical_reframe import build_reframe, choose_mode

_running: dict[str, set[subprocess.Popen]] = {}
_lock = threading.Lock()


def _track(pid: str, proc: subprocess.Popen) -> None:
    with _lock:
        _running.setdefault(pid, set()).add(proc)


def _untrack(pid: str, proc: subprocess.Popen) -> None:
    with _lock:
        _running.get(pid, set()).discard(proc)


def kill_running(pid: str) -> int:
    """Kill all ffmpeg processes for a project (used by /cancel)."""
    killed = 0
    with _lock:
        procs = list(_running.get(pid, set()))
    for p in procs:
        try:
            p.kill()
            killed += 1
        except Exception:
            pass
    return killed


class RenderError(RuntimeError):
    pass


def render_clip(project: dict, candidate: dict, source: Path, media: MediaInfo,
                out_path: Path, options: dict,
                broll_ctx: Optional[dict] = None,
                ass_path: Optional[str] = None,
                progress_cb=None) -> Path:
    """Render one vertical clip. `options` keys:
    crop_mode, caption_style, resolution, sfx, music, denoise, normalize_audio
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    w, h = (int(x) for x in (options.get("resolution") or "1080x1920").split("x"))
    if media.height and media.height < 720:
        w, h = config.FALLBACK_WIDTH, config.FALLBACK_HEIGHT
    dur = min(float(candidate["end"]) - float(candidate["start"]), config.MAX_RENDER_SECONDS)
    fps = min(media.fps or 30.0, 60.0)

    mode = choose_mode(
        options.get("crop_mode") or "smart",
        0.0,
        broll_ctx is not None,
    )
    has_broll = broll_ctx is not None
    reframe = build_reframe(mode, media.width, media.height, w, h,
                            focus_x=float(options.get("focus_x") or 0.5),
                            broll_label=(broll_ctx or {}).get("credit"))

    inputs: list[str] = ["-ss", f"{candidate['start']:.3f}", "-i", str(source)]
    if has_broll:
        inputs += ["-i", str(broll_ctx["path"])]
    music_path = audio_mixer.first_music_file() if options.get("music") else None
    if music_path:
        inputs += ["-stream_loop", "-1", "-i", str(music_path)]
    sfx_path: Optional[Path] = None
    if options.get("sfx"):
        sfx_path = config.TMP_DIR / "whoosh.m4a"
        try:
            if not sfx_path.exists():
                audio_mixer.generate_whoosh(sfx_path)
            inputs += ["-i", str(sfx_path)]
        except Exception:
            sfx_path = None

    # audio chain (indices shift because inputs were added in order)
    audio_opts = {
        "normalize": options.get("normalize_audio", True),
        "denoise": options.get("denoise", False),
        "music_path": str(music_path) if music_path else None,
        "sfx_path": str(sfx_path) if sfx_path else None,
    }
    music_idx = 1 if has_broll else None
    sfx_idx = (2 if music_idx is not None else 1) if sfx_path else None
    if music_idx is not None:
        audio_opts["music_index"] = music_idx
    if sfx_idx is not None:
        audio_opts["sfx_index"] = sfx_idx
    if media.has_audio:
        audio_frag, _ = audio_chain_with_indices(audio_opts)
        segments = [reframe, audio_frag]
    else:
        segments = [reframe]

    # captions burned in last (above everything, below platform buttons)
    if ass_path:
        from .security import ff_filter_path
        segments.append(
            f"[vmain]ass='{ff_filter_path(ass_path)}':fontsdir="
            f"'{ff_filter_path(str(_fonts_dir()))}'[vout]"
        )
    else:
        segments.append("[vmain]null[vout]")

    # B-roll credit label (transparency: viewers must see where clips came from)
    if has_broll and broll_ctx.get("credit"):
        from .security import ff_drawtext
        segments.append(
            f"[vout]drawtext=text='{ff_drawtext(broll_ctx['credit'])}':"
            f"fontcolor=white@0.85:fontsize={int(h * 0.018)}:box=1:boxcolor=black@0.45:"
            f"boxborderw=10:x=(w-text_w)/2:y={int(h * 0.055)}[vfinal]"
        )
    else:
        segments.append("[vout]null[vfinal]")

    if not media.has_audio:
        segments.append("anullsrc=rate=44100:channel_layout=stereo[asilent]")
        map_audio = ["-map", "[asilent]"]
    else:
        map_audio = ["-map", "[aout]"]

    filter_complex = ";".join(segments)
    cmd = [
        config.FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
        *inputs,
        "-t", f"{dur:.3f}",
        "-filter_complex", filter_complex,
        "-map", "[vfinal]", *map_audio,
        "-c:v", "libx264", "-preset", config.VIDEO_PRESET, "-crf", str(config.VIDEO_CRF),
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-r", f"{fps:.2f}",
        "-c:a", "aac", "-b:a", config.AUDIO_BITRATE, "-ar", "44100",
        "-movflags", "+faststart",
        "-max_muxing_queue_size", "1024",
        str(out_path),
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    _track(str(project.get("id")), proc)
    try:
        _, err = proc.communicate(timeout=7200)
    finally:
        _untrack(str(project.get("id")), proc)
    if proc.returncode != 0 or not out_path.exists():
        tail = (err or b"").decode(errors="ignore").strip()[-500:]
        raise RenderError(f"ffmpeg render failed: {tail}")
    return out_path


def audio_chain_with_indices(opts: dict) -> tuple[str, list[str]]:
    """Like audio_mixer.build_audio_chain but with explicit input indices for
    the renderer's input order: 0=source, optional broll/music/sfx after it."""
    parts: list[str] = []
    chain = []
    if opts.get("denoise"):
        chain.append("afftdn=nf=-25")
    if opts.get("normalize", True):
        chain.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    chain_str = ",".join(chain) if chain else "anull"

    music_idx = opts.get("music_index")
    sfx_idx = opts.get("sfx_index")
    if music_idx is None and sfx_idx is None:
        parts.append(f"[0:a]{chain_str}[aout]")
        return ";".join(parts), []

    main = "voice0"
    parts.append(f"[0:a]{chain_str}[voice0]")
    if music_idx is not None:
        parts.append(
            f"[{music_idx}:a]volume=0.12[bgm];"
            f"[voice0][bgm]sidechaincompress=threshold=0.03:ratio=6:attack=60:release=500[ducked]"
        )
        main = "ducked"
    if sfx_idx is not None:
        parts.append(
            f"[{sfx_idx}:a]volume=0.45,apad=whole_dur=1[sfxp];"
            f"[{main}][sfxp]amix=inputs=2:duration=first:dropout_transition=0[aout]"
        )
    else:
        parts.append(f"[{main}]anull[aout]")
    return ";".join(parts), []


def _fonts_dir() -> Path:
    """libass font dir (DejaVu in Debian images, others scanned as fallback)."""
    for p in (
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts"),
        Path("C:/Windows/Fonts"),
        Path("/System/Library/Fonts"),
    ):
        if p.exists():
            return p
    return config.DATA_DIR
