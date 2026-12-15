CREATE TABLE IF NOT EXISTS rooms(
 rid TEXT PRIMARY KEY, title TEXT NOT NULL, invite TEXT UNIQUE NOT NULL, state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_members(
 rid TEXT REFERENCES rooms(rid), uid TEXT REFERENCES users(uid), mid TEXT UNIQUE NOT NULL,
 role TEXT NOT NULL, source TEXT NOT NULL, prefs TEXT NOT NULL, seen BIGINT DEFAULT 0,
 reading BIGINT DEFAULT 0, suspended BIGINT DEFAULT 0, PRIMARY KEY(rid,uid)
);
CREATE INDEX IF NOT EXISTS chat_lookup ON chat_members(uid);
CREATE TABLE IF NOT EXISTS chat_roster(
 rid TEXT REFERENCES rooms(rid), email_key TEXT NOT NULL, PRIMARY KEY(rid,email_key)
);
CREATE TABLE IF NOT EXISTS messages(
 rid TEXT REFERENCES rooms(rid), seq BIGINT, uid TEXT, nonce TEXT, stamp BIGINT,
 body TEXT, label TEXT, icon TEXT, anon INTEGER, reply BIGINT, pic TEXT, board INTEGER,
 edited INTEGER DEFAULT 0, deleted INTEGER DEFAULT 0, PRIMARY KEY(rid,seq), UNIQUE(rid,uid,nonce)
);
CREATE INDEX IF NOT EXISTS message_owner ON messages(rid,uid,stamp);
CREATE TABLE IF NOT EXISTS chat_images(rid TEXT, id TEXT, jpeg TEXT, PRIMARY KEY(rid,id));
CREATE TABLE IF NOT EXISTS chat_reacts(rid TEXT, seq BIGINT, uid TEXT, emoji TEXT, PRIMARY KEY(rid,seq,uid));
CREATE TABLE IF NOT EXISTS chat_reports(rid TEXT, seq BIGINT, reporter TEXT, reason TEXT, stamp BIGINT, closed INTEGER DEFAULT 0, PRIMARY KEY(rid,seq,reporter));
CREATE TABLE IF NOT EXISTS chat_log(rid TEXT, actor TEXT, action TEXT, target TEXT, stamp BIGINT);
