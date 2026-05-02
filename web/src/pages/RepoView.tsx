import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, FileItem } from "../api";

export default function RepoView() {
  const { repoId } = useParams();
  const id = Number(repoId);
  const [files, setFiles] = useState<FileItem[]>([]);
  const [startHere, setStartHere] = useState<Array<{ id: number; path: string; touches: number }>>([]);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshMsg, setRefreshMsg] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);

  const load = async () => {
    const [f, s] = await Promise.all([api.listFiles(id), api.startHere(id)]);
    setFiles(f);
    setStartHere(s);
    return f;
  };

  useEffect(() => {
    load();
    return () => {
      if (pollRef.current !== null) window.clearInterval(pollRef.current);
    };
  }, [id]);

  const onRefresh = async () => {
    if (refreshing) return;
    setRefreshing(true);
    setRefreshMsg("Refresh queued. Watching for updates…");
    try {
      const before = await load();
      const baseline = new Set(before.map((f) => f.path));
      const baselineUpdated = new Map(before.map((f) => [f.path, f.narrative_updated_at]));

      await api.refreshRepo(id);

      const start = Date.now();
      const TIMEOUT_MS = 3 * 60 * 1000;

      if (pollRef.current !== null) window.clearInterval(pollRef.current);
      pollRef.current = window.setInterval(async () => {
        try {
          const current = await load();
          const newPaths = current.filter((f) => !baseline.has(f.path));
          const updated = current.filter(
            (f) => baseline.has(f.path) && baselineUpdated.get(f.path) !== f.narrative_updated_at
          );

          if (newPaths.length || updated.length) {
            setRefreshMsg(
              `Updated: ${newPaths.length} new file(s), ${updated.length} changed file(s). Still processing…`
            );
          }

          if (Date.now() - start > TIMEOUT_MS) {
            window.clearInterval(pollRef.current!);
            pollRef.current = null;
            setRefreshing(false);
            setRefreshMsg(
              newPaths.length || updated.length
                ? `Done. ${newPaths.length} new, ${updated.length} updated.`
                : "Refresh finished — no new commits to process (or all skipped as binaries/unchanged)."
            );
          }
        } catch {
          /* keep polling */
        }
      }, 4000);
    } catch (e) {
      setRefreshing(false);
      setRefreshMsg(`Refresh failed: ${(e as Error).message}`);
    }
  };

  return (
    <>
      <div className="panel" style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div>
          <strong>Manual refresh</strong>{" "}
          <span className="muted" style={{ fontSize: 12 }}>
            Pulls latest commits, builds narratives, and commits an updated README to the default branch.
          </span>
        </div>
        <button onClick={onRefresh} disabled={refreshing}>
          {refreshing ? "Refreshing…" : "Refresh now"}
        </button>
      </div>
      {refreshMsg && <div className="panel muted" style={{ fontSize: 13 }}>{refreshMsg}</div>}

      <div className="panel">
        <h2>Start here</h2>
        {startHere.length === 0 && <div className="muted">Backfill in progress — refresh in a minute.</div>}
        <ul className="file-list">
          {startHere.map((f) => (
            <li key={f.id}>
              <Link to={`/repos/${id}/files/${f.id}`}>{f.path}</Link>{" "}
              <span className="muted" style={{ fontSize: 12 }}>· {f.touches} commits</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="panel">
        <h2>All files ({files.length})</h2>
        <ul className="file-list">
          {files.map((f) => (
            <li key={f.id}>
              <Link to={`/repos/${id}/files/${f.id}`}>{f.path}</Link>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
