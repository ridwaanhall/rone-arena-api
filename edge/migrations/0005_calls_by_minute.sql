-- Calls by minute, inside the hour's row so that counting writes no extra row: {"7": 12} is 12 calls in minute 7.
ALTER TABLE calls ADD COLUMN minutes TEXT NOT NULL DEFAULT '{}';
