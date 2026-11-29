"""Export packaging: metadata JSON, SRT, thumbnail, MP4, QC status, and the
final "Download All as ZIP" bundle. Vetoed clips are excluded from the ZIP."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Iterable

from .. import config
from .hooks import filename_for


def write_meta_json(meta: dict, candidate: dict, project: dict, out_path: Path) -> Path:
    payload = {
        "app": config.APP_NAME,
        "version": config.VERSION,
        "notice": config.COPYRIGHT_NOTICE,
        "project": {
            "id": project.get("id"),
            "title": project.get("title"),
            "game": project.get("game"),
            "source": project.get("source"),
        },
        "clip": {
            "source_start": candidate.get("start"),
            "source_end": candidate.get("end"),
            "duration_s": candidate.get("duration"),
            "score": candidate.get("score"),
            "scores": candidate.get("scores"),
            "events": candidate.get("events"),
            "reason": candidate.get("reason"),
            "labels": {"video": meta.get("source_label", "source"),
                       "broll_credit": (candidate.get("broll") or {}).get("credit")},
        },
        "posting": {k: meta.get(k) for k in
                    ("hook", "title", "description", "hashtags", "filename", "thumbnail_text")},
        "quality_control": meta.get("qc", "pending"),
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path


def build_zip(project: dict, exports: Iterable[dict], out_zip: Path) -> Path:
    """Zip every exported clip that passed QC (falls back to all pending when
    the user has not approved anything yet, so downloads never come back empty)."""
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    files: list[tuple[Path, str]] = []
    approved = [e for e in exports if e.get("status") == "approved"]
    chosen = approved if approved else [e for e in exports if e.get("status") == "rendered"]
    for e in chosen:
        for fname, path in (e.get("files") or {}).items():
            p = Path(path)
            if p.exists():
                files.append((p, f"{Path(e['files'].get('mp4', out_zip.stem)).stem}/{fname}"))
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        readme = (
            f"{config.APP_NAME}\n\n{config.COPYRIGHT_NOTICE}\n\n"
            f"Project: {project.get('title')}\n"
            f"Clips in this bundle: {len(chosen)}\n"
            "Each folder contains: vertical MP4, SRT captions, thumbnail JPG and metadata.json "
            "(hook, title, description, hashtags, source timestamps, quality scores).\n"
        )
        z.writestr("README.txt", readme)
        for p, arc in files:
            z.write(p, arc)
    return out_zip


def safe_export_name(meta: dict, candidate: dict) -> str:
    return meta.get("filename") or filename_for(meta.get("hook") or "clip", candidate.get("start", 0))
