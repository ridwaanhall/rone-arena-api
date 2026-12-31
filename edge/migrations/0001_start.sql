-- One row per app. The key itself is never stored, only its SHA-256.
CREATE TABLE api_keys (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  key_hash TEXT NOT NULL UNIQUE,
  daily_limit INTEGER NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Two callers without a key of their own. Their "hash" can never match a real one.
-- `website`: the site's own pages. `no-key`: apps that have no key yet; set active to 0 to require a key.
INSERT INTO api_keys (name, key_hash, daily_limit) VALUES ('website', 'website', 20000), ('no-key', 'no-key', 10000);

CREATE TABLE usage (
  day TEXT NOT NULL,
  key_id INTEGER NOT NULL,
  requests INTEGER NOT NULL,
  PRIMARY KEY (day, key_id)
) WITHOUT ROWID;

-- What the collector fetches and when. Times are milliseconds since 1970.
CREATE TABLE jobs (
  path TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  priority INTEGER NOT NULL,
  every INTEGER NOT NULL,
  next_at INTEGER NOT NULL DEFAULT 0,
  fails INTEGER NOT NULL DEFAULT 0,
  stored_at INTEGER,
  empty_since INTEGER
) WITHOUT ROWID;

-- A source that refused us is left alone until `paused_until`.
CREATE TABLE sources (
  name TEXT PRIMARY KEY,
  paused_until INTEGER NOT NULL,
  pause INTEGER NOT NULL
) WITHOUT ROWID;
