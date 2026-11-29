'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

export default function KeysPage() {
  const [keys, setKeys] = useState<{
    gemini_api_key: string | null; pexels_api_key: string | null;
    gemini_from_env: boolean; pexels_from_env: boolean; note: string;
  } | null>(null);
  const [gemini, setGemini] = useState('');
  const [pexels, setPexels] = useState('');
  const [caps, setCaps] = useState<{ transcription: boolean; opencv: boolean; gemini_key: boolean; pexels_key: boolean } | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api.getKeys().then(setKeys).catch(() => {});
    api.health().then((h) => setCaps(h.capabilities)).catch(() => {});
  }, []);

  async function save() {
    await api.saveKeys({
      gemini_api_key: gemini || undefined,
      pexels_api_key: pexels || undefined,
    });
    setSaved(true);
    setGemini('');
    setPexels('');
    api.getKeys().then(setKeys);
    setTimeout(() => setSaved(false), 2000);
  }

  return (
    <main className="space-y-5">
      <h1 className="text-2xl font-black">API keys & local configuration</h1>

      <section className="card space-y-3">
        <div>
          <label className="label">
            Gemini API key (optional) — better hooks & transcript understanding
          </label>
          <input className="input" type="password" placeholder={keys?.gemini_api_key || 'AIza…'}
                 value={gemini} onChange={(e) => setGemini(e.target.value)} />
          {keys?.gemini_from_env && (
            <p className="mt-1 text-xs text-lime">Also set via GOOGLE_API_KEY environment variable.</p>
          )}
        </div>
        <div>
          <label className="label">
            Pexels API key (optional) — free stock B-roll clips
          </label>
          <input className="input" type="password" placeholder={keys?.pexels_api_key || 'paste key…'}
                 value={pexels} onChange={(e) => setPexels(e.target.value)} />
          {keys?.pexels_from_env && (
            <p className="mt-1 text-xs text-lime">Also set via PEXELS_API_KEY environment variable.</p>
          )}
        </div>
        <button className="btn-lime w-full" onClick={save}>
          {saved ? '✓ Saved locally' : 'Save keys (stored on this machine only)'}
        </button>
        <p className="text-xs text-mute">
          {keys?.note || 'Keys are optional. The whole pipeline runs 100% free and local without them.'}
        </p>
      </section>

      <section className="card space-y-2">
        <h2 className="font-bold">Local capabilities</h2>
        {caps && (
          <ul className="space-y-1.5 text-sm">
            <li className="flex justify-between">
              <span>Speech transcription (faster-whisper)</span>
              <span className={caps.transcription ? 'text-lime' : 'text-amber-300'}>
                {caps.transcription ? 'available' : 'not installed'}
              </span>
            </li>
            <li className="flex justify-between">
              <span>OpenCV motion analysis</span>
              <span className={caps.opencv ? 'text-lime' : 'text-amber-300'}>
                {caps.opencv ? 'available' : 'ffmpeg fallback'}
              </span>
            </li>
            <li className="flex justify-between">
              <span>Gemini key active</span>
              <span className={caps.gemini_key ? 'text-lime' : 'text-mute'}>
                {caps.gemini_key ? 'yes' : 'no (rule-based hooks)'}
              </span>
            </li>
            <li className="flex justify-between">
              <span>Pexels key active</span>
              <span className={caps.pexels_key ? 'text-lime' : 'text-mute'}>
                {caps.pexels_key ? 'yes' : 'no (source B-roll only)'}
              </span>
            </li>
          </ul>
        )}
        <p className="text-xs text-mute">
          Without any keys, Stream2Shorts still: downloads, chunks, analyzes audio + video, scores
          moments, writes rule-based hooks, and renders 9:16 clips with animated captions.
        </p>
      </section>
    </main>
  );
}
