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


# ---- README schema (mirrors readme.json — keep in sync) -------------------
class Maintainer(BaseModel):
    team: str
    email: str


class ServiceMetadata(BaseModel):
    name: str
    version: str
    description: str = Field(min_length=20, max_length=300)
    maintainer: Maintainer


class Overview(BaseModel):
    purpose: str = Field(min_length=50)
    key_features: list[str] = Field(min_length=2, max_length=8)
    dependencies: list[str] = Field(default_factory=list)


class KeyEndpoint(BaseModel):
    path: str
    method: str
    description: str


class ApiDocumentation(BaseModel):
    base_url: str
    authentication: Literal["jwt", "api-key", "oauth", "none"]
    swagger_url: str | None = None
    key_endpoints: list[KeyEndpoint] = Field(default_factory=list)


class Development(BaseModel):
    setup_instructions: list[str] = Field(min_length=1)
    start_command: str
    test_command: str | None = None
    build_command: str | None = None


class EnvVar(BaseModel):
    name: str
    description: str
    required: bool | None = None


class Deployment(BaseModel):
    docker_image: str
    environment_variables: list[EnvVar] = Field(default_factory=list)


class FileChange(BaseModel):
    path: str
    what_md: str
    why_md: str | None = None
    confidence: Literal["high", "medium", "low"] | None = None


class LatestCommit(BaseModel):
    sha: str
    short_sha: str | None = None
    author: str
    message: str
    committed_at: str | None = None
    file_changes: list[FileChange] = Field(default_factory=list)


class ReadmeDoc(BaseModel):
    service_metadata: ServiceMetadata
    overview: Overview
    api_documentation: ApiDocumentation
    development: Development
    deployment: Deployment
    latest_commit: LatestCommit

    model_config = {"extra": "ignore"}
