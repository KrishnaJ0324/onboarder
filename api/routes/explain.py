from fastapi import APIRouter, HTTPException
from .. import github
from ..crypto import decrypt
from ..db import pool
from ..llm import explain_file
from ..models import ExplainRequest, ExplainResponse

router = APIRouter(prefix="/api/explain", tags=["explain"])


@router.post("", response_model=ExplainResponse)
async def explain(req: ExplainRequest):
    repo = await pool().fetchrow(
        "SELECT full_name, default_branch, encrypted_pat FROM repos WHERE id = $1",
        req.repo_id,
    )
    if not repo:
        raise HTTPException(404, "Repo not found")

    pat = decrypt(repo["encrypted_pat"])
    content = await github.get_file_at(repo["full_name"], pat, req.path, repo["default_branch"])
    if content is None:
        raise HTTPException(404, "File not found in repo")

    explanation = await explain_file(req.path, content)
    return ExplainResponse(explanation=explanation)
