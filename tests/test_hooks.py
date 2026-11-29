"""Hooks & posting pack: factual validation, hashtags, filenames."""
from app.pipeline import hooks

CAND = {
    "id": "cand_001",
    "start": 605.5,
    "end": 640.0,
    "duration": 34.5,
    "events": ["chase"],
    "transcript": "bro this chase went completely insane i almost lost the cop look at that",
    "scores": {"hook": 80},
}

PROJECT = {"id": "prj_x", "title": "Friday night stream", "game": "GTA 6", "source": "upload"}


def _words(s):
    return set(hooks._clean_words(s))


def test_hook_is_factual():
    m = hooks.build_metadata(CAND, PROJECT)
    allowed = _words(CAND["transcript"]) | hooks.ALLOWED_FUNCTION_WORDS | set(hooks._EVENT_NOUN.values())
    allowed |= {"gta", "6"}
    hook_words = _words(m["hook"])
    unknown = hook_words - allowed
    assert not unknown, f"hook invented words: {unknown}"


def test_hook_mentions_event_or_quote():
    m = hooks.build_metadata(CAND, PROJECT)
    lw = _words(m["hook"])
    assert "chase" in lw or ("insane" in lw and "chase" in lw)


def test_title_and_description():
    m = hooks.build_metadata(CAND, PROJECT)
    assert m["title"].strip()
    assert "Stream2Shorts" in m["description"]
    assert "10:05" in m["description"]  # start timestamp mm:ss
    assert m["hashtags"]


def test_hashtags_count():
    m = hooks.build_metadata(CAND, PROJECT)
    assert 3 <= len(m["hashtags"]) <= 6
    assert "#shorts" in m["hashtags"]
    assert all(t.startswith("#") for t in m["hashtags"])


def test_filename_safe_and_unique():
    m = hooks.build_metadata(CAND, PROJECT)
    assert m["filename"].endswith(".mp4")
    assert " " not in m["filename"]
    assert "605" in m["filename"] or "00605" in m["filename"]
    m2 = hooks.build_metadata({**CAND, "start": 900.0}, PROJECT)
    assert m2["filename"] != m["filename"]


def test_thumbnail_text_short():
    m = hooks.build_metadata(CAND, PROJECT)
    assert len(m["thumbnail_text"].split()) <= 3


def test_validation_rejects_fabricated_hook():
    fake = "aliens landed in los santos and gave everyone free pizza"
    assert hooks._validate_hook(fake, CAND["transcript"], CAND["events"]) is False


def test_gemini_fallback_without_key():
    # no key -> None, rule-based hook stays
    assert hooks.gemini_hook(CAND, api_key=None) is None


def test_no_game_no_crash():
    m = hooks.build_metadata(CAND, {"id": "x", "title": "t", "game": None})
    assert m["hook"]
