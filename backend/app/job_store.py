"""Persistent job + data store on SQLite (WAL). Survives restarts: completed
chunks, transcripts and ranked candidates are kept so a job can resume exactly
where it stopped. Every method opens its own short-lived connection, which makes
it safe to use from worker threads."""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  source TEXT NOT NULL,                -- 'youtube' | 'upload'
  youtube_url TEXT,
  source_path TEXT,
  game TEXT,
  status TEXT NOT NULL DEFAULT 'created',
  stage TEXT NOT NULL DEFAULT 'created',
  stage_message TEXT NOT NULL DEFAULT '',
  stage_progress REAL NOT NULL DEFAULT 0,
  error TEXT,
  settings_json TEXT NOT NULL DEFAULT '{}',
  metadata_json TEXT NOT NULL DEFAULT '{}',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
  project_id TEXT NOT NULL,
  idx INTEGER NOT NULL,
  start_s REAL NOT NULL,
  end_s REAL NOT NULL,
  done INTEGER NOT NULL DEFAULT 0,
  result_json TEXT,
  PRIMARY KEY (project_id, idx)
);
CREATE TABLE IF NOT EXISTS candidates (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  rank INTEGER NOT NULL DEFAULT 0,
  selected INTEGER NOT NULL DEFAULT 0,
  data_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exports (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  candidate_id TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',   -- pending|approved|vetoed|rendering|rendered|failed
  files_json TEXT NOT NULL DEFAULT '{}',
  meta_json TEXT NOT NULL DEFAULT '{}',
  error TEXT,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


def _now() -> float:
    return time.time()


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class JobStore:
    def __init__(self, db_path: Path | None = None):
        self.db_path = Path(db_path or config.DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._cx() as cx:
            cx.executescript(SCHEMA)

    @contextmanager
    def _cx(self):
        cx = sqlite3.connect(self.db_path, timeout=30)
        cx.execute("PRAGMA journal_mode=WAL")
        cx.execute("PRAGMA busy_timeout=30000")
        try:
            yield cx
            cx.commit()
        finally:
            cx.close()

    # ------------------------------------------------------------- projects
    def create_project(self, title: str, source: str, settings: dict,
                       youtube_url: str | None = None, game: str | None = None) -> dict:
        pid = _uid("prj")
        now = _now()
        with self._cx() as cx:
            cx.execute(
                "INSERT INTO projects (id,title,source,youtube_url,game,status,stage,"
                "settings_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (pid, title, source, youtube_url, game or "", "created", "created",
                 json.dumps(settings), now, now),
            )
        return self.get_project(pid)  # type: ignore[return-value]

    def get_project(self, pid: str) -> dict | None:
        with self._cx() as cx:
            row = cx.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        return self._project_row(row)

    def list_projects(self) -> list[dict]:
        with self._cx() as cx:
            rows = cx.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
        return [r for r in (self._project_row(x) for x in rows) if r]

    def update_project(self, pid: str, **fields: Any) -> None:
        allowed = {
            "title", "source", "youtube_url", "source_path", "game", "status", "stage",
            "stage_message", "stage_progress", "error", "settings_json", "metadata_json",
        }
        sets, vals = [], []
        for k, v in fields.items():
            if k not in allowed:
                raise ValueError(f"Cannot update project field {k}")
            sets.append(f"{k}=?")
            vals.append(v if isinstance(v, (int, float)) else json.dumps(v) if isinstance(v, dict) else v)
        sets.append("updated_at=?")
        vals.append(_now())
        vals.append(pid)
        with self._cx() as cx:
            cx.execute(f"UPDATE projects SET {', '.join(sets)} WHERE id=?", vals)

    def set_stage(self, pid: str, stage: str, message: str = "", progress: float | None = None,
                  status: str | None = None, error: str | None = None) -> None:
        fields: dict[str, Any] = {"stage": stage, "stage_message": message}
        if progress is not None:
            fields["stage_progress"] = float(progress)
        if status is not None:
            fields["status"] = status
        if error is not None:
            fields["error"] = error
        self.update_project(pid, **fields)

    def set_metadata(self, pid: str, meta: dict) -> None:
        self.update_project(pid, metadata_json=meta)

    def delete_project(self, pid: str) -> None:
        with self._cx() as cx:
            for t in ("projects", "chunks", "candidates", "exports"):
                cx.execute(f"DELETE FROM {t} WHERE {'id' if t=='projects' else 'project_id'}=?", (pid,))

    @staticmethod
    def _project_row(row) -> dict | None:
        if row is None:
            return None
        cols = ("id", "title", "source", "youtube_url", "source_path", "game", "status",
                "stage", "stage_message", "stage_progress", "error", "settings_json",
                "metadata_json", "created_at", "updated_at")
        d = dict(zip(cols, row))
        d["settings"] = json.loads(d.pop("settings_json") or "{}")
        d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
        return d

    # --------------------------------------------------------------- chunks
    def plan_chunks(self, pid: str, plan: Iterable[tuple[float, float]]) -> int:
        """Insert the chunk plan; PRESERVE completed chunks when the plan is
        unchanged (resume), replace everything when it actually changed."""
        new = [(i, float(a), float(b)) for i, (a, b) in enumerate(plan)]
        with self._cx() as cx:
            rows = cx.execute(
                "SELECT idx,start_s,end_s FROM chunks WHERE project_id=? ORDER BY idx", (pid,)
            ).fetchall()
            existing = [(int(r[0]), float(r[1]), float(r[2])) for r in rows]
            same = len(existing) == len(new) and all(
                abs(e[1] - n[1]) < 0.01 and abs(e[2] - n[2]) < 0.01
                for e, n in zip(existing, new)
            )
            if not same:
                cx.execute("DELETE FROM chunks WHERE project_id=?", (pid,))
            for i, a, b in new:
                cx.execute(
                    "INSERT OR IGNORE INTO chunks (project_id,idx,start_s,end_s) VALUES (?,?,?,?)",
                    (pid, i, a, b),
                )
        return len(new)

    def pending_chunks(self, pid: str) -> list[tuple[int, float, float]]:
        with self._cx() as cx:
            rows = cx.execute(
                "SELECT idx,start_s,end_s FROM chunks WHERE project_id=? AND done=0 ORDER BY idx",
                (pid,),
            ).fetchall()
        return [(int(r[0]), float(r[1]), float(r[2])) for r in rows]

    def chunk_count(self, pid: str) -> tuple[int, int]:
        with self._cx() as cx:
            total = cx.execute("SELECT COUNT(*) FROM chunks WHERE project_id=?", (pid,)).fetchone()[0]
            done = cx.execute("SELECT COUNT(*) FROM chunks WHERE project_id=? AND done=1", (pid,)).fetchone()[0]
        return int(done), int(total)

    def mark_chunk_done(self, pid: str, idx: int, result: dict) -> None:
        with self._cx() as cx:
            cx.execute(
                "UPDATE chunks SET done=1, result_json=? WHERE project_id=? AND idx=?",
                (json.dumps(result), pid, idx),
            )

    def chunk_results(self, pid: str) -> list[dict]:
        with self._cx() as cx:
            rows = cx.execute(
                "SELECT idx,start_s,end_s,result_json FROM chunks "
                "WHERE project_id=? AND done=1 ORDER BY idx",
                (pid,),
            ).fetchall()
        out = []
        for idx, a, b, rj in rows:
            d = json.loads(rj or "{}")
            d.update({"idx": int(idx), "start": float(a), "end": float(b)})
            out.append(d)
        return out

    def clear_chunks(self, pid: str) -> None:
        with self._cx() as cx:
            cx.execute("DELETE FROM chunks WHERE project_id=?", (pid,))

    # ------------------------------------------------------------ candidates
    def save_candidates(self, pid: str, candidates: list[dict]) -> None:
        with self._cx() as cx:
            cx.execute("DELETE FROM candidates WHERE project_id=?", (pid,))
            for rank, c in enumerate(candidates, start=1):
                cx.execute(
                    "INSERT INTO candidates (id,project_id,rank,selected,data_json) "
                    "VALUES (?,?,?,0,?)",
                    (c["id"], pid, rank, json.dumps(c)),
                )

    def get_candidates(self, pid: str) -> list[dict]:
        with self._cx() as cx:
            rows = cx.execute(
                "SELECT data_json FROM candidates WHERE project_id=? ORDER BY rank", (pid,)
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def get_candidate(self, cand_id: str) -> dict | None:
        with self._cx() as cx:
            row = cx.execute(
                "SELECT data_json, project_id FROM candidates WHERE id=?", (cand_id,)
            ).fetchone()
        if not row:
            return None
        d = json.loads(row[0])
        d.setdefault("project_id", row[1])
        return d

    def set_selected(self, pid: str, cand_ids: list[str]) -> None:
        with self._cx() as cx:
            cx.execute("UPDATE candidates SET selected=0 WHERE project_id=?", (pid,))
            for cid in cand_ids:
                cx.execute(
                    "UPDATE candidates SET selected=1 WHERE project_id=? AND id=?", (pid, cid)
                )

    def selected_candidates(self, pid: str) -> list[dict]:
        with self._cx() as cx:
            rows = cx.execute(
                "SELECT data_json FROM candidates WHERE project_id=? AND selected=1 ORDER BY rank",
                (pid,),
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    # ---------------------------------------------------------------- exports
    def create_export(self, pid: str, cand_id: str, meta: dict) -> str:
        eid = _uid("exp")
        with self._cx() as cx:
            cx.execute(
                "INSERT INTO exports (id,project_id,candidate_id,status,meta_json,created_at) "
                "VALUES (?,?,?,?,?,?)",
                (eid, pid, cand_id, "pending", json.dumps(meta), _now()),
            )
        return eid

    def update_export(self, eid: str, **fields: Any) -> None:
        column_map = {"files": "files_json", "meta": "meta_json"}
        allowed = {"status", "files_json", "meta_json", "error"}
        sets, vals = [], []
        for k, v in fields.items():
            col = column_map.get(k, k)
            if col not in allowed:
                raise ValueError(f"Cannot update export field {k}")
            sets.append(f"{col}=?")
            vals.append(json.dumps(v) if isinstance(v, dict) else v)
        vals.append(eid)
        with self._cx() as cx:
            cx.execute(f"UPDATE exports SET {', '.join(sets)} WHERE id=?", vals)

    def get_exports(self, pid: str) -> list[dict]:
        with self._cx() as cx:
            rows = cx.execute(
                "SELECT id,project_id,candidate_id,status,files_json,meta_json,error,created_at "
                "FROM exports WHERE project_id=? ORDER BY created_at",
                (pid,),
            ).fetchall()
        out = []
        for eid, p, c, st, fj, mj, err, ca in rows:
            out.append({
                "id": eid, "project_id": p, "candidate_id": c, "status": st,
                "files": json.loads(fj or "{}"), "meta": json.loads(mj or "{}"),
                "error": err, "created_at": ca,
            })
        return out

    def all_exports(self) -> list[dict]:
        with self._cx() as cx:
            rows = cx.execute(
                "SELECT id,project_id,candidate_id,status,files_json,meta_json,error,created_at "
                "FROM exports ORDER BY created_at DESC"
            ).fetchall()
        return [
            {"id": e[0], "project_id": e[1], "candidate_id": e[2], "status": e[3],
             "files": json.loads(e[4] or "{}"), "meta": json.loads(e[5] or "{}"),
             "error": e[6], "created_at": e[7]}
            for e in rows
        ]

    # --------------------------------------------------------------------- kv
    def set_kv(self, key: str, value: str) -> None:
        with self._cx() as cx:
            cx.execute("INSERT INTO kv (key,value) VALUES (?,?) "
                       "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def get_kv(self, key: str, default: str | None = None) -> str | None:
        with self._cx() as cx:
            row = cx.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def delete_kv(self, key: str) -> None:
        with self._cx() as cx:
            cx.execute("DELETE FROM kv WHERE key=?", (key,))

    # -------------------------------------------------------------- dashboard
    def stats(self) -> dict:
        with self._cx() as cx:
            p = cx.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            c = cx.execute("SELECT COUNT(*) FROM candidates").fetchone()[0]
            e = cx.execute("SELECT COUNT(*) FROM exports WHERE status='rendered'").fetchone()[0]
            done_chunks = cx.execute("SELECT COUNT(*) FROM chunks WHERE done=1").fetchone()[0]
        return {"projects": p, "candidates": c, "rendered": e, "chunks_done": done_chunks}
