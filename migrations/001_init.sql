CREATE TABLE IF NOT EXISTS repos (
    id              SERIAL PRIMARY KEY,
    full_name       TEXT NOT NULL UNIQUE,
    default_branch  TEXT NOT NULL DEFAULT 'main',
    webhook_id      BIGINT,
    webhook_secret  TEXT NOT NULL,
    encrypted_pat   TEXT NOT NULL,
    last_processed_sha TEXT,
    connected_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS files (
    id                       SERIAL PRIMARY KEY,
    repo_id                  INTEGER NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
    path                     TEXT NOT NULL,
    content_hash             TEXT,
    current_narrative_md     TEXT,
    narrative_updated_at     TIMESTAMPTZ,
    UNIQUE (repo_id, path)
);

CREATE INDEX IF NOT EXISTS files_repo_idx ON files(repo_id);

CREATE TABLE IF NOT EXISTS commits (
    id            SERIAL PRIMARY KEY,
    repo_id       INTEGER NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
    sha           TEXT NOT NULL,
    message       TEXT,
    author        TEXT,
    committed_at  TIMESTAMPTZ,
    processed_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (repo_id, sha)
);

CREATE TABLE IF NOT EXISTS file_history (
    id              SERIAL PRIMARY KEY,
    file_id         INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    commit_sha      TEXT NOT NULL,
    committed_at    TIMESTAMPTZ,
    author          TEXT,
    what_md         TEXT,
    why_md          TEXT,
    confidence      TEXT,
    commit_message  TEXT,
    pr_title        TEXT,
    pr_url          TEXT,
    parse_error     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS file_history_file_idx ON file_history(file_id, created_at DESC);

CREATE TABLE IF NOT EXISTS readme_runs (
    id            SERIAL PRIMARY KEY,
    repo_id       INTEGER NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
    generated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    pr_number     INTEGER,
    status        TEXT NOT NULL
);
