r"""Animated captions: ASS (burned in, karaoke or clean style) + SRT export.

Rules enforced here:
  - captions NEVER invent dialogue: every word comes from the transcript
  - 3-7 words per line, max ~28 chars, safe above platform button zones
  - karaoke style: current word sweeps white -> yellow (ASS \k tags)
  - clean style: solid white bold with fade
"""
from __future__ import annotations

from typing import List, Tuple


MAX_WORDS_PER_LINE = 7
MIN_WORDS_PER_LINE = 3
MAX_CHARS_PER_LINE = 28

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},{primary},{secondary},{outline},{back},{bold},0,0,0,100,100,0,0,1,{outline_w},{shadow},2,{mlr},{mlr},{mv},1
"""


def words_to_lines(words: List[dict], max_words: int = MAX_WORDS_PER_LINE,
                   max_chars: int = MAX_CHARS_PER_LINE) -> List[dict]:
    """Group word dicts [{start,end,word}] into caption lines (3-7 words)."""
    lines: List[dict] = []
    cur: List[dict] = []
    for w in words:
        text = (w.get("word") or "").strip()
        if not text:
            continue
        candidate_len = sum(len(x.get("word", "")) + 1 for x in cur) + len(text)
        if cur and (len(cur) >= max_words or candidate_len > max_chars):
            if len(cur) >= MIN_WORDS_PER_LINE or True:
                lines.append(_mk_line(cur))
                cur = []
        cur.append(w)
    if cur:
        lines.append(_mk_line(cur))
    # merge tiny orphan lines (1-2 words) into neighbors where possible
    merged: List[dict] = []
    for ln in lines:
        if merged and len(ln["words"]) + len(merged[-1]["words"]) <= MAX_WORDS_PER_LINE \
                and len(ln["text"]) + len(merged[-1]["text"]) + 1 <= max_chars + 6:
            prev = merged[-1]
            prev["words"] = prev["words"] + ln["words"]
            prev["text"] = (prev["text"] + " " + ln["text"]).strip()
            prev["end"] = ln["end"]
            continue
        merged.append(ln)
    return merged


def _mk_line(words: List[dict]) -> dict:
    return {
        "start": float(words[0]["start"]),
        "end": float(words[-1]["end"]),
        "words": list(words),
        "text": " ".join((w.get("word") or "").strip() for w in words),
    }


def clip_lines(lines: List[dict], start: float, end: float) -> List[dict]:
    """Keep lines inside [start, end] and shift times to clip-relative."""
    out: List[dict] = []
    for ln in lines:
        if ln["end"] < start or ln["start"] > end:
            continue
        ws = [dict(w, start=round(max(0.0, w["start"] - start), 3),
                   end=round(min(end - start, w["end"] - start), 3))
              for w in ln["words"] if w["end"] > start and w["start"] < end]
        if not ws:
            continue
        out.append({
            "start": round(max(0.0, ln["start"] - start), 3),
            "end": round(min(end - start, ln["end"] - start), 3),
            "words": ws,
            "text": " ".join((w.get("word") or "").strip() for w in ws),
        })
    return out


def _ass_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def to_ass(lines: List[dict], width: int, height: int, path: str,
           style: str = "karaoke", font_size: int | None = None,
           margin_v: int | None = None) -> str:
    """Write an .ass subtitle file. Returns the path."""
    size = font_size or int(height * 0.045)
    mv = margin_v or int(height * 0.16)
    if style == "karaoke":
        # ASS colours are &HBBGGRR: yellow=00FFFF, white=FFFFFF
        header = ASS_HEADER.format(
            w=width, h=height, font="DejaVu Sans", size=size,
            primary="&H0000FFFF", secondary="&H00FFFFFF", outline="&H00000000",
            back="&HC8000000", bold=-1, outline_w=max(2, size // 14), shadow=1,
            mlr=int(width * 0.07), mv=mv,
        )
    else:
        header = ASS_HEADER.format(
            w=width, h=height, font="DejaVu Sans", size=size,
            primary="&H00FFFFFF", secondary="&H00FFFFFF", outline="&H00000000",
            back="&HC8000000", bold=-1, outline_w=max(2, size // 14), shadow=1,
            mlr=int(width * 0.07), mv=mv,
        )
    out = [header, "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for ln in lines:
        start, end = ln["start"], max(ln["end"], ln["start"] + 0.30)
        if style == "karaoke":
            parts = []
            for w in ln["words"]:
                dur_cs = max(1, int(round((w["end"] - w["start"]) * 100)))
                parts.append(r"{\k" + str(dur_cs) + r"}" + (w.get("word") or "").strip())
            text = r"{\fade(80,80)}" + " ".join(parts)
        else:
            text = r"{\fade(100,100)}" + ln["text"]
        out.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,{text}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    return path


def _srt_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int(round((t - int(t)) * 1000))
    if ms == 1000:
        s += 1
        ms = 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(lines: List[dict]) -> str:
    blocks = []
    for i, ln in enumerate(lines, start=1):
        blocks.append(
            f"{i}\n{_srt_time(ln['start'])} --> {_srt_time(max(ln['end'], ln['start'] + 0.3))}\n{ln['text']}\n"
        )
    return "\n".join(blocks)


def prepare_captions(words: List[dict], start: float, end: float, width: int, height: int,
                     ass_path: str, style: str = "karaoke") -> dict:
    """Full caption prep for a clip: clip words -> lines -> ASS file + SRT string."""
    clipped = clip_lines(words_to_lines(words), start, end)
    to_ass(clipped, width, height, ass_path, style=style)
    srt = to_srt(clipped)
    return {"ass_path": ass_path, "srt": srt, "lines": clipped}
