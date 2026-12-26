"""Small-pilot management. No access to private workspace tables."""
import time, logging
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,StrictBool
from storage import control,identity
import account

FEATURES={"menu":"دریافت منو","book":"رزرو و تغییر غذا","courses":"دریافت درس‌ها","signup":"ثبت‌نام جدید"}
def profile(c,uid):
    row=c.execute("SELECT * FROM member_state WHERE uid=?",(uid,)).fetchone()
    return dict(row) if row else dict(admin_flag=0,blocked=0,verified=0,last_seen=0)

def state_update(c,uid,field,value):
    if field not in ("admin_flag","blocked","last_seen","verified"):
        raise ValueError
    c.execute(f"""INSERT INTO member_state(uid,{field}) VALUES(?,?)
                 ON CONFLICT(uid) DO UPDATE SET {field}=excluded.{field}""",(uid,int(value)))

def ensure_admin():
    with control() as c:
        state=profile(c,identity.get())
        if not state["admin_flag"] or state["blocked"]:
            raise HTTPException(403,"دسترسی مدیریت لازم است.")

def enabled(name):
    with control() as c:
        row=c.execute("SELECT enabled FROM service_flags WHERE name=?",(name,)).fetchone()
        return not row or bool(row["enabled"])

def require_feature(name):
    if not enabled(name):
        raise HTTPException(503,"مدیر سامانه این قابلیت را موقتاً غیرفعال کرده است.")

def record(kind,ms,status,ok,bad):
    try:
        now=int(time.time())
        with control() as c:
            c.execute("DELETE FROM operations WHERE happened<?",(now-30*86400,))
            c.execute("INSERT INTO operations VALUES(?,?,?,?,?,?)",(now,kind,ms,status,ok,bad))
    except Exception:
        logging.warning("Operation metric could not be saved")

router=APIRouter(prefix="/api/admin",dependencies=[Depends(ensure_admin)])

@router.get("/summary")
def summary():
    now=int(time.time())
    with control() as c:
        counts=dict(c.execute("""SELECT count(*) AS total,
            count(CASE WHEN last_seen>=? THEN 1 END) AS daily,
            count(CASE WHEN last_seen>=? THEN 1 END) AS weekly,
            count(CASE WHEN blocked=1 THEN 1 END) AS suspended
            FROM users u LEFT JOIN member_state m ON u.uid=m.uid""",(now-86400,now-604800)).fetchone())
        stats=c.execute("""SELECT kind, count(*) AS requests,
            count(CASE WHEN status>=400 THEN 1 END) AS errors,
            sum(confirmed) AS confirmed, sum(unconfirmed) AS unconfirmed,
            avg(duration_ms) AS mean_ms, max(happened) AS latest
            FROM operations WHERE happened>=? GROUP BY kind""",(now-604800,)).fetchall()
        failures=c.execute("""SELECT kind,status,count(*) AS n FROM operations
            WHERE happened>=? AND status>=400 GROUP BY kind,status ORDER BY n DESC LIMIT 8""",(now-604800,)).fetchall()
        flags={r["name"]:bool(r["enabled"]) for r in c.execute("SELECT * FROM service_flags").fetchall()}
    return dict(counts=counts,stats=[dict(s) for s in stats],errors=[dict(x) for x in failures],
                connector=account.enabled,features=[dict(name=k,title=v,enabled=flags.get(k,True)) for k,v in FEATURES.items()])

@router.get("/members")
def members(q:str="",page:int=0):
    pattern="%"+q.strip().lower()[:190]+"%"
    with control() as c:
        rows=c.execute("""SELECT u.uid,u.login,u.created,m.admin_flag,m.blocked,m.verified,m.last_seen
            FROM users u LEFT JOIN member_state m ON u.uid=m.uid
            WHERE u.login LIKE ? ORDER BY u.created DESC,u.uid LIMIT 21 OFFSET ?""",
            (pattern,min(max(page,0),100000)*20)).fetchall()
    return {"items":[dict(x) for x in rows[:20]],"more":len(rows)>20}

class Toggle(BaseModel):
    enabled:StrictBool

@router.put("/features/{name}")
def toggle(name:str,change:Toggle):
    if name not in FEATURES:
        raise HTTPException(404,"قابلیت نامعتبر است.")
    with control() as c:
        c.execute("INSERT INTO service_flags VALUES(?,?) ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled",(name,int(change.enabled)))
    return {"ok":True}

def revoke(c,uid):
    rows=c.execute("DELETE FROM sessions WHERE uid=? RETURNING sid",(uid,)).fetchall()
    for r in rows:
        account.drop(r["sid"])

@router.put("/members/{uid}")
def suspend(uid:str,change:Toggle):
    with control() as c:
        if uid==identity.get() or profile(c,uid)["admin_flag"]:
            raise HTTPException(409,"دسترسی مدیر را از پنل نمی‌توان تغییر داد.")
        if not c.execute("SELECT uid FROM users WHERE uid=?",(uid,)).fetchone():
            raise HTTPException(404,"حساب پیدا نشد.")
        state_update(c,uid,"blocked",not change.enabled)
        revoke(c,uid)
    return {"ok":True}

@router.get('/incidents')
def incidents(ticket:str=''):
    import diagnostics
    return diagnostics.recent(ticket)
