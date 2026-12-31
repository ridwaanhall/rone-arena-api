-- What the admin's addresses show instead of the row number: a random UUID (version 4).
ALTER TABLE apps ADD COLUMN uid TEXT;
UPDATE apps SET uid = lower(hex(randomblob(4)) || '-' || hex(randomblob(2)) || '-4' || substr(hex(randomblob(2)), 2) || '-' || substr('89ab', 1 + (random() & 3), 1) || substr(hex(randomblob(2)), 2) || '-' || hex(randomblob(6)));
CREATE UNIQUE INDEX apps_uid ON apps (uid);
