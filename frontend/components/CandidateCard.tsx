import type { Candidate } from '@/lib/api';
import { fmtTime, scoreColor } from '@/lib/utils';

const DIM_LABELS: Record<string, string> = {
  hook: 'Hook',
  visual: 'Visual',
  entertainment: 'Fun',
  reaction: 'Reaction',
  story: 'Story',
  originality: 'Original',
  audio: 'Audio',
  replay_share: 'Replay',
};

export default function CandidateCard({
  c,
  selected,
  onToggle,
  previewUrl,
}: {
  c: Candidate;
  selected: boolean;
  onToggle: () => void;
  previewUrl?: string;
}) {
  const m = c.meta;
  return (
    <div
      className={`card cursor-pointer transition ${selected ? 'border-lime bg-lime/5' : 'hover:border-grape'}`}
      onClick={onToggle}
    >
      <div className="flex gap-3">
        {previewUrl && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={previewUrl}
            alt={`Frame from ${fmtTime(c.start)}`}
            className="h-24 w-[54px] shrink-0 rounded-xl border border-edge object-cover"
            loading="lazy"
          />
        )}
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="chip">#{c.rank}</span>
            <span className={`text-2xl font-black ${scoreColor(c.score)}`}>{Math.round(c.score)}</span>
            <span className="text-xs text-mute">/100 quality</span>
            <span className="ml-auto grid h-7 w-7 place-items-center rounded-lg border border-edge">
              {selected ? '✓' : ''}
            </span>
          </div>
          <h3 className="mt-1 truncate text-base font-bold leading-snug">
            {m?.hook || 'Strong moment'}
          </h3>
          <p className="mt-0.5 text-xs text-mute">
            {fmtTime(c.start)} → {fmtTime(c.end)} · {Math.round(c.duration)}s · {c.crop_mode}
            {c.events.length > 0 && ` · ${c.events.join(', ')}`}
          </p>
          <p className="mt-1 line-clamp-2 text-xs text-mute italic">“{c.reason}”</p>
        </div>
      </div>
      {m?.title && (
        <p className="mt-2 truncate text-xs text-grape2">
          Title: {m.title} {m.factual_check === false && '⚠️ (check hook)'}
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-1">
        {Object.entries(c.scores || {}).map(([k, v]) => (
          <span key={k} className="chip !py-0.5 !text-[10px]">
            {DIM_LABELS[k] || k} {Math.round(v)}
          </span>
        ))}
      </div>
      {c.transcript && (
        <p className="mt-2 line-clamp-2 rounded-xl bg-black/30 p-2 text-xs text-mute">
          {c.transcript}
        </p>
      )}
    </div>
  );
}
