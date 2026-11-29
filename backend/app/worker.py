"""Background pipeline orchestrator.

Stages: downloading -> splitting -> transcribing -> detecting -> ranking ->
awaiting_selection -> (user picks) -> rendering -> complete.

- Every completed chunk is persisted (SQLite) so a cancelled/interrupted job
  resumes from the last completed chunk, never from zero.
- Cancel is checked between chunks and between renders; running ffmpeg
  processes are killed.
- Transcription is optional: without faster-whisper the pipeline continues on
  audio + visual signals and records a clear warning.
"""
from __future__ import annotations

import logging
import threading
import time
import traceback
from pathlib import Path
from typing import Optional

from . import config, job_store
from .pipeline import (audio_analysis, broll, candidate_ranker, captions,
                       chunk_manager, downloader, export_manager, hooks,
                       media_probe, renderer, thumbnail, transcriber,
                       visual_analysis)

log = logging.getLogger("stream2shorts.worker")

STAGES = ["downloading", "splitting", "transcribing", "detecting", "ranking",
          "awaiting_selection", "rendering", "complete"]

_workers: dict[str, "AnalysisWorker"] = {}
_render_workers: dict[str, "RenderWorker"] = {}
_lock = threading.Lock()


def start_analysis(store: job_store.JobStore, project: dict) -> bool:
    pid = project["id"]
    with _lock:
        w = _workers.get(pid)
        if w and w.is_alive():
            return False
        w = AnalysisWorker(store, pid)
        _workers[pid] = w
        w.start()
    return True


def cancel(store: job_store.JobStore, pid: str) -> bool:
    stopped = False
    with _lock:
        w = _workers.get(pid)
        if w and w.is_alive():
            w.cancel_event.set()
            stopped = True
        r = _render_workers.get(pid)
        if r and r.is_alive():
            r.cancel_event.set()
            stopped = True
    renderer.kill_running(pid)
    if stopped:
        store.set_stage(pid, "cancelled", "Job cancelled. You can resume at any time.",
                        status="cancelled")
    return stopped


def resume(store: job_store.JobStore, pid: str) -> bool:
    p = store.get_project(pid)
    if not p:
        return False
    if p["stage"] in ("rendering",):
        return start_render(store, pid, [c["id"] for c in store.selected_candidates(pid)])
    return start_analysis(store, p)


def start_render(store: job_store.JobStore, pid: str, candidate_ids: list[str],
                 options: Optional[dict] = None) -> bool:
    with _lock:
        w = _render_workers.get(pid)
        if w and w.is_alive():
            return False
        w = RenderWorker(store, pid, candidate_ids, options or {})
        _render_workers[pid] = w
        w.start()
    return True


def workers_alive(pid: str) -> bool:
    with _lock:
        w = _workers.get(pid)
        r = _render_workers.get(pid)
    return bool((w and w.is_alive()) or (r and r.is_alive()))


class AnalysisWorker(threading.Thread):
    def __init__(self, store: job_store.JobStore, pid: str):
        super().__init__(daemon=True, name=f"analysis-{pid}")
        self.store = store
        self.pid = pid
        self.cancel_event = threading.Event()

    def _progress(self, stage: str, pct: float, msg: str, status: str | None = None) -> None:
        self.store.set_stage(self.pid, stage, msg, progress=float(max(0.0, min(1.0, pct))),
                             status=status)

    def run(self) -> None:
        try:
            self._run()
        except Exception as exc:  # noqa: BLE001
            log.error("analysis failed for %s: %s\n%s", self.pid, exc, traceback.format_exc())
            p = self.store.get_project(self.pid)
            if p:
                self.store.set_stage(self.pid, p["stage"], "Pipeline error",
                                     error=str(exc)[:500], status="failed")

    def _run(self) -> None:
        store, pid = self.store, self.pid
        project = store.get_project(pid)
        if not project:
            return
        settings = project.get("settings") or {}
        store.set_stage(pid, "downloading", "Preparing source…", 0.0, status="processing")

        # ---------- 1. source ----------
        source_path: Optional[Path] = None
        if project.get("source") == "youtube":
            if not project.get("source_path") or not Path(project["source_path"]).exists():
                url = project.get("youtube_url") or ""
                try:
                    path, title = downloader.download_youtube(
                        url, config.SOURCES_DIR,
                        progress_cb=lambda s, p, m: self._progress("downloading", p or 0.05, m),
                    )
                except RuntimeError as exc:
                    store.set_stage(pid, "downloading", str(exc), error=str(exc), status="failed")
                    return
                project = store.get_project(pid)
                if not project:
                    return  # project was deleted while downloading
                store.update_project(pid, source_path=str(path),
                                     title=title if title else project["title"])
                store.set_stage(pid, "downloading", "Download complete", 1.0)
            source_path = Path(store.get_project(pid)["source_path"])
        else:
            source_path = Path(project.get("source_path") or "")
            if not source_path.exists():
                store.set_stage(pid, "downloading", "Uploaded file is missing",
                                error="uploaded file missing", status="failed")
                return

        if self.cancel_event.is_set():
            return

        # ---------- 2. probe + disk precheck ----------
        try:
            media = media_probe.probe(source_path)
        except Exception as exc:
            store.set_stage(pid, "splitting", f"Could not read video: {exc}",
                            error=str(exc)[:300], status="failed")
            return
        store.set_metadata(pid, {"media": media.as_dict()})
        pre = media_probe.disk_precheck(media.duration, media.bitrate_bps)
        if not pre["ok"]:
            store.set_stage(pid, "splitting", pre["message"], error=pre["message"],
                            status="failed")
            return

        # ---------- 3. plan chunks ----------
        plan = chunk_manager.plan_chunks(media.duration, int(settings.get("chunk_minutes", 15)))
        store.plan_chunks(pid, plan)
        project_dir = config.WORK_DIR / pid
        project_dir.mkdir(parents=True, exist_ok=True)

        transcript_available = transcriber.is_available()
        warnings: list[str] = []
        if not transcript_available:
            warnings.append(
                "faster-whisper is not installed - speech is skipped, moments come from "
                "audio + visual signals only. Install it for transcript-based detection."
            )

        total = len(plan)
        done_results = store.chunk_results(pid)
        results_by_idx = {r["idx"]: r for r in done_results}

        for i, (start, end) in enumerate(plan):
            if self.cancel_event.is_set():
                return
            if i in results_by_idx:
                continue
            base = i / max(1, total)
            frac = 0.9 / max(1, total)

            # ---- split
            self._progress("splitting", base + frac * 0.10, f"Splitting chunk {i+1}/{total}")
            chunk_path = chunk_manager.split_chunk(
                source_path, start, end, project_dir / f"chunk_{i:03d}.mp4")

            # ---- transcribe
            chunk_result: dict = {"idx": i, "warnings": []}
            if transcript_available:
                self._progress("transcribing", base + frac * 0.35,
                               f"Transcribing chunk {i+1}/{total}")
                try:
                    want_english = (settings.get("caption_language", "en") == "en")
                    tr = transcriber.transcribe_audio(
                        str(chunk_path), language=settings.get("language", "auto"),
                        translate_to_english=bool(want_english))
                    chunk_result["transcript"] = tr
                except transcriber.TranscriberUnavailable:
                    warnings.append("Transcription stopped being available mid-run.")
                except Exception as exc:  # noqa: BLE001
                    chunk_result.setdefault("warnings", []).append(f"transcribe: {exc}")
            else:
                chunk_result["transcript"] = None

            # ---- audio
            self._progress("transcribing", base + frac * 0.75, f"Analyzing audio {i+1}/{total}")
            try:
                pcm = chunk_manager.extract_audio_pcm(chunk_path, sr=16000)
                chunk_result["audio"] = audio_analysis.analyze_pcm(pcm, 16000, chunk_start=start)
            except Exception as exc:  # noqa: BLE001
                chunk_result["audio"] = {}
                chunk_result["warnings"].append(f"audio analysis: {exc}")

            # ---- visual
            self._progress("splitting", base + frac * 0.95,
                           f"Analyzing video frames {i+1}/{total}")
            chunk_result["visual"] = visual_analysis.analyze(str(chunk_path), chunk_start=start)
            chunk_result["chunk_file"] = str(chunk_path)
            store.mark_chunk_done(pid, i, chunk_result)
            self._progress("splitting", base + frac, f"Chunk {i+1}/{total} complete")

        if self.cancel_event.is_set():
            return

        # ---------- 4. detect + rank (pure CPU on stored signals) ----------
        results = store.chunk_results(pid)
        self._progress("detecting", 0.92, "Detecting moments…")
        cand = candidate_ranker.build_candidates(results, settings)
        self._progress("ranking", 0.97, f"Ranking {len(cand)} candidates…")

        # attach metadata (hook/title/etc.) so the UI can show everything at once
        gemini_key = store.get_kv("gemini_api_key") or config.GOOGLE_API_KEY or None
        all_words: list[dict] = []
        for c in results:
            for seg in (c.get("transcript") or {}).get("segments") or []:
                for w in seg.get("words") or []:
                    all_words.append({
                        "start": float(w.get("start", 0)) + float(c.get("start", 0.0)),
                        "end": float(w.get("end", 0)) + float(c.get("start", 0.0)),
                        "word": w.get("word", ""),
                    })
        for c in cand:
            c["words"] = [w for w in all_words if c["start"] <= w["start"] <= c["end"]]
            meta = hooks.build_metadata(c, store.get_project(pid) or {}, gemini_key)
            c["meta"] = meta
            c["crop_mode"] = settings.get("crop_mode", "smart")
        # globally unique, project-scoped ids (candidate ids are used in URLs)
        for i, c in enumerate(cand, start=1):
            c["id"] = f"{pid}_c{i:02d}"
            c["rank"] = i

        store.save_candidates(pid, cand)
        store.set_metadata(pid, {"media": media.as_dict(), "warnings": warnings,
                                 "transcription": transcript_available})
        if cand:
            store.set_stage(pid, "awaiting_selection",
                            f"{len(cand)} strong moment(s) found. Review and pick your clips.",
                            1.0, status="awaiting_selection")
        else:
            store.set_stage(pid, "awaiting_selection",
                            "No strong moments found in this video. Try different settings "
                            "or a more eventful video.", 1.0, status="awaiting_selection")


class RenderWorker(threading.Thread):
    def __init__(self, store: job_store.JobStore, pid: str, candidate_ids: list[str],
                 options: dict):
        super().__init__(daemon=True, name=f"render-{pid}")
        self.store = store
        self.pid = pid
        self.candidate_ids = candidate_ids
        self.options = options
        self.cancel_event = threading.Event()

    def run(self) -> None:
        try:
            self._run()
        except Exception as exc:  # noqa: BLE001
            log.error("render failed for %s: %s", self.pid, exc, traceback.format_exc())
            p = self.store.get_project(self.pid)
            if p:
                self.store.set_stage(self.pid, "rendering", "Render error",
                                     error=str(exc)[:500], status="failed")

    def _run(self) -> None:
        store, pid = self.store, self.pid
        project = store.get_project(pid)
        if not project:
            return
        settings = project.get("settings") or {}
        options = {**settings, **self.options}
        store.set_stage(pid, "rendering", "Rendering selected clips…", 0.0,
                        status="rendering")
        store.set_selected(pid, self.candidate_ids)

        cands = [c for c in store.get_candidates(pid) if c["id"] in set(self.candidate_ids)]
        if not cands:
            store.set_stage(pid, "rendering", "Nothing selected to render.",
                            error="no candidates selected", status="failed")
            return

        source_path = Path(project["source_path"])
        media = media_probe.probe(source_path)  # cheap; metadata only

        project_dir = config.WORK_DIR / pid
        exports_dir = config.EXPORTS_DIR / pid
        exports_dir.mkdir(parents=True, exist_ok=True)

        # all transcript words for caption generation
        all_words: list[dict] = []
        for c in store.chunk_results(pid):
            for seg in (c.get("transcript") or {}).get("segments") or []:
                for w in seg.get("words") or []:
                    all_words.append({
                        "start": float(w.get("start", 0)) + float(c.get("start", 0.0)),
                        "end": float(w.get("end", 0)) + float(c.get("start", 0.0)),
                        "word": w.get("word", ""),
                    })

        pexels_key = store.get_kv("pexels_api_key") or config.PEXELS_API_KEY or None
        total = len(cands)
        for i, cand in enumerate(cands):
            if self.cancel_event.is_set():
                return
            pct = i / total
            store.set_stage(pid, "rendering",
                            f"Rendering clip {i+1}/{total}: {cand['meta']['title'][:60]}",
                            pct)
            eid = store.create_export(pid, cand["id"], cand.get("meta") or {})
            files: dict[str, str] = {}
            try:
                w, h = (int(x) for x in (options.get("resolution") or "1080x1920").split("x"))

                # captions (word-accurate, karaoke or clean)
                caption_style = options.get("caption_style", "karaoke")
                cap = None
                if all_words and settings.get("caption_style", "karaoke") != "off":
                    ass_path = str(exports_dir / f"{cand['id']}.ass")
                    cap = captions.prepare_captions(
                        all_words, cand["start"], cand["end"], w, h,
                        ass_path, style=caption_style)
                    srt_path = exports_dir / f"{cand['id']}.srt"
                    srt_path.write_text(cap["srt"], encoding="utf-8")
                    files["srt"] = str(srt_path)

                # B-roll (optional, graceful)
                broll_ctx = broll.prepare_broll(cand, {**project, "settings": options},
                                                project_dir, pexels_key)
                if broll_ctx:
                    cand["broll"] = {"credit": broll_ctx["credit"]}

                focus_x = float(options.get("focus_x") or 0.5)
                out_mp4 = exports_dir / cand["meta"]["filename"]
                renderer.render_clip(project, cand, source_path, media, out_mp4,
                                     {**options, "focus_x": focus_x},
                                     broll_ctx=broll_ctx, ass_path=(cap or {}).get("ass_path"))
                files["mp4"] = str(out_mp4)

                thumb = thumbnail.generate(
                    source_path, cand["start"] + (cand["duration"] * 0.5),
                    exports_dir / f"{cand['id']}.jpg",
                    cand["meta"]["thumbnail_text"],
                    f"from {int(cand['start'] // 60)}:{int(cand['start'] % 60):02d}")
                files["jpg"] = str(thumb)

                meta_json = export_manager.write_meta_json(
                    cand["meta"], cand, project,
                    exports_dir / f"{cand['id']}.json")
                files["json"] = str(meta_json)

                store.update_export(eid, status="rendered", files=files,
                                    meta_json=cand["meta"])
            except Exception as exc:  # noqa: BLE001
                log.error("clip render failed: %s", exc)
                store.update_export(eid, status="failed",
                                    error=str(exc)[:400], files=files)

        store.set_stage(pid, "complete",
                        "All clips rendered. Review quality control, then download.",
                        1.0, status="complete")
