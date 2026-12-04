/* API client - all calls go through same-origin /api (proxied to the FastAPI backend). */

export interface ProjectSettings {
  chunk_minutes: number;
  preferred_clip_count: number;
  min_clip_seconds: number;
  max_clip_seconds: number;
  pacing: 'fast' | 'normal' | 'story';
  language: string;
  caption_language: 'en' | 'hi' | 'hinglish';
  caption_style: 'karaoke' | 'clean';
  resolution: '1080x1920' | '720x1280';
  crop_mode: string;
  broll_mode: string;
  sfx: boolean;
  music: boolean;
  denoise: boolean;
  normalize_audio: boolean;
}

export interface CandidateMeta {
  hook: string;
  title: string;
  description: string;
  hashtags: string[];
  filename: string;
  thumbnail_text: string;
  source_label: string;
  factual_check: boolean;
}

export interface Candidate {
  id: string;
  rank: number;
  start: number;
  end: number;
  duration: number;
  score: number;
  scores: Record<string, number>;
  events: string[];
  transcript: string;
  reason: string;
  crop_mode?: string;
  meta?: CandidateMeta;
  broll?: { credit?: string };
}

export interface ExportFile {
  name: string;
  url: string | null;
}

export interface ExportRow {
  id: string;
  project_id: string;
  candidate_id: string;
  status: 'pending' | 'approved' | 'vetoed' | 'rendered' | 'failed';
  files: Record<string, ExportFile>;
  meta: CandidateMeta & { qc?: string };
  error?: string | null;
  created_at: number;
}

export interface Project {
  id: string;
  title: string;
  source: string;
  game?: string;
  status: string;
  stage: string;
  stage_message: string;
  stage_progress: number;
  error?: string | null;
  settings: ProjectSettings;
  metadata: Record<string, unknown>;
  chunks?: { done: number; total: number };
  candidates?: Candidate[];
  notice?: string;
  working?: boolean;
  created_at?: number;
}

export interface DriveInfo {
  path: string;
  free_gb: number;
  total_gb: number;
}

export interface StorageInfo {
  current: string;
  source: string;
  free_gb: number | null;
  drives: DriveInfo[];
  default_dir: string;
  notice: string;
}

export interface StorageUpdateResult {
  ok: boolean;
  path: string;
  moved_items: number;
  env_file_written?: boolean;
  setx_done?: boolean | null;
  restart_required: boolean;
  message?: string;
}

async function j<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch { /* keep statusText */ }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  stats: () => fetch('/api/stats').then(j<{ projects: number; candidates: number; rendered: number }>),
  listProjects: () => fetch('/api/projects').then(j<Project[]>),
  getProject: (id: string) => fetch(`/api/projects/${id}`).then(j<Project>),
  deleteProject: (id: string, purge: boolean) =>
    fetch(`/api/projects/${id}?purge_files=${purge}`, { method: 'DELETE' }).then(j<{ deleted: string }>),
  createProject: (body: { title: string; game?: string; settings: Partial<ProjectSettings> }) =>
    fetch('/api/projects', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }).then(j<Project>),
  attachYoutube: (id: string, url: string) =>
    fetch(`/api/projects/${id}/youtube`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    }).then(j<{ ok: boolean; error?: string }>),
  uploadVideo: (id: string, file: File, onProgress?: (pct: number) => void) =>
    new Promise<{ ok: boolean; duration: number }>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `/api/projects/${id}/upload`);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total);
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try { resolve(JSON.parse(xhr.responseText)); } catch { resolve({ ok: true, duration: 0 }); }
        } else {
          let detail = `Upload failed (${xhr.status})`;
          try { detail = JSON.parse(xhr.responseText).detail || detail; } catch { /* noop */ }
          reject(new Error(detail));
        }
      };
      xhr.onerror = () => reject(new Error('Upload failed - network error'));
      const fd = new FormData();
      fd.append('file', file);
      xhr.send(fd);
    }),
  status: (id: string) =>
    fetch(`/api/projects/${id}/status`).then(j<{
      stage: string; stage_message: string; stage_progress: number; error: string | null;
      chunks: { done: number; total: number }; working: boolean; candidates_ready: boolean;
      status: string;
    }>),
  cancel: (id: string) => fetch(`/api/projects/${id}/cancel`, { method: 'POST' }).then(j<{ ok: boolean }>),
  resume: (id: string) => fetch(`/api/projects/${id}/resume`, { method: 'POST' }).then(j<{ ok: boolean }>),
  candidates: (id: string) =>
    fetch(`/api/projects/${id}/candidates`).then(j<{ candidates: Candidate[] }>),
  render: (id: string, candidateIds: string[], options: Record<string, unknown> = {}) =>
    fetch(`/api/projects/${id}/render`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ candidate_ids: candidateIds, ...options }),
    }).then(j<{ ok: boolean; clips: number }>),
  exportsFor: (id: string) =>
    fetch(`/api/projects/${id}/exports`).then(j<{ exports: ExportRow[] }>),
  allExports: () => fetch('/api/exports').then(j<{ exports: ExportRow[] }>),
  qc: (eid: string, decision: 'approve' | 'veto') =>
    fetch(`/api/exports/${eid}/qc`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision }),
    }).then(j<{ ok: boolean; status: string }>),
  zip: (id: string) =>
    fetch(`/api/projects/${id}/zip`, { method: 'POST' })
      .then(j<{ ok: boolean; download_url: string; clips: number }>),
  purgeChunks: (id: string) =>
    fetch(`/api/projects/${id}/chunks`, { method: 'DELETE' }).then(j<{ removed: number }>),
  uploadBroll: (id: string, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return fetch(`/api/projects/${id}/broll`, { method: 'POST', body: fd }).then(j<{ ok: boolean }>);
  },
  getSettings: () => fetch('/api/settings').then(j<Record<string, unknown>>),
  saveSettings: (values: Record<string, unknown>) =>
    fetch('/api/settings', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(values),
    }).then(j<Record<string, unknown>>),
  getStorage: () => fetch('/api/storage').then(j<StorageInfo>),
  saveStorage: (path: string, moveData: boolean) =>
    fetch('/api/storage', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path, move_data: moveData }),
    }).then(j<StorageUpdateResult>),
  getKeys: () => fetch('/api/keys').then(j<{
    gemini_api_key: string | null; pexels_api_key: string | null;
    gemini_from_env: boolean; pexels_from_env: boolean; note: string;
  }>),
  saveKeys: (values: { gemini_api_key?: string; pexels_api_key?: string }) =>
    fetch('/api/keys', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(values),
    }).then(j<Record<string, unknown>>),
  health: () => fetch('/healthz').then(j<{
    version: string; notice: string;
    capabilities: { transcription: boolean; opencv: boolean; gemini_key: boolean; pexels_key: boolean };
  }>),
};
