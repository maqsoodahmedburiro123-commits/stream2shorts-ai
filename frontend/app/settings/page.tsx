'use client';

import { useEffect, useState } from 'react';
import { api, Project, StorageInfo } from '@/lib/api';

export default function SettingsPage() {
  const [settings, setSettings] = useState<Record<string, string | number>>({});
  const [projects, setProjects] = useState<Project[]>([]);
  const [saved, setSaved] = useState(false);
  const [info, setInfo] = useState('');

  const [storage, setStorage] = useState<StorageInfo | null>(null);
  const [newPath, setNewPath] = useState('');
  const [moveData, setMoveData] = useState(false);
  const [storageMsg, setStorageMsg] = useState('');
  const [storageErr, setStorageErr] = useState(false);
  const [storageBusy, setStorageBusy] = useState(false);

  useEffect(() => {
    api.getSettings().then((s) => setSettings(s as Record<string, string | number>)).catch(() => {});
    api.listProjects().then(setProjects).catch(() => {});
    api.getStorage()
      .then((s) => { setStorage(s); setNewPath(s.current); })
      .catch(() => {});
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

  async function saveStorage() {
    setStorageBusy(true);
    setStorageErr(false);
    setStorageMsg('');
    try {
      const r = await api.saveStorage(newPath.trim(), moveData);
      setStorageMsg(r.message || 'Storage saved.');
      try {
        const s = await api.getStorage();
        setStorage(s);
      } catch { /* keep old info */ }
    } catch (e) {
      setStorageErr(true);
      setStorageMsg(e instanceof Error ? e.message : 'Could not save the storage location.');
    } finally {
      setStorageBusy(false);
    }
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

  function suggestDrive(root: string): string {
    if (/^[A-Z]:\\?$/i.test(root)) return `${root.slice(0, 2)}\\Stream2ShortsData`;
    return root;
  }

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
        <h2 className="font-bold">Storage location</h2>
        <p className="text-sm text-mute">
          Where videos, chunks and rendered clips are written on this computer.
        </p>
        {storage && (
          <p className="text-sm">
            <span className="text-mute">Current: </span>
            <span className="break-all">{storage.current}</span>
            {storage.free_gb != null && (
              <span className="text-mute"> · {storage.free_gb} GB free · via {storage.source}</span>
            )}
          </p>
        )}
        {storage && (storage.drives?.length ?? 0) > 0 && (
          <div className="flex flex-wrap gap-2">
            {storage.drives.map((d) => (
              <button key={d.path} type="button"
                      className="btn-ghost !min-h-[40px] !px-3 !py-1 text-xs"
                      onClick={() => setNewPath(suggestDrive(d.path))}>
                {d.path} · {d.free_gb} GB free
              </button>
            ))}
          </div>
        )}
        <div className="grid grid-cols-[1fr_auto] items-end gap-2">
          <div>
            <label className="label">New storage folder (full path)</label>
            <input className="input" placeholder="e.g. D:\Stream2ShortsData"
                   value={newPath} onChange={(e) => setNewPath(e.target.value)} />
          </div>
          <button className="btn-lime !px-4" disabled={storageBusy || !newPath.trim()}
                  onClick={saveStorage}>
            {storageBusy ? 'Saving…' : 'Use this folder'}
          </button>
        </div>
        <label className="flex items-center gap-2 text-sm text-mute">
          <input type="checkbox" checked={moveData} onChange={(e) => setMoveData(e.target.checked)} />
          Copy existing data (projects, sources, clips, database) to the new folder
        </label>
        {storageMsg && (
          <p className={`text-sm ${storageErr ? 'text-red-400' : 'text-grape2'}`}>{storageMsg}</p>
        )}
        <p className="text-xs text-mute">
          The new location is saved permanently and takes effect after you close both app
          windows and start the app again. Your old folder is never deleted.
        </p>
      </section>

      <section className="card space-y-3">
        <h2 className="font-bold">Disk cleanup &amp; projects</h2>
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
