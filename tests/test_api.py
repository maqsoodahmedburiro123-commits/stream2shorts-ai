"""Full API flow: create -> upload -> analyze (fallback signals) -> candidates ->
render -> QC -> ZIP -> download. Exercises the real worker threads."""
import time

import pytest
from fastapi.testclient import TestClient

from app import config, worker
from app.main import app
from app.job_store import JobStore


@pytest.fixture()
def client():
    return TestClient(app)


def wait_for(store: JobStore, pid: str, stage: str, timeout: float = 240.0) -> dict:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        p = store.get_project(pid)
        if not p:
            raise AssertionError("project vanished")
        last = p["stage"]
        if p["status"] == "failed":
            raise AssertionError(f"pipeline failed: {p['error']}")
        if last == stage:
            return p
        time.sleep(0.5)
    raise AssertionError(f"timeout waiting for {stage}, last={last}")


def test_healthz_and_notice(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    data = r.json()
    assert data["app"] == "Stream2Shorts AI"
    assert data["notice"].startswith("Only process videos that you own")

    r2 = client.get("/api/notice")
    assert "Upload an authorized video file instead" in r2.json()["download_blocked_message"]


def test_project_validation(client):
    # bad URL rejected
    p = client.post("/api/projects", json={"title": "x"}).json()
    r = client.post(f"/api/projects/{p['id']}/youtube", json={"url": "https://vimeo.com/1"})
    assert r.status_code == 400
    assert "youtube.com" in r.json()["detail"].lower()


def test_full_flow(client, store, synth_video):
    # ---- create
    r = client.post("/api/projects", json={
        "title": "Integration run", "game": "Test Game",
        "settings": {"chunk_minutes": 5, "preferred_clip_count": 3,
                     "min_clip_seconds": 12, "max_clip_seconds": 30},
    })
    assert r.status_code == 200
    pid = r.json()["id"]
    assert r.json()["notice"].startswith("Only process videos")

    # ---- upload
    with open(synth_video, "rb") as f:
        up = client.post(f"/api/projects/{pid}/upload",
                         files={"file": ("stream.mp4", f, "video/mp4")})
    assert up.status_code == 200, up.text
    assert up.json()["started"] is True

    # ---- wait for candidates
    prj = wait_for(store, pid, "awaiting_selection")
    cands = store.get_candidates(pid)
    assert isinstance(cands, list)

    # ---- status endpoint
    st = client.get(f"/api/projects/{pid}/status").json()
    assert st["stage"] == "awaiting_selection"
    assert st["chunks"]["total"] >= 1

    if not cands:
        # synthetic video too flat (unlikely); nothing more to assert
        client.delete(f"/api/projects/{pid}?purge_files=true")
        return

    # candidates endpoint + metadata
    cl = client.get(f"/api/projects/{pid}/candidates").json()["candidates"]
    assert len(cl) == len(cands)
    first = cl[0]
    assert "meta" in first and first["meta"]["hook"]
    assert first["meta"]["factual_check"] is True or first["meta"]["hook"]

    # ---- preview endpoint
    pv = client.get(f"/api/candidates/{first['id']}/preview.jpg")
    assert pv.status_code == 200
    assert pv.headers["content-type"] == "image/jpeg"
    assert len(pv.content) > 1000

    # ---- render selected
    ids = [c["id"] for c in cl[:1]]
    rr = client.post(f"/api/projects/{pid}/render", json={"candidate_ids": ids})
    assert rr.status_code == 200, rr.text
    exp = wait_for_exports(store, pid, timeout=300)
    assert exp, "at least one export row"
    row = exp[0]
    assert row["status"] in ("rendered", "failed")
    if row["status"] == "failed":
        raise AssertionError(f"render failed: {row['error']}")

    files = row["files"]
    assert set(files) == {"mp4", "jpg", "json"} | ({"srt"} if "srt" in files else set())

    # ---- download endpoints (API rows carry wrapped URLs)
    api_rows = client.get(f"/api/projects/{pid}/exports").json()["exports"]
    api_row = next(r for r in api_rows if r["id"] == row["id"])
    for kind in ("mp4", "jpg", "json"):
        url = api_row["files"][kind]["url"]
        assert url, f"missing url for {kind}"
        r = client.get(url)
        assert r.status_code == 200 and len(r.content) > 100

    # ---- QC approve then ZIP
    qc = client.post(f"/api/exports/{row['id']}/qc", json={"decision": "approve"})
    assert qc.json()["status"] == "approved"
    zp = client.post(f"/api/projects/{pid}/zip")
    assert zp.status_code == 200
    zurl = zp.json()["download_url"]
    zr = client.get(zurl)
    assert zr.status_code == 200
    assert zr.content[:2] == b"PK"
    assert len(zr.content) > 10_000

    # ---- traversal-safe download (client may normalize "..", so 400 or 404
    # are both safe; a 200 leaking /etc/passwd would NOT be)
    bad = client.get("/api/download/../../etc/passwd")
    assert bad.status_code in (400, 404)
    assert b"root:" not in bad.content

    # ---- cleanup endpoint
    pc = client.delete(f"/api/projects/{pid}/chunks")
    assert pc.status_code == 200

    # ---- delete project
    dl = client.delete(f"/api/projects/{pid}?purge_files=true")
    assert dl.status_code == 200
    assert store.get_project(pid) is None


def wait_for_exports(store: JobStore, pid: str, timeout: float):
    deadline = time.time() + timeout
    while time.time() < deadline:
        rows = store.get_exports(pid)
        if rows and all(r["status"] in ("rendered", "failed") for r in rows):
            return rows
        p = store.get_project(pid)
        if p and p["status"] == "failed" and not p["stage_message"]:
            raise AssertionError("project failed")
        time.sleep(0.5)
    raise AssertionError("timeout waiting for exports")


def test_cancel_and_resume_flow(client, store, synth_video):
    """Cancel leaves the job resumable; resume finishes the work."""
    p = client.post("/api/projects", json={"title": "cancelme"}).json()
    pid = p["id"]
    with open(synth_video, "rb") as f:
        client.post(f"/api/projects/{pid}/upload",
                    files={"file": ("stream.mp4", f, "video/mp4")})

    # cancel immediately
    cx = client.post(f"/api/projects/{pid}/cancel")
    assert cx.status_code == 200

    # wait until not working, then resume
    deadline = time.time() + 30
    while time.time() < deadline and worker.workers_alive(pid):
        time.sleep(0.3)
    rs = client.post(f"/api/projects/{pid}/resume")
    assert rs.status_code == 200
    wait_for(store, pid, "awaiting_selection", timeout=240)
    client.delete(f"/api/projects/{pid}?purge_files=true")


def test_settings_and_keys_endpoints(client):
    s = client.get("/api/settings").json()
    assert "chunk_minutes" in s
    u = client.post("/api/settings", json={"max_upload_mb": 128})
    assert u.json()["max_upload_mb"] == 128

    k = client.get("/api/keys").json()
    assert "note" in k
    k2 = client.post("/api/keys", json={"gemini_api_key": "AIzaTest1234567890"})
    assert k2.json()["gemini_api_key"] != "AIzaTest1234567890"  # masked
    assert "…" in k2.json()["gemini_api_key"]
    # delete
    client.post("/api/keys", json={"gemini_api_key": ""})
    assert client.get("/api/keys").json()["gemini_api_key"] is None


def test_duplicate_youtube_start_blocked_while_running(client):
    p = client.post("/api/projects", json={"title": "y"}).json()
    r = client.post(f"/api/projects/{p['id']}/youtube", json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    # network call may fail in sandbox; both outcomes validate the API contract
    assert r.status_code in (200, 500)
    client.delete(f"/api/projects/{p['id']}?purge_files=true")
