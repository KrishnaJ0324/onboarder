# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`Onboarder` is an auto-documentation service for a multi-repo BaaS platform. A user connects a GitHub repo + PAT through the React dashboard; on every push, Claude Haiku writes a per-file "what changed and why" entry, updates a rolling per-file narrative, and opens a PR to refresh the repo's `README.md`. Audience: open-source contributors who land on a service repo cold and need to understand how it got this way.

## Commands

Backend (Python ≥3.11):
```bash
docker compose up -d                                        # Postgres on :5432
uv sync                                                     # or: pip install -e .
uvicorn api.main:app --reload --port 8000                   # API + worker in one process
```

Frontend (Vite proxies /api → :8000):
```bash
cd web && npm install && npm run dev                        # http://localhost:5173
```

Webhook plumbing for local dev:
```bash
ngrok http 8000                                             # set the https URL as PUBLIC_WEBHOOK_URL in .env
```

PAT encryption key (one-time):
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

There is no test suite yet. Migrations in `migrations/*.sql` run automatically on FastAPI startup via `api.db.init_pool` — do not invoke them manually.

## Architecture

**Single FastAPI process, no queue.** The plan considered RabbitMQ but the MVP uses FastAPI `BackgroundTasks` instead. Webhook handler returns 200 immediately and dispatches `process_push` in the background. If you find yourself wanting a real queue, that is the seam — replace the `bg.add_task(...)` call sites in `api/webhook.py` and `api/routes/repos.py`.

**Per-repo PAT model, no global GitHub token.** `api/github.py` helpers all take `pat` as an argument; nothing reads a global. The PAT is supplied by the user via the dashboard's Connect form, validated against `GET /repos/{full_name}`, encrypted with Fernet (`api/crypto.py`, key from `PAT_ENCRYPTION_KEY`), and stored in `repos.encrypted_pat`. The webhook on the GitHub side is created by the connect endpoint with a per-repo `webhook_secret` used for HMAC verification.

**Two-layer doc model — both layers matter:**
- `file_history` rows are atomic per-(file, commit) entries with `what_md`, `why_md`, `confidence`. The dashboard's timeline reads these.
- `files.current_narrative_md` is a rolling per-file paragraph that the LLM **rewrites in place** every commit — not appended. This is what new contributors actually read on the FileView page. Always pass the previous `current_narrative_md` to `llm.update_narrative` so the model can evolve it rather than starting fresh.

**Pipeline (`api/services/process_push.py`)** for each push:
1. Decrypt PAT, ignore pushes to non-default branches.
2. For each commit in payload (skip if already in `commits` table — idempotency):
   - `services/context.py` enriches the commit with linked PR title/body via `list_prs_for_commit`.
   - For each changed file, call `services/narrative.update_file_for_commit`:
     - Skip binaries / `node_modules`-style paths (see `SKIP_EXTENSIONS`/`SKIP_PATH_PARTS` in `narrative.py`).
     - **Content-hash short-circuit**: if SHA-256 of new content matches stored `files.content_hash`, skip the LLM call entirely. This is what makes re-delivered webhooks free.
     - Call `llm.update_narrative` → insert into `file_history`, update `files.current_narrative_md` and `content_hash` in one transaction.
3. If any file changed, call `services/readme.regenerate_readme_pr`.

**LLM layer (`api/llm.py`)** — Haiku-only (`claude-haiku-4-5-20251001`) by constraint, so:
- **Prompt caching is mandatory**: the cached block (system prompt + prior narrative + truncated prior file content) carries `cache_control: {"type": "ephemeral"}`. The fresh block is just diff + commit/PR metadata. When adding new LLM calls, preserve this split — don't put diff content in the cached block.
- **Strict JSON output + retry-repair**: model returns JSON validated by `LLMNarrativeOutput`. On parse failure, a second call asks the model to fix the JSON only (no content regeneration). Still failing → store with `confidence: "low"` and `parse_error: true` rather than crashing.
- **README regen is a two-step reduce** (`services/readme.py`): per-module summary first (group by top-level path segment), then assemble final README from module summaries. Do not try to regenerate the README from all narratives in one call — Haiku's context isn't built for that.

**Backfill (`services/backfill.py`)** runs on first connect: last 50 commits, oldest→newest, then one README PR. Same pipeline as live pushes, just driven by `list_recent_commits` instead of a webhook payload.

## Conventions worth knowing

- `httpx.AsyncClient` is created per call in `api/github.py`. Fine for MVP scale; if you see real load, hoist a shared client into module scope.
- All routes are mounted under `/api/*` so the Vite dev proxy works without CORS in development. CORS is also enabled for `localhost:5173` for safety.
- Database access uses raw SQL via `asyncpg` — no ORM. Queries live next to the routes/services that use them. Add new queries inline rather than building a repository layer.
- The plan file at `~/.claude/plans/i-want-u-to-deep-dewdrop.md` is the source of truth for design intent and Phase A–E build order. If you make architectural changes, update it.
