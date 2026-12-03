# Stream2Shorts AI

**Turn long YouTube streams & videos (10 minutes to 30 hours) into high-quality vertical Shorts / Reels — 100% local-first, no paid API required.**

Paste a link or upload a video → the pipeline chunks the whole video, listens to it, watches it, ranks the best moments → you pick your clips → get back vertical 9:16 MP4s with animated karaoke captions, hooks, descriptions, hashtags, thumbnails and SRT sidecars.

> ⚖️ **Only process videos that you own or have permission to edit and publish. This tool does not bypass DRM, CAPTCHA, private-video restrictions, login restrictions, Premium restrictions, or copyright protection.**

---

## The flow

```
Phone (Android Chrome)                     Your computer (or Colab / Docker)
┌──────────────────────────┐               ┌────────────────────────────────┐
│ 1. Paste YouTube URL     │  ──────────▶  │ 2. Download → chunk (5-60 min) │
│    or upload a file      │               │ 3. Transcribe (faster-whisper) │
│                          │               │ 4. Audio+visual signal analysis│
│ 5. Review ranked moments │  ◀──────────  │    → multi-signal scoring      │
│ 6. Render Selected       │  ──────────▶  │ 7. 9:16 render + captions +    │
│    Shorts                │               │    hooks + thumbnails + ZIP    │
│ 8. QC → Download MP4/ZIP │  ◀──────────  │                                │
└──────────────────────────┘               └────────────────────────────────┘
```

Every stage persists its progress — **close the tab, cancel, or crash: the job resumes from the last completed chunk.**

## Highlights

| Capability | How it works |
|---|---|
| **Long-video chunking** | Fixed chunks (5/10/15/30/60 min) on disk, never in memory; per-chunk results in SQLite; disk-space pre-check before big jobs |
| **Multi-signal moment detection** | Transcript reactions/laughter/events + loudness spikes + silence-then-burst + scene cuts + motion + static-zone (menus) exclusion |
| **Quality over quantity** | 8-dimension score (hook, visual, fun, reaction, story, originality, audio, replay) → only clips above threshold; never padded |
| **Duplicate removal** | Time-overlap + transcript-trigram similarity merge |
| **7 vertical crop modes** | smart / center / subject / blur-bg / gamezoom / split / pip — game HUD, vehicles and faces never cut when avoided |
| **Animated captions** | Word-accurate ASS karaoke (white→yellow sweep) or clean style; 3–7 words/line; safe above platform buttons; SRT export |
| **Factual hooks** | Built ONLY from transcript words + event lexicon + function words — never invented. Optional Gemini upgrade with the same factual validation |
| **Posting pack** | Hook, title, description, 3–6 hashtags, filename, thumbnail text, source timestamps, source/B-roll labels |
| **Optional B-roll** | Source replay / user upload / Pexels (free API) / PiP / split — gracefully skips when unavailable, always labelled on-screen |
| **Audio finishing** | EBU R128 loudness normalize, optional denoise, synthesized whoosh SFX, optional ducked music from `data/music/` |
| **Three modes** | ① Fully local (default, free) ② +Gemini key (optional) ③ +Pexels key (optional) — all degrade gracefully |
| **Mobile PWA** | Installable from Android Chrome; big touch targets; dark gaming-creator theme |
| **Cancel + resume** | Cancels mid-chunk or mid-render (kills ffmpeg), resumes from last completed chunk or export |
| **Safety** | YouTube-only URL whitelist, SSRF guards, upload magic-byte sniffing, size/duration limits, path-traversal protection, rate limiting, no cookies/logins/DRM bypass — ever |

## Quick start (PC + phone)

### Windows — easiest way (one click)

Clone or download the repo, then **double-click [`start-windows.bat`](start-windows.bat)**.
It checks Python/Node/FFmpeg, creates the venv, installs everything (first run only) and opens the backend + frontend in two separate windows:

- UI: `http://localhost:3000` (browser opens automatically)
- API docs: `http://localhost:8000/docs`

### Windows PowerShell (manual, one command per line)

PowerShell 5.1 does **not** support `&&` — run these one at a time.

> **Three common first-run errors:**
> - `npm.ps1 cannot be loaded ... running scripts is disabled` → run this once, press Y: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`
> - `Could not read package.json` → you are not inside the project folder — `cd` into `stream2shorts-ai\backend` or `stream2shorts-ai\frontend` first
> - `'next' is not recognized` → `node_modules` missing — run `npm install` inside the frontend folder first

```powershell
git clone https://github.com/maqsoodahmedburiro123-commits/stream2shorts-ai.git
cd stream2shorts-ai

# Terminal 1 - backend (needs Python 3.10+ and FFmpeg)
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

```powershell
# Terminal 2 - frontend (needs Node 18+)
cd stream2shorts-ai\frontend
npm install
npm run dev
```

### macOS / Linux

```bash
git clone https://github.com/maqsoodahmedburiro123-commits/stream2shorts-ai.git
cd stream2shorts-ai

# Terminal 1 - backend (needs Python 3.10+ and FFmpeg)
cd backend && pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000

# Terminal 2 - frontend (needs Node 18+)
cd ../frontend && npm install && npm run dev
```

Then on your **phone** (same Wi-Fi): open `http://<pc-ip>:3000`.

### Docker (one command)

```bash
docker compose up -d --build
# UI: http://localhost:3000 · API: http://localhost:8000/docs
```

### Google Colab (no PC needed)

Open [`colab/stream2shorts_colab.ipynb`](colab/stream2shorts_colab.ipynb) in Colab, run all cells, open the printed URL on your phone. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for Colab/Kaggle/VPS details.

## What you get per clip

- `MP4` — vertical 9:16, H.264 + AAC, source frame rate (30/60 fps), 1080×1920 (or 720×1280)
- `SRT` — word-accurate captions
- `JPG` — thumbnail with big text + source-timestamp badge
- `json` — metadata: hook, title, description, hashtags, filename, timestamps, quality scores, source/B-roll labels
- **Download All as ZIP** — after quality control (approve / veto each clip)

## API overview

REST API at `:8000` — interactive docs at `/docs`. Full reference: [docs/API.md](docs/API.md).

```
POST /api/projects                      create project
POST /api/projects/{id}/youtube         attach YouTube URL → analyze
POST /api/projects/{id}/upload          upload video file → analyze
GET  /api/projects/{id}/status          live stage + chunk progress
GET  /api/projects/{id}/candidates      ranked moments
POST /api/projects/{id}/render          render selected candidates
POST /api/projects/{id}/cancel|resume   job control (resume-safe)
GET  /api/projects/{id}/exports         results + download URLs
POST /api/exports/{id}/qc               approve / veto (quality control)
POST /api/projects/{id}/zip             download-all bundle
GET  /api/download/{path}               safe file download
GET/POST /api/settings, /api/keys       local configuration (keys stay local)
```

## Tech stack

**Backend:** Python · FastAPI · SQLite (WAL) · FFmpeg/ffprobe · yt-dlp · Faster-Whisper (word timestamps) · OpenCV (motion/scene) · NumPy · Pillow
**Frontend:** Next.js 14 (App Router) · TypeScript · Tailwind CSS · PWA (manifest + service worker)
**No paid services.** Optional: Gemini API, Pexels API.

## Repository layout

```
backend/app/            FastAPI app, config, security, job store, worker
backend/app/pipeline/   18 pipeline modules (downloader … export_manager)
frontend/app/           10 pages (dashboard → keys)
frontend/components/    cards, stage progress, nav, PWA
tests/                  60+ pytest tests incl. real ffmpeg e2e
docs/                   mobile guide, deployment, troubleshooting, API
colab/                  run-it-on-your-phone notebook
.github/workflows/      CI: backend tests + frontend build + docker
```

## Testing

```bash
make test            # backend: 60+ tests incl. real 9:16 render e2e
make test-frontend   # frontend unit tests
make typecheck && make lint && make build
```

The backend suite runs the **real pipeline** on an ffmpeg-generated synthetic video (audio bursts + motion) and asserts the rendered short is genuinely 1080×1920 H.264/AAC.

## Credit & licenses

This project is original code (MIT). Ideas were studied from these MIT-licensed projects — see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md):
- [OpenShorts](https://github.com/mutonby/openshorts) (MIT)
- [OpenSource Clipping](https://github.com/NaufalRizqullah/opensource-clipping) (MIT)
- [LibreCuts](https://github.com/tharunbirla/LibreCuts) (MIT)

Architecture inspiration only (custom license, no code reused): [beyondgtaclips](https://github.com/beyondtahir/beyondgtaclips).

## Responsible use

- Clip only creators who allow it; credit them (hashtags/credits in every export).
- Captions mirror what was actually said; hooks describe what actually happens.
- If YouTube refuses a download, the app stops and tells you:
  **“YouTube did not allow this download. Upload an authorized video file instead.”**

## Contributing

PRs welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [SECURITY.md](SECURITY.md).
