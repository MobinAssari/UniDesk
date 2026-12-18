CREATE TABLE IF NOT EXISTS dish_comments(
 id TEXT PRIMARY KEY, dish_key TEXT NOT NULL, food_name TEXT NOT NULL,
 body TEXT NOT NULL, created BIGINT NOT NULL, modified BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS comments_dish ON dish_comments(dish_key,modified);
CREATE TABLE IF NOT EXISTS meal_alerts(
 id INTEGER PRIMARY KEY AUTOINCREMENT, alert_date TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
 body TEXT NOT NULL, created_at TEXT NOT NULL, read_at TEXT, desktop_sent_at TEXT
);
CREATE TABLE IF NOT EXISTS notification_events(
 id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
 created_at TEXT NOT NULL, read_at TEXT, desktop_sent_at TEXT
);
CREATE TABLE IF NOT EXISTS notification_delivery(
 id TEXT PRIMARY KEY, attempted BIGINT NOT NULL, status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transfer_recipients(
 id TEXT PRIMARY KEY, encrypted TEXT NOT NULL, updated BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS transfer_guard(id INTEGER PRIMARY KEY, revision BIGINT NOT NULL);
INSERT INTO transfer_guard(id,revision) VALUES(1,0) ON CONFLICT(id) DO NOTHING;
CREATE TABLE IF NOT EXISTS transfer_checks(id TEXT PRIMARY KEY, stamp BIGINT NOT NULL);
