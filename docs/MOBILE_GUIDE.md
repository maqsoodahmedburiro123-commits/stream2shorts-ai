# Mobile Guide — Stream2Shorts AI from your phone

The whole studio runs on your computer (or Colab/Docker); your phone is the
remote control. Everything below was tested against Android Chrome.

## 1. Start the app on your computer

**Docker (easiest):**
```bash
docker compose up -d --build
```

**Manual:**

- **Windows (easiest):** double-click `start-windows.bat` in the repo folder — it starts both servers for you.
- **Windows PowerShell:** run commands one per line (PowerShell 5.1 does not support `&&`) — see the README Quick Start.
- **Linux / macOS:**

```bash
# terminal 1
cd backend && pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
# terminal 2
cd frontend && npm install && npm run dev
```

## 2. Find your computer's LAN IP

- Linux/macOS: `hostname -I` or `ipconfig getifaddr en0`
- Windows: `ipconfig` → IPv4 Address (e.g. `192.168.1.23`)

## 3. Open it on your phone (same Wi-Fi)

```
http://192.168.1.23:3000
```

You see the dark Stream2Shorts dashboard.

## 4. Install it as an app (PWA)

In Chrome (Android): **⋮ menu → Add to Home screen → Install**.
Stream2Shorts now opens full-screen like a native app.

## 5. Make clips

1. **+ New** → project name, game/topic (used for hashtags).
2. Paste a **public YouTube URL** you own/may edit, **or** pick a video file.
3. Settings (optional): chunk size, pacing, caption language/style, crop mode,
   B-roll, resolution, SFX/music.
4. **Analyze Full Video** → Processing screen shows stage + chunk progress.
   *You can close the tab — progress is saved per chunk.*
5. When it says **Ready to pick clips** → review ranked candidates (score,
   hook, transcript, reason, preview frame) → select the good ones.
6. **Render Selected Shorts** → watch the queue.
7. **Exports** → approve/veto each clip (quality control) → download MP4 /
   SRT / thumbnail / metadata, or **Download All as ZIP**.

## 6. Hotspot / no shared Wi-Fi?

- **USB tethering** the phone to the PC works too (find the USB interface IP).
- **Colab:** open `colab/stream2shorts_colab.ipynb` on the phone browser
  itself (desktop mode not required), run the cells, tap the printed URL.
- **Tailscale/ZeroTier:** install on PC + phone, then use the tailscale IP —
  works over the internet, not just LAN.

## 7. Battery & data tips

- Long renders happen on the computer; the phone UI is lightweight.
- Downloads over mobile data: prefer ZIP while on Wi-Fi.
- The status page polls every ~2 s; leaving it open is fine.

## 8. Common phone-side issues

| Symptom | Fix |
|---|---|
| `site can't be reached` | Phone and PC not on the same network, or firewall blocks port 3000/8000. Allow them, or use Tailscale. |
| Upload fails on big files | Use `S2S_MAX_UPLOAD_MB` higher, or upload while on Wi-Fi; Chrome mobile caps some uploads — a file manager share to the PC also works. |
| PWA install option missing | Serve over LAN http is fine for Chrome "Add to Home screen"; a full install prompt needs HTTPS (e.g. Tailscale serve). |
| Download doesn't start | Long-press the download button → *Open in new tab*. |
