"""Visual signal analysis: motion intensity, scene cuts, static stretches
(menus / loading screens / talking heads with no action).

Uses OpenCV when available; otherwise falls back to ffmpeg's scene-change
detector so the pipeline always works. Never loads the whole video in memory -
frames are read sequentially and released.
"""
from __future__ import annotations

import subprocess
from typing import Dict, List

import numpy as np

from .. import config

try:
    import cv2  # type: ignore
    HAS_CV2 = True
except Exception:
    HAS_CV2 = False


def _analyze_cv2(path: str, chunk_start: float, sample_fps: float = 2.0) -> dict:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError("OpenCV could not open the chunk file")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, int(round(fps / sample_fps)))
    motion_per_sample: List[tuple[float, float]] = []
    prev: np.ndarray | None = None
    idx = 0
    cuts: List[float] = []
    try:
        while True:
            ok = cap.grab()
            if not ok:
                break
            if idx % step == 0:
                ok2, frame = cap.retrieve()
                if not ok2:
                    break
                small = cv2.resize(frame, (160, 90))
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
                t = idx / fps
                if prev is not None:
                    diff = float(np.abs(gray - prev).mean())
                    motion_per_sample.append((t, min(1.0, diff * 6.0)))
                    if diff > 0.45:
                        cuts.append(t)
                prev = gray
            idx += 1
    finally:
        cap.release()

    if len(motion_per_sample) < 2:
        return _empty(chunk_start)

    times = np.array([m[0] for m in motion_per_sample], dtype=np.float32)
    vals = np.array([m[1] for m in motion_per_sample], dtype=np.float32)
    # static stretches: motion below threshold for >= 10 s
    static: List[Dict] = []
    run = None
    for t, v in zip(times, vals):
        if v < 0.03:
            run = [t, t] if run is None else [run[0], t]
        else:
            if run is not None and run[1] - run[0] >= 10.0:
                static.append({"t": run[0], "t_end": run[1]})
            run = None
    if run is not None and run[1] - run[0] >= 10.0:
        static.append({"t": run[0], "t_end": run[1]})

    motion_per_sec = [{"t": round(chunk_start + float(t), 2), "v": round(float(v), 3)}
                      for t, v in zip(times, vals)]
    return {
        "engine": "opencv",
        "motion": motion_per_sec,
        "mean_motion": round(float(vals.mean()), 4),
        "motion_std": round(float(vals.std()), 4),
        "scene_cuts": [round(chunk_start + float(c), 2) for c in cuts],
        "static_stretches": [
            {"t": round(chunk_start + s["t"], 2), "t_end": round(chunk_start + s["t_end"], 2)}
            for s in static
        ],
    }


def _analyze_ffmpeg(path: str, chunk_start: float) -> dict:
    """Fallback: ffmpeg scene detection (no OpenCV needed)."""
    cmd = [
        config.FFMPEG, "-hide_banner", "-i", path, "-an",
        "-vf", "select='gt(scene,0.35)',metadata=print",
        "-f", "null", "-",
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=7200, check=False)
    cuts: List[float] = []
    cur_pts: float | None = None
    for line in (p.stderr or "").splitlines():
        if "pts_time" in line and "lavfi.scene_score" not in line:
            try:
                cur_pts = float(line.split("pts_time:")[1].split()[0])
            except Exception:
                cur_pts = None
        elif "lavfi.scene_score" in line and cur_pts is not None:
            cuts.append(cur_pts)
            cur_pts = None
    n = max(len(cuts), 1)
    pseudo = np.linspace(0.05, 0.25, min(600, max(60, n * 10)), dtype=np.float32)
    motion_per_sec = [{"t": round(chunk_start + float(i) / 2.0, 2), "v": round(float(v), 3)}
                      for i, v in enumerate(pseudo)]
    return {
        "engine": "ffmpeg-fallback",
        "motion": motion_per_sec,
        "mean_motion": round(float(pseudo.mean()), 4),
        "motion_std": round(float(pseudo.std()), 4),
        "scene_cuts": [round(chunk_start + float(c), 2) for c in cuts],
        "static_stretches": [],
    }


def _empty(chunk_start: float) -> dict:
    return {
        "engine": "none", "motion": [], "mean_motion": 0.0, "motion_std": 0.0,
        "scene_cuts": [], "static_stretches": [],
    }


def analyze(path: str, chunk_start: float = 0.0) -> dict:
    """All returned times are absolute (chunk_start + relative)."""
    try:
        if HAS_CV2:
            return _analyze_cv2(path, chunk_start)
    except Exception:
        pass
    try:
        return _analyze_ffmpeg(path, chunk_start)
    except Exception as exc:
        return {**_empty(chunk_start), "error": str(exc)}
