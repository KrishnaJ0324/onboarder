"""Anthropic Haiku wrapper. Strict JSON output with retry-repair. Prompt caching on prior context."""
import json
from pathlib import Path
from anthropic import AsyncAnthropic
from pydantic import ValidationError

from .config import settings
from .models import LLMNarrativeOutput

_README_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "readme.json"
README_SCHEMA_TEXT = _README_SCHEMA_PATH.read_text(encoding="utf-8")

_client = AsyncAnthropic(api_key=settings.anthropic_api_key)
MODEL = settings.anthropic_model

NARRATIVE_SYSTEM = """You are a code historian. For each file change you see, you produce four things:
1. what_changed: one sentence, plain English, no fluff.
2. why_changed: one sentence inferring the motivation. Use the commit message and PR description as primary evidence; only infer from the diff if those are unhelpful.
3. updated_narrative: a SHORT paragraph (3-6 sentences) describing how this file evolved into its current form. Rewrite the previous narrative in light of the new change. Include WHY non-obvious choices exist when you can tell. This is what a NEW contributor will read to understand the file.
4. confidence: "high" if the commit message + PR clearly explain the change, "medium" if you had to infer some, "low" if you are mostly guessing.

ALWAYS respond with ONLY a single JSON object matching this exact schema:
{"what_changed": str, "why_changed": str, "updated_narrative": str, "confidence": "low"|"medium"|"high"}
No prose before or after. No markdown code fences."""


async def _call_with_cache(system: str, cached_block: str, fresh_block: str) -> str:
    """Single Haiku call with prompt caching on the cached_block."""
    resp = await _client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=[{"type": "text", "text": system}],
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": cached_block,
                        "cache_control": {"type": "ephemeral"},
                    },
                    {"type": "text", "text": fresh_block},
                ],
            }
        ],
    )
    return resp.content[0].text


async def _repair_json(broken: str) -> str:
    resp = await _client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system="You repair invalid JSON. Output ONLY a single valid JSON object matching the requested schema. No prose, no fences.",
        messages=[
            {
                "role": "user",
                "content": (
                    "Repair this into valid JSON matching schema "
                    '{"what_changed": str, "why_changed": str, "updated_narrative": str, "confidence": "low"|"medium"|"high"}. '
                    "Do not invent new content, just fix the structure:\n\n" + broken
                ),
            }
        ],
    )
    return resp.content[0].text


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1] if "```" in text[3:] else text[3:]
        if text.startswith("json"):
            text = text[4:]
        text = text.rsplit("```", 1)[0]
    return text.strip()


async def update_narrative(
    *,
    path: str,
    prior_narrative: str,
    prior_file_content: str,
    diff: str,
    commit_message: str,
    pr_title: str | None,
    pr_body: str | None,
) -> tuple[LLMNarrativeOutput, bool]:
    """Returns (output, parse_error_flag). On unrecoverable parse failure, returns a low-confidence fallback."""
    cached = (
        f"FILE PATH: {path}\n\n"
        f"PRIOR NARRATIVE:\n{prior_narrative or '(none yet — this may be the first time we are documenting this file)'}\n\n"
        f"PRIOR FILE CONTENT (truncated):\n{prior_file_content[:8000]}"
    )
    fresh = (
        f"COMMIT MESSAGE:\n{commit_message}\n\n"
        f"PR TITLE: {pr_title or '(none)'}\n"
        f"PR DESCRIPTION:\n{pr_body or '(none)'}\n\n"
        f"DIFF:\n{diff[:8000]}"
    )

    raw = await _call_with_cache(NARRATIVE_SYSTEM, cached, fresh)
    cleaned = _strip_fences(raw)

    for attempt in range(2):
        try:
            data = json.loads(cleaned)
            return LLMNarrativeOutput(**data), False
        except (json.JSONDecodeError, ValidationError):
            if attempt == 0:
                cleaned = _strip_fences(await _repair_json(cleaned))
            continue

    return (
        LLMNarrativeOutput(
            what_changed="(could not parse model output — see raw response in logs)",
            why_changed="(parse failure)",
            updated_narrative=prior_narrative or "",
            confidence="low",
        ),
        True,
    )


EXPLAIN_SYSTEM = """You explain a single source file to a developer who has never seen it before.
Output: 1-2 short paragraphs. Cover: what this file is responsible for, the main entry points or exports, any non-obvious patterns. Plain prose, no bullet points unless a list is genuinely the clearest form."""


async def explain_file(path: str, content: str) -> str:
    resp = await _client.messages.create(
        model=MODEL,
        max_tokens=800,
        system=EXPLAIN_SYSTEM,
        messages=[{"role": "user", "content": f"FILE: {path}\n\n{content[:16000]}"}],
    )
    return resp.content[0].text


README_MODULE_SYSTEM = """You summarize one module of a codebase for a README.
Given the per-file narratives below, produce 3-5 sentences describing this module's purpose, what it contains, and how it relates to the rest of the system. Plain prose."""

README_DOC_SYSTEM = (
    "You produce a structured README as JSON for an open-source backend service.\n"
    "Output ONLY a single JSON object matching the JSON Schema below. No prose, no fences.\n"
    "Use the module summaries to fill values truthfully. For unknown fields, use sensible "
    "placeholders that satisfy the schema (e.g. semver '0.1.0', authentication 'none', a docker "
    "image tag derived from the repo name). Do NOT include a 'latest_commit' key — the caller "
    "fills that. Omit '$schema' and 'additionalProperties' meta-keys; output only the data object.\n\n"
    "SCHEMA:\n" + README_SCHEMA_TEXT
)


async def summarize_module(module_path: str, file_narratives: list[tuple[str, str]]) -> str:
    body = "\n\n".join(f"### {p}\n{n}" for p, n in file_narratives if n)
    if not body:
        return ""
    resp = await _client.messages.create(
        model=MODEL,
        max_tokens=600,
        system=README_MODULE_SYSTEM,
        messages=[{"role": "user", "content": f"MODULE: {module_path}\n\n{body[:12000]}"}],
    )
    return resp.content[0].text


async def _repair_generic_json(broken: str, schema_hint: str) -> str:
    resp = await _client.messages.create(
        model=MODEL,
        max_tokens=2000,
        system="You repair invalid JSON. Output ONLY a single valid JSON object matching the requested schema. No prose, no fences.",
        messages=[
            {
                "role": "user",
                "content": (
                    f"Repair this into valid JSON matching this schema:\n{schema_hint}\n\n"
                    "Do not invent new content, just fix the structure:\n\n" + broken
                ),
            }
        ],
    )
    return resp.content[0].text


async def generate_readme_doc(repo_full_name: str, module_summaries: list[tuple[str, str]]) -> dict:
    """Returns a dict matching readme.json (minus latest_commit). Caller validates + fills latest_commit."""
    body = "\n\n".join(f"## {m}\n{s}" for m, s in module_summaries if s)
    resp = await _client.messages.create(
        model=MODEL,
        max_tokens=2500,
        system=README_DOC_SYSTEM,
        messages=[{"role": "user", "content": f"REPO: {repo_full_name}\n\nMODULE SUMMARIES:\n{body[:14000]}"}],
    )
    raw = _strip_fences(resp.content[0].text)
    for attempt in range(2):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            if attempt == 0:
                raw = _strip_fences(await _repair_generic_json(raw, README_SCHEMA_TEXT))
                continue
            raise
