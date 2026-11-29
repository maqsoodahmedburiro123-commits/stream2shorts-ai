'use client';

import { useEffect, useState } from 'react';
import { api, Project } from '@/lib/api';

export default function SettingsPage() {
  const [settings, setSettings] = useState<Record<string, string | number>>({});
  const [projects, setProjects] = useState<Project[]>([]);
  const [saved, setSaved] = useState(false);
  const [info, setInfo] = useState('');

  useEffect(() => {
    api.getSettings().then((s) => setSettings(s as Record<string, string | number>)).catch(() => {});
    api.listProjects().then(setProjects).catch(() => {});
  }, []);

  async function save() {
    const allowed = ['chunk_minutes', 'whisper_model', 'resolution', 'caption_style',
      'broll_mode', 'max_upload_mb', 'max_duration_h'];
    const payload = Object.fromEntries(
      Object.entries(settings).filter(([k]) => allowed.includes(k)),
    );
    await api.saveSettings(payload);
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  }

  async function purgeChunks(pid: string) {
    const r = await api.purgeChunks(pid);
    setInfo(`Removed ${r.removed} chunk file(s) for project ${pid}.`);
  }

  async function deleteProject(pid: string, purge: boolean) {
    if (!confirm(`Delete project ${pid}${purge ? ' including all files' : ''}?`)) return;
    await api.deleteProject(pid, purge);
    setProjects((ps) => ps.filter((p) => p.id !== pid));
    setInfo(`Deleted ${pid}.`);
  }

  const set = (k: string, v: string | number) => setSettings((s) => ({ ...s, [k]: v }));

  return (
    <main className="space-y-5">
      <h1 className="text-2xl font-black">Settings</h1>

      <section className="card space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Default chunk size (minutes)</label>
            <select className="select" value={String(settings.chunk_minutes || '')}
                    onChange={(e) => set('chunk_minutes', Number(e.target.value))}>
              {[5, 10, 15, 30, 60].map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Whisper model</label>
            <select className="select" value={String(settings.whisper_model || '')}
                    onChange={(e) => set('whisper_model', e.target.value)}>
              {['tiny', 'base', 'small', 'medium', 'large-v3'].map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Max upload size (MB)</label>
            <input className="input" type="number" min={64} value={Number(settings.max_upload_mb || 0)}
                   onChange={(e) => set('max_upload_mb', Number(e.target.value))} />
          </div>
          <div>
            <label className="label">Max duration (hours)</label>
            <input className="input" type="number" min={0.5} step={0.5}
                   value={Number(settings.max_duration_h || 0)}
                   onChange={(e) => set('max_duration_h', Number(e.target.value))} />
          </div>
          <div>
            <label className="label">Default resolution</label>
            <select className="select" value={String(settings.resolution || '')}
                    onChange={(e) => set('resolution', e.target.value)}>
              <option value="1080x1920">1080×1920</option>
              <option value="720x1280">720×1280</option>
            </select>
          </div>
          <div>
            <label className="label">Default caption style</label>
            <select className="select" value={String(settings.caption_style || '')}
                    onChange={(e) => set('caption_style', e.target.value)}>
              <option value="karaoke">karaoke</option>
              <option value="clean">clean</option>
            </select>
          </div>
        </div>
        <button className="btn-lime w-full" onClick={save}>
          {saved ? '✓ Saved' : 'Save settings'}
        </button>
      </section>

      <section className="card space-y-3">
        <h2 className="font-bold">Storage & projects</h2>
        {info && <p className="text-sm text-grape2">{info}</p>}
        <div className="space-y-2">
          {projects.map((p) => (
            <div key={p.id} className="flex items-center gap-2 rounded-2xl border border-edge p-3">
              <span className="min-w-0 flex-1 truncate text-sm">{p.title}</span>
              <button className="btn-ghost !min-h-[40px] !px-3 !py-1 text-xs"
                      onClick={() => purgeChunks(p.id)}>
                Clear chunks
              </button>
              <button className="btn-danger !min-h-[40px] !px-3 !py-1 text-xs"
                      onClick={() => deleteProject(p.id, true)}>
                Delete
              </button>
            </div>
          ))}
        </div>
        <p className="text-xs text-mute">
          Chunk intermediates use the most disk space — clearing them never touches your rendered
          clips or candidates. Deleting a project permanently removes its files.
        </p>
      </section>
    </main>
  );
}
