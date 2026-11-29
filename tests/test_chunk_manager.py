"""Chunk planning + splitting + probe tests with a real synthetic video."""
import pytest

from app.pipeline import chunk_manager, media_probe
from app.pipeline.media_probe import ProbeError


class TestPlan:
    def test_exact_multiple(self):
        plan = chunk_manager.plan_chunks(1800, 15)
        assert len(plan) == 2
        assert plan[0] == (0.0, 900.0)
        assert plan[1] == (900.0, 1800.0)

    def test_remainder(self):
        plan = chunk_manager.plan_chunks(1000, 5)
        assert plan[-1][1] == 1000.0
        assert all(b - a <= 300.0 for a, b in plan)

    def test_thirty_hours(self):
        plan = chunk_manager.plan_chunks(30 * 3600, 60)
        assert len(plan) == 30
        total = sum(b - a for a, b in plan)
        assert abs(total - 30 * 3600) < 1e-6

    def test_resume_plan_skips_done(self):
        plan = chunk_manager.plan_chunks(1800, 15)
        resume = chunk_manager.resume_plan(1800, 15, done_idx=[0])
        assert resume == [plan[1]]


class TestProbe:
    def test_probe_synthetic(self, synth_video):
        info = media_probe.probe(synth_video)
        assert 38 <= info.duration <= 42
        assert info.width == 1280
        assert info.height == 720
        assert info.fps > 25
        assert info.has_audio

    def test_probe_missing_file(self):
        with pytest.raises(ProbeError):
            media_probe.probe("/nonexistent/file.mp4")


class TestSplit:
    def test_split_chunk(self, synth_video, tmp_path):
        out = tmp_path / "chunk_000.mp4"
        chunk_manager.split_chunk(synth_video, 5.0, 20.0, out)
        info = media_probe.probe(out)
        assert 14.0 <= info.duration <= 17.0

    def test_disk_precheck(self, synth_video):
        info = media_probe.probe(synth_video)
        pre = media_probe.disk_precheck(info.duration, info.bitrate_bps or 2_000_000)
        assert pre["ok"] is True
        assert pre["free_gb"] > pre["needed_gb"]

    def test_audio_extract(self, synth_video):
        import numpy as np
        pcm = chunk_manager.extract_audio_pcm(synth_video, sr=16000)
        x = np.frombuffer(pcm, dtype=np.int16).astype("float32") / 32768.0
        assert len(x) > 16000 * 30  # at least 30 s of audio
        assert float(np.abs(x).max()) > 0.1  # non-silent
