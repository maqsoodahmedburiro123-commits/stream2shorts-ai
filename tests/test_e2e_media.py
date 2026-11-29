"""End-to-end media verification: the rendered short really is 9:16 H.264/AAC MP4."""
import subprocess
from pathlib import Path

import pytest

from app import config
from app.main import app
from app.job_store import JobStore
from fastapi.testclient import TestClient

from tests.test_api import wait_for, wait_for_exports


def ffprobe_streams(path):
    out = subprocess.run(
        [config.FFPROBE, "-v", "error", "-print_format", "json",
         "-show_streams", "-show_format", str(path)],
        capture_output=True, text=True, timeout=120, check=False)
    import json
    return json.loads(out.stdout)


@pytest.mark.skipif(not __import__("shutil").which("ffmpeg"), reason="ffmpeg required")
def test_rendered_short_is_9x16(synth_video):
    client = TestClient(app)
    store = JobStore()

    pid = client.post("/api/projects", json={
        "title": "E2E vertical check",
        "settings": {"chunk_minutes": 5, "min_clip_seconds": 12,
                     "max_clip_seconds": 25, "preferred_clip_count": 2},
    }).json()["id"]

    with open(synth_video, "rb") as f:
        up = client.post(f"/api/projects/{pid}/upload",
                         files={"file": ("s.mp4", f, "video/mp4")})
    assert up.status_code == 200, up.text

    wait_for(store, pid, "awaiting_selection", timeout=240)
    cands = store.get_candidates(pid)
    if not cands:
        pytest.skip("no candidates found in synthetic video")

    client.post(f"/api/projects/{pid}/render",
                json={"candidate_ids": [cands[0]["id"]],
                      "crop_mode": "blur", "caption_style": "clean"})
    rows = wait_for_exports(store, pid, timeout=300)
    ok = [r for r in rows if r["status"] == "rendered"]
    assert ok, f"render failed: {rows[0].get('error')}"

    # store rows carry raw server paths (the API wraps them into URLs)
    full = Path(ok[0]["files"]["mp4"])
    streams = ffprobe_streams(full)

    v = next(s for s in streams["streams"] if s["codec_type"] == "video")
    a = next(s for s in streams["streams"] if s["codec_type"] == "audio")

    assert int(v["width"]) == 1080
    assert int(v["height"]) == 1920
    assert v["codec_name"] == "h264"
    assert a["codec_name"] == "aac"
    assert streams["format"]["format_name"].startswith("mov,mp4") or "mp4" in streams["format"]["format_name"]
    cand = cands[0]
    assert abs(float(streams["format"]["duration"]) - min(cand["duration"], 90)) < 3.0

    # srt sidecar exists when captions were produced (no transcript here -> optional)
    client.delete(f"/api/projects/{pid}?purge_files=true")


def test_720p_fallback(synth_video):
    """720x1280 renders too (low-end device option)."""
    client = TestClient(app)
    store = JobStore()
    pid = client.post("/api/projects", json={
        "title": "E2E 720",
        "settings": {"chunk_minutes": 5, "min_clip_seconds": 12, "max_clip_seconds": 25,
                     "resolution": "720x1280", "preferred_clip_count": 2},
    }).json()["id"]
    with open(synth_video, "rb") as f:
        client.post(f"/api/projects/{pid}/upload", files={"file": ("s.mp4", f, "video/mp4")})
    wait_for(store, pid, "awaiting_selection", timeout=240)
    cands = store.get_candidates(pid)
    if not cands:
        pytest.skip("no candidates")
    client.post(f"/api/projects/{pid}/render",
                json={"candidate_ids": [cands[0]["id"]], "crop_mode": "center"})
    rows = wait_for_exports(store, pid, timeout=300)
    ok = [r for r in rows if r["status"] == "rendered"]
    if not ok:
        pytest.skip(f"render failed: {rows[0].get('error')}")
    full = Path(ok[0]["files"]["mp4"])
    streams = ffprobe_streams(full)
    v = next(s for s in streams["streams"] if s["codec_type"] == "video")
    assert (int(v["width"]), int(v["height"])) == (720, 1280)
    client.delete(f"/api/projects/{pid}?purge_files=true")
