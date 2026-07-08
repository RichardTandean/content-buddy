CREATE TABLE IF NOT EXISTS artifacts (
    id              TEXT PRIMARY KEY,
    session_id      TEXT NOT NULL,
    type            TEXT NOT NULL,
    content         TEXT NOT NULL,
    scenes          TEXT,
    metadata        TEXT,
    version         INTEGER DEFAULT 1,
    parent_id       TEXT,
    created_at      DATETIME DEFAULT (datetime('now')),
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE TABLE IF NOT EXISTS user_profile (
    id                  TEXT PRIMARY KEY DEFAULT 'default',
    vocabulary          TEXT NOT NULL DEFAULT '{}',
    sentence_style      TEXT NOT NULL DEFAULT '{}',
    transition_style    TEXT NOT NULL DEFAULT '{}',
    deep_principles     TEXT NOT NULL DEFAULT '[]',
    hook_patterns       TEXT NOT NULL DEFAULT '{}',
    feedback_log        TEXT NOT NULL DEFAULT '[]',
    last_updated        DATETIME DEFAULT (datetime('now'))
);

-- ALTER TABLE messages ADD COLUMN artifact_id TEXT REFERENCES artifacts(id);
-- Run via Python: handled in app.database.init_db()

