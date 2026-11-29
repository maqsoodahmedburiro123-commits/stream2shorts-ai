"""Duplicate candidate removal.

Two moments are duplicates when they overlap heavily in time, or when their
transcripts are near-identical (re-tellings of the same event). The stronger
candidate survives; event tags are merged.
"""
from __future__ import annotations

import re
from typing import Dict, List, Set


def _tokens(text: str) -> Set[str]:
    return set(re.findall(r"[a-z']+", (text or "").lower()))


def _trigrams(text: str) -> Set[str]:
    toks = re.findall(r"[a-z']+", (text or "").lower())
    if len(toks) < 3:
        return set(toks)
    return {" ".join(toks[i: i + 3]) for i in range(len(toks) - 2)}


def text_similarity(a: str, b: str) -> float:
    ta, tb = _trigrams(a), _trigrams(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def time_overlap(a: Dict, b: Dict) -> float:
    inter = max(0.0, min(a["end"], b["end"]) - max(a["start"], b["start"]))
    union = max(a["end"], b["end"]) - min(a["start"], b["start"])
    return inter / union if union > 0 else 0.0


def dedupe(candidates: List[Dict], overlap_thr: float = 0.45,
           text_sim_thr: float = 0.55) -> List[Dict]:
    out: List[Dict] = []
    for c in sorted(candidates, key=lambda x: -x.get("score", 0)):
        dup_of = None
        for kept in out:
            if time_overlap(c, kept) >= overlap_thr:
                dup_of = kept
                break
            if text_similarity(c.get("transcript", ""), kept.get("transcript", "")) >= text_sim_thr:
                dup_of = kept
                break
        if dup_of is not None:
            kept = dup_of
            kept_events = set(kept.get("events") or [])
            kept_events |= set(c.get("events") or [])
            kept["events"] = sorted(kept_events)
            kept.setdefault("duplicates_merged", 0)
            kept["duplicates_merged"] += 1
            continue
        out.append(c)
    return out
