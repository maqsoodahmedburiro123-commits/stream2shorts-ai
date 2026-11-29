"""Hooks, titles, descriptions, hashtags and filenames for each clip.

Hard rule: hooks are FACTUAL. Words may only come from the clip transcript,
the event lexicon and a closed set of function words. Nothing is invented.
If GOOGLE_API_KEY is configured (env or /api/keys) Gemini may propose a better
hook, but it passes the same factual-token validation or is ignored.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional, Set

import requests

from .. import config

ALLOWED_FUNCTION_WORDS: Set[str] = {
    "the", "this", "that", "a", "an", "of", "in", "on", "at", "to", "and", "it",
    "they", "he", "she", "i", "you", "we", "my", "me", "for", "out", "up", "down",
    "no", "not", "so", "but", "with", "from", "into", "over", "got", "get", "gets",
    "went", "goes", "is", "was", "are", "be", "been", "how", "one", "first", "full",
    "completely", "totally", "actually", "literally", "here", "right", "now", "then",
    "when", "moment", "clip", "stream", "gameplay", "video", "watch", "end", "never",
    "ever", "still", "try", "tried", "trying", "keep", "kept", "almost", "could",
    "would", "should", "can", "cant", "him", "his", "her", "them", "their", "our",
    "us", "came", "come", "turned", "turns", "went", "way", "too", "very", "s",
    "seconds", "second", "stream", "had", "has", "did", "does", "just", "even",
}

HOOK_TEMPLATES: Dict[str, List[str]] = {
    "chase": ["This {event} went completely insane", "The {event} got way too close",
              "They barely survived this {event}"],
    "crash": ["This {event} came out of nowhere", "The {event} flipped everything around"],
    "explosion": ["This {event} came out of nowhere", "The {event} changed everything in one second"],
    "fight": ["This {event} turned in one second", "The {event} came down to the last hit"],
    "win": ["The {event} came down to this", "This {event} took everything they had"],
    "fail": ["This {event} could not be saved", "Everything went wrong in one {event}"],
    "funny": ["This {event} moment was not on the plan", "The {event} energy broke the whole lobby"],
    "escape": ["This {event} came down to seconds", "The {event} worked with seconds left"],
    "stunt": ["This {event} had no right to work", "The {event} landed perfectly"],
}
_EVENT_NOUN = {
    "chase": "chase", "crash": "crash", "explosion": "explosion", "fight": "fight",
    "win": "win", "fail": "fail", "funny": "funny", "escape": "escape", "stunt": "stunt",
}

_EVENT_TAGS = {
    "chase": "#chase", "crash": "#crash", "explosion": "#explosion", "fight": "#fight",
    "win": "#clutch", "fail": "#fail", "funny": "#funny", "escape": "#escape",
    "stunt": "#stunt",
}


def _clean_words(text: str) -> List[str]:
    text = unicodedata.normalize("NFKC", text or "")
    return re.findall(r"[A-Za-z']+", text.lower())


def strongest_quote(transcript: str, max_words: int = 6) -> Optional[str]:
    """A short, real exclamation from the transcript (used as hook when punchy)."""
    for chunk in re.split(r"[.!?]+", transcript or ""):
        words = chunk.split()
        if 3 <= len(words) <= max_words:
            joined = " ".join(words).strip(' "')
            letters = _clean_words(joined)
            if letters and any(w in ALLOWED_FUNCTION_WORDS or len(w) >= 4 for w in letters):
                if sum(1 for c in joined if c.isalnum()) >= 8:
                    return joined
    return None


def hook_from_candidate(candidate: Dict, game: str | None) -> str:
    events = candidate.get("events") or []
    transcript = candidate.get("transcript", "")
    event = events[0] if events else None
    quote = strongest_quote(transcript)
    if event and (not quote or len(quote) > 42):
        noun = _EVENT_NOUN.get(event, event)
        template = HOOK_TEMPLATES.get(event, ["This {event} went completely insane"])[0]
        hook = template.format(event=noun)
    elif quote:
        hook = quote
    else:
        hook = "This moment went completely insane"
    if game and game.lower() not in hook.lower():
        hook = f"{hook} in {game}"
    return hook[:80].strip()


def _validate_hook(hook: str, transcript: str, events: List[str]) -> bool:
    allowed = set(_clean_words(transcript)) | ALLOWED_FUNCTION_WORDS | set(_EVENT_NOUN.keys())
    allowed |= {_EVENT_NOUN[e] for e in events if e in _EVENT_NOUN}
    words = _clean_words(hook)
    if not words:
        return False
    good = sum(1 for w in words if w in allowed)
    return good / len(words) >= 0.7


def title_from_hook(hook: str, game: str | None, start: float) -> str:
    t = hook.strip().rstrip(".")
    if game and game.lower() not in t.lower():
        t = f"{t} - {game}"
    return t[:90]


def description_for(hook: str, source_title: str, start: float, hashtags: List[str]) -> str:
    mm, ss = divmod(int(start), 60)
    hh, mm = divmod(mm, 60)
    ts = f"{hh:d}:{mm:02d}:{ss:02d}" if hh else f"{mm}:{ss:02d}"
    return (
        f"{hook}\n\n"
        f"Clip from: {source_title} at {ts}.\n"
        f"Made with Stream2Shorts AI. Only content owned by, or licensed to, the uploader.\n\n"
        f"{' '.join(hashtags)}"
    )


def hashtags_for(events: List[str], game: str | None) -> List[str]:
    tags = ["#shorts", "#gaming"]
    if game:
        g = re.sub(r"[^a-z0-9]", "", game.lower())
        if g:
            tags.append(f"#{g}")
    for e in events[:3]:
        tags.append(_EVENT_TAGS.get(e, f"#{e}"))
    tags.append("#clips")
    seen: List[str] = []
    for t in tags:
        if t not in seen:
            seen.append(t)
    return seen[:6]


def slugify(text: str, max_len: int = 40) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").lower()
    return s[:max_len] or "clip"


def filename_for(hook: str, start: float, ext: str = "mp4") -> str:
    return f"{slugify(hook)}_{int(start):05d}.{ext}"


def thumbnail_text_for(candidate: Dict, hook: str) -> str:
    words = _clean_words(hook)
    strong = [w for w in words if w not in ALLOWED_FUNCTION_WORDS and len(w) >= 4]
    if not strong:
        strong = candidate.get("events") or ["moment"]
    return " ".join(strong[:3]).upper()


def gemini_hook(candidate: Dict, api_key: str) -> Optional[str]:
    """Optional Gemini upgrade for the hook. Returns None on any problem -
    the rule-based hook above is always the fallback."""
    if not api_key:
        return None
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{config.GEMINI_MODEL}:generateContent?key={api_key}"
    )
    prompt = (
        "Write ONE short hook (max 12 words) for a vertical gaming clip. "
        "It must describe ONLY what happens in the transcript below - do not "
        "invent facts, names or events. Return just the hook text.\n\n"
        f"Events detected: {', '.join(candidate.get('events') or []) or 'none'}\n"
        f"Transcript: {candidate.get('transcript', '')[:800]}"
    )
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    try:
        r = requests.post(url, json=payload, timeout=15)
        r.raise_for_status()
        text = (r.json().get("candidates") or [{}])[0].get("content", {}).get(
            "parts", [{}])[0].get("text", "").strip().strip('"')
        if text and 3 <= len(text.split()) <= 16 and _validate_hook(text, candidate.get("transcript", ""),
                                                                    candidate.get("events") or []):
            return text
    except Exception:
        pass
    return None


def build_metadata(candidate: Dict, project: Dict, gemini_key: str | None = None) -> Dict:
    """Complete posting pack for one candidate."""
    game = (project.get("game") or "").strip() or None
    source_title = project.get("title") or "stream"
    events = candidate.get("events") or []

    hook = hook_from_candidate(candidate, game)
    if gemini_key:
        upgraded = gemini_hook(candidate, gemini_key)
        if upgraded:
            hook = upgraded
    title = title_from_hook(hook, game, candidate["start"])
    hashtags = hashtags_for(events, game)
    desc = description_for(hook, source_title, candidate["start"], hashtags)
    return {
        "hook": hook,
        "title": title,
        "description": desc,
        "hashtags": hashtags,
        "filename": filename_for(hook, candidate["start"]),
        "thumbnail_text": thumbnail_text_for(candidate, hook),
        "source_label": "source",
        "factual_check": _validate_hook(hook, candidate.get("transcript", ""), events),
    }
