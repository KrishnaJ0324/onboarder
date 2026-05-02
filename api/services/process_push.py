"""Process a single push webhook payload: walk commits, update narratives, regen README."""
import logging

from ..crypto import decrypt
from ..db import pool
from .context import get_commit_context
from .narrative import update_file_for_commit

log = logging.getLogger(__name__)


async def process_push(repo_id: int, payload: dict) -> None:
    repo = await pool().fetchrow(
        "SELECT full_name, default_branch, encrypted_pat FROM repos WHERE id = $1", repo_id
    )
    if not repo:
        log.warning("process_push: repo %s vanished", repo_id)
        return

    pat = decrypt(repo["encrypted_pat"])
    full_name = repo["full_name"]
    default_branch = repo["default_branch"]

    ref = payload.get("ref", "")
    if not ref.endswith(f"/{default_branch}"):
        log.info("process_push: ignoring push to %s (default is %s)", ref, default_branch)
        return

    commits = payload.get("commits") or []
    any_change = False

    for commit_summary in commits:
        sha = commit_summary.get("id") or commit_summary.get("sha")
        if not sha:
            continue
        # Skip docbot's own README refresh commits to avoid a feedback loop
        msg = (commit_summary.get("message") or "").strip()
        if msg.startswith("docs: refresh README via docbot"):
            log.info("process_push: skipping docbot self-commit %s", sha)
            continue
        # Idempotency: skip if we've already processed this commit
        seen = await pool().fetchval("SELECT 1 FROM commits WHERE repo_id=$1 AND sha=$2", repo_id, sha)
        if seen:
            continue

        try:
            ctx = await get_commit_context(full_name, pat, sha)
        except Exception as e:
            log.exception("failed to fetch commit %s: %s", sha, e)
            continue

        for fc in ctx["files"]:
            try:
                changed = await update_file_for_commit(
                    repo_id=repo_id,
                    repo_full_name=full_name,
                    pat=pat,
                    file_change=fc,
                    commit_sha=sha,
                    committed_at=ctx["committed_at"],
                    author=ctx["author"],
                    commit_message=ctx["message"],
                    pr_title=ctx["pr_title"],
                    pr_body=ctx["pr_body"],
                    pr_url=ctx["pr_url"],
                )
                any_change = any_change or changed
            except Exception:
                log.exception("file update failed for %s in %s", fc.get("filename"), sha)

        await pool().execute(
            """
            INSERT INTO commits (repo_id, sha, message, author, committed_at)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (repo_id, sha) DO NOTHING
            """,
            repo_id, sha, ctx["message"], ctx["author"],
            ctx["committed_at"] and __import__("datetime").datetime.fromisoformat(ctx["committed_at"].replace("Z", "+00:00")),
        )
        await pool().execute(
            "UPDATE repos SET last_processed_sha = $1 WHERE id = $2", sha, repo_id
        )

    if any_change:
        from .readme import regenerate_readme_pr
        try:
            await regenerate_readme_pr(repo_id)
        except Exception:
            log.exception("README regen failed for repo %s", repo_id)
