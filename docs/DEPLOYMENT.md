# Deployment Guide

Pick the path that matches your hardware. The pipeline is CPU-bound; a GPU
only speeds up transcription.

---

## 1. Local (PC / gaming rig) — recommended

Requirements: Python 3.10+, Node 18+, FFmpeg on PATH.

```bash
git clone https://github.com/maqsoodahmedburiro123-commits/stream2shorts-ai.git
cd stream2shorts-ai
make setup
make api        # terminal 1 → :8000
make web        # terminal 2 → :3000
```

Phone access: see `docs/MOBILE_GUIDE.md`.

**Tuning for 30-hour videos:**
- `S2S_WHISPER_MODEL=base` (faster) or `small` (default, better)
- Chunk size 30–60 min reduces per-chunk overhead
- NVIDIA GPU: `S2S_DEVICE=cuda S2S_COMPUTE_TYPE=float16` (+ CUDA ctranslate2)
- Keep ≥ 20 GB free disk; the app pre-checks and refuses otherwise

## 2. Docker Compose

```bash
docker compose up -d --build
# UI http://localhost:3000 · API http://localhost:8000 · docs /docs
docker compose logs -f api
docker compose down          # data survives in the s2s-data volume
```

Data lives in the `s2s-data` volume; wipe with
`docker volume rm stream2shorts-ai_s2s-data`.

## 3. Google Colab (free, temporary)

1. Upload/open `colab/stream2shorts_colab.ipynb` in Colab.
2. Run all cells top-to-bottom.
3. Cell 6 prints a `https://*.colab.googleusercontent.com/...` URL — open on
   your phone.
4. **Session limits:** free Colab gives hours, not days; idle sessions die.
   Download finished clips (cell 7) before the session ends. GitHub does not
   run notebooks — this only works inside Colab/Kaggle.
5. GPU runtime: Runtime → Change runtime type → T4 GPU, then
   `S2S_DEVICE=cuda S2S_COMPUTE_TYPE=float16` in cell 3.

## 4. Kaggle GPU

Same idea as Colab: enable Internet + GPU in settings, clone the repo in a
notebook cell, install requirements, run uvicorn in background, expose with
`ngrok`/`cloudflared` (requires your own free token):

```python
!git clone https://github.com/maqsoodahmedburiro123-commits/stream2shorts-ai.git
%cd stream2shorts-ai && !pip install -q -r backend/requirements.txt
# start API, then tunnel:
!cloudflared tunnel --url http://localhost:8000 &   # prints a trycloudflare URL
```

Kaggle sessions also expire; download results before they do.

## 5. VPS (Hetzner/DigitalOcean/OVH — €5-15/mo)

```bash
sudo apt update && sudo apt install -y ffmpeg python3-pip nodejs npm git
git clone <repo> && cd stream2shorts-ai && make setup
# production-ish: systemd units or pm2; simplest: tmux + make api / make web
```

- Front a reverse proxy (Caddy: `mydomain.com { reverse_proxy localhost:3000 }`)
  for HTTPS — required for full PWA install.
- **Protect it:** the API has no auth by design (single-user, LAN tool).
  On a public VPS add an auth proxy (Caddy basic_auth / Authelia) or bind to
  localhost + WireGuard/Tailscale.
- Disk: size for source + exports (a 30 h 1080p stream ≈ 20–40 GB).

## 6. Environment variables

See `.env.example`. Highlights:

| Variable | Default | Notes |
|---|---|---|
| `S2S_DATA_DIR` | `./data` | all artifacts live here |
| `S2S_MAX_UPLOAD_MB` | 2048 | upload size cap |
| `S2S_MAX_DURATION_H` | 12 | duration cap |
| `S2S_CHUNK_MINUTES` | 15 | 5/10/15/30/60 |
| `S2S_WHISPER_MODEL` | small | tiny/base/small/medium/large-v3 |
| `S2S_DEVICE` | cpu | `cuda` for NVIDIA |
| `GOOGLE_API_KEY` | — | optional Gemini hooks |
| `PEXELS_API_KEY` | — | optional Pexels B-roll |

## 7. Backups

Everything valuable lives in `data/`: the SQLite DB (`stream2shorts.db`)
holds projects/candidates/QC decisions; exports are files. Back up `data/`
and you have everything.
