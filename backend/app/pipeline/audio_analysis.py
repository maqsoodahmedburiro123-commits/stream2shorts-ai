"""Audio signal analysis on decoded PCM (numpy only, no heavyweight deps).

Produces per-second loudness, energy spikes (shouting / crowd / surprise after
silence), sustained-hype stretches and dead-air zones used by the moment
detector to find - and to skip - parts of long videos.
"""
from __future__ import annotations

import io
import struct
import wave
from typing import Dict, List

import numpy as np

try:
    import numpy.fft as _fft  # noqa: F401  (kept for future spectral features)
except Exception:  # pragma: no cover
    _fft = None


def pcm_bytes_to_float16k(pcm: bytes) -> np.ndarray:
    """16-bit mono PCM bytes -> float32 array in [-1, 1]."""
    if not pcm:
        return np.zeros(0, dtype=np.float32)
    n = len(pcm) // 2
    data = np.frombuffer(pcm[: n * 2], dtype=np.int16).astype(np.float32) / 32768.0
    return data


def wav_bytes_to_float(wav_bytes: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        raw = w.readframes(n)
    if sw == 2:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sw == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError("Unsupported sample width")
    if ch > 1:
        data = data[: len(data) // ch * ch].reshape(-1, ch).mean(axis=1)
    return data.astype(np.float32), sr


def rms_dbfs(x: np.ndarray, sr: int, window_s: float = 0.5) -> tuple[np.ndarray, float]:
    """Per-window RMS in dBFS + global integrated dBFS."""
    win = max(1, int(window_s * sr))
    if len(x) == 0:
        return np.zeros(0, dtype=np.float32), -120.0
    n_win = int(np.ceil(len(x) / win))
    padded = np.zeros(n_win * win, dtype=np.float32)
    padded[: len(x)] = x
    frames = padded.reshape(n_win, win)
    rms = np.sqrt((frames.astype(np.float64) ** 2).mean(axis=1) + 1e-12)
    db = 20.0 * np.log10(rms + 1e-10)
    integrated = float(20.0 * np.log10(np.sqrt((x.astype(np.float64) ** 2).mean()) + 1e-10))
    return db.astype(np.float32), integrated


def _spikes(db: np.ndarray, window_s: float, jump_db: float = 8.0,
            sustain_windows: int = 1) -> List[Dict]:
    out: List[Dict] = []
    i = 1
    while i < len(db):
        if db[i] - db[i - 1] >= jump_db and db[i] > -35.0:
            j = i
            while j + 1 < len(db) and db[j + 1] - db[j] >= -3.0:
                j += 1
            if (j - i + 1) >= sustain_windows:
                out.append({
                    "t": round(i * window_s, 2),
                    "t_end": round((j + 1) * window_s, 2),
                    "rise_db": round(float(db[i] - db[i - 1]), 1),
                    "peak_db": round(float(db[i:j + 1].max()), 1),
                })
            i = j + 1
        else:
            i += 1
    return out


def _sustained_hype(db: np.ndarray, window_s: float, integrated_db: float,
                    min_s: float = 3.0) -> List[Dict]:
    """Sustained loud stretches, relative to the chunk's own integrated loudness
    (works for both quiet and mastered sources)."""
    thresh_db = min(max(integrated_db + 4.0, -40.0), -8.0)
    out: List[Dict] = []
    run = None
    for i, v in enumerate(db):
        if v >= thresh_db:
            if run is None:
                run = [i, i]
            else:
                run[1] = i
        else:
            if run is not None and (run[1] - run[0] + 1) * window_s >= min_s:
                out.append({"t": round(run[0] * window_s, 2),
                            "t_end": round((run[1] + 1) * window_s, 2)})
            run = None
    if run is not None and (run[1] - run[0] + 1) * window_s >= min_s:
        out.append({"t": round(run[0] * window_s, 2), "t_end": round((run[1] + 1) * window_s, 2)})
    return out


def _dead_air(db: np.ndarray, window_s: float, min_s: float = 8.0,
              thresh_db: float = -45.0) -> List[Dict]:
    out: List[Dict] = []
    run = None
    for i, v in enumerate(db):
        if v < thresh_db:
            if run is None:
                run = [i, i]
            else:
                run[1] = i
        else:
            if run is not None and (run[1] - run[0] + 1) * window_s >= min_s:
                out.append({"t": round(run[0] * window_s, 2),
                            "t_end": round((run[1] + 1) * window_s, 2)})
            run = None
    if run is not None and (run[1] - run[0] + 1) * window_s >= min_s:
        out.append({"t": round(run[0] * window_s, 2), "t_end": round((run[1] + 1) * window_s, 2)})
    return out


def _quiet_then_burst(db: np.ndarray, window_s: float, integrated_db: float) -> List[Dict]:
    """Silence followed by an explosion of sound - a strong short-form hook.
    Thresholds are relative to the chunk's own loudness."""
    quiet_thr = min(integrated_db - 10.0, -35.0)
    burst_thr = max(integrated_db + 4.0, -25.0)
    out: List[Dict] = []
    for i in range(1, len(db)):
        if db[i - 1] < quiet_thr and db[i] > burst_thr and db[i] - db[i - 1] > 15.0:
            out.append({"t": round(i * window_s, 2), "rise_db": round(float(db[i] - db[i - 1]), 1)})
    return out


def analyze_pcm(pcm: bytes, sr: int = 16000, chunk_start: float = 0.0) -> dict:
    """Full audio feature extraction for one chunk. All times are absolute
    (chunk_start + relative time)."""
    x = pcm_bytes_to_float16k(pcm)
    window_s = 0.5
    db, integrated = rms_dbfs(x, sr, window_s)
    peaks = _spikes(db, window_s)
    hype = _sustained_hype(db, window_s, integrated)
    dead = _dead_air(db, window_s)
    qtb = _quiet_then_burst(db, window_s, integrated)
    clipping = bool(len(x) and float(np.abs(x).max()) >= 0.985)

    def abs_time(e: Dict) -> Dict:
        e2 = dict(e)
        e2["t"] = round(chunk_start + e2.get("t", 0.0), 2)
        if "t_end" in e2:
            e2["t_end"] = round(chunk_start + e2["t_end"], 2)
        return e2

    loudness_per_sec = [
        {"t": round(chunk_start + i * window_s, 2), "db": round(float(v), 1)}
        for i, v in enumerate(db)
    ]
    return {
        "integrated_dbfs": round(integrated, 1),
        "clipping": clipping,
        "loudness": loudness_per_sec,
        "energy_spikes": [abs_time(e) for e in peaks],
        "sustained_hype": [abs_time(e) for e in hype],
        "dead_air": [abs_time(e) for e in dead],
        "quiet_then_burst": [abs_time(e) for e in qtb],
    }
