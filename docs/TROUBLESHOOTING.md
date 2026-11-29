# Troubleshooting

## Downloading

**"YouTube did not allow this download. Upload an authorized video file instead."**
YouTube refused the fetch: the video is private/age-restricted/members-only,
DRM-protected, or YouTube is rate-limiting this IP. The app does not bypass
any protection — instead:
- upload the video file directly (you own it), or
- try later (rate limits clear in ~15–30 min), or
- use a public video you own/are licensed to edit.

**`Unable to extract ...` / yt-dlp errors**
YouTube changes constantly; yt-dlp fixes fast:
```bash
pip install -U yt-dlp        # or: docker compose build --pull api
```

**Download crawls at 50 kB/s**
Some IPs get throttled by YouTube. Nothing the app can do — upload the file.

## Processing

**"faster-whisper is not installed"**
```bash
pip install faster-whisper          # ~200 MB incl. ctranslate2
```
Without it the pipeline still finds moments from audio + visual signals, but
transcript-driven detection, captions and quote hooks are disabled.

**Transcription is slow**
- `S2S_WHISPER_MODEL=base` or `tiny` (Settings page works too)
- GPU: `S2S_DEVICE=cuda S2S_COMPUTE_TYPE=float16`
- CPU expectation: small ≈ 1–2× realtime on a modern 8-core; a 3 h stream ≈ 2–3 h.

**"Needs about X GB, Y GB free — below head-room"**
Free disk or change `S2S_DATA_DIR` to a bigger drive, then resume the job —
completed chunks are kept.

**Job stuck / weird progress**
Progress persists per chunk. Cancel → Resume starts from the last completed
chunk. If the DB itself is corrupted, delete `data/stream2shorts.db*` (you
lose project metadata, files remain on disk).

**No candidates found on a boring video**
That's the quality-over-quantity rule working — no filler clips. Try:
shorter `min_clip_seconds`, pacing `fast`, or a more eventful section
(`--section`-style trimming is on the roadmap; upload a cut for now).

## Rendering

**ffmpeg errors mentioning filters**
Usually a text-escaping bug — please open an issue with the stderr tail
(the API returns the last 500 chars in the export `error` field).

**Output looks soft**
720p-class sources are not upscaled to 1080×1920 by design (the app
auto-downgrades). Set `S2S_CRF=18` for crisper exports.

**Captions don't show**
No transcript words existed in the clip (whisper missing or silent video) —
captions are only rendered when words exist; SRT likewise. Install
faster-whisper and re-analyze.

**Audio too quiet/loud**
Loudness normalization targets −14 LUFS (platform standard). Turn it off per
render via the options if you prefer raw levels.

## Frontend

**`/api/...` 404 from the web app**
The Next.js rewrite target comes from `API_PROXY_URL` (default
`http://localhost:8000`). In docker-compose it's pre-wired; manually set it
when running `npm run dev` against a remote API.

**Phone can't reach the app**
See docs/MOBILE_GUIDE.md §8 (firewall ports 3000/8000, same Wi-Fi, Tailscale).

**PWA won't install**
Full install prompts need HTTPS; plain LAN HTTP still supports
"Add to Home screen". For HTTPS: Caddy reverse proxy or `tailscale serve`.

## Docker

**`exec format error`** on ARM (Apple Silicon) — images build natively on
ARM too; make sure you didn't force amd64.

**Out of memory during render** — renders are serial and bounded; on tiny
VPSes use `S2S_OUTPUT_WIDTH=720 S2S_OUTPUT_HEIGHT=1280`.

## Colab / Kaggle

**Session died mid-job** → re-run the notebook; completed chunks do not
survive the machine. For long jobs use a PC/VPS.

**Proxy URL expired** → re-run cell 5/6 to get a fresh URL.
