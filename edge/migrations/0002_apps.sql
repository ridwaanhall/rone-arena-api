-- Apps instead of single keys: one app has a contact, an allowance and up to two keys, so it can change keys without a gap.
-- Limits are requests a day; days start at 00:00 UTC, as Cloudflare's own limit does. Times are milliseconds since 1970.
CREATE TABLE apps (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL COLLATE NOCASE UNIQUE,
  -- 1: not an app but a share of the day the service keeps for itself (the four rows below).
  own INTEGER NOT NULL DEFAULT 0,
  contact TEXT NOT NULL DEFAULT '',
  about TEXT NOT NULL DEFAULT '',
  daily_limit INTEGER NOT NULL,
  -- Only on `today_day`.
  today_limit INTEGER,
  today_day TEXT,
  -- From `next_day` on.
  next_limit INTEGER,
  next_day TEXT,
  -- The last day it works.
  ends_on TEXT,
  paused_at INTEGER,
  pause_reason TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL
);

-- `website`: data for the site's own pages. `no-key`: all callers without a key, until a key is required.
-- `pages`: web pages and pictures, never refused. `refused`: kept free for refused calls, which Cloudflare counts too.
INSERT INTO apps (id, name, own, daily_limit, ends_on, created_at) VALUES
  (1, 'website', 1, 20000, NULL, 0),
  (2, 'no-key', 1, 10000, '2027-01-31', 0),
  (3, 'pages', 1, 20000, NULL, 0),
  (4, 'refused', 1, 10000, NULL, 0);

-- The key itself is never stored: only its SHA-256, and its last four characters to tell two keys apart.
CREATE TABLE app_keys (
  key_hash TEXT PRIMARY KEY,
  app_id INTEGER NOT NULL,
  tail TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  ends_at INTEGER,
  used_at INTEGER
) WITHOUT ROWID;

-- No app had a key yet when this ran.
DROP TABLE api_keys;
DROP TABLE usage;

CREATE TABLE usage (
  day TEXT NOT NULL,
  app_id INTEGER NOT NULL,
  requests INTEGER NOT NULL DEFAULT 0,
  refused INTEGER NOT NULL DEFAULT 0,
  last_at INTEGER NOT NULL,
  PRIMARY KEY (day, app_id)
) WITHOUT ROWID;

-- What was asked, by hour. `what` is an address without its ids, or "!CODE" for a refusal. `same`: answered with a 304.
CREATE TABLE calls (
  day TEXT NOT NULL,
  app_id INTEGER NOT NULL,
  hour INTEGER NOT NULL,
  what TEXT NOT NULL,
  n INTEGER NOT NULL,
  same INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, app_id, hour, what)
) WITHOUT ROWID;

-- What the owner changed in the admin.
CREATE TABLE changes (id INTEGER PRIMARY KEY, at INTEGER NOT NULL, text TEXT NOT NULL);

-- The switches of the admin. No row or 0: off. `until`: when maintenance is expected to be over; it does not end by itself.
CREATE TABLE switches (name TEXT PRIMARY KEY, active INTEGER NOT NULL, until INTEGER) WITHOUT ROWID;
