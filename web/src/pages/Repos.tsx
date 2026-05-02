import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, Repo } from "../api";

export default function Repos() {
  const [repos, setRepos] = useState<Repo[]>([]);
  const [fullName, setFullName] = useState("");
  const [pat, setPat] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function refresh() {
    setRepos(await api.listRepos());
  }

  useEffect(() => { refresh(); }, []);

  async function connect(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      await api.connectRepo(fullName.trim(), pat.trim());
      setFullName(""); setPat("");
      await refresh();
    } catch (e: any) {
      setErr(e.message || String(e));
    } finally {
      setBusy(false);
    }
  }

  async function disconnect(id: number) {
    if (!confirm("Disconnect this repo and remove its webhook?")) return;
    await api.disconnectRepo(id);
    await refresh();
  }

  return (
    <>
      <div className="panel">
        <h2>Connect a repo</h2>
        <form className="col" onSubmit={connect}>
          <input
            type="text"
            placeholder="owner/name (e.g. acme/auth-service)"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            required
          />
          <input
            type="password"
            placeholder="GitHub PAT (scopes: repo, admin:repo_hook)"
            value={pat}
            onChange={(e) => setPat(e.target.value)}
            required
          />
          <div className="row">
            <button disabled={busy} type="submit">
              {busy ? "Connecting…" : "Connect"}
            </button>
            <span className="muted" style={{ fontSize: 12 }}>
              The PAT is encrypted at rest. We create a push webhook on the repo and backfill the last 50 commits.
            </span>
          </div>
          {err && <div className="error">{err}</div>}
        </form>
      </div>

      <div className="panel">
        <h2>Connected repos</h2>
        {repos.length === 0 && <div className="muted">No repos yet — connect one above.</div>}
        {repos.map((r) => (
          <div key={r.id} className="repo-row">
            <div>
              <Link to={`/repos/${r.id}`}>{r.full_name}</Link>
              <div className="muted" style={{ fontSize: 12 }}>
                branch <code>{r.default_branch}</code>
                {r.last_processed_sha && <> · last sha <span className="sha">{r.last_processed_sha.slice(0, 7)}</span></>}
              </div>
            </div>
            <button className="danger" onClick={() => disconnect(r.id)}>Disconnect</button>
          </div>
        ))}
      </div>
    </>
  );
}
