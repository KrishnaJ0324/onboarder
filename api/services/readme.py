"""Two-step README regeneration, committed directly to the default branch."""
import logging
from collections import defaultdict

from .. import github, llm
from ..crypto import decrypt
from ..db import pool

log = logging.getLogger(__name__)


def _module_of(path: str) -> str:
    parts = path.split("/")
    return parts[0] if len(parts) > 1 else "root"


async def _latest_commit_section(repo_id: int) -> str:
    """Render a deterministic 'Latest Commit' markdown section from the most recent
    *user* commit we've processed (docbot's own README refresh commits are excluded)
    and its file_history rows. Empty string if none."""
    commit = await pool().fetchrow(
        """
        SELECT sha, message, author, committed_at
        FROM commits
        WHERE repo_id = $1
          AND (message IS NULL OR message NOT LIKE 'docs: refresh README via docbot%%')
        ORDER BY committed_at DESC NULLS LAST, id DESC
        LIMIT 1
        """,
        repo_id,
    )
    if not commit:
        return ""

    rows = await pool().fetch(
        """
        SELECT f.path, h.what_md
        FROM file_history h
        JOIN files f ON f.id = h.file_id
        WHERE f.repo_id = $1 AND h.commit_sha = $2
        ORDER BY f.path
        """,
        repo_id, commit["sha"],
    )

    short_sha = commit["sha"][:7]
    first_line = (commit["message"] or "").splitlines()[0] if commit["message"] else ""
    author = commit["author"] or "unknown"

    lines = [
        "## Latest Commit",
        "",
        f"**`{short_sha}`** by {author} — {first_line}".rstrip(" —"),
        "",
    ]
    if rows:
        for r in rows:
            what = (r["what_md"] or "").strip() or "_(no summary)_"
            lines.append(f"- `{r['path']}` — {what}")
    else:
        lines.append("_No tracked file changes in this commit._")
    lines.append("")
    return "\n".join(lines)


def _readmes_equal(a: str | None, b: str | None) -> bool:
    """Compare with whitespace tolerance — GitHub may normalize trailing newlines."""
    if a is None or b is None:
        return False
    return a.strip() == b.strip()


async def _fetch_readme_content(full_name: str, pat: str, branch: str) -> str | None:
    try:
        return await github.get_file_at(full_name, pat, "README.md", branch)
    except Exception:
        return None


async def regenerate_readme_pr(repo_id: int) -> None:
    repo = await pool().fetchrow(
        "SELECT full_name, default_branch, encrypted_pat FROM repos WHERE id=$1", repo_id
    )
    if not repo:
        return

    pat = decrypt(repo["encrypted_pat"])
    full_name = repo["full_name"]
    base_branch = repo["default_branch"]

    files = await pool().fetch(
        """
        SELECT path, current_narrative_md
        FROM files
        WHERE repo_id = $1 AND current_narrative_md IS NOT NULL
        ORDER BY path
        """,
        repo_id,
    )
    if not files:
        log.info("no narratives yet, skipping readme regen")
        return

    by_module: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for f in files:
        by_module[_module_of(f["path"])].append((f["path"], f["current_narrative_md"]))

    module_summaries: list[tuple[str, str]] = []
    for module, file_narratives in sorted(by_module.items()):
        try:
            summary = await llm.summarize_module(module, file_narratives)
            if summary:
                module_summaries.append((module, summary))
        except Exception:
            log.exception("module summary failed for %s", module)

    if not module_summaries:
        return

    readme_md = await llm.assemble_readme(full_name, module_summaries)

    latest_section = await _latest_commit_section(repo_id)
    if latest_section:
        readme_md = readme_md.rstrip() + "\n\n" + latest_section

    existing = await _fetch_readme_content(full_name, pat, base_branch)
    if _readmes_equal(existing, readme_md):
        await pool().execute(
            "INSERT INTO readme_runs (repo_id, pr_number, status) VALUES ($1, $2, $3)",
            repo_id, None, "skipped_no_change",
        )
        log.info("readme unchanged on %s, skipping commit", base_branch)
        return

    existing_sha = await github.get_file_sha(full_name, pat, "README.md", base_branch)
    await github.put_file(
        full_name, pat, "README.md", readme_md,
        message="docs: refresh README via docbot", branch=base_branch, sha=existing_sha,
    )

    await pool().execute(
        "INSERT INTO readme_runs (repo_id, pr_number, status) VALUES ($1, $2, $3)",
        repo_id, None, "committed",
    )
    log.info("readme committed directly to %s", base_branch)
