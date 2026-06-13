# Onboarder

Auto-doc service for BaaS service repos. Connect a GitHub repo + PAT through the dashboard; on every push, an LLM (Claude Haiku) writes a per-file "what changed and why" entry, updates a rolling per-file narrative, and opens a PR to refresh the repo's `README.md`.

## Quick start

```bash
# 1. Bring up Postgres
docker compose up -d

# 2. Install Python deps (uv recommended)
uv sync   # or: pip install -e .

# 3. Generate a PAT encryption key
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# paste it into .env as PAT_ENCRYPTION_KEY

# 4. Expose the webhook URL (one terminal)
ngrok http 8000
# copy the https URL into .env as PUBLIC_WEBHOOK_URL

# 5. Run the API (another terminal)
cp .env.example .env  # fill in keys
uvicorn api.main:app --reload --port 8000


# 6. Run the dashboard (another terminal)
cd web && npm install && npm run dev
```

Then open http://localhost:5173, paste a repo (`owner/name`) and a GitHub PAT (scopes: `repo`, `admin:repo_hook`) in the **Connect a repo** form.

## Required PAT scopes

- `repo` — read code, open PRs
- `admin:repo_hook` — create/delete the push webhook on the repo

## Architecture

See `plan.md` (or `~/.claude/plans/i-want-u-to-deep-dewdrop.md`) for the full plan.

```
GitHub repo  --push webhook-->  FastAPI  -->  Anthropic Haiku
                                  |    \-->  GitHub REST (PRs)
                                  v
                              Postgres
                                  ^
                                  |
                          React dashboard (Vite)
```
