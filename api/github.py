"""PAT-based GitHub REST helpers. Every function takes the PAT explicitly — no globals."""
from typing import Any
import httpx

API = "https://api.github.com"


def _headers(pat: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {pat}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


async def get_repo(full_name: str, pat: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(f"{API}/repos/{full_name}", headers=_headers(pat))
        r.raise_for_status()
        return r.json()


async def create_webhook(full_name: str, pat: str, callback_url: str, secret: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(
            f"{API}/repos/{full_name}/hooks",
            headers=_headers(pat),
            json={
                "name": "web",
                "active": True,
                "events": ["push"],
                "config": {
                    "url": callback_url,
                    "content_type": "json",
                    "secret": secret,
                    "insecure_ssl": "0",
                },
            },
        )
        r.raise_for_status()
        return r.json()


async def delete_webhook(full_name: str, pat: str, hook_id: int) -> None:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.delete(f"{API}/repos/{full_name}/hooks/{hook_id}", headers=_headers(pat))
        if r.status_code not in (204, 404):
            r.raise_for_status()


async def get_commit(full_name: str, pat: str, sha: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{API}/repos/{full_name}/commits/{sha}", headers=_headers(pat))
        r.raise_for_status()
        return r.json()


async def get_file_at(full_name: str, pat: str, path: str, ref: str) -> str | None:
    """Returns decoded file content, or None if not found."""
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(
            f"{API}/repos/{full_name}/contents/{path}",
            headers={**_headers(pat), "Accept": "application/vnd.github.raw"},
            params={"ref": ref},
        )
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.text


async def list_recent_commits(full_name: str, pat: str, branch: str, limit: int = 50) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(
            f"{API}/repos/{full_name}/commits",
            headers=_headers(pat),
            params={"sha": branch, "per_page": min(limit, 100)},
        )
        r.raise_for_status()
        return r.json()[:limit]


async def list_prs_for_commit(full_name: str, pat: str, sha: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(
            f"{API}/repos/{full_name}/commits/{sha}/pulls",
            headers={**_headers(pat), "Accept": "application/vnd.github.groot-preview+json"},
        )
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return r.json()


async def get_default_branch_sha(full_name: str, pat: str, branch: str) -> str:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(f"{API}/repos/{full_name}/git/ref/heads/{branch}", headers=_headers(pat))
        r.raise_for_status()
        return r.json()["object"]["sha"]


async def create_branch(full_name: str, pat: str, new_branch: str, from_sha: str) -> None:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(
            f"{API}/repos/{full_name}/git/refs",
            headers=_headers(pat),
            json={"ref": f"refs/heads/{new_branch}", "sha": from_sha},
        )
        if r.status_code == 422:  # already exists
            return
        r.raise_for_status()


async def put_file(
    full_name: str, pat: str, path: str, content: str, message: str, branch: str, sha: str | None
) -> dict[str, Any]:
    import base64
    body: dict[str, Any] = {
        "message": message,
        "content": base64.b64encode(content.encode()).decode(),
        "branch": branch,
    }
    if sha:
        body["sha"] = sha
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.put(
            f"{API}/repos/{full_name}/contents/{path}", headers=_headers(pat), json=body
        )
        r.raise_for_status()
        return r.json()


async def get_file_sha(full_name: str, pat: str, path: str, ref: str) -> str | None:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(
            f"{API}/repos/{full_name}/contents/{path}",
            headers=_headers(pat),
            params={"ref": ref},
        )
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json().get("sha")


async def open_pr(
    full_name: str, pat: str, title: str, body: str, head: str, base: str
) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(
            f"{API}/repos/{full_name}/pulls",
            headers=_headers(pat),
            json={"title": title, "body": body, "head": head, "base": base},
        )
        r.raise_for_status()
        return r.json()
