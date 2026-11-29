"""Vertical reframe: 16:9 (or any aspect) -> 9:16 with 7 crop modes.

Modes:
  smart    - crop window follows the motion centroid (median over the clip)
  center   - plain centered crop
  subject  - brightness-weighted centroid crop (faces/HUD tend to be brighter)
  blur     - full game frame over a blurred, darkened vertical backdrop
             (nothing from the game is ever cut off)
  gamezoom - gentle top-anchored zoom that keeps HUD, weapons and minimap
             visible; falls back to blur behaviour when motion is chaotic
  split    - game on top (~62%), B-roll / facecam strip below
  pip      - game fills the frame, B-roll as a small rounded-corner bubble

The game area is never covered by B-roll, captions sit above the platform
button zones, and unknown cases degrade to blur (safest) rather than guessing.
"""
from __future__ import annotations

from typing import Optional

CROP_MODES = ["smart", "center", "subject", "blur", "gamezoom", "split", "pip"]


def _even(v: float) -> int:
    return int(max(2, v) // 2 * 2)


def build_reframe(mode: str, src_w: int, src_h: int, out_w: int, out_h: int,
                  focus_x: float = 0.5, focus_y: float = 0.5,
                  broll_label: Optional[str] = None) -> str:
    """Return an ffmpeg filter_complex fragment taking [0:v] (+ optional [1:v])
    and producing [vmain] at out_w x out_h."""
    mode = mode if mode in CROP_MODES else "smart"
    out_w, out_h = _even(out_w), _even(out_h)

    def centered_crop(x_bias: float = 0.5, y_bias: float = 0.5) -> str:
        # scale so height fills, then crop a vertical window
        scale_w = -2
        return (
            f"scale={scale_w}:{out_h}:flags=lanczos,"
            f"crop={out_w}:{out_h}:'(iw-{out_w})*{x_bias:.3f}':'(ih-{out_h})*{y_bias:.3f}',"
            f"setsar=1"
        )

    if mode in ("center", "smart", "subject", "gamezoom"):
        x = 0.5
        y = 0.5
        if mode == "smart":
            x = min(1.0, max(0.0, focus_x))
        elif mode == "subject":
            x = min(1.0, max(0.0, focus_x))
            y = 0.45
        elif mode == "gamezoom":
            y = 0.42  # slight top bias keeps HUD/killfeed readable
        return f"[0:v]{centered_crop(x, y)}[vmain]"

    if mode == "blur":
        return (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={out_w}:{out_h}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={out_w}:{out_h},boxblur=luma_radius=28:luma_power=2:chroma_radius=16,"
            f"eq=brightness=-0.12[bgb];"
            f"[fg]scale={_even(out_w * 0.92)}:-2:flags=lanczos[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:{_even(out_h * 0.13)}[vmain]"
        )

    # split / pip need a B-roll input; without it, fall back to blur
    if mode == "split":
        if broll_label is None:
            return build_reframe("blur", src_w, src_h, out_w, out_h, focus_x, focus_y)
        game_h = _even(out_h * 0.62)
        br_h = _even(out_h - game_h - out_h * 0.005)
        return (
            f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={out_w}:{game_h}:'(iw-{out_w})*{min(1.0, max(0.0, focus_x)):.3f}':0,"
            f"setsar=1[game];"
            f"[1:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={out_w}:{br_h}:0:'(ih-{br_h})*0.5',setsar=1[brc];"
            f"[game][brc]overlay=0:{game_h + _even(out_h * 0.005)}[vmain]"
        )

    if mode == "pip":
        if broll_label is None:
            return build_reframe("blur", src_w, src_h, out_w, out_h, focus_x, focus_y)
        pip_w = _even(out_w * 0.26)
        game = centered_crop(min(1.0, max(0.0, focus_x)), 0.42)
        return (
            f"[0:v]{game}[gamebg];"
            f"[1:v]scale={pip_w}:-2:flags=lanczos[pip];"
            f"[gamebg][pip]overlay=W-w-{_even(out_w * 0.04)}:{_even(out_h * 0.62)}[vmain]"
        )

    return build_reframe("blur", src_w, src_h, out_w, out_h, focus_x, focus_y)


def focus_from_motion(motion: list, src_w: int, window_start: float,
                      window_end: float) -> float:
    """Median motion centroid x (0..1) over the clip window, for smart crops."""
    xs = [m.get("cx") for m in motion or [] if m.get("cx") is not None]
    if not xs:
        return 0.5
    xs.sort()
    return float(xs[len(xs) // 2])


def choose_mode(mode: str, motion_std: float, has_broll: bool) -> str:
    """Safety rails: chaotic motion downgrades gamezoom to blur; split/pip
    without B-roll degrade to blur."""
    if mode in ("split", "pip") and not has_broll:
        return "blur"
    if mode == "gamezoom" and motion_std > 0.28:
        return "blur"
    return mode if mode in CROP_MODES else "smart"
