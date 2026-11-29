'use client';

import { useState } from 'react';

export default function NoticeBar({ text }: { text: string }) {
  const [open, setOpen] = useState(true);
  if (!open) return null;
  return (
    <div className="mb-4 flex items-start gap-2 rounded-2xl border border-edge bg-card/80 px-4 py-3">
      <span className="text-base leading-5">⚖️</span>
      <p className="flex-1 text-xs leading-relaxed text-mute">{text}</p>
      <button
        onClick={() => setOpen(false)}
        aria-label="Dismiss notice"
        className="text-mute hover:text-ink"
      >
        ✕
      </button>
    </div>
  );
}
