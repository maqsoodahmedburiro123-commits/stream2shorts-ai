"""Thumbnail generation: real game frame + bold text overlay (PIL), saved as JPG."""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .. import config

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for p in _FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def grab_frame(source: Path, t: float, width: int, height: int, out_path: Path) -> Path:
    """Precise seek + vertical center crop of a single frame."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        config.FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
        "-ss", f"{max(0.0, t):.3f}", "-i", str(source), "-frames:v", "1",
        "-vf", (
            f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={width}:{height}"
        ),
        str(out_path),
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    if p.returncode != 0 or not out_path.exists():
        raise RuntimeError(f"frame grab failed: {p.stderr[-200:]}")
    return out_path


def generate(source: Path, t: float, out_jpg: Path, title_text: str,
             badge: str, width: int = 1080, height: int = 1920) -> Path:
    """Vertical thumbnail: frame + dark gradient + big bold words + yellow bar + badge."""
    frame = grab_frame(source, t, width, height, out_jpg.with_suffix(".frame.jpg"))
    img = Image.open(frame).convert("RGB")

    # bottom gradient for text legibility
    grad = Image.new("L", (1, height), 0)
    for y in range(height):
        grad.putpixel((0, y), int(max(0.0, (y / height - 0.45)) / 0.55 * 190))
    shadow = Image.new("RGB", (width, height), (8, 6, 18))
    img = Image.composite(shadow, img, grad.resize((width, height)))

    draw = ImageDraw.Draw(img)

    # yellow accent bar
    bar_y = int(height * 0.68)
    draw.rectangle([int(width * 0.08), bar_y, int(width * 0.08) + 150, bar_y + 16],
                   fill=(255, 214, 10))

    # big text, wrapped to 3 lines max
    words = (title_text or "MOMENT").split()
    lines: list[str] = []
    cur: list[str] = []
    fs = int(width * 0.115)
    font = _font(fs)
    for w in words:
        test = " ".join(cur + [w])
        if draw.textlength(test, font=font) > width * 0.84 and cur:
            lines.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    lines = lines[:3]
    y = bar_y + 44
    for line in lines:
        tw = draw.textlength(line, font=font)
        x = (width - tw) / 2
        draw.text((x + 6, y + 6), line, font=font, fill=(0, 0, 0))
        draw.text((x, y), line, font=font, fill=(255, 255, 255))
        y += int(fs * 1.16)

    # source timestamp badge
    bfont = _font(int(width * 0.038))
    bw = draw.textlength(badge, font=bfont)
    pad = 24
    bx, by = int(width * 0.06), int(height * 0.06)
    draw.rounded_rectangle(
        [bx, by, bx + bw + pad * 2, by + int(width * 0.038) + pad + 8],
        radius=18, fill=(124, 58, 237),
    )
    draw.text((bx + pad, by + 10), badge, font=bfont, fill=(255, 255, 255))

    img.save(out_jpg, "JPEG", quality=88)
    out_jpg.with_suffix(".frame.jpg").unlink(missing_ok=True)
    return out_jpg
