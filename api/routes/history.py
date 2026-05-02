from fastapi import APIRouter
from ..db import pool
from ..models import FileHistoryOut

router = APIRouter(prefix="/api/files/{file_id}/history", tags=["history"])


@router.get("", response_model=list[FileHistoryOut])
async def file_history(file_id: int):
    rows = await pool().fetch(
        """
        SELECT id, commit_sha, committed_at, author, what_md, why_md, confidence,
               commit_message, pr_title, pr_url
        FROM file_history
        WHERE file_id = $1
        ORDER BY committed_at DESC NULLS LAST, created_at DESC
        """,
        file_id,
    )
    return [dict(r) for r in rows]
