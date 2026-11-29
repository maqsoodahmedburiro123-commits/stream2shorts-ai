"""JobStore persistence: resume across reopen, candidates, exports, kv."""
import json

from app.job_store import JobStore


def test_project_lifecycle(store):
    p = store.create_project("t", "upload", {"chunk_minutes": 15})
    pid = p["id"]
    assert p["stage"] == "created"
    store.set_stage(pid, "splitting", "halfway", 0.5)
    got = store.get_project(pid)
    assert got["stage"] == "splitting"
    assert got["stage_progress"] == 0.5
    assert got["settings"]["chunk_minutes"] == 15


def test_chunks_persist_and_resume(store):
    p = store.create_project("t", "upload", {})
    pid = p["id"]
    plan = [(0, 900), (900, 1800), (1800, 2400)]
    store.plan_chunks(pid, plan)
    assert store.chunk_count(pid) == (0, 3)

    store.mark_chunk_done(pid, 0, {"audio": {"integrated_dbfs": -20}})
    done, total = store.chunk_count(pid)
    assert (done, total) == (1, 3)
    pending = store.pending_chunks(pid)
    assert [x[0] for x in pending] == [1, 2]

    results = store.chunk_results(pid)
    assert len(results) == 1
    assert results[0]["audio"]["integrated_dbfs"] == -20
    assert results[0]["start"] == 0.0


def test_plan_preserved_when_unchanged_replaced_when_changed(store):
    pid = store.create_project("t", "upload", {})["id"]
    store.plan_chunks(pid, [(0, 600)])
    store.mark_chunk_done(pid, 0, {"ok": True})
    # same plan again -> chunk preserved
    store.plan_chunks(pid, [(0, 600)])
    assert store.chunk_count(pid) == (1, 1)
    # changed plan -> wiped
    store.plan_chunks(pid, [(0, 300), (300, 600)])
    assert store.chunk_count(pid) == (0, 2)


def test_resume_across_reopen(tmp_path):
    """The critical restart-recovery guarantee: completed chunks survive a full
    store reopen (simulated server restart)."""
    db = tmp_path / "resume.db"
    s1 = JobStore(db)
    pid = s1.create_project("long stream", "upload", {"chunk_minutes": 15})["id"]
    s1.plan_chunks(pid, [(0, 900), (900, 1800)])
    s1.mark_chunk_done(pid, 0, {"transcript": {"segments": []}, "audio": {}, "visual": {}})
    s1.set_stage(pid, "splitting", "interrupted", 0.5, status="cancelled")

    s2 = JobStore(db)
    p = s2.get_project(pid)
    assert p["status"] == "cancelled"
    done, total = s2.chunk_count(pid)
    assert (done, total) == (1, 2)
    pending = s2.pending_chunks(pid)
    assert pending == [(1, 900.0, 1800.0)]


def test_candidates_and_selection(store):
    pid = store.create_project("t", "upload", {})["id"]
    cands = [
        {"id": "cand_001", "start": 10, "end": 40, "score": 88, "events": ["win"], "transcript": "x"},
        {"id": "cand_002", "start": 90, "end": 120, "score": 72, "events": [], "transcript": "y"},
    ]
    store.save_candidates(pid, cands)
    got = store.get_candidates(pid)
    assert [c["id"] for c in got] == ["cand_001", "cand_002"]

    store.set_selected(pid, ["cand_002"])
    sel = store.selected_candidates(pid)
    assert len(sel) == 1 and sel[0]["id"] == "cand_002"


def test_exports_and_kv(store):
    pid = store.create_project("t", "upload", {})["id"]
    eid = store.create_export(pid, "cand_001", {"hook": "h"})
    store.update_export(eid, status="rendered", files={"mp4": "/tmp/a.mp4"})
    rows = store.get_exports(pid)
    assert rows[0]["status"] == "rendered"
    assert rows[0]["meta"]["hook"] == "h"

    store.set_kv("gemini_api_key", "abc123")
    assert store.get_kv("gemini_api_key") == "abc123"
    assert store.get_kv("missing", "dflt") == "dflt"

    stats = store.stats()
    assert stats["projects"] >= 1
    assert stats["rendered"] >= 1
