"""Audio finishing: loudness normalization, optional denoise, optional
user-provided music with side-chain ducking, and synthesized whoosh/impact SFX.

The original voice/game audio stays clear and dominant: music is mixed at low
volume and auto-ducked under speech.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .. import config


def build_audio_chain(opts: dict) -> tuple[str, list[str]]:
    """Return (filter_complex_fragment, extra_labels).

    opts: normalize, denoise, music_path, sfx_path
    Produces [aout] from [0:a]. Music input is index 1 when present, SFX index 2.
    """
    parts: list[str] = []
    chain = []
    if opts.get("denoise"):
        chain.append("afftdn=nf=-25")
    if opts.get("normalize", True):
        chain.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    chain_str = ",".join(chain) if chain else "anull"
    if not opts.get("music_path") and not opts.get("sfx_path"):
        parts.append(f"[0:a]{chain_str}[aout]")
        return ";".join(parts), []

    labels = []
    if opts.get("music_path"):
        labels.append("1:a")
        parts.append(
            f"[1:a]volume=0.12[bgm];"
            f"[0:a]{chain_str}[voice];"
            f"[voice][bgm]sidechaincompress=threshold=0.03:ratio=6:attack=60:release=500[ducked]"
        )
        main_label = "ducked"
    else:
        parts.append(f"[0:a]{chain_str}[voice0]")
        main_label = "voice0"

    if opts.get("sfx_path"):
        labels.append("2:a")
        parts.append(
            f"[2:a]volume=0.45,adelay=0|0,apad=whole_dur=1[sfxp];"
            f"[{main_label}][sfxp]amix=inputs=2:duration=first:dropout_transition=0[aout]"
        )
    else:
        parts.append(f"[{main_label}]anull[aout]")

    return ";".join(parts), labels


def generate_whoosh(out_path: Path) -> Path:
    """Synthesize a short whoosh/impact with ffmpeg (no binary assets shipped)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        config.FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.7:duration=1.2:seed=42",
        "-f", "lavfi", "-i", "sine=frequency=60:duration=0.35",
        "-filter_complex",
        "[0:a]lowpass=f=900,afade=t=in:d=0.15,afade=t=out:st=0.5:d=0.7,volume=1.4[w];"
        "[1:a]volume=0.9,afade=t=out:st=0.15:d=0.2[i];"
        "[w][i]amix=inputs=2:duration=longest,alimiter=limit=0.9[a]",
        "-map", "[a]", "-ar", "44100", "-ac", "2",
        "-c:a", "aac", "-b:a", "128k", str(out_path),
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"whoosh synth failed: {p.stderr[-200:]}")
    return out_path


def first_music_file() -> Path | None:
    """User drops royalty-free tracks into data/music/*.mp3|wav|m4a."""
    if not config.MUSIC_DIR.exists():
        return None
    for ext in ("*.mp3", "*.wav", "*.m4a", "*.ogg", "*.flac"):
        files = sorted(config.MUSIC_DIR.glob(ext))
        if files:
            return files[0]
    return None
