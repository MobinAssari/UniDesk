CREATE TABLE IF NOT EXISTS member_state(
 uid TEXT PRIMARY KEY REFERENCES users(uid) ON DELETE CASCADE,
 admin_flag INTEGER NOT NULL DEFAULT 0, blocked INTEGER NOT NULL DEFAULT 0,
 verified INTEGER NOT NULL DEFAULT 0, last_seen BIGINT NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS service_flags(
 name TEXT PRIMARY KEY, enabled INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS operations(
 happened BIGINT NOT NULL, kind TEXT NOT NULL, duration_ms INTEGER NOT NULL,
 status INTEGER NOT NULL, confirmed INTEGER NOT NULL, unconfirmed INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ops_when ON operations(happened);
CREATE TABLE IF NOT EXISTS mail_tokens(
 login TEXT NOT NULL, purpose TEXT NOT NULL, signature TEXT NOT NULL,
 issued BIGINT NOT NULL, PRIMARY KEY(login,purpose)
);

CREATE TABLE IF NOT EXISTS university_incidents(
 ticket TEXT PRIMARY KEY, happened BIGINT NOT NULL, kind TEXT NOT NULL,
 reason TEXT NOT NULL, duration_ms INTEGER NOT NULL, status INTEGER NOT NULL, version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS incidents_when ON university_incidents(happened);
