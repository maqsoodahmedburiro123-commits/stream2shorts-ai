"""Local speech transcription via Faster-Whisper with word-level timestamps.

100% offline, no API key. If faster-whisper is not installed the pipeline
degrades gracefully: candidates are still produced from audio + visual signals
and a clear warning is shown. Imports are lazy so tests/CI never download models.
"""
from __future__ import annotations

import logging
import threading
from typing import Any, List, Optional

from .. import config

log = logging.getLogger("stream2shorts.transcriber")

_lock = threading.Lock()
_model_cache: dict[str, Any] = {}


class TranscriberUnavailable(RuntimeError):
    pass


def is_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def _get_model(model_size: str | None = None):
    from faster_whisper import WhisperModel
    size = model_size or config.WHISPER_MODEL
    with _lock:
        if size not in _model_cache:
            _model_cache[size] = WhisperModel(
                size,
                device=config.WHISPER_DEVICE,
                compute_type=config.WHISPER_COMPUTE_TYPE,
            )
        return _model_cache[size]


def transcribe_audio(audio_path: str, language: str = "auto",
                     model_size: str | None = None,
                     translate_to_english: bool = False) -> dict:
    """Return {segments: [{start,end,text,words:[{start,end,word}]}], language, task}.

    Times are relative to the START of the given audio file; the worker adds the
    chunk offset to produce absolute stream times.
    """
    if not is_available():
        raise TranscriberUnavailable(
            "faster-whisper is not installed. Run: pip install faster-whisper"
        )
    model = _get_model(model_size)
    kwargs: dict[str, Any] = {
        "word_timestamps": True,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 500},
        "condition_on_previous_text": False,
    }
    task = "transcribe"
    if translate_to_english:
        task = "translate"
        kwargs["task"] = "translate"
    if language and language != "auto":
        kwargs["language"] = language

    segments_iter, info = model.transcribe(audio_path, **kwargs)
    segments: List[dict] = []
    for seg in segments_iter:
        words = []
        for w in (seg.words or []):
            words.append({
                "start": float(w.start),
                "end": float(w.end),
                "word": (w.word or "").strip(),
            })
        segments.append({
            "start": float(seg.start),
            "end": float(seg.end),
            "text": (seg.text or "").strip(),
            "words": words,
        })
    return {
        "segments": segments,
        "language": getattr(info, "language", None) or "unknown",
        "task": task,
    }


def segments_to_flat_words(segments: List[dict]) -> List[dict]:
    out: List[dict] = []
    for seg in segments:
        for w in seg.get("words") or []:
            if w.get("word"):
                out.append(w)
    return out


def transcript_text(segments: List[dict]) -> str:
    return " ".join(s.get("text", "") for s in segments).strip()
