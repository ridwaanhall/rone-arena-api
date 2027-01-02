-- The day is planned on 150,000 (DAY_TOTAL in src/apps.js), so callers without a key share more until keys are required on
-- 1 February 2027. HOSTED_API_TERMS.md states this number; a test keeps the two equal.
UPDATE apps SET daily_limit = 60000, next_limit = NULL, next_day = NULL, today_limit = NULL, today_day = NULL WHERE id = 2;
