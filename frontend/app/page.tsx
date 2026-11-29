'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { api, Project } from '@/lib/api';
import { fmtDuration, stageLabel } from '@/lib/utils';

export default function Dashboard() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [stats, setStats] = useState({ projects: 0, candidates: 0, rendered: 0 });
  const [err, setErr] = useState('');

  const load = () => {
    api.listProjects().then(setProjects).catch((e) => setErr(e.message));
    api.stats().then(setStats).catch(() => {});
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, []);

  return (
    <main className="space-y-4">
      <section className="grid grid-cols-3 gap-3">
        {[
          { label: 'Projects', value: stats.projects },
          { label: 'Moments found', value: stats.candidates },
          { label: 'Clips ready', value: stats.rendered },
        ].map((s) => (
          <div key={s.label} className="card !p-3 text-center">
            <p className="text-2xl font-black text-grape2">{s.value}</p>
            <p className="text-[11px] text-mute">{s.label}</p>
          </div>
        ))}
      </section>

      <Link href="/new" className="btn-primary w-full">
        🎬 Start a new clip run
      </Link>

      {err && <p className="rounded-2xl bg-red-500/10 p-3 text-sm text-red-300">{err}</p>}

      <h2 className="pt-2 text-lg font-bold">Your projects</h2>
      {projects.length === 0 && (
        <p className="card text-sm text-mute">
          No projects yet. Paste a YouTube link or upload a long video (10 minutes to 30 hours) to
          find its best vertical-clip moments.
        </p>
      )}
      <div className="space-y-3">
        {projects.map((p) => (
          <Link key={p.id} href={`/project/${p.id}`} className="card block hover:border-grape">
            <div className="flex items-center justify-between gap-3">
              <h3 className="truncate font-bold">{p.title}</h3>
              <span
                className={`chip ${
                  p.status === 'complete'
                    ? '!border-lime/40 !text-lime'
                    : p.status === 'failed'
                      ? '!border-red-500/40 !text-red-300'
                      : ''
                }`}
              >
                {stageLabel(p.stage)}
              </span>
            </div>
            <p className="mt-1 truncate text-xs text-mute">
              {p.source === 'youtube' ? 'YouTube' : 'Uploaded file'}
              {p.metadata?.media ? ` · ${fmtDuration((p.metadata.media as { duration: number }).duration)}` : ''}
              {p.settings ? ` · ${p.settings.chunk_minutes} min chunks · ${p.settings.crop_mode}` : ''}
            </p>
            {p.chunks && p.chunks.total > 0 && p.stage !== 'complete' && (
              <div className="progress-track mt-2 !h-1.5">
                <div
                  className="progress-fill !h-1.5"
                  style={{ width: `${(p.chunks.done / p.chunks.total) * 100}%` }}
                />
              </div>
            )}
          </Link>
        ))}
      </div>
    </main>
  );
}
