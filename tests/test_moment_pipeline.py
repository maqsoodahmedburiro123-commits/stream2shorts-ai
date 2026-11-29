"""Moment detection + ranking + dedupe on synthetic signals (no transcript)."""
from app.pipeline import candidate_ranker, chunk_manager, duplicate_detector

SETTINGS = {
    "chunk_minutes": 1,
    "preferred_clip_count": 4,
    "min_clip_seconds": 12,
    "max_clip_seconds": 30,
    "pacing": "fast",
    "caption_language": "en",
    "caption_style": "karaoke",
    "resolution": "1080x1920",
    "crop_mode": "smart",
    "broll_mode": "none",
    "sfx": True,
    "music": False,
    "denoise": False,
    "normalize_audio": True,
    "language": "auto",
}


def _chunk_result(idx, start, end, bursts, hype, dead_air=None, cuts=None, motion=None):
    return {
        "idx": idx,
        "start": start,
        "end": end,
        "transcript": None,
        "audio": {
            "integrated_dbfs": -18.0,
            "clipping": False,
            "loudness": [{"t": t, "db": -40 + 40 * (bursts(t) if callable(bursts) else 0)} for t in
                         [start + i * 0.5 for i in range(int((end - start) * 2))]],
            "energy_spikes": bursts and [{"t": t, "t_end": t + 2, "rise_db": 18, "peak_db": -8}
                                         for t in bursts] or [],
            "sustained_hype": hype,
            "dead_air": dead_air or [],
            "quiet_then_burst": bursts and [{"t": t, "rise_db": 20} for t in bursts] or [],
        },
        "visual": {
            "engine": "opencv",
            "motion": motion or [{"t": start + i, "v": 0.1} for i in range(int(end - start))],
            "mean_motion": 0.1,
            "motion_std": 0.05,
            "scene_cuts": cuts or [],
            "static_stretches": [],
        },
    }


def test_candidates_from_real_video(synth_video):
    """Full signal path on the synthetic stream: split -> analyze -> detect -> rank."""
    info = chunk_manager  # keep import explicit
    from app.pipeline import audio_analysis, visual_analysis

    results = []
    for idx, (a, b) in enumerate([(0.0, 20.0), (20.0, 40.0)]):
        chunk = {"idx": idx, "start": a, "end": b, "transcript": None}
        pcm = chunk_manager.extract_audio_pcm(synth_video, sr=16000, start=a, duration=b - a)
        chunk["audio"] = audio_analysis.analyze_pcm(pcm, 16000, chunk_start=a)
        chunk["visual"] = visual_analysis.analyze(str(synth_video), chunk_start=a)
        results.append(chunk)

    cands = candidate_ranker.build_candidates(results, SETTINGS)
    assert cands, "synthetic video with bursts must yield candidates"
    assert len(cands) <= SETTINGS["preferred_clip_count"]

    first = cands[0]
    assert 0 <= first["start"] < first["end"] <= 40
    assert 12 <= first["duration"] <= 30
    assert 1 <= first["score"] <= 100
    # a real burst (t≈10 or t≈25) must be covered by some candidate
    covered = any(c["start"] <= t <= c["end"]
                  for c in cands for t in (10.5, 25.5))
    assert covered, f"burst moments not covered: {[(c['start'], c['end']) for c in cands]}"
    # reason strings are present for the UI
    assert first.get("reason")
    # ids + ranks assigned
    assert [c["id"] for c in cands] == [f"cand_{i:03d}" for i in range(1, len(cands) + 1)]


def test_dedupe_by_overlap():
    a = {"start": 10, "end": 40, "score": 80, "transcript": "alpha", "events": ["chase"]}
    b = {"start": 12, "end": 42, "score": 60, "transcript": "beta", "events": []}
    out = duplicate_detector.dedupe([b, a])
    assert len(out) == 1
    assert out[0]["score"] == 80
    assert "chase" in out[0]["events"]


def test_dedupe_by_transcript_similarity():
    t = "this police chase went completely insane they could not lose the cop"
    a = {"start": 0, "end": 30, "score": 70, "transcript": t, "events": []}
    b = {"start": 500, "end": 530, "score": 65, "transcript": t + " bro", "events": []}
    out = duplicate_detector.dedupe([a, b])
    assert len(out) == 1


def test_no_padding_when_weak():
    """A completely flat signal must produce zero candidates - never filler."""
    flat = [_chunk_result(0, 0, 600, bursts=None, hype=[])]
    cands = candidate_ranker.build_candidates(flat, SETTINGS)
    assert cands == []
