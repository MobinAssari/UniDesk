CREATE TABLE IF NOT EXISTS exchange_guard (id INTEGER PRIMARY KEY, revision BIGINT NOT NULL);
INSERT INTO exchange_guard(id,revision) VALUES(1,0) ON CONFLICT(id) DO NOTHING;
CREATE TABLE IF NOT EXISTS exchange_posts (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE,
 kind TEXT NOT NULL CHECK(kind IN ('offer','request')), day TEXT NOT NULL, meal TEXT NOT NULL CHECK(meal IN ('lunch','dinner')),
 venue TEXT NOT NULL, dish TEXT NOT NULL, name TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('open','matched','completed','cancelled','expired','disputed')),
 created BIGINT NOT NULL, expires BIGINT NOT NULL, queue_order BIGINT NOT NULL, match_id TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS exchange_one_active ON exchange_posts(owner,day,meal) WHERE state IN ('open','matched','completed','disputed');
CREATE INDEX IF NOT EXISTS exchange_lookup ON exchange_posts(state,day,meal,venue,dish,kind,queue_order);
CREATE INDEX IF NOT EXISTS exchange_owner ON exchange_posts(owner,created);
CREATE TABLE IF NOT EXISTS exchange_matches (
 id TEXT PRIMARY KEY, offer_id TEXT UNIQUE NOT NULL REFERENCES exchange_posts(id) ON DELETE CASCADE,
 request_id TEXT UNIQUE NOT NULL REFERENCES exchange_posts(id) ON DELETE CASCADE,
 giver TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE, receiver TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE,
 state TEXT NOT NULL CHECK(state IN ('pending','completed','cancelled','disputed')),
 giver_ok INTEGER NOT NULL DEFAULT 0, receiver_ok INTEGER NOT NULL DEFAULT 0,
 created BIGINT NOT NULL, updated BIGINT NOT NULL, expires BIGINT NOT NULL, CHECK(giver<>receiver)
);
CREATE TABLE IF NOT EXISTS exchange_messages (
 match_id TEXT NOT NULL REFERENCES exchange_matches(id) ON DELETE CASCADE,
 seq INTEGER NOT NULL, author TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE, body TEXT NOT NULL, created BIGINT NOT NULL,
 PRIMARY KEY(match_id,seq)
);

CREATE TABLE IF NOT EXISTS exchange_message_receipts (
 match_id TEXT NOT NULL, author TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE,
 nonce TEXT NOT NULL, seq INTEGER NOT NULL,
 PRIMARY KEY(match_id,author,nonce), FOREIGN KEY(match_id,seq) REFERENCES exchange_messages(match_id,seq) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS exchange_message_rate ON exchange_messages(match_id,author,created);
