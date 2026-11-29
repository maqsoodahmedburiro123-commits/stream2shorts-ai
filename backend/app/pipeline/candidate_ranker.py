"""Multi-dimensional candidate scoring (all dimensions 0-100, weighted total).

Dimensions per the product spec: hook strength, visual clarity, entertainment,
reaction intensity, story completeness, originality, audio quality,
replay/share potential. Candidates below the quality threshold are dropped -
the list is never padded to a target count.
"""
from __future__ import annotations

from typing import Dict, List

import numpy as np

from .moment_detector import CURIOSITY_WORDS, LAUGHTER_WORDS

WEIGHTS: Dict[str, float] = {
    "hook": 0.18,
    "visual": 0.12,
    "entertainment": 0.16,
    "reaction": 0.14,
    "story": 0.14,
    "originality": 0.08,
    "audio": 0.10,
    "replay_share": 0.08,
}

QUALITY_THRESHOLD = 55.0


def _clip(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return float(max(lo, min(hi, v)))


def _ramp(v: float, lo: float, hi: float) -> float:
    """Linear 0-100 ramp between lo and hi."""
    if hi <= lo:
        return 50.0
    return _clip((v - lo) / (hi - lo) * 100.0)


def _window_audio(chunk_results: List[dict], start: float, end: float) -> dict:
    dbs = [d["db"] for c in chunk_results for d in (c.get("audio") or {}).get("loudness") or []
           if start <= d["t"] <= end]
    spikes = [s for c in chunk_results for s in (c.get("audio") or {}).get("energy_spikes") or []
              if start <= s["t"] <= end]
    integrated = float(np.mean(dbs)) if dbs else -60.0
    peak_db = max(dbs) if dbs else -60.0
    return {"integrated": integrated, "peak": peak_db, "spikes": len(spikes),
            "clipping": any((c.get("audio") or {}).get("clipping") for c in chunk_results
                            if c.get("start", 0) <= start <= (c.get("end") or 0))}


def _window_transcript(chunk_results: List[dict], start: float, end: float) -> tuple[str, list[dict], list[dict]]:
    texts: List[str] = []
    words: List[dict] = []
    segs: List[dict] = []
    for c in chunk_results:
        for seg in (c.get("transcript") or {}).get("segments") or []:
            s = float(seg.get("start", 0)) + float(c.get("start", 0.0))
            e = float(seg.get("end", 0)) + float(c.get("start", 0.0))
            if e >= start and s <= end:
                texts.append(seg.get("text", ""))
                segs.append({"start": s, "end": e, "text": seg.get("text", "")})
                for w in seg.get("words") or []:
                    w_t = float(w.get("start", 0)) + float(c.get("start", 0.0))
                    if start <= w_t <= end:
                        words.append({**w, "start": w_t,
                                      "end": float(w.get("end", 0)) + float(c.get("start", 0.0))})
    return " ".join(texts).strip(), words, segs


def score_window(window: Dict, chunk_results: List[dict], settings: dict) -> Dict:
    start, end = window["start"], window["end"]
    dur = window["duration"]
    sig = window.get("signals", {})
    text, words, segs = _window_transcript(chunk_results, start, end)
    audio = _window_audio(chunk_results, start, end)
    wl = [w["word"].strip().lower().strip(".,!?\"'") for w in words]
    wset = set(wl)

    # ---- hook strength: instant curiosity in the first 3 seconds
    first_words = wl[:12]
    hook = 30.0
    hook += 12.0 * len([w for w in first_words if w in CURIOSITY_WORDS])
    hook += 15.0 * min(3, sig.get("quiet_then_burst", 0))
    hook += _ramp(audio["peak"], -30, -8) * 0.35
    hook += 8.0 if sig.get("event_hits", 0) else 0.0
    hook = _clip(hook)

    # ---- visual clarity: healthy cut density, real motion, no static
    cuts = sig.get("cuts", 0)
    cuts_10s = cuts / max(0.1, dur) * 10.0
    visual = 40.0
    visual += _ramp(cuts_10s, 0.5, 5.0) * 0.35
    visual -= 25.0 if cuts_10s > 9 else 0.0          # chaotic strobe cuts
    motions = [m["v"] for c in chunk_results for m in (c.get("visual") or {}).get("motion") or []
               if start <= m["t"] <= end]
    if motions:
        visual += _ramp(float(np.mean(motions)), 0.02, 0.25) * 0.3
    static_frac = _static_fraction(chunk_results, start, end)
    visual -= 30.0 * static_frac
    visual = _clip(visual)

    # ---- entertainment: event keywords + laughter density
    per_min = 60.0 / max(1.0, dur)
    transcript_missing = not wl and not segs
    if transcript_missing:
        # No speech detected anywhere in the clip (e.g. faster-whisper not
        # installed): entertainment/reaction must still work from audio+visual.
        motions_arr = motions if motions else [0.0]
        ent = 35.0
        ent += _ramp(float(np.mean(motions_arr)), 0.02, 0.25) * 0.25
        ent += _ramp(audio["spikes"] / max(1.0, dur) * 60.0, 0.5, 4.0) * 0.25
        ent += 10.0 if window.get("events") else 0.0
        ent = _clip(ent)
    else:
        ent = 25.0
        ent += _ramp(sig.get("event_hits", 0) * per_min, 0.5, 8.0) * 0.5
        ent += _ramp(sig.get("laughter", 0) * per_min, 0.0, 6.0) * 0.3
        ent += 10.0 if window.get("events") else 0.0
        ent = _clip(ent)

    # ---- reaction intensity: shouting + laughter + post-peak energy
    if transcript_missing:
        reaction = 30.0
        reaction += _ramp(audio["spikes"] / max(1.0, dur) * 60.0, 0.5, 4.0) * 0.35
        reaction += _ramp(audio["peak"], -30, -8) * 0.2
        reaction += 10.0 * min(2, sig.get("quiet_then_burst", 0))
        reaction = _clip(reaction)
    else:
        reaction = 20.0
        reaction += _ramp(sig.get("shouts", 0) * per_min, 0.0, 6.0) * 0.35
        reaction += _ramp(sig.get("laughter", 0) * per_min, 0.0, 6.0) * 0.25
        reaction += _ramp(sig.get("transcript_hits", 0) * per_min, 1.0, 14.0) * 0.3
        reaction += 10.0 if sig.get("shouts", 0) >= 2 else 0.0
        reaction = _clip(reaction)

    # ---- story completeness: setup before peak + payoff after
    story = 35.0
    pre = [s for s in segs if s["end"] <= window.get("peak_t", start)]
    post = [s for s in segs if s["start"] >= window.get("peak_t", start)]
    if pre:
        story += 20.0
    if post:
        story += 20.0
    if len(segs) >= 3:
        story += 10.0
    tail_energy_drop = _tail_settles(chunk_results, window)
    story += 15.0 if tail_energy_drop else 0.0
    story = _clip(story)

    # ---- audio quality
    aq = 45.0
    if -22 <= audio["integrated"] <= -10:
        aq += 30.0
    elif -30 <= audio["integrated"] < -22:
        aq += 15.0
    aq -= 30.0 if audio.get("clipping") else 0.0
    aq += _ramp(audio["peak"], -30, -6) * 0.2
    aq = _clip(aq)

    # ---- replay / share potential
    replay = 30.0
    if 20 <= dur <= 40:
        replay += 25.0
    elif 15 <= dur <= 50:
        replay += 15.0
    replay += 15.0 * min(2, sig.get("laughter", 0))
    replay += 10.0 if "funny" in window.get("events", []) or "fail" in window.get("events", []) else 0.0
    end_energy = _end_energy(chunk_results, end)
    replay += 15.0 if end_energy > 0.5 else 0.0
    replay = _clip(replay)

    # ---- originality placeholder; recomputed against the others after ranking
    originality = 60.0

    dims = {
        "hook": round(hook, 1),
        "visual": round(visual, 1),
        "entertainment": round(ent, 1),
        "reaction": round(reaction, 1),
        "story": round(story, 1),
        "originality": round(originality, 1),
        "audio": round(aq, 1),
        "replay_share": round(replay, 1),
    }
    total = sum(dims[k] * WEIGHTS[k] for k in WEIGHTS)
    return {"scores": dims, "total": round(_clip(total, 1, 100), 1), "transcript": text,
            "words": words, "segments": segs, "audio": audio}


def _static_fraction(chunk_results: List[dict], start: float, end: float) -> float:
    cover = 0.0
    for c in chunk_results:
        for s in (c.get("visual") or {}).get("static_stretches") or []:
            inter = max(0.0, min(end, s["t_end"]) - max(start, s["t"]))
            cover += inter
    return min(1.0, cover / max(0.001, end - start))


def _tail_settles(chunk_results: List[dict], window: Dict) -> bool:
    tail_dbs = [d["db"] for c in chunk_results for d in (c.get("audio") or {}).get("loudness") or []
                if window["peak_t"] <= d["t"] <= window["end"]]
    if len(tail_dbs) < 4:
        return True
    return tail_dbs[-1] < tail_dbs[0] + 6.0


def _end_energy(chunk_results: List[dict], end: float) -> float:
    near = [d["db"] for c in chunk_results for d in (c.get("audio") or {}).get("loudness") or []
            if end - 4 <= d["t"] <= end]
    if not near:
        return 0.0
    return float(np.clip((np.mean(near) + 30.0) / 30.0, 0.0, 1.0))


def rank_candidates(windows: List[Dict], chunk_results: List[dict], settings: dict) -> List[Dict]:
    scored: List[Dict] = []
    for w in windows:
        s = score_window(w, chunk_results, settings)
        scored.append({**w, **s, "score": s["total"]})
    # originality: distance to the other candidates in time
    for i, c in enumerate(scored):
        dists = []
        for j, o in enumerate(scored):
            if i == j:
                continue
            gap = abs((c["start"] + c["end"]) / 2 - (o["start"] + o["end"]) / 2)
            dists.append(min(gap, 1800.0))
        if dists:
            near = float(np.median(dists))
            c["scores"]["originality"] = round(_ramp(near, 20.0, 900.0), 1)
            c["score"] = round(_clip(sum(c["scores"][k] * WEIGHTS[k] for k in WEIGHTS), 1, 100), 1)
    scored.sort(key=lambda c: -c["score"])

    cap = int(settings.get("preferred_clip_count", 6) or 0)
    out = [c for c in scored if c["score"] >= QUALITY_THRESHOLD]
    if cap > 0:
        out = out[:cap]
    # never pad: fewer strong candidates beat many weak ones
    out.sort(key=lambda c: c["start"])
    for i, c in enumerate(out, start=1):
        c["id"] = f"cand_{i:03d}"
        c["rank"] = i
    return out


def build_candidates(chunk_results: List[dict], settings: dict) -> List[Dict]:
    """detect -> score -> rank -> dedupe -> re-rank (final candidate list)."""
    from .moment_detector import detect_moments
    from .duplicate_detector import dedupe

    windows = detect_moments(chunk_results, settings)
    if not windows:
        return []
    ranked = rank_candidates(windows, chunk_results, settings)
    deduped = dedupe(ranked)
    deduped.sort(key=lambda c: -c["score"])
    if int(settings.get("preferred_clip_count", 6) or 0) > 0:
        deduped = deduped[: int(settings["preferred_clip_count"])]
    deduped.sort(key=lambda c: c["start"])
    for i, c in enumerate(deduped, start=1):
        c["id"] = f"cand_{i:03d}"
        c["rank"] = i
    return deduped
