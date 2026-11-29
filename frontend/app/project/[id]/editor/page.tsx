'use client';

import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import { api, Candidate, ExportRow } from '@/lib/api';
import ExportCard from '@/components/ExportCard';
import StageProgress from '@/components/StageProgress';

export default function EditorPage() {
  const { id } = useParams<{ id: string }>();
  const [cands, setCands] = useState<Candidate[]>([]);
  const [exports, setExports] = useState<ExportRow[]>([]);
  const [status, setStatus] = useState<{ stage: string; stage_message: string; stage_progress: number; working: boolean } | null>(null);
  const [editing, setEditing] = useState<string>('');
  const [opts, setOpts] = useState<Record<string, unknown>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [brollFile, setBrollFile] = useState<File | null>(null);

  const load = useCallback(() => {
    api.candidates(id).then((r) => setCands(r.candidates)).catch(() => {});
    api.exportsFor(id).then((r) => setExports(r.exports)).catch(() => {});
    api.status(id).then(setStatus).catch(() => {});
  }, [id]);

  useEffect(() => {
    load();
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [load]);

  async function reRender(cid: string) {
    setBusy(true);
    setError('');
    try {
      if (brollFile) await api.uploadBroll(id, brollFile);
      await api.render(id, [cid], opts);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const editable = cands.find((c) => c.id === editing);

  return (
    <main className="space-y-4">
      <h1 className="text-2xl font-black">Editor & render queue</h1>

      {status && status.working && status.stage === 'rendering' && (
        <section className="card">
          <StageProgress stage={status.stage} progress={status.stage_progress} message={status.stage_message} />
        </section>
      )}

      <section className="card space-y-3">
        <h2 className="font-bold">Re-render a clip</h2>
        <div>
          <label className="label">Pick a moment</label>
          <select className="select" value={editing} onChange={(e) => setEditing(e.target.value)}>
            <option value="">— choose —</option>
            {cands.map((c) => (
              <option key={c.id} value={c.id}>
                #{c.rank} · score {Math.round(c.score)} · {c.meta?.hook || c.reason}
              </option>
            ))}
          </select>
        </div>
        {editable && (
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Crop mode</label>
              <select className="select" onChange={(e) => setOpts((o) => ({ ...o, crop_mode: e.target.value }))}>
                <option value="">project default</option>
                {['smart', 'center', 'subject', 'blur', 'gamezoom', 'split', 'pip'].map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label">Caption style</label>
              <select className="select" onChange={(e) => setOpts((o) => ({ ...o, caption_style: e.target.value }))}>
                <option value="">project default</option>
                <option value="karaoke">karaoke</option>
                <option value="clean">clean</option>
              </select>
            </div>
            <div>
              <label className="label">B-roll file (optional)</label>
              <input type="file" accept="video/*" className="input"
                     onChange={(e) => setBrollFile(e.target.files?.[0] || null)} />
            </div>
            <div className="flex items-end pb-1">
              <button className="btn-primary w-full" disabled={busy} onClick={() => reRender(editable.id)}>
                {busy ? 'Working…' : '🔁 Re-render this clip'}
              </button>
            </div>
          </div>
        )}
        {error && <p className="text-sm text-red-300">{error}</p>}
      </section>

      <h2 className="pt-2 text-lg font-bold">Exports for this project</h2>
      {exports.length === 0 && <p className="card text-sm text-mute">Nothing rendered yet.</p>}
      <div className="space-y-3">
        {exports.map((e) => (
          <ExportCard key={e.id} e={e} onQC={(d) => api.qc(e.id, d).then(load)} />
        ))}
      </div>
    </main>
  );
}
