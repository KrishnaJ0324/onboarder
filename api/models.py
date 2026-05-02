from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class ConnectRepoRequest(BaseModel):
    full_name: str = Field(..., pattern=r"^[\w.-]+/[\w.-]+$", description="owner/name")
    pat: str = Field(..., min_length=10)


class RepoOut(BaseModel):
    id: int
    full_name: str
    default_branch: str
    last_processed_sha: str | None
    connected_at: datetime


class FileOut(BaseModel):
    id: int
    path: str
    current_narrative_md: str | None
    narrative_updated_at: datetime | None


class FileHistoryOut(BaseModel):
    id: int
    commit_sha: str
    committed_at: datetime | None
    author: str | None
    what_md: str | None
    why_md: str | None
    confidence: str | None
    commit_message: str | None
    pr_title: str | None
    pr_url: str | None


class LLMNarrativeOutput(BaseModel):
    what_changed: str
    why_changed: str
    updated_narrative: str
    confidence: Literal["low", "medium", "high"]


class ExplainRequest(BaseModel):
    repo_id: int
    path: str


class ExplainResponse(BaseModel):
    explanation: str
