"""Schema-driven README regeneration.

The shape of the README is defined by `readme.json` at the repo root and mirrored
by Pydantic models in `api.models` (ReadmeDoc + nested types). The LLM produces a
JSON object conforming to that schema; we attach a deterministic `latest_commit`
section, validate the whole document, then render markdown so every service repo
ends up with the same structure.
"""
import logging
from collections import defaultdict

from .. import github, llm
from ..crypto import decrypt
from ..db import pool
from ..models import ReadmeDoc, LatestCommit, FileChange

log = logging.getLogger(__name__)


def _module_of(path: str) -> str:
    parts = path.split("/")
    return parts[0] if len(parts) > 1 else "root"


async def _build_latest_commit(repo_id: int) -> LatestCommit | None:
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
        return None

    rows = await pool().fetch(
        """
        SELECT f.path, h.what_md, h.why_md, h.confidence
        FROM file_history h
        JOIN files f ON f.id = h.file_id
        WHERE f.repo_id = $1 AND h.commit_sha = $2
        ORDER BY f.path
        """,
        repo_id, commit["sha"],
    )

    return LatestCommit(
        sha=commit["sha"],
        short_sha=commit["sha"][:7],
        author=commit["author"] or "unknown",
        message=commit["message"] or "",
        committed_at=commit["committed_at"].isoformat() if commit["committed_at"] else None,
        file_changes=[
            FileChange(
                path=r["path"],
                what_md=(r["what_md"] or "").strip() or "(no summary)",
                why_md=(r["why_md"] or None),
                confidence=r["confidence"] if r["confidence"] in {"high", "medium", "low"} else None,
            )
            for r in rows
        ],
    )


def _render_markdown(doc: ReadmeDoc) -> str:
    sm, ov, api, dev, dep, lc = (
        doc.service_metadata, doc.overview, doc.api_documentation,
        doc.development, doc.deployment, doc.latest_commit,
    )

    out: list[str] = [
        f"# {sm.name}",
        "",
        sm.description,
        "",
        f"**Version:** `{sm.version}`  ",
        f"**Maintainer:** {sm.maintainer.team} &lt;{sm.maintainer.email}&gt;",
        "",
        "## Overview",
        "",
        ov.purpose,
        "",
        "### Key Features",
        "",
    ]
    out += [f"- {f}" for f in ov.key_features]
    if ov.dependencies:
        out += ["", "### Dependencies", ""]
        out += [f"- {d}" for d in ov.dependencies]

    out += [
        "",
        "## API Documentation",
        "",
        f"- **Base URL:** `{api.base_url}`",
        f"- **Authentication:** `{api.authentication}`",
    ]
    if api.swagger_url:
        out.append(f"- **Swagger:** {api.swagger_url}")
    if api.key_endpoints:
        out += ["", "### Key Endpoints", ""]
        for ep in api.key_endpoints:
            out.append(f"- `{ep.method} {ep.path}` — {ep.description}")

    out += ["", "## Development", "", "### Setup", ""]
    out += [f"{i}. {step}" for i, step in enumerate(dev.setup_instructions, 1)]
    out += ["", f"- **Start:** `{dev.start_command}`"]
    if dev.test_command:
        out.append(f"- **Test:** `{dev.test_command}`")
    if dev.build_command:
        out.append(f"- **Build:** `{dev.build_command}`")

    out += [
        "",
        "## Deployment",
        "",
        f"- **Docker image:** `{dep.docker_image}`",
        "",
        "### Environment Variables",
        "",
    ]
    if dep.environment_variables:
        for ev in dep.environment_variables:
            req = " *(required)*" if ev.required else ""
            out.append(f"- `{ev.name}`{req} — {ev.description}")
    else:
        out.append("_None._")

    out += ["", "## Latest Commit", ""]
    short = lc.short_sha or lc.sha[:7]
    first_line = lc.message.splitlines()[0] if lc.message else ""
    header = f"**`{short}`** by {lc.author} — {first_line}".rstrip(" —")
    out += [header, ""]
    if lc.file_changes:
        for fc in lc.file_changes:
            out.append(f"- `{fc.path}` — {fc.what_md}")
    else:
        out.append("_No tracked file changes in this commit._")
    out.append("")
    return "\n".join(out)


def _placeholder_latest_commit() -> LatestCommit:
    return LatestCommit(
        sha="0000000",
        short_sha="0000000",
        author="unknown",
        message="(no commits processed yet)",
        file_changes=[],
    )


def _readmes_equal(a: str | None, b: str | None) -> bool:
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

    try:
        doc_dict = await llm.generate_readme_doc(full_name, module_summaries)
    except Exception:
        log.exception("readme doc generation failed for %s", full_name)
        return

    latest = await _build_latest_commit(repo_id) or _placeholder_latest_commit()
    doc_dict["latest_commit"] = latest.model_dump()

    try:
        doc = ReadmeDoc.model_validate(doc_dict)
    except Exception:
        log.exception("readme doc failed schema validation for %s; raw=%s", full_name, doc_dict)
        await pool().execute(
            "INSERT INTO readme_runs (repo_id, pr_number, status) VALUES ($1, $2, $3)",
            repo_id, None, "schema_validation_failed",
        )
        return

    readme_md = _render_markdown(doc)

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
