import hmac
import hashlib
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request

from .db import pool
from .services.process_push import process_push

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


def _verify_signature(body: bytes, secret: str, signature_header: str | None) -> bool:
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


@router.post("/github")
async def github_webhook(
    request: Request,
    bg: BackgroundTasks,
    x_hub_signature_256: str | None = Header(None),
    x_github_event: str | None = Header(None),
):
    body = await request.body()
    payload = await request.json()

    full_name = (payload.get("repository") or {}).get("full_name")
    if not full_name:
        raise HTTPException(400, "No repository in payload")

    repo = await pool().fetchrow(
        "SELECT id, webhook_secret FROM repos WHERE full_name = $1", full_name
    )
    if not repo:
        raise HTTPException(404, "Repo not connected")

    if not _verify_signature(body, repo["webhook_secret"], x_hub_signature_256):
        raise HTTPException(401, "Bad signature")

    if x_github_event == "ping":
        return {"ok": True, "pong": True}

    if x_github_event == "push":
        bg.add_task(process_push, repo["id"], payload)
        return {"ok": True, "queued": True}

    return {"ok": True, "ignored": x_github_event}
