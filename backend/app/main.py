"""Stream2Shorts AI - FastAPI application and REST API.

Mobile-first API consumed by the Next.js PWA. All state is local (SQLite +
filesystem); optional Gemini / Pexels keys are stored locally only.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from . import config, worker
from .job_store import JobStore
from .pipeline import chunk_manager, downloader, hooks as hooks_mod, media_probe
from .pipeline.thumbnail import generate as generate_thumb
from .schemas import (CreateProjectRequest, KeysRequest, QCRequest, RenderRequest,
                      SettingsUpdate, StorageUpdateRequest, YouTubeRequest)
from .security import (RateLimiter, SecurityError, safe_join, validate_upload,
                       validate_youtube_url, ff_filter_path)

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("stream2shorts.api")

app = FastAPI(title=config.APP_NAME, version=config.VERSION, docs_url="/docs")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS if config.CORS_ORIGINS != ["*"] else ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = JobStore()
limiter = RateLimiter(config.RATE_LIMIT_PER_MIN)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def rate_limit(request: Request, bucket: str = "api") -> None:
    if not limiter.allow(f"{client_ip(request)}:{bucket}"):
        raise HTTPException(429, "Too many requests - slow down a little.")


@app.exception_handler(SecurityError)
async def security_error_handler(_req: Request, exc: SecurityError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.on_event("startup")
def _startup() -> None:
    config.ensure_dirs()


# --------------------------------------------------------------------- meta
@app.get("/healthz")
def healthz():
    from .pipeline import transcriber, visual_analysis
    return {
        "app": config.APP_NAME,
        "version": config.VERSION,
        "notice": config.COPYRIGHT_NOTICE,
        "capabilities": {
            "transcription": transcriber.is_available(),
            "opencv": visual_analysis.HAS_CV2,
            "ffmpeg": shutil.which("ffmpeg") is not None,
            "gemini_key": bool(store.get_kv("gemini_api_key") or config.GOOGLE_API_KEY),
            "pexels_key": bool(store.get_kv("pexels_api_key") or config.PEXELS_API_KEY),
        },
    }


@app.get("/api/notice")
def notice():
    return {"notice": config.COPYRIGHT_NOTICE,
            "download_blocked_message": config.DOWNLOAD_BLOCKED_MSG}


@app.get("/api/stats")
def stats():
    return store.stats()


# ------------------------------------------------------------------ projects
@app.post("/api/projects")
def create_project(req: CreateProjectRequest):
    s = req.settings.model_dump()
    if s["chunk_minutes"] not in config.CHUNK_CHOICES_MIN:
        s["chunk_minutes"] = config.DEFAULT_CHUNK_MINUTES
    if s["min_clip_seconds"] >= s["max_clip_seconds"]:
        s["min_clip_seconds"] = max(8, s["max_clip_seconds"] - 10)
    p = store.create_project(req.title, "pending", s, game=req.game)
    return {**p, "notice": config.COPYRIGHT_NOTICE}


@app.get("/api/projects")
def list_projects():
    return store.list_projects()


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    done, total = store.chunk_count(pid)
    p["chunks"] = {"done": done, "total": total}
    p["candidates"] = store.get_candidates(pid)
    p["notice"] = config.COPYRIGHT_NOTICE
    p["working"] = worker.workers_alive(pid)
    return p


@app.delete("/api/projects/{pid}")
def delete_project(pid: str, purge_files: bool = Query(default=False)):
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    worker.cancel(store, pid)
    store.delete_project(pid)
    if purge_files:
        for d in (config.WORK_DIR / pid, config.EXPORTS_DIR / pid):
            shutil.rmtree(d, ignore_errors=True)
        src = p.get("source_path")
        if src and Path(src).exists() and config.SOURCES_DIR in Path(src).parents:
            Path(src).unlink(missing_ok=True)
    return {"deleted": pid}


# ------------------------------------------------------------- source attach
def _reset_for_new_source(pid: str) -> None:
    store.clear_chunks(pid)
    store.save_candidates(pid, [])


@app.post("/api/projects/{pid}/youtube")
def attach_youtube(pid: str, req: YouTubeRequest, request: Request):
    rate_limit(request, "youtube")
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    if worker.workers_alive(pid):
        raise HTTPException(409, "A job is already running for this project.")
    vid = validate_youtube_url(req.url)
    url = f"https://www.youtube.com/watch?v={vid}"
    _reset_for_new_source(pid)
    store.update_project(pid, source="youtube", youtube_url=url, source_path=None)
    started = worker.start_analysis(store, store.get_project(pid))
    return {"ok": True, "video_id": vid, "started": started,
            "notice": config.COPYRIGHT_NOTICE}


@app.post("/api/projects/{pid}/upload")
async def upload_video(pid: str, request: Request, file: UploadFile = File(...)):
    rate_limit(request, "upload")
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    if worker.workers_alive(pid):
        raise HTTPException(409, "A job is already running for this project.")

    limit_mb = int(store.get_kv("max_upload_mb") or config.MAX_UPLOAD_MB)
    dest = config.UPLOADS_DIR / f"{pid}{Path(file.filename or 'video.mp4').suffix.lower()}"
    size = 0
    head = b""
    try:
        with dest.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                if not head:
                    head = chunk[:64]
                size += len(chunk)
                if size > limit_mb * 1024 * 1024:
                    raise SecurityError(
                        f"Upload exceeds the configured limit of {limit_mb} MB.")
                out.write(chunk)
    finally:
        await file.close()

    validate_upload(file.filename or "", size, head)
    store.update_project(pid, source="upload", source_path=str(dest))
    try:
        info = media_probe.probe(dest)
        max_h = float(store.get_kv("max_duration_h") or config.MAX_DURATION_H)
        if info.duration > max_h * 3600:
            dest.unlink(missing_ok=True)
            raise SecurityError(
                f"Video is longer than the configured limit of {max_h:g} hours.")
        _reset_for_new_source(pid)
    except media_probe.ProbeError as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, f"Not a playable video: {exc}")
    started = worker.start_analysis(store, store.get_project(pid))
    return {"ok": True, "size_bytes": size, "duration": info.duration,
            "started": started, "notice": config.COPYRIGHT_NOTICE}


@app.post("/api/projects/{pid}/broll")
async def upload_broll(pid: str, request: Request, file: UploadFile = File(...)):
    rate_limit(request, "broll")
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    dest_dir = config.WORK_DIR / pid / "broll"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for old in dest_dir.glob("uploaded_*"):
        old.unlink(missing_ok=True)
    ext = Path(file.filename or "broll.mp4").suffix.lower() or ".mp4"
    if ext not in (".mp4", ".mov", ".webm", ".mkv"):
        raise SecurityError("B-roll must be mp4/mov/webm/mkv.")
    dest = dest_dir / f"uploaded_{int(time.time())}{ext}"
    size = 0
    head = b""
    with dest.open("wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            if not head:
                head = chunk[:64]
            size += len(chunk)
            if size > config.MAX_BROLL_MB * 1024 * 1024:
                raise SecurityError(f"B-roll must be under {config.MAX_BROLL_MB} MB.")
            out.write(chunk)
    validate_upload(file.filename or "broll.mp4", size, head)
    return {"ok": True, "size_bytes": size}


# ------------------------------------------------------------------ job flow
@app.post("/api/projects/{pid}/analyze")
def analyze(pid: str, request: Request):
    rate_limit(request, "analyze")
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    if worker.workers_alive(pid):
        return {"ok": True, "already_running": True}
    if not p.get("source_path") and not p.get("youtube_url"):
        raise HTTPException(400, "Attach a YouTube URL or upload a video first.")
    started = worker.start_analysis(store, p)
    return {"ok": started, "started": started}


@app.post("/api/projects/{pid}/cancel")
def cancel_job(pid: str, request: Request):
    rate_limit(request, "cancel")
    if not store.get_project(pid):
        raise HTTPException(404, "Project not found")
    stopped = worker.cancel(store, pid)
    return {"ok": True, "was_running": stopped}


@app.post("/api/projects/{pid}/resume")
def resume_job(pid: str, request: Request):
    rate_limit(request, "resume")
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    started = worker.resume(store, pid)
    return {"ok": bool(started), "started": started}


@app.get("/api/projects/{pid}/status")
def status(pid: str):
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    done, total = store.chunk_count(pid)
    return {
        "id": pid, "status": p["status"], "stage": p["stage"],
        "stage_message": p["stage_message"], "stage_progress": p["stage_progress"],
        "error": p["error"], "chunks": {"done": done, "total": total},
        "working": worker.workers_alive(pid),
        "candidates_ready": len(store.get_candidates(pid)) > 0,
    }


@app.get("/api/projects/{pid}/candidates")
def candidates(pid: str):
    if not store.get_project(pid):
        raise HTTPException(404, "Project not found")
    return {"candidates": store.get_candidates(pid)}


@app.get("/api/candidates/{cid}/preview.jpg")
def candidate_preview(cid: str):
    c = store.get_candidate(cid)
    if not c:
        raise HTTPException(404, "Candidate not found")
    pid = c.get("project_id") or ""
    p = store.get_project(pid)
    if not p or not p.get("source_path"):
        raise HTTPException(404, "Source not available")
    t = float(c["start"]) + float(c.get("duration", 30)) * 0.45
    out = config.WORK_DIR / f"preview_{cid}.jpg"
    if not out.exists():
        try:
            generate_thumb(Path(p["source_path"]), t, out, "", "", 405, 720)
        except Exception as exc:
            raise HTTPException(500, f"Preview failed: {exc}")
    return FileResponse(out, media_type="image/jpeg")


# ------------------------------------------------------------------- render
@app.post("/api/projects/{pid}/render")
def render_selected(pid: str, req: RenderRequest, request: Request):
    rate_limit(request, "render")
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    if worker.workers_alive(pid):
        raise HTTPException(409, "A job is already running for this project.")
    if not p.get("source_path"):
        raise HTTPException(400, "No source video for this project yet.")
    known = {c["id"] for c in store.get_candidates(pid)}
    chosen = [c for c in req.candidate_ids if c in known]
    if not chosen:
        raise HTTPException(400, "None of the selected candidates exist.")
    opts = req.model_dump(exclude_none=True)
    opts.pop("candidate_ids", None)
    started = worker.start_render(store, pid, chosen, opts)
    return {"ok": bool(started), "started": started, "clips": len(chosen)}


@app.get("/api/projects/{pid}/exports")
def project_exports(pid: str):
    if not store.get_project(pid):
        raise HTTPException(404, "Project not found")
    exps = _with_download_urls(store.get_exports(pid))
    return {"exports": exps}


@app.get("/api/exports")
def all_exports():
    return {"exports": _with_download_urls(store.all_exports())}


@app.post("/api/exports/{eid}/qc")
def qc(eid: str, req: QCRequest):
    found = None
    for e in store.all_exports():
        if e["id"] == eid:
            found = e
            break
    if not found:
        raise HTTPException(404, "Export not found")
    new_status = "approved" if req.decision == "approve" else "vetoed"
    files = dict(found["files"])
    meta = dict(found["meta"])
    meta["qc"] = new_status
    store.update_export(eid, status=new_status, files_json=files, meta_json=meta)
    return {"ok": True, "status": new_status}


@app.post("/api/projects/{pid}/zip")
def zip_project(pid: str, request: Request):
    rate_limit(request, "zip")
    from .pipeline.export_manager import build_zip
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    exps = store.get_exports(pid)
    rendered = [e for e in exps if e["status"] in ("rendered", "approved", "vetoed")]
    if not rendered:
        raise HTTPException(400, "No rendered clips to bundle yet.")
    out = config.EXPORTS_DIR / pid / "stream2shorts_bundle.zip"
    build_zip(p, exps, out)
    rel = out.relative_to(config.EXPORTS_DIR).as_posix()
    return {"ok": True, "download_url": f"/api/download/{rel}",
            "clips": len(rendered)}


@app.get("/api/download/{file_path:path}")
def download(file_path: str):
    """Safe download endpoint for any produced artifact (mp4/srt/jpg/json/zip)."""
    try:
        target = safe_join(config.EXPORTS_DIR, file_path)
    except SecurityError:
        raise HTTPException(400, "Unsafe download path.")
    if not target.exists() or not target.is_file():
        raise HTTPException(404, "File not found.")
    media_type = {
        ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
        ".mkv": "video/x-matroska", ".srt": "application/x-subrip",
        ".ass": "text/plain", ".jpg": "image/jpeg", ".json": "application/json",
        ".zip": "application/zip",
    }.get(target.suffix.lower(), "application/octet-stream")
    return FileResponse(target, media_type=media_type,
                        filename=target.name)


@app.delete("/api/projects/{pid}/chunks")
def purge_chunks(pid: str):
    """Explicit cleanup of chunk intermediates (frees the most disk space)."""
    if not store.get_project(pid):
        raise HTTPException(404, "Project not found")
    n = chunk_manager.cleanup_chunks(config.WORK_DIR / pid)
    return {"ok": True, "removed": n}


# ------------------------------------------------------------------ settings
@app.get("/api/settings")
def get_settings():
    def kv(k, d):
        v = store.get_kv(k)
        return v if v is not None else d
    return {
        "chunk_minutes": int(kv("chunk_minutes", config.DEFAULT_CHUNK_MINUTES)),
        "whisper_model": kv("whisper_model", config.WHISPER_MODEL),
        "resolution": kv("resolution", "1080x1920"),
        "caption_style": kv("caption_style", "karaoke"),
        "broll_mode": kv("broll_mode", "none"),
        "max_upload_mb": int(kv("max_upload_mb", config.MAX_UPLOAD_MB)),
        "max_duration_h": float(kv("max_duration_h", config.MAX_DURATION_H)),
        "notice": config.COPYRIGHT_NOTICE,
    }


@app.post("/api/settings")
def set_settings(req: SettingsUpdate):
    for k, v in req.model_dump(exclude_none=True).items():
        store.set_kv(k, str(v))
    return get_settings()


# ---------------------------------------------------------------------- keys
def _mask(key: str | None) -> str | None:
    if not key:
        return None
    return f"{key[:4]}…{key[-4:]}" if len(key) > 8 else "…"


@app.get("/api/keys")
def get_keys():
    return {
        "gemini_api_key": _mask(store.get_kv("gemini_api_key")),
        "pexels_api_key": _mask(store.get_kv("pexels_api_key")),
        "gemini_from_env": bool(config.GOOGLE_API_KEY),
        "pexels_from_env": bool(config.PEXELS_API_KEY),
        "note": "Keys are stored locally in this machine's SQLite database only. "
                "They are optional - the app works fully without them.",
    }


@app.post("/api/keys")
def set_keys(req: KeysRequest):
    if req.gemini_api_key is not None:
        if req.gemini_api_key.strip() == "":
            store.delete_kv("gemini_api_key")
        else:
            store.set_kv("gemini_api_key", req.gemini_api_key.strip())
    if req.pexels_api_key is not None:
        if req.pexels_api_key.strip() == "":
            store.delete_kv("pexels_api_key")
        else:
            store.set_kv("pexels_api_key", req.pexels_api_key.strip())
    return get_keys()


# ------------------------------------------------------------------- storage
def _drive_list() -> list[dict]:
    """Free/total space per drive (Windows) or root (Linux/macOS)."""
    drives = []
    if os.name == "nt":
        import string
        for letter in string.ascii_uppercase:
            root = f"{letter}:\\"
            if os.path.exists(root):
                try:
                    u = shutil.disk_usage(root)
                    drives.append({"path": root,
                                   "free_gb": round(u.free / 1024**3, 1),
                                   "total_gb": round(u.total / 1024**3, 1)})
                except OSError:
                    continue
    else:
        try:
            u = shutil.disk_usage("/")
            drives.append({"path": "/",
                           "free_gb": round(u.free / 1024**3, 1),
                           "total_gb": round(u.total / 1024**3, 1)})
        except OSError:
            pass
    return drives


def _env_file() -> Path:
    """backend/.env - read/written so the chosen storage survives restarts."""
    return Path(__file__).resolve().parents[1] / ".env"


def _env_file_value(key: str) -> str:
    envp = _env_file()
    if not envp.exists():
        return ""
    for line in envp.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if s.startswith(f"{key}="):
            return s.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _write_env_value(key: str, value: str) -> bool:
    envp = _env_file()
    lines = envp.read_text(encoding="utf-8", errors="ignore").splitlines() if envp.exists() else []
    out, found = [], False
    for line in lines:
        if line.strip().startswith(f"{key}="):
            out.append(f"{key}={value}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key}={value}")
    try:
        envp.write_text("\n".join(out) + "\n", encoding="utf-8")
        return True
    except OSError:
        return False


@app.get("/api/storage")
def storage_info():
    """Current storage location, how it was set, and free space per drive."""
    free_gb = None
    try:
        free_gb = round(shutil.disk_usage(config.DATA_DIR).free / 1024**3, 1)
    except OSError:
        pass
    if os.environ.get("S2S_DATA_DIR"):
        source = "environment variable"
    elif _env_file_value("S2S_DATA_DIR"):
        source = ".env file"
    else:
        source = "default (repo/data)"
    return {
        "current": str(config.DATA_DIR),
        "source": source,
        "free_gb": free_gb,
        "drives": _drive_list(),
        "default_dir": str(config.REPO_ROOT / "data"),
        "notice": config.COPYRIGHT_NOTICE,
    }


@app.post("/api/storage")
def storage_update(req: StorageUpdateRequest, request: Request):
    """Pick a new storage folder, optionally copy existing data into it.

    The choice is persisted (Windows user env var via setx + backend/.env) and
    takes effect the next time the backend starts. The running process keeps
    using the old folder until then - SQLite handles must not move under it.
    """
    rate_limit(request, "storage")
    raw = req.path.strip().strip('"').strip("'")
    if not raw:
        raise HTTPException(400, "Please enter a folder path.")
    new_dir = Path(raw).expanduser()
    if not new_dir.is_absolute():
        raise HTTPException(400, "Please enter a full path, e.g. D:\\Stream2ShortsData")
    try:
        new_dir = new_dir.resolve()
    except OSError as exc:
        raise HTTPException(400, f"Cannot use this path: {exc}")
    old_dir = Path(config.DATA_DIR).resolve()
    if new_dir == old_dir:
        return {"ok": True, "path": str(new_dir), "moved_items": 0,
                "setx_done": None, "restart_required": False,
                "message": "This folder is already the storage location.",
                "notice": config.COPYRIGHT_NOTICE}
    if old_dir in new_dir.parents or new_dir in old_dir.parents:
        raise HTTPException(400, "Choose a folder outside the current data folder.")
    busy = [p["id"] for p in store.list_projects() if worker.workers_alive(p["id"])]
    if busy:
        raise HTTPException(409, "A job is still running. Cancel it or let it finish, then try again.")
    try:
        new_dir.mkdir(parents=True, exist_ok=True)
        probe = new_dir / ".s2s_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        raise HTTPException(400, f"Cannot use this folder: {exc}")

    moved = 0
    if req.move_data and old_dir.exists():
        for item in old_dir.iterdir():
            target = new_dir / item.name
            try:
                if item.is_dir():
                    shutil.copytree(item, target, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, target)
                moved += 1
            except OSError:
                continue

    env_written = _write_env_value("S2S_DATA_DIR", str(new_dir))
    setx_done = None
    if os.name == "nt":
        try:
            r = subprocess.run(["setx", "S2S_DATA_DIR", str(new_dir)],
                               capture_output=True, text=True, timeout=20)
            setx_done = r.returncode == 0
        except Exception:
            setx_done = False

    return {
        "ok": True,
        "path": str(new_dir),
        "moved_items": moved,
        "env_file_written": env_written,
        "setx_done": setx_done,
        "restart_required": True,
        "message": ("Storage saved. Close both app windows and run start-windows.bat "
                    f"again - the app will then write into {new_dir}."),
        "notice": config.COPYRIGHT_NOTICE,
    }


# -------------------------------------------------------------------- helper
def _with_download_urls(exports: list[dict]) -> list[dict]:
    out = []
    for e in exports:
        e = dict(e)
        files = {}
        for kind, path in (e.get("files") or {}).items():
            try:
                rel = Path(path).relative_to(config.EXPORTS_DIR).as_posix()
                files[kind] = {"name": Path(path).name,
                               "url": f"/api/download/{rel}"}
            except ValueError:
                files[kind] = {"name": Path(path).name, "url": None}
        e["files"] = files
        out.append(e)
    return out
