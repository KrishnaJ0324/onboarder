import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, FileHistoryEntry, FileItem } from "../api";

export default function FileView() {
  const { repoId, fileId } = useParams();
  const rid = Number(repoId), fid = Number(fileId);

  const [file, setFile] = useState<FileItem | null>(null);
  const [history, setHistory] = useState<FileHistoryEntry[]>([]);
  const [code, setCode] = useState<string | null>(null);
  const [codeErr, setCodeErr] = useState<string | null>(null);
  const [showNarrative, setShowNarrative] = useState(false);

  useEffect(() => {
    api.listFiles(rid).then((fs) => setFile(fs.find((f) => f.id === fid) || null));
    api.fileHistory(fid).then(setHistory);
    api
      .fileContent(rid, fid)
      .then((r) => setCode(r.content))
      .catch((e) => setCodeErr(e.message || String(e)));
  }, [rid, fid]);

  if (!file) return <div className="muted">Loading…</div>;

  return (
    <>
      <div style={{ marginBottom: 8 }}>
        <Link to={`/repos/${rid}`}>← back to repo</Link>
      </div>

      <div className="panel">
        <h2>Source</h2>
        {codeErr && <div className="error">{codeErr}</div>}
        {!codeErr && code === null && <div className="muted">Loading file…</div>}
        {code !== null && (
          <pre style={{ maxHeight: 600, overflow: "auto", margin: 0 }}>
            <code>{code}</code>
          </pre>
        )}
      </div>
      <div className="panel">
        <h2>{file.path}</h2>
        <div className="row" style={{ marginTop: 4 }}>
          <button onClick={() => setShowNarrative((v) => !v)}>
            {showNarrative ? "Hide explanation" : "Explain this file"}
          </button>
          <span className="muted" style={{ fontSize: 12 }}>
            Shows the rolling narrative Onboarder maintains for this file.
          </span>
        </div>
        {showNarrative && (
          file.current_narrative_md ? (
            <div className="narrative" style={{ marginTop: 12 }}>{file.current_narrative_md}</div>
          ) : (
            <div className="muted" style={{ marginTop: 12 }}>No narrative yet.</div>
          )
        )}
      </div>
      <div className="panel">
        <h2>Timeline ({history.length})</h2>
        {history.length === 0 && <div className="muted">No history yet.</div>}
        {history.map((h) => (
          <div key={h.id} className="timeline-entry">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <span className="sha">{h.commit_sha.slice(0, 7)}</span>
              {h.confidence && (
                <span className={`confidence ${h.confidence}`}>{h.confidence}</span>
              )}
            </div>
            <div style={{ marginTop: 6 }}>
              <strong>What:</strong> {h.what_md}
            </div>
            <div style={{ marginTop: 4 }}>
              <strong>Why:</strong> {h.why_md}
            </div>
            <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>
              {h.author && <>by {h.author} </>}
              {h.committed_at && <>· {new Date(h.committed_at).toLocaleString()} </>}
              {h.pr_url && (
                <>
                  · <a href={h.pr_url} target="_blank" rel="noreferrer">PR: {h.pr_title}</a>
                </>
              )}
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
