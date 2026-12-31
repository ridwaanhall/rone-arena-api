-- The owner can copy a key again later. This is the key locked with the admin's secret KEY_LOCK, which the database never
-- holds: without that secret it cannot be read. NULL for a key made before this.
ALTER TABLE app_keys ADD COLUMN locked TEXT;
