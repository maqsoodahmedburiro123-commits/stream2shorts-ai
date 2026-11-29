# Security Policy

## What this app is allowed to touch

- **Network:** public YouTube pages via yt-dlp (downloads only, no logins),
  Google Gemini API and Pexels API **only if** you configure keys.
- **Disk:** everything under `data/` (uploads, sources, chunks, exports, the
  SQLite database) inside the project folder or the path set via `S2S_DATA_DIR`.
- **Nothing else.** No cookies, no browser profiles, no account access, no
  DRM/CAPTCHA/premium/private-video bypass of any kind.

## Built-in protections

1. **URL allow-list** — only `youtube.com`, `www.youtube.com`, `youtu.be`;
   scheme, host, IP-literal (SSRF) and video-id validation before anything runs.
2. **Upload validation** — extension allow-list (mp4/mov/webm/mkv), magic-byte
   sniffing, size limit (`S2S_MAX_UPLOAD_MB`), duration limit
   (`S2S_MAX_DURATION_H`).
3. **Path safety** — every download/cleanup path passes a traversal guard
   (`safe_join`); filenames are sanitized.
4. **FFmpeg hygiene** — user-controlled text (captions, labels) passes through
   filter escaping before reaching ffmpeg arguments; no shell interpolation.
5. **Rate limiting** — token bucket per client on heavy endpoints
   (`analyze`, `render`, `upload`, `youtube`, `zip`).
6. **Secrets** — API keys are stored only in the local SQLite database, are
   masked in API responses, never logged, never committed (`.env` is
   git-ignored). Prefer environment variables in production.
7. **Job control** — cancel kills running ffmpeg processes; nothing keeps
   running after project deletion.

## Reporting a vulnerability

Open a GitHub Security Advisory ("Report a vulnerability" on the Security
tab) or open an issue marked `security` **without exploit details**. Please
give 90 days for a fix before public disclosure. Do not test against systems
you do not own.

## Scope

In scope: this repository's backend, frontend, Docker setup, CI.
Out of scope: YouTube's platform, yt-dlp upstream issues, third-party APIs.
