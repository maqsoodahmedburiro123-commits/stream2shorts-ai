'use client';

import { useEffect, useState } from 'react';
import { api, Project } from '@/lib/api';
import StageProgress from '@/components/StageProgress';
import { stageLabel } from '@/lib/utils';

export default function QueuePage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [statuses, setStatuses] = useState<Record<string, { stage: string; stage_message: string; stage_progress: number; working: boolean; chunks: { done: number; total: number } }>>({});

  useEffect(() => {
    const load = () => {
      api.listProjects().then((ps) => {
        setProjects(ps);
        ps.forEach((p) => {
          api.status(p.id).then((s) => setStatuses((m) => ({ ...m, [p.id]: s }))).catch(() => {});
        });
      }).catch(() => {});
    };
    load();
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, []);

  const active = projects.filter((p) => {
    const s = statuses[p.id];
    return s && s.working;
  });
  const recent = projects.filter((p) => !statuses[p.id]?.working).slice(0, 8);

  return (
    <main className="space-y-4">
      <h1 className="text-2xl font-black">Render queue</h1>

      {active.length === 0 && (
        <p className="card text-sm text-mute">
          Nothing is processing right now. Jobs you start appear here with live progress.
        </p>
      )}

      {active.map((p) => {
        const s = statuses[p.id];
        return (
          <section key={p.id} className="card space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="truncate font-bold">{p.title}</h2>
              <span className="chip">{stageLabel(s.stage)}</span>
            </div>
            <StageProgress stage={s.stage} progress={s.stage_progress}
                           message={s.stage_message} chunks={s.chunks} />
          </section>
        );
      })}

      <h2 className="pt-2 text-lg font-bold">All projects</h2>
      <div className="space-y-2">
        {recent.map((p) => (
          <a key={p.id} href={`/project/${p.id}`} className="card flex items-center justify-between hover:border-grape">
            <span className="truncate font-medium">{p.title}</span>
            <span className="chip">{stageLabel(statuses[p.id]?.stage || p.stage)}</span>
          </a>
        ))}
      </div>
    </main>
  );
}
