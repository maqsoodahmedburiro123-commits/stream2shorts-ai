# API Reference

Base URL: `http://localhost:8000` · Interactive docs: `/docs` (OpenAPI).

All responses from project endpoints include the verbatim notice:

> Only process videos that you own or have permission to edit and publish. This tool does not bypass DRM, CAPTCHA, private-video restrictions, login restrictions, Premium restrictions, or copyright protection.

Errors use `{"detail": "message"}`. Rate limit: 429 with `Too many requests`.

---

## Health & meta

| Method | Path | Description |
|---|---|---|
| GET | `/healthz` | version, verbatim notice, capability flags (whisper/opencv/keys) |
| GET | `/api/notice` | notice + download-blocked message |
| GET | `/api/stats` | dashboard counters |

## Projects

| Method | Path | Description |
|---|---|---|
| POST | `/api/projects` | create. Body `{title, game?, settings}` → project |
| GET | `/api/projects` | list (newest first) |
| GET | `/api/projects/{id}` | detail incl. chunks progress, candidates, notice |
| DELETE | `/api/projects/{id}?purge_files=true` | delete metadata (+files) |

`settings` (all optional, defaults shown):

```json
{
  "chunk_minutes": 15,            // 5|10|15|30|60
  "preferred_clip_count": 6,      // soft cap; 0 = all qualifying
  "min_clip_seconds": 20,
  "max_clip_seconds": 45,
  "pacing": "normal",             // fast 20-35s | normal 30-45s | story 40-60s
  "language": "auto",
  "caption_language": "en",       // en | hi | hinglish
  "caption_style": "karaoke",     // karaoke | clean
  "resolution": "1080x1920",      // 1080x1920 | 720x1280
  "crop_mode": "smart",           // smart|center|subject|blur|gamezoom|split|pip
  "broll_mode": "none",           // none|source|upload|pexels|pip|split
  "sfx": true,
  "music": false,
  "denoise": false,
  "normalize_audio": true
}
```

## Source attach & job control

| Method | Path | Description |
|---|---|---|
| POST | `/api/projects/{id}/youtube` | `{url}` — youtube.com/www.youtube.com/youtu.be only. Starts pipeline. |
| POST | `/api/projects/{id}/upload` | multipart `file`. Validates magic bytes + size + duration. Starts pipeline. |
| POST | `/api/projects/{id}/broll` | multipart `file` — B-roll used by pip/split/upload modes |
| POST | `/api/projects/{id}/analyze` | (re)start analysis |
| POST | `/api/projects/{id}/cancel` | kill current work; state saved |
| POST | `/api/projects/{id}/resume` | continue from last completed chunk/stage |
| DELETE | `/api/projects/{id}/chunks` | confirm-cleanup of chunk intermediates |

YouTube refusals return stage error = `YouTube did not allow this download.
Upload an authorized video file instead.`

## Status & candidates

| Method | Path | Description |
|---|---|---|
| GET | `/api/projects/{id}/status` | stage, message, progress 0-1, chunks {done,total}, working |
| GET | `/api/projects/{id}/candidates` | ranked candidates with full metadata |
| GET | `/api/candidates/{cid}/preview.jpg` | vertical preview frame |

Candidate shape (excerpt):

```json
{
  "id": "prj_ab12_c01", "rank": 1,
  "start": 1204.5, "end": 1239.0, "duration": 34.5,
  "score": 82.4,
  "scores": {"hook": 88, "visual": 70, "entertainment": 90, "reaction": 85,
              "story": 78, "originality": 66, "audio": 84, "replay_share": 80},
  "events": ["chase"], "transcript": "…", "reason": "Picked for: …",
  "meta": {"hook": "…", "title": "…", "description": "…",
            "hashtags": ["#shorts"], "filename": "…_01204.mp4",
            "thumbnail_text": "…", "factual_check": true},
  "crop_mode": "smart"
}
```

## Render & exports

| Method | Path | Description |
|---|---|---|
| POST | `/api/projects/{id}/render` | `{candidate_ids: [...], crop_mode?, caption_style?, broll_mode?, sfx?, music?}` |
| GET | `/api/projects/{id}/exports` | exports for project (files wrapped with `/api/download/...` URLs) |
| GET | `/api/exports` | all exports |
| POST | `/api/exports/{eid}/qc` | `{"decision": "approve"|"veto"}` — QC screen |
| POST | `/api/projects/{id}/zip` | build bundle of approved (or pending) clips → `{download_url}` |
| GET | `/api/download/{path}` | safe download of any artifact (mp4/srt/jpg/json/zip) |

Export statuses: `pending → rendered → approved | vetoed`, or `failed` with
`error` detail.

## Configuration

| Method | Path | Description |
|---|---|---|
| GET/POST | `/api/settings` | defaults (chunk size, whisper model, caps, resolution, captions) |
| GET/POST | `/api/keys` | optional Gemini/Pexels keys — stored locally, returned masked |
| GET | `/api/notice` | legal notice strings |

## curl walkthrough

```bash
B=http://localhost:8000
PID=$(curl -s $B/api/projects -H 'Content-Type: application/json' \
  -d '{"title":"my stream","game":"GTA 6"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')

curl -s -F file=@stream.mp4 $B/api/projects/$PID/upload
curl -s $B/api/projects/$PID/status
curl -s $B/api/projects/$PID/candidates | python3 -m json.tool | head -50

CID=$(curl -s $B/api/projects/$PID/candidates | python3 -c 'import sys,json;print(json.load(sys.stdin)["candidates"][0]["id"])')
curl -s $B/api/projects/$PID/render -H 'Content-Type: application/json' \
  -d "{\"candidate_ids\":[\"$CID\"],\"crop_mode\":\"blur\",\"sfx\":true}"

curl -s $B/api/projects/$PID/exports
curl -s -X POST $B/api/projects/$PID/zip
```
