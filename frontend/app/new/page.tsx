'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { api } from '@/lib/api';
import { DOWNLOAD_BLOCKED_MSG } from '@/lib/utils';

const CHUNK_OPTIONS = [5, 10, 15, 30, 60];

export default function NewRun() {
  const router = useRouter();
  const [title, setTitle] = useState('');
  const [game, setGame] = useState('');
  const [ytUrl, setYtUrl] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [showSettings, setShowSettings] = useState(false);
  const [settings, setSettings] = useState({
    chunk_minutes: 15,
    preferred_clip_count: 6,
    pacing: 'normal' as 'fast' | 'normal' | 'story',
    caption_language: 'en' as 'en' | 'hi' | 'hinglish',
    caption_style: 'karaoke' as 'karaoke' | 'clean',
    resolution: '1080x1920' as '1080x1920' | '720x1280',
    crop_mode: 'smart',
    broll_mode: 'none',
    sfx: true,
    music: false,
  });

  async function start() {
    setError('');
    setBusy(true);
    try {
      const project = await api.createProject({
        title: title || 'Untitled run',
        game: game || undefined,
        settings,
      });
      if (ytUrl.trim()) {
        await api.attachYoutube(project.id, ytUrl.trim());
      } else if (file) {
        setUploadPct(0);
        await api.uploadVideo(project.id, file, setUploadPct);
        setUploadPct(null);
      } else {
        throw new Error('Paste a YouTube URL or choose a video file first.');
      }
      router.push(`/project/${project.id}`);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg.includes('did not allow') ? DOWNLOAD_BLOCKED_MSG : msg);
    } finally {
      setBusy(false);
      setUploadPct(null);
    }
  }

  const set = (k: string, v: unknown) => setSettings((s) => ({ ...s, [k]: v }));

  return (
    <main className="space-y-5">
      <h1 className="text-2xl font-black">New clip run</h1>

      <section className="card space-y-3">
        <div>
          <label className="label">Project name</label>
          <input
            className="input"
            placeholder="e.g. GTA 6 stream highlights"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </div>
        <div>
          <label className="label">Game / topic (optional, used for titles & hashtags)</label>
          <input
            className="input"
            placeholder="e.g. GTA 6"
            value={game}
            onChange={(e) => setGame(e.target.value)}
          />
        </div>
      </section>

      <section className="card space-y-3">
        <div>
          <label className="label">YouTube URL (public videos you own or may edit)</label>
          <input
            className="input"
            inputMode="url"
            placeholder="https://www.youtube.com/watch?v=…"
            value={ytUrl}
            onChange={(e) => setYtUrl(e.target.value)}
          />
        </div>
        <div className="flex items-center gap-3 text-xs text-mute">
          <span className="h-px flex-1 bg-edge" /> or upload instead <span className="h-px flex-1 bg-edge" />
        </div>
        <div>
          <label className="label">Video file (mp4, mov, webm, mkv)</label>
          <input
            type="file"
            accept="video/mp4,video/mov,video/webm,video/x-matroska,video/quicktime,.mkv"
            className="input file:mr-3 file:rounded-xl file:border-0 file:bg-grape file:px-4 file:py-2 file:text-white"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
          {uploadPct !== null && (
            <div className="progress-track mt-2">
              <div className="progress-fill" style={{ width: `${Math.round(uploadPct * 100)}%` }} />
            </div>
          )}
        </div>
      </section>

      <section className="card">
        <button className="flex w-full items-center justify-between" onClick={() => setShowSettings((v) => !v)}>
          <span className="font-bold">⚙️ Settings</span>
          <span className="text-mute">{showSettings ? '▲' : '▼'}</span>
        </button>
        {showSettings && (
          <div className="mt-4 space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label">Chunk size</label>
                <select className="select" value={settings.chunk_minutes}
                        onChange={(e) => set('chunk_minutes', Number(e.target.value))}>
                  {CHUNK_OPTIONS.map((m) => <option key={m} value={m}>{m} minutes</option>)}
                </select>
              </div>
              <div>
                <label className="label">Clip pacing</label>
                <select className="select" value={settings.pacing}
                        onChange={(e) => set('pacing', e.target.value)}>
                  <option value="fast">Fast (20–35s)</option>
                  <option value="normal">Normal (30–45s)</option>
                  <option value="story">Story (40–60s)</option>
                </select>
              </div>
              <div>
                <label className="label">Caption language</label>
                <select className="select" value={settings.caption_language}
                        onChange={(e) => set('caption_language', e.target.value)}>
                  <option value="en">English</option>
                  <option value="hinglish">Hinglish</option>
                  <option value="hi">Hindi</option>
                </select>
              </div>
              <div>
                <label className="label">Caption style</label>
                <select className="select" value={settings.caption_style}
                        onChange={(e) => set('caption_style', e.target.value)}>
                  <option value="karaoke">Karaoke (highlighted word)</option>
                  <option value="clean">Clean bold</option>
                </select>
              </div>
              <div>
                <label className="label">Crop mode</label>
                <select className="select" value={settings.crop_mode}
                        onChange={(e) => set('crop_mode', e.target.value)}>
                  {['smart', 'center', 'subject', 'blur', 'gamezoom', 'split', 'pip'].map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label">B-roll</label>
                <select className="select" value={settings.broll_mode}
                        onChange={(e) => set('broll_mode', e.target.value)}>
                  <option value="none">None</option>
                  <option value="source">Source replay</option>
                  <option value="pexels">Pexels (needs key)</option>
                  <option value="pip">Picture-in-picture</option>
                  <option value="split">Split screen</option>
                </select>
              </div>
              <div>
                <label className="label">Resolution</label>
                <select className="select" value={settings.resolution}
                        onChange={(e) => set('resolution', e.target.value)}>
                  <option value="1080x1920">1080×1920</option>
                  <option value="720x1280">720×1280 (faster)</option>
                </select>
              </div>
              <div>
                <label className="label">Soft cap on clips</label>
                <input className="input" type="number" min={0} max={30} value={settings.preferred_clip_count}
                       onChange={(e) => set('preferred_clip_count', Number(e.target.value))} />
              </div>
            </div>
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={settings.sfx} onChange={(e) => set('sfx', e.target.checked)} />
                Sound effects (whoosh)
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={settings.music} onChange={(e) => set('music', e.target.checked)} />
                Background music (data/music)
              </label>
            </div>
            <p className="text-xs text-mute">
              Quality over quantity: you get only clips that genuinely score well — never padded
              filler. A cap of 0 means “all qualifying moments”.
            </p>
          </div>
        )}
      </section>

      {error && (
        <p className="rounded-2xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
          {error}
        </p>
      )}

      <button className="btn-lime w-full text-lg" disabled={busy || (!ytUrl.trim() && !file)} onClick={start}>
        {busy ? (uploadPct !== null ? `Uploading ${Math.round(uploadPct * 100)}%` : 'Working…') : '🔍 Analyze Full Video'}
      </button>
      <p className="pb-4 text-center text-xs text-mute">
        Processing runs on this machine. Long videos take time — you can close the tab and come back.
      </p>
    </main>
  );
}
