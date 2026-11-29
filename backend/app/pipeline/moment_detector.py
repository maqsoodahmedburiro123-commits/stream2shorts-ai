"""Multi-signal moment detection for game streams and long videos.

Three signal families are merged into one per-second excitement timeline:
  1. Transcript  - reaction words, laughter, shouting, event keywords with
                   word-level timestamps from Faster-Whisper
  2. Audio       - loudness spikes, silence-then-burst, sustained crowd hype,
                   dead-air zones to avoid
  3. Visual      - scene cuts, motion intensity, static stretches (menus,
                   loading screens, long driving with nothing happening)

Windows are cut with a 2-8 s lead-in before the peak and end after the
reaction/payoff settles, snapped to sentence or scene boundaries so clips never
start mid-sentence or end mid-action. Loading screens, menus and cold air are
excluded. Quality over quantity: no padding, ever.
"""
from __future__ import annotations

import math
import re
from typing import Dict, List, Optional

import numpy as np

EXCITEMENT_WORDS = {
    "whoa", "woah", "wow", "what", "wait", "look", "no", "way", "omg", "oh",
    "god", "holy", "insane", "crazy", "bro", "dude", "yooo", "yo", "wtf",
    "damn", "jesus", "christ", "kidding", "noooo", "finally", "go", "goes",
    "lesss", "goood", "sheesh", "stop", "seriously", "unbelievable", "ridiculous",
}
LAUGHTER_WORDS = {"haha", "hahaha", "hahahaha", "lol", "lmao", "lmfao", "hilarious", "laughing"}
CURIOSITY_WORDS = {"wait", "look", "watch", "see", "what", "how", "why", "check"}

EVENT_LEXICON: Dict[str, List[str]] = {
    "chase": ["chase", "chasing", "chased", "cop", "cops", "police", "wanted", "getaway",
              "fleeing", "pursuit", "sirens", "escape", "escaped", "escaping", "running"],
    "crash": ["crash", "crashed", "crashing", "flip", "flipped", "flipping", "rolled",
              "wreck", "wrecked", "totaled", "smashed", "collided"],
    "explosion": ["explosion", "explode", "exploded", "blew", "bomb", "rocket", "grenade",
                  "blast", "boom"],
    "fight": ["fight", "fighting", "fought", "punch", "punched", "shot", "shooting", "gun",
              "guns", "kill", "killed", "downed", "clutch", "1v1", "battle", "attacked",
              "attack"],
    "win": ["win", "won", "winning", "victory", "winner", "clutch", "ace", "beat", "champion",
            "first", "place", "record", "perfect"],
    "fail": ["fail", "failed", "failing", "fell", "falling", "died", "death", "dying", "down",
             "missed", "missing", "oops", "rip", "lost", "losing"],
    "funny": ["funny", "hilarious", "npc", "npcs", "trolling", "trolled", "meme", "glitch",
              "glitches", "bug", "bugged", "weird", "random", "goofy", "silly"],
    "escape": ["escape", "escaped", "hiding", "hidden", "sneak", "sneaking", "sneaky", "stealth",
               "got", "away"],
    "stunt": ["jump", "jumped", "jumping", "stunt", "stunts", "ramp", "trick", "drift",
              "drifted", "drifting", "backflip", "frontflip", "grind"],
}
EVENT_WORD_TO_EVENT = {w: ev for ev, ws in EVENT_LEXICON.items() for w in ws}

_ALL_LEX = EXCITEMENT_WORDS | LAUGHTER_WORDS | CURIOSITY_WORDS | set(EVENT_WORD_TO_EVENT)

_SHOUT_RE = re.compile(r"\b[A-Z]{3,}\b")

PACING_RANGES = {
    "fast": (20, 35),
    "normal": (30, 45),
    "story": (40, 60),
}

_LEAD_MIN, _LEAD_MAX = 2.0, 8.0
_TAIL_MAX = 15.0


def _bump(timeline: np.ndarray, t_abs: float, weight: float, sigma_s: float = 2.0) -> None:
    """Add a gaussian bump centered at absolute time t (seconds)."""
    n = len(timeline)
    c = int(t_abs)
    r = int(sigma_s * 3)
    lo, hi = max(0, c - r), min(n, c + r + 1)
    if hi <= lo:
        return
    xs = np.arange(lo, hi, dtype=np.float32)
    timeline[lo:hi] += weight * np.exp(-((xs - t_abs) ** 2) / (2 * sigma_s * sigma_s))


def _transcript_hits(chunk: dict) -> List[Dict]:
    hits: List[Dict] = []
    for seg in (chunk.get("transcript") or {}).get("segments") or []:
        text = seg.get("text") or ""
        exclam = text.count("!")
        shout = bool(_SHOUT_RE.search(text))
        for w in seg.get("words") or []:
            word = (w.get("word") or "").strip().lower().strip(".,!?\"'")
            if not word:
                continue
            # whisper word times are chunk-relative -> make absolute
            t_abs = float(w.get("start", 0.0)) + float(chunk.get("start", 0.0))
            if word in EVENT_WORD_TO_EVENT:
                hits.append({"t": t_abs, "kind": "event", "event": EVENT_WORD_TO_EVENT[word],
                             "weight": 1.0, "word": word})
            elif word in LAUGHTER_WORDS:
                hits.append({"t": t_abs, "kind": "laughter", "weight": 0.9, "word": word})
            elif word in EXCITEMENT_WORDS:
                hits.append({"t": t_abs, "kind": "excitement", "weight": 0.6, "word": word})
            elif word in CURIOSITY_WORDS:
                hits.append({"t": t_abs, "kind": "curiosity", "weight": 0.35, "word": word})
        if exclam >= 2 or shout:
            hits.append({"t": float(seg.get("start", 0)) + float(chunk.get("start", 0.0)),
                         "kind": "shout", "weight": 0.7,
                         "word": (text[:40] if shout else "!" * exclam)})
    return hits


def build_timeline(chunk_results: List[dict]) -> tuple[np.ndarray, List[Dict], dict]:
    """Return (per-second excitement timeline over absolute stream time, hits, meta)."""
    total_end = max((c.get("end") or c.get("start") or 0.0) for c in chunk_results) if chunk_results else 0.0
    n = max(1, int(math.ceil(total_end)) + 1)
    timeline = np.zeros(n, dtype=np.float32)
    hits: List[Dict] = []
    for chunk in chunk_results:
        hits.extend(_transcript_hits(chunk))
        audio = chunk.get("audio") or {}
        for e in audio.get("energy_spikes") or []:
            _bump(timeline, e["t"], 0.5 + min(0.5, e.get("rise_db", 0) / 40.0), sigma_s=2.5)
        for e in audio.get("quiet_then_burst") or []:
            _bump(timeline, e["t"], 1.0, sigma_s=3.0)
        for s in audio.get("sustained_hype") or []:
            for tt in np.arange(s["t"], s["t_end"], 2.0):
                _bump(timeline, float(tt), 0.15, sigma_s=2.0)
        for d in audio.get("dead_air") or []:
            _bump(timeline, d["t"], -0.6, sigma_s=5.0)
        visual = chunk.get("visual") or {}
        for c in visual.get("scene_cuts") or []:
            _bump(timeline, c, 0.18, sigma_s=1.2)
        for m in visual.get("motion") or []:
            _bump(timeline, m["t"], 0.25 * float(m.get("v", 0.0)), sigma_s=1.0)
        for s in visual.get("static_stretches") or []:
            for tt in np.arange(s["t"], min(s["t_end"], s["t"] + 60), 5.0):
                _bump(timeline, float(tt), -0.35, sigma_s=4.0)
    return timeline, hits, {"duration": total_end}


def _smooth(x: np.ndarray, win: int = 5) -> np.ndarray:
    if len(x) < 2:
        return x
    kernel = np.ones(win, dtype=np.float32) / win
    return np.convolve(x, kernel, mode="same")


def _overlaps(a_start: float, a_end: float, zones: List[Dict]) -> float:
    """Fraction of [a_start, a_end] covered by exclusion zones."""
    cover = 0.0
    for z in zones:
        s, e = z["t"], z.get("t_end", z["t"])
        inter = max(0.0, min(a_end, e) - max(a_start, s))
        cover += inter
    return min(1.0, cover / max(0.001, a_end - a_start))


def detect_moments(chunk_results: List[dict], settings: dict) -> List[Dict]:
    if not chunk_results:
        return []
    timeline, hits, meta = build_timeline(chunk_results)
    tl = _smooth(timeline, 5)
    duration = meta["duration"]

    lo = float(np.percentile(tl[tl > 0], 55)) if (tl > 0).any() else 0.5
    thr = max(0.45, lo)
    min_clip = float(settings.get("min_clip_seconds", 30))
    max_clip = float(settings.get("max_clip_seconds", 45))
    pacing_lo, pacing_hi = PACING_RANGES.get(settings.get("pacing", "normal"), (30, 45))
    min_clip = max(min_clip, pacing_lo)
    max_clip = min(max_clip, pacing_hi)
    if max_clip < min_clip:
        max_clip = min_clip
    # short videos must still be clippable: never demand more than half the video
    min_clip = min(min_clip, max(8.0, duration * 0.5))
    max_clip = max(max_clip, min_clip)

    # candidate peak times
    peaks: List[tuple[float, float]] = []
    i = 1
    while i < len(tl) - 1:
        if tl[i] >= thr and tl[i] >= tl[i - 1] and tl[i] >= tl[i + 1]:
            peaks.append((float(tl[i]), float(i)))
            i += 6  # spacing between distinct moments
        else:
            i += 1
    peaks.sort(reverse=True)
    peaks = peaks[:120]

    exclusion = []
    for c in chunk_results:
        exclusion.extend((c.get("audio") or {}).get("dead_air") or [])
        exclusion.extend((c.get("visual") or {}).get("static_stretches") or [])

    seg_bounds: List[float] = []
    for c in chunk_results:
        for seg in (c.get("transcript") or {}).get("segments") or []:
            seg_bounds.append(float(seg.get("start", 0)) + float(c.get("start", 0.0)))
    all_cuts = sorted({float(x) for c in chunk_results for x in (c.get("visual") or {}).get("scene_cuts") or []})

    def nearest_boundary(t: float, window_s: float) -> Optional[float]:
        cands = [b for b in (seg_bounds + all_cuts) if 0 < t - b <= window_s]
        return min(cands) if cands else None

    windows: List[Dict] = []
    for peak_val, peak_t in peaks:
        lead = nearest_boundary(peak_t, _LEAD_MAX)
        start = max(0.0, (lead if lead is not None else peak_t - (_LEAD_MIN + 2.0)))
        # tail: extend until energy drops below 45% of peak
        end = peak_t
        thresh = peak_val * 0.45
        j = int(peak_t)
        while j < len(tl) - 1 and (j - peak_t) < _TAIL_MAX and tl[j] > thresh:
            j += 1
        end = float(j)
        end_b = nearest_boundary(end + 0.5, 3.0)
        if end_b:
            end = min(end_b, end + 3.0)
        dur = end - start
        if dur < min_clip:
            start = max(0.0, peak_t - (min_clip - (end - peak_t)) if end > peak_t else peak_t - min_clip)
            dur = end - start
        if dur < min_clip:
            end = start + min_clip
        if end > duration:
            end = duration
            dur = end - start
        if dur < max(4.0, min_clip * 0.6):
            continue
        if dur > max_clip:
            end = start + max_clip
            dur = max_clip
        # Exclusion policy:
        #  - quiet-before-the-storm is a GOOD hook, so audio dead air never
        #    rejects a window by coverage - only when the PEAK itself sits
        #    strictly inside a dead/static zone (nothing happens there).
        #  - visual static stretches (menus / loading screens) poison a whole
        #    window, so dominant coverage by them rejects it.
        peak_in_zone = any(
            z["t"] + 0.5 <= peak_t < z.get("t_end", z["t"]) - 0.5 for z in exclusion
        )
        if peak_in_zone:
            continue
        statics = []
        for c in chunk_results:
            statics.extend((c.get("visual") or {}).get("static_stretches") or [])
        if _overlaps(start, end, statics) > 0.35:
            continue
        win_hits = [h for h in hits if start <= h["t"] <= end]
        events = sorted({h["event"] for h in win_hits if h.get("kind") == "event"})
        words_in = [h["word"] for h in win_hits if h.get("kind") in ("excitement", "laughter", "curiosity")]
        windows.append({
            "start": round(start, 2),
            "end": round(end, 2),
            "duration": round(end - start, 2),
            "peak_t": round(peak_t, 2),
            "peak_val": round(float(peak_val), 3),
            "events": events,
            "excitement_words": words_in[:24],
            "signals": {
                "transcript_hits": len([h for h in win_hits if h["kind"] != "event"]),
                "event_hits": len([h for h in win_hits if h.get("kind") == "event"]),
                "laughter": len([h for h in win_hits if h.get("kind") == "laughter"]),
                "shouts": len([h for h in win_hits if h.get("kind") == "shout"]),
                "cuts": len([c for c in all_cuts if start <= c <= end]),
                "quiet_then_burst": len([q for c in chunk_results
                                         for q in (c.get("audio") or {}).get("quiet_then_burst") or []
                                         if start <= q["t"] <= end]),
            },
            "reason": _reason(win_hits, len([c for c in all_cuts if start <= c <= end]), events),
        })
    # merge overlapping windows, keep stronger peak first
    windows.sort(key=lambda w: -w["peak_val"])
    merged: List[Dict] = []
    for w in windows:
        if any(_iou(w, m) > 0.35 for m in merged):
            continue
        merged.append(w)
    return merged


def _iou(a: Dict, b: Dict) -> float:
    inter = max(0.0, min(a["end"], b["end"]) - max(a["start"], b["start"]))
    union = max(a["end"], b["end"]) - min(a["start"], b["start"])
    return inter / union if union > 0 else 0.0


def _reason(hits: List[Dict], cuts: int, events: List[str]) -> str:
    bits = []
    exc = len([h for h in hits if h.get("kind") == "excitement"])
    lau = len([h for h in hits if h.get("kind") == "laughter"])
    sh = len([h for h in hits if h.get("kind") == "shout"])
    ev = len([h for h in hits if h.get("kind") == "event"])
    if ev:
        bits.append(f"{ev} game-event keyword{'s' if ev != 1 else ''} ({', '.join(events[:3]) or 'action'})")
    if exc:
        bits.append(f"{exc} reaction words")
    if lau:
        bits.append("laughter")
    if sh:
        bits.append("shouting")
    if cuts >= 3:
        bits.append(f"{cuts} scene cuts")
    if not bits:
        bits.append("audio energy spike")
    return "Picked for: " + " + ".join(bits[:4])
