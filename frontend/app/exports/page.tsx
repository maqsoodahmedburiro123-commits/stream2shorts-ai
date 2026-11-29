'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, ExportRow } from '@/lib/api';
import ExportCard from '@/components/ExportCard';

export default function ExportsPage() {
  const [exports, setExports] = useState<ExportRow[]>([]);
  const [zipBusy, setZipBusy] = useState<string>('');
  const [info, setInfo] = useState('');
  const [showQC, setShowQC] = useState(true);

  const load = useCallback(() => {
    api.allExports().then((r) => setExports(r.exports)).catch(() => {});
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 2500);
    return () => clearInterval(t);
  }, [load]);

  const byProject = useMemo(() => {
    const m = new Map<string, ExportRow[]>();
    for (const e of exports) {
      const arr = m.get(e.project_id) || [];
      arr.push(e);
      m.set(e.project_id, arr);
    }
    return [...m.entries()];
  }, [exports]);

  async function downloadZip(pid: string) {
    setZipBusy(pid);
    setInfo('');
    try {
      const r = await api.zip(pid);
      window.location.href = r.download_url;
      setInfo(`Bundling ${r.clips} clip(s) — ZIP download started.`);
    } catch (e) {
      setInfo(e instanceof Error ? e.message : String(e));
    } finally {
      setZipBusy('');
    }
  }

  return (
    <main className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-black">Finished exports</h1>
        <button className="btn-ghost !min-h-[40px] !px-3 !py-1.5 text-xs" onClick={() => setShowQC((v) => !v)}>
          {showQC ? 'QC: on' : 'QC: off'}
        </button>
      </div>
      <p className="text-sm text-mute">
        Quality control: approve the clips you want in the bundle, veto the rest. Vetoed clips are
        excluded from the ZIP.
      </p>
      {info && <p className="rounded-2xl bg-grape/15 p-3 text-sm text-grape2">{info}</p>}

      {byProject.length === 0 && (
        <p className="card text-sm text-mute">No exports yet — render some clips first.</p>
      )}

      {byProject.map(([pid, rows]) => (
        <section key={pid} className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="truncate font-bold">Project {pid}</h2>
            <button
              className="btn-primary !min-h-[44px] !px-4 !py-2 text-sm"
              disabled={zipBusy === pid}
              onClick={() => downloadZip(pid)}
            >
              {zipBusy === pid ? 'Bundling…' : '📦 Download All as ZIP'}
            </button>
          </div>
          {rows.map((e) => (
            <ExportCard key={e.id} e={e} showQC={showQC} onQC={(d) => api.qc(e.id, d).then(load)} />
          ))}
        </section>
      ))}
    </main>
  );
}
