/* Small helpers shared by the UI. */

export function fmtTime(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  return `${m}:${String(r).padStart(2, '0')}`;
}

export function fmtDuration(sec: number): string {
  if (sec < 90) return `${Math.round(sec)}s`;
  const m = Math.round(sec / 60);
  if (m < 90) return `${m} min`;
  return `${(sec / 3600).toFixed(1)} h`;
}

export const STAGES = [
  'downloading',
  'splitting',
  'transcribing',
  'detecting',
  'ranking',
  'awaiting_selection',
  'rendering',
  'complete',
] as const;

export function stageIndex(stage: string): number {
  const i = STAGES.indexOf(stage as (typeof STAGES)[number]);
  return i < 0 ? 0 : i;
}

export function stageLabel(stage: string): string {
  const labels: Record<string, string> = {
    created: 'Created',
    downloading: 'Downloading',
    splitting: 'Chunking video',
    transcribing: 'Listening & analyzing',
    detecting: 'Detecting moments',
    ranking: 'Ranking candidates',
    awaiting_selection: 'Ready to pick clips',
    rendering: 'Rendering shorts',
    complete: 'Complete',
    cancelled: 'Cancelled',
    failed: 'Failed',
  };
  return labels[stage] || stage;
}

export const COPYRIGHT_NOTICE =
  'Only process videos that you own or have permission to edit and publish. ' +
  'This tool does not bypass DRM, CAPTCHA, private-video restrictions, login ' +
  'restrictions, Premium restrictions, or copyright protection.';

export const DOWNLOAD_BLOCKED_MSG =
  'YouTube did not allow this download. Upload an authorized video file instead.';

export function scoreColor(score: number): string {
  if (score >= 80) return 'text-lime';
  if (score >= 65) return 'text-grape2';
  if (score >= 55) return 'text-amber-300';
  return 'text-mute';
}
