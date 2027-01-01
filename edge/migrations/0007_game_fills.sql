-- A short lease keeps two Cloudflare locations from filling the same public answer at once.
CREATE TABLE IF NOT EXISTS game_fills (
  path TEXT PRIMARY KEY,
  started INTEGER NOT NULL,
  retry_at INTEGER NOT NULL
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS game_fills_started ON game_fills(started);
