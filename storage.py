"""One private schema per principal in PostgreSQL, separate files in local development."""
import os, re, sqlite3
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar

BASE = Path(__file__).resolve().parent
DATA = Path(os.getenv("UNIDESK_DATA", BASE/"web-data")).resolve()
DATA.mkdir(mode=0o700,parents=True,exist_ok=True)
URL = os.getenv("DATABASE_URL","")
identity = ContextVar("identity")
session_id = ContextVar("session_id")

def folder():
    uid = identity.get()
    if not re.fullmatch("[a-f0-9]{32}",uid):
        raise ValueError("Invalid workspace")
    return DATA/uid

def files():
    return folder()/"files"

class PG:
    def __init__(self,conn):
        self.conn=conn

    def execute(self,sql,args=()):
        # SQL is application-owned. All data remains bound as parameters.
        if "INSERT OR IGNORE INTO" in sql:
            sql=sql.replace("INSERT OR IGNORE INTO","INSERT INTO")+" ON CONFLICT DO NOTHING"
        if args:
            sql=sql.replace("%","%%").replace("?","%s")
        return self.conn.execute(sql,tuple(int(a) if type(a) is bool else a for a in args) or None)

@contextmanager
def connection(control=False,create=False):
    if not control:
        directory=folder()
    if URL:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(URL,row_factory=dict_row,connect_timeout=6) as conn:
            schema="public" if control else "u_"+directory.name
            if create and not control:
                conn.execute("CREATE SCHEMA "+schema)
            conn.execute("SET LOCAL search_path TO "+schema)
            yield PG(conn)
    else:
        path=DATA/"accounts.db" if control else directory/"workspace.db"
        conn=sqlite3.connect(path,timeout=10)
        try:
            conn.row_factory=sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            with conn:
                yield conn
        finally:
            conn.close()

def control():
    return connection(control=True)

def db():
    upgrade_workspace(folder(),bool(URL))
    return connection()

def provision(uid):
    token=identity.set(uid)
    try:
        files().mkdir(mode=0o700,parents=True,exist_ok=True)
        with connection(create=True) as conn:
            script=(BASE/"migrations/001_workspace.sql").read_text(encoding="utf-8")
            if URL:
                script=script.replace("INTEGER PRIMARY KEY AUTOINCREMENT","SERIAL PRIMARY KEY")
            for sql in script.split(";"):
                if sql.strip():
                    conn.execute(sql)
    finally:
        identity.reset(token)

def initialize():
    with control() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS users(
        uid TEXT PRIMARY KEY, login TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
        created BIGINT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS sessions(
        sid TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE,
        expires BIGINT NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires)")
        conn.execute("""CREATE TABLE IF NOT EXISTS aut_claims(
            fingerprint TEXT PRIMARY KEY, uid TEXT UNIQUE NOT NULL REFERENCES users(uid) ON DELETE CASCADE)""")
        for statement in (BASE/'migrations/004_chat.sql').read_text(encoding="utf-8").split(";"):
            if statement.strip():
                conn.execute(statement)
        # v2.1: additive control-plane migration. Workspace schemas remain unchanged.
        for statement in (BASE/'migrations/002_control.sql').read_text(encoding="utf-8").split(";"):
            if statement.strip():
                conn.execute(statement)

    import notifications, food_exchange, mobile_push
    notifications.initialize()
    mobile_push.initialize()
    with control() as c:
        food_exchange.initialize(c)

from functools import lru_cache

@lru_cache(maxsize=512)
def upgrade_workspace(path,engine):
    sql=(BASE/'migrations/003_private.sql').read_text(encoding="utf-8")
    if URL:
        sql=sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT","SERIAL PRIMARY KEY")
    with connection() as c:
        import account
        old=c.execute("SELECT value FROM settings WHERE key='linked_aut'").fetchone()
        if old and not old["value"].startswith("id3:"):
            c.execute("UPDATE settings SET value=? WHERE key='linked_aut'",(account.binding(old["value"]),))
        for query in sql.split(";"):
            if query.strip():
                c.execute(query)
