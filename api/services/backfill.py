"""On first connect: walk the last 50 commits oldest-to-newest, build narratives."""
import logging

from ..crypto import decrypt
from ..db import pool
from .. import github
from .context import get_commit_context
from .narrative import update_file_for_commit

log = logging.getLogger(__name__)


async def backfill_repo(repo_id: int, limit: int = 50) -> None:
    repo = await pool().fetchrow(
        "SELECT full_name, default_branch, encrypted_pat FROM repos WHERE id=$1", repo_id
    )
    if not repo:
        return
    pat = decrypt(repo["encrypted_pat"])
    full_name = repo["full_name"]

    log.info("backfill start: %s (last %d commits)", full_name, limit)
    try:
        commits = await github.list_recent_commits(full_name, pat, repo["default_branch"], limit)
    except Exception:
        log.exception("backfill: failed to list commits")
        return

    any_change = False
    new_commit_recorded = False
    for commit in reversed(commits):  # oldest first
        sha = commit["sha"]
        # Skip Onboarder's own README refresh commits so they don't pollute the
        # latest-commit section or burn LLM cycles.
        msg_preview = ((commit.get("commit") or {}).get("message") or "").strip()
        if msg_preview.startswith("docs: refresh README via "):
            log.info("backfill: skipping Onboarder self-commit %s", sha[:7])
            continue
        seen = await pool().fetchval(
            "SELECT 1 FROM commits WHERE repo_id=$1 AND sha=$2", repo_id, sha
        )
        if seen:
            continue
        try:
            ctx = await get_commit_context(full_name, pat, sha)
        except Exception:
            log.exception("backfill: ctx for %s failed", sha)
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
                log.exception("backfill: file %s @ %s failed", fc.get("filename"), sha)

        import datetime as _dt
        result = await pool().execute(
            """
            INSERT INTO commits (repo_id, sha, message, author, committed_at)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (repo_id, sha) DO NOTHING
            """,
            repo_id, sha, ctx["message"], ctx["author"],
            ctx["committed_at"] and _dt.datetime.fromisoformat(ctx["committed_at"].replace("Z", "+00:00")),
        )
        if result and result.endswith(" 1"):
            new_commit_recorded = True

    await pool().execute(
        "UPDATE repos SET last_processed_sha=$1 WHERE id=$2",
        commits[0]["sha"] if commits else None, repo_id,
    )

    if any_change or new_commit_recorded:
        try:
            from .readme import regenerate_readme_pr
            await regenerate_readme_pr(repo_id)
        except Exception:
            log.exception("backfill: readme regen failed")
    else:
        log.info("backfill: nothing new, skipping README regen")

    log.info("backfill done: %s", full_name)
