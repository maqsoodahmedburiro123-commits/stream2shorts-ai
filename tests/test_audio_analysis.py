"""Audio analysis on real synthetic audio: bursts must be detected, dead air mapped."""
import numpy as np

from app.pipeline import audio_analysis, chunk_manager


def test_bursts_detected(synth_video):
    pcm = chunk_manager.extract_audio_pcm(synth_video, sr=16000)
    res = audio_analysis.analyze_pcm(pcm, 16000, chunk_start=0.0)

    assert res["loudness"], "per-second loudness timeline must exist"
    assert len(res["loudness"]) >= 70  # 40 s at 0.5 s windows

    # bursts happen around t=10-14s and t=25-29s (volume envelope in conftest)
    burst_times = [s["t"] for s in res["energy_spikes"]]
    assert any(9 <= t <= 16 for t in burst_times), f"no burst near t=10: {burst_times}"
    assert any(24 <= t <= 31 for t in burst_times), f"no burst near t=25: {burst_times}"

    # the loud stretches should be flagged as sustained hype
    hype = [(s["t"], s["t_end"]) for s in res["sustained_hype"]]
    assert any(10 <= t <= 15 for t, _ in hype)

    # loudness of the burst section must exceed the quiet section by > 6 dB
    def db_at(t):
        for d in res["loudness"]:
            if abs(d["t"] - t) < 0.3:
                return d["db"]
        return -120

    assert db_at(12.0) - db_at(5.0) > 6.0


def test_dead_air_detection():
    sr = 16000
    silence = np.zeros(sr * 20, dtype=np.float32)
    tone = 0.4 * np.sin(2 * np.pi * 440 * np.arange(sr * 5) / sr).astype(np.float32)
    x = np.concatenate([tone, silence, tone])
    import struct
    pcm = struct.pack("<" + "h" * len(x), *(np.clip(x, -1, 1) * 32767).astype(np.int16))
    res = audio_analysis.analyze_pcm(pcm, sr, chunk_start=0)
    assert res["dead_air"], "20 s of silence must be flagged as dead air"
    assert res["dead_air"][0]["t"] >= 4.0
