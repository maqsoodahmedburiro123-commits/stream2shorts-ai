import type { ExportRow } from '@/lib/api';

const STATUS_STYLE: Record<string, string> = {
  rendered: 'bg-lime/15 text-lime border-lime/40',
  approved: 'bg-lime text-black border-lime',
  vetoed: 'bg-red-500/15 text-red-300 border-red-500/40',
  failed: 'bg-red-500/15 text-red-300 border-red-500/40',
  pending: 'bg-black/40 text-mute border-edge',
};

export default function ExportCard({
  e,
  onQC,
  showQC = true,
}: {
  e: ExportRow;
  onQC?: (decision: 'approve' | 'veto') => void;
  showQC?: boolean;
}) {
  const mp4 = e.files?.mp4;
  const srt = e.files?.srt;
  const jpg = e.files?.jpg;
  const json = e.files?.json;
  return (
    <div className="card">
      <div className="flex items-start gap-3">
        {jpg?.url && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={jpg.url} alt="thumbnail" className="h-28 w-[63px] rounded-xl border border-edge object-cover" loading="lazy" />
        )}
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold uppercase ${STATUS_STYLE[e.status] || STATUS_STYLE.pending}`}>
              {e.status}
            </span>
            {e.meta?.qc === 'vetoed' && <span className="text-xs text-red-300">vetoed at QC</span>}
          </div>
          <h3 className="mt-1 line-clamp-2 text-sm font-bold">{e.meta?.hook || e.candidate_id}</h3>
          {e.meta?.hashtags?.length ? (
            <p className="mt-0.5 truncate text-xs text-grape2">{e.meta.hashtags.join(' ')}</p>
          ) : null}
          {e.error && <p className="mt-1 text-xs text-red-300">{e.error}</p>}
        </div>
      </div>

      {showQC && e.status === 'rendered' && (
        <div className="mt-3 grid grid-cols-2 gap-2">
          <button className="btn-lime !min-h-[44px] !py-2 text-sm" onClick={() => onQC?.('approve')}>
            ✓ Approve
          </button>
          <button className="btn-danger !min-h-[44px] !py-2 text-sm" onClick={() => onQC?.('veto')}>
            ✕ Veto
          </button>
        </div>
      )}

      <div className="mt-3 flex flex-wrap gap-2 text-sm">
        {mp4?.url && (
          <a className="btn-primary !min-h-[44px] !px-4 !py-2 text-sm" href={mp4.url} download>
            ⬇ MP4
          </a>
        )}
        {srt?.url && (
          <a className="btn-ghost !min-h-[44px] !px-4 !py-2 text-sm" href={srt.url} download>
            SRT
          </a>
        )}
        {jpg?.url && (
          <a className="btn-ghost !min-h-[44px] !px-4 !py-2 text-sm" href={jpg.url} download>
            Thumb
          </a>
        )}
        {json?.url && (
          <a className="btn-ghost !min-h-[44px] !px-4 !py-2 text-sm" href={json.url} download>
            Meta
          </a>
        )}
      </div>
    </div>
  );
}
