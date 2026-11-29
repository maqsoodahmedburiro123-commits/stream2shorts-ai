'use client';

import { useEffect, useMemo, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { api, Candidate } from '@/lib/api';
import CandidateCard from '@/components/CandidateCard';

export default function CandidatesPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [cands, setCands] = useState<Candidate[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [showOpts, setShowOpts] = useState(false);
  const [opts, setOpts] = useState<Record<string, unknown>>({});

  useEffect(() => {
    api.candidates(id).then((r) => setCands(r.candidates)).catch((e) => setError(e.message));
  }, [id]);

  const sorted = useMemo(() => [...cands].sort((a, b) => a.rank - b.rank), [cands]);

  function toggle(cid: string) {
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(cid)) n.delete(cid);
      else n.add(cid);
      return n;
    });
  }

  async function render() {
    setBusy(true);
    setError('');
    try {
      await api.render(id, [...selected], opts);
      router.push(`/project/${id}/editor`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  if (cands.length === 0 && !error) {
    return (
      <main>
        <h1 className="text-2xl font-black">Candidate clips</h1>
        <p className="card mt-4 text-sm text-mute">
          Still analyzing… moments appear here as soon as ranking finishes.
        </p>
      </main>
    );
  }

  return (
    <main className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-black">Candidate clips</h1>
        <div className="flex gap-2">
          <button className="btn-ghost !min-h-[40px] !px-3 !py-1.5 text-xs"
                  onClick={() => setSelected(new Set(sorted.map((c) => c.id)))}>
            All
          </button>
          <button className="btn-ghost !min-h-[40px] !px-3 !py-1.5 text-xs"
                  onClick={() => setSelected(new Set())}>
            None
          </button>
        </div>
      </div>
      <p className="text-sm text-mute">
        {sorted.length} strong moment(s) found. Select the ones you want rendered as vertical
        shorts — weak moments are never included.
      </p>

      {error && <p className="rounded-2xl bg-red-500/10 p-3 text-sm text-red-300">{error}</p>}

      <div className="space-y-3">
        {sorted.map((c) => (
          <CandidateCard
            key={c.id}
            c={c}
            selected={selected.has(c.id)}
            onToggle={() => toggle(c.id)}
            previewUrl={`/api/candidates/${c.id}/preview.jpg`}
          />
        ))}
      </div>

      <section className="card">
        <button className="flex w-full items-center justify-between" onClick={() => setShowOpts((v) => !v)}>
          <span className="font-bold">⚙️ Render options</span>
          <span className="text-mute">{showOpts ? '▲' : '▼'}</span>
        </button>
        {showOpts && (
          <div className="mt-4 grid grid-cols-2 gap-3">
            <div>
              <label className="label">Crop mode</label>
              <select className="select" onChange={(e) => setOpts((o) => ({ ...o, crop_mode: e.target.value }))}>
                {['', 'smart', 'center', 'subject', 'blur', 'gamezoom', 'split', 'pip'].map((m) => (
                  <option key={m || 'default'} value={m}>{m || 'project default'}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label">Captions</label>
              <select className="select" onChange={(e) => setOpts((o) => ({ ...o, caption_style: e.target.value }))}>
                <option value="">project default</option>
                <option value="karaoke">karaoke</option>
                <option value="clean">clean</option>
              </select>
            </div>
            <div>
              <label className="label">B-roll</label>
              <select className="select" onChange={(e) => setOpts((o) => ({ ...o, broll_mode: e.target.value }))}>
                <option value="">project default</option>
                <option value="none">none</option>
                <option value="source">source replay</option>
                <option value="pexels">pexels</option>
              </select>
            </div>
            <div className="flex items-end gap-4 pb-1 text-sm">
              <label className="flex items-center gap-2">
                <input type="checkbox" defaultChecked onChange={(e) => setOpts((o) => ({ ...o, sfx: e.target.checked }))} />
                SFX
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" onChange={(e) => setOpts((o) => ({ ...o, music: e.target.checked }))} />
                Music
              </label>
            </div>
          </div>
        )}
      </section>

      <div className="sticky bottom-4 z-10">
        <button
          className="btn-lime w-full text-lg shadow-2xl"
          disabled={busy || selected.size === 0}
          onClick={render}
        >
          {busy ? 'Starting…' : `🎬 Render ${selected.size || ''} Selected Short${selected.size === 1 ? '' : 's'}`}
        </button>
      </div>
    </main>
  );
}
