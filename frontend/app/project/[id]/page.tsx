'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { api } from '@/lib/api';
import { DOWNLOAD_BLOCKED_MSG, stageLabel } from '@/lib/utils';
import StageProgress from '@/components/StageProgress';

interface Status {
  stage: string;
  stage_message: string;
  stage_progress: number;
  error: string | null;
  chunks: { done: number; total: number };
  working: boolean;
  candidates_ready: boolean;
  status: string;
}

export default function ProjectStatusPage() {
  const { id } = useParams<{ id: string }>();
  const [st, setSt] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.status(id).then(setSt).catch(() => {});
  }, [id]);

  useEffect(() => {
    load();
    const t = setInterval(load, 1500);
    return () => clearInterval(t);
  }, [load]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    try {
      await fn();
      load();
    } finally {
      setBusy(false);
    }
  }

  if (!st) return <main><p className="text-mute">Loading…</p></main>;

  const failed = st.status === 'failed';
  const done = st.stage === 'complete';
  const ready = st.stage === 'awaiting_selection' || st.candidates_ready;

  return (
    <main className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-black">Processing</h1>
        <span className="chip">{stageLabel(st.stage)}</span>
      </div>

      <section className="card space-y-4">
        <StageProgress stage={st.stage} progress={st.stage_progress}
                       message={st.stage_message} chunks={st.chunks} />
        {st.error && (
          <p className="rounded-2xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
            {st.error.includes('did not allow') ? DOWNLOAD_BLOCKED_MSG : st.error}
          </p>
        )}
      </section>

      {ready && !failed && (
        <Link href={`/project/${id}/candidates`} className="btn-lime w-full text-lg">
          🏆 {st.candidates_ready ? 'Review candidate clips' : 'Wait — no candidates yet'}
        </Link>
      )}

      <div className="grid grid-cols-2 gap-3">
        {failed || st.status === 'cancelled' ? (
          <button className="btn-primary" disabled={busy}
                  onClick={() => act(() => api.resume(id))}>
            ▶ Resume job
          </button>
        ) : (
          <button className="btn-danger" disabled={busy || !st.working}
                  onClick={() => act(() => api.cancel(id))}>
            ⏹ Cancel job
          </button>
        )}
        {done && (
          <Link href={`/project/${id}/editor`} className="btn-ghost">
            ✂ Editor & re-render
          </Link>
        )}
        {(failed || st.status === 'cancelled') && (
          <Link href="/new" className="btn-ghost">＋ New run</Link>
        )}
      </div>

      <p className="pb-6 text-center text-xs text-mute">
        Progress is saved after every chunk — cancel or close anytime and resume from the last
        completed chunk. Long videos are never loaded fully into memory.
      </p>
    </main>
  );
}
