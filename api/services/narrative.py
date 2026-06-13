"""Per-file narrative update pipeline."""
import hashlib
import logging
from datetime import datetime

from .. import github, llm
from ..db import pool

log = logging.getLogger(__name__)

SKIP_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".lock", ".min.js", ".map", ".svg", ".ico", ".woff", ".woff2"}
SKIP_PATH_PARTS = {"node_modules", "dist", "build", ".next", "__pycache__", "venv", ".venv"}
# README is the artifact Onboarder itself rewrites — never treat its changes as
# a tracked file event, otherwise the latest entry on every repo becomes the
# README refresh instead of the real code change that triggered it.
SKIP_BASENAMES = {"readme.md", "readme.rst", "readme.txt", "readme"}


def _should_skip_path(path: str) -> bool:
    lower = path.lower()
    if lower.rsplit("/", 1)[-1] in SKIP_BASENAMES:
        return True
    if any(part in path.split("/") for part in SKIP_PATH_PARTS):
        return True
    return any(lower.endswith(ext) for ext in SKIP_EXTENSIONS)


def _content_hash(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", errors="replace")).hexdigest()


async def _upsert_file(repo_id: int, path: str) -> dict:
    return dict(
        await pool().fetchrow(
            """
            INSERT INTO files (repo_id, path) VALUES ($1, $2)
            ON CONFLICT (repo_id, path) DO UPDATE SET path = EXCLUDED.path
            RETURNING id, path, content_hash, current_narrative_md
            """,
            repo_id, path,
        )
    )


async def update_file_for_commit(
    *,
    repo_id: int,
    repo_full_name: str,
    pat: str,
    file_change: dict,
    commit_sha: str,
    committed_at: str | None,
    author: str | None,
    commit_message: str,
    pr_title: str | None,
    pr_body: str | None,
    pr_url: str | None,
) -> bool:
    """Returns True if a narrative update happened."""
    path = file_change.get("filename")
    status = file_change.get("status")
    if not path or _should_skip_path(path):
        return False
    if status == "removed":
        return False

    diff = file_change.get("patch") or ""
    if not diff:
        return False

    file_row = await _upsert_file(repo_id, path)

    current_content = await github.get_file_at(repo_full_name, pat, path, commit_sha) or ""
    new_hash = _content_hash(current_content) if current_content else None

    if new_hash and new_hash == file_row.get("content_hash"):
        log.info("skip unchanged %s @ %s", path, commit_sha[:7])
        return False

    output, parse_err = await llm.update_narrative(
        path=path,
        prior_narrative=file_row.get("current_narrative_md") or "",
        prior_file_content=current_content,
        diff=diff,
        commit_message=commit_message,
        pr_title=pr_title,
        pr_body=pr_body,
    )

    committed_dt = datetime.fromisoformat(committed_at.replace("Z", "+00:00")) if committed_at else None

    async with pool().acquire() as con:
        async with con.transaction():
            await con.execute(
                """
                INSERT INTO file_history
                  (file_id, commit_sha, committed_at, author, what_md, why_md, confidence,
                   commit_message, pr_title, pr_url, parse_error)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                """,
                file_row["id"], commit_sha, committed_dt, author,
                output.what_changed, output.why_changed, output.confidence,
                commit_message, pr_title, pr_url, parse_err,
            )
            await con.execute(
                """
                UPDATE files
                SET current_narrative_md = $1,
                    narrative_updated_at = NOW(),
                    content_hash = $2
                WHERE id = $3
                """,
                output.updated_narrative, new_hash, file_row["id"],
            )

    return True
