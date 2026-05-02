import secrets
import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException

from .. import github
from ..config import settings
from ..crypto import encrypt, decrypt
from ..db import pool
from ..models import ConnectRepoRequest, RepoOut

router = APIRouter(prefix="/api/repos", tags=["repos"])


@router.get("", response_model=list[RepoOut])
async def list_repos():
    rows = await pool().fetch(
        "SELECT id, full_name, default_branch, last_processed_sha, connected_at FROM repos ORDER BY connected_at DESC"
    )
    return [dict(r) for r in rows]


@router.post("", response_model=RepoOut)
async def connect_repo(req: ConnectRepoRequest, bg: BackgroundTasks):
    try:
        repo = await github.get_repo(req.full_name, req.pat)
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=400, detail=f"Cannot access repo: {e.response.status_code}")

    default_branch = repo.get("default_branch", "main")
    webhook_secret = secrets.token_urlsafe(32)
    webhook_id: int | None = None

    if settings.public_webhook_url:
        callback = settings.public_webhook_url.rstrip("/") + "/api/webhooks/github"
        try:
            hook = await github.create_webhook(req.full_name, req.pat, callback, webhook_secret)
            webhook_id = hook["id"]
        except httpx.HTTPStatusError as e:
            raise HTTPException(status_code=400, detail=f"Cannot create webhook: {e.response.status_code} {e.response.text}")

    encrypted = encrypt(req.pat)

    row = await pool().fetchrow(
        """
        INSERT INTO repos (full_name, default_branch, webhook_id, webhook_secret, encrypted_pat)
        VALUES ($1, $2, $3, $4, $5)
        ON CONFLICT (full_name) DO UPDATE
          SET default_branch = EXCLUDED.default_branch,
              webhook_id = EXCLUDED.webhook_id,
              webhook_secret = EXCLUDED.webhook_secret,
              encrypted_pat = EXCLUDED.encrypted_pat
        RETURNING id, full_name, default_branch, last_processed_sha, connected_at
        """,
        req.full_name, default_branch, webhook_id, webhook_secret, encrypted,
    )

    # Kick off backfill of recent commits in the background
    from ..services.backfill import backfill_repo
    bg.add_task(backfill_repo, row["id"])

    return dict(row)


@router.post("/{repo_id}/refresh")
async def refresh_repo(repo_id: int, bg: BackgroundTasks):
    row = await pool().fetchrow("SELECT id FROM repos WHERE id = $1", repo_id)
    if not row:
        raise HTTPException(404, "Repo not found")
    from ..services.backfill import backfill_repo
    from ..services import refresh_state

    async def run():
        try:
            await backfill_repo(repo_id, 20)
        finally:
            refresh_state.mark_finished(repo_id)

    refresh_state.mark_started(repo_id)  # mark synchronously so an immediate status poll sees it
    bg.add_task(run)
    return {"ok": True, "queued": True}


@router.get("/{repo_id}/refresh-status")
async def refresh_status(repo_id: int):
    from ..services import refresh_state
    return {"running": refresh_state.is_running(repo_id)}


@router.delete("/{repo_id}")
async def disconnect_repo(repo_id: int):
    row = await pool().fetchrow(
        "SELECT full_name, webhook_id, encrypted_pat FROM repos WHERE id = $1", repo_id
    )
    if not row:
        raise HTTPException(404, "Repo not found")

    if row["webhook_id"]:
        try:
            pat = decrypt(row["encrypted_pat"])
            await github.delete_webhook(row["full_name"], pat, row["webhook_id"])
        except Exception:
            pass  # best-effort; still remove the row

    await pool().execute("DELETE FROM repos WHERE id = $1", repo_id)
    return {"ok": True}
