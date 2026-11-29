import { STAGES, stageIndex, stageLabel } from '@/lib/utils';

export default function StageProgress({
  stage,
  progress,
  message,
  chunks,
}: {
  stage: string;
  progress: number;
  message?: string;
  chunks?: { done: number; total: number };
}) {
  const idx = stageIndex(stage);
  const visible = STAGES.filter((s) => s !== 'transcribing' || true).slice(0, 6);
  return (
    <div className="space-y-3">
      <div className="progress-track">
        <div className="progress-fill" style={{ width: `${Math.round(progress * 100)}%` }} />
      </div>
      <ol className="grid grid-cols-3 gap-1.5 text-center sm:grid-cols-6">
        {visible.map((s, i) => {
          const state = idx > i ? 'done' : idx === i ? 'active' : 'todo';
          return (
            <li
              key={s}
              className={`rounded-xl px-1.5 py-2 text-[11px] font-semibold leading-tight ${
                state === 'done'
                  ? 'bg-lime/15 text-lime'
                  : state === 'active'
                    ? 'bg-grape text-white'
                    : 'bg-black/30 text-mute'
              }`}
            >
              {stageLabel(s)}
            </li>
          );
        })}
      </ol>
      {chunks && chunks.total > 0 && (
        <p className="text-xs text-mute">
          Chunk {Math.min(chunks.done + 1, chunks.total)}/{chunks.total} processed
          {chunks.done > 0 && ` · ${chunks.done} completed (resumable)`}
        </p>
      )}
      {message && <p className="text-sm text-mute">{message}</p>}
    </div>
  );
}
