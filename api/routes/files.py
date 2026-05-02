from fastapi import APIRouter, HTTPException
from .. import github
from ..crypto import decrypt
from ..db import pool
from ..models import FileOut

router = APIRouter(prefix="/api/repos/{repo_id}/files", tags=["files"])


@router.get("", response_model=list[FileOut])
async def list_files(repo_id: int):
    rows = await pool().fetch(
        """
        SELECT id, path, current_narrative_md, narrative_updated_at
        FROM files WHERE repo_id = $1
        ORDER BY path
        """,
        repo_id,
    )
    return [dict(r) for r in rows]


@router.get("/by-path", response_model=FileOut)
async def get_file(repo_id: int, path: str):
    row = await pool().fetchrow(
        """
        SELECT id, path, current_narrative_md, narrative_updated_at
        FROM files WHERE repo_id = $1 AND path = $2
        """,
        repo_id, path,
    )
    if not row:
        raise HTTPException(404, "File not found")
    return dict(row)


@router.get("/{file_id}/content")
async def get_file_content(repo_id: int, file_id: int):
    file_row = await pool().fetchrow(
        "SELECT path FROM files WHERE id = $1 AND repo_id = $2", file_id, repo_id
    )
    if not file_row:
        raise HTTPException(404, "File not found")

    repo = await pool().fetchrow(
        "SELECT full_name, default_branch, encrypted_pat FROM repos WHERE id = $1", repo_id
    )
    if not repo:
        raise HTTPException(404, "Repo not found")

    pat = decrypt(repo["encrypted_pat"])
    content = await github.get_file_at(
        repo["full_name"], pat, file_row["path"], repo["default_branch"]
    )
    if content is None:
        raise HTTPException(404, "File not found in repo")
    return {"path": file_row["path"], "content": content}


@router.get("/start-here")
async def start_here(repo_id: int):
    """Return up to 10 files most likely to matter for a new contributor:
    most-touched (most file_history rows)."""
    rows = await pool().fetch(
        """
        SELECT f.id, f.path, COUNT(h.id) AS touches
        FROM files f LEFT JOIN file_history h ON h.file_id = f.id
        WHERE f.repo_id = $1
        GROUP BY f.id, f.path
        ORDER BY touches DESC, f.path
        LIMIT 10
        """,
        repo_id,
    )
    return [dict(r) for r in rows]
