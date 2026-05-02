"""Enrich a commit with its linked PR title + body, when one exists."""
from .. import github


async def get_commit_context(full_name: str, pat: str, sha: str) -> dict:
    commit = await github.get_commit(full_name, pat, sha)
    message = (commit.get("commit") or {}).get("message", "")
    author = ((commit.get("commit") or {}).get("author") or {}).get("name")
    committed_at = ((commit.get("commit") or {}).get("author") or {}).get("date")
    files = commit.get("files") or []

    pr_title = None
    pr_body = None
    pr_url = None
    prs = await github.list_prs_for_commit(full_name, pat, sha)
    if prs:
        pr_title = prs[0].get("title")
        pr_body = prs[0].get("body")
        pr_url = prs[0].get("html_url")

    return {
        "sha": sha,
        "message": message,
        "author": author,
        "committed_at": committed_at,
        "files": files,
        "pr_title": pr_title,
        "pr_body": pr_body,
        "pr_url": pr_url,
    }
