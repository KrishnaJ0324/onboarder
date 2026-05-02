export type Repo = {
  id: number;
  full_name: string;
  default_branch: string;
  last_processed_sha: string | null;
  connected_at: string;
};

export type FileItem = {
  id: number;
  path: string;
  current_narrative_md: string | null;
  narrative_updated_at: string | null;
};

export type FileHistoryEntry = {
  id: number;
  commit_sha: string;
  committed_at: string | null;
  author: string | null;
  what_md: string | null;
  why_md: string | null;
  confidence: "low" | "medium" | "high" | null;
  commit_message: string | null;
  pr_title: string | null;
  pr_url: string | null;
};

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) {
    const text = await r.text();
    throw new Error(`${r.status}: ${text}`);
  }
  return r.json();
}

export const api = {
  listRepos: () => fetch("/api/repos").then(j<Repo[]>),
  connectRepo: (full_name: string, pat: string) =>
    fetch("/api/repos", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ full_name, pat }),
    }).then(j<Repo>),
  disconnectRepo: (id: number) =>
    fetch(`/api/repos/${id}`, { method: "DELETE" }).then(j<{ ok: boolean }>),
  refreshRepo: (id: number) =>
    fetch(`/api/repos/${id}/refresh`, { method: "POST" }).then(
      j<{ ok: boolean; queued: boolean }>
    ),
  refreshStatus: (id: number) =>
    fetch(`/api/repos/${id}/refresh-status`).then(j<{ running: boolean }>),
  listFiles: (repoId: number) =>
    fetch(`/api/repos/${repoId}/files`).then(j<FileItem[]>),
  startHere: (repoId: number) =>
    fetch(`/api/repos/${repoId}/files/start-here`).then(
      j<Array<{ id: number; path: string; touches: number }>>
    ),
  fileHistory: (fileId: number) =>
    fetch(`/api/files/${fileId}/history`).then(j<FileHistoryEntry[]>),
  fileContent: (repoId: number, fileId: number) =>
    fetch(`/api/repos/${repoId}/files/${fileId}/content`).then(
      j<{ path: string; content: string }>
    ),
  explain: (repo_id: number, path: string) =>
    fetch("/api/explain", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ repo_id, path }),
    }).then(j<{ explanation: string }>),
};
