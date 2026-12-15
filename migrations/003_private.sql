CREATE TABLE IF NOT EXISTS dish_comments(
 id TEXT PRIMARY KEY, dish_key TEXT NOT NULL, food_name TEXT NOT NULL,
 body TEXT NOT NULL, created BIGINT NOT NULL, modified BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS comments_dish ON dish_comments(dish_key,modified);
CREATE TABLE IF NOT EXISTS meal_alerts(
 id INTEGER PRIMARY KEY AUTOINCREMENT, alert_date TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
 body TEXT NOT NULL, created_at TEXT NOT NULL, read_at TEXT, desktop_sent_at TEXT
);
