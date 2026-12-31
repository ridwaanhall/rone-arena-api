-- Cloudflare's 100,000 a day is shared with the other sites on the account (13,000 to 17,000 a day in Dec 2026), which this
-- database does not see. The spare part keeps 20,000 for them, so the admin never gives those to apps.
UPDATE apps SET daily_limit = 30000 WHERE id = 4;
