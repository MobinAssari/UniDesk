"""University credentials are short-lived, in RAM, tied to an authenticated device.
No passwords, tokens or browser state are persisted by UniDesk.
"""
import os,time,threading,hashlib,hmac
from fastapi import HTTPException
from storage import session_id, identity, control

hosted=bool(os.getenv('PUBLIC_ORIGIN') or os.getenv('DATABASE_URL'))
enabled=(bool(os.getenv('PUBLIC_ORIGIN') and os.getenv('DATABASE_URL')) and os.getenv('ENABLE_AUT','0')=='1') if hosted else os.getenv('ENABLE_AUT','1')=='1'

claim_key=os.getenv("AUT_BIND_KEY", "")
if hosted and enabled and len(claim_key)<32:
    raise RuntimeError("Set AUT_BIND_KEY (32+ random characters) before enabling hosted AUT")

def fingerprint(name):
    return hmac.new(claim_key.encode(),name.strip().casefold().encode(),hashlib.sha256).hexdigest()

def ensure_claim(name, *, verified=False):
    if not hosted:return
    uid=identity.get()
    with control() as c:
        key=fingerprint(name)
        if verified:
            c.execute("INSERT INTO aut_claims(fingerprint,uid) VALUES(?,?) ON CONFLICT DO NOTHING",(key,uid))
        row=c.execute("SELECT uid FROM aut_claims WHERE fingerprint=?",(key,)).fetchone()
        own=c.execute("SELECT fingerprint FROM aut_claims WHERE uid=?",(uid,)).fetchone()
        if (row and row["uid"]!=uid) or (own and own["fingerprint"]!=key) or (verified and not row):
            raise HTTPException(409,"این حساب دانشگاه به حساب دیگری در یونی‌دسک متصل است.")

def binding(name):
    import hashlib,secrets
    salt=secrets.token_hex(16)
    return 'id3:'+salt+':'+hashlib.scrypt(name.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=3,maxmem=67108864).hex()

def matches(stored,name):
    import hashlib,secrets
    if not stored.startswith('id3:'):
        return stored==name
    _,salt,key=stored.split(':')
    return secrets.compare_digest(key,hashlib.scrypt(name.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=3,maxmem=67108864).hex())

_values={}
_lock=threading.Lock()

def drop(sid):
    with _lock:
        _values.pop(sid,None)

def revoke_user(uid):
    with _lock:
        for sid,entry in list(_values.items()):
            if entry[3]==uid: _values.pop(sid,None)

def update(name=None,password=None,expires=0):
    sid=session_id.get()
    if name is None:
        drop(sid)
        return
    if not enabled:
        raise HTTPException(403,'اتصال دانشگاه در این محیط فعال نیست.')
    uid=identity.get()
    ensure_claim(name)
    end=min(time.time()+(12*3600 if hosted else 3600),expires)
    if end<=time.time(): raise HTTPException(409,'نشست منقضی شده است.')
    with _lock:
        # One active university connection per workspace, even with multiple devices.
        for key,entry in list(_values.items()):
            if entry[3]==uid: _values.pop(key,None)
        _values[sid]=(name,password,end,uid)

def valid_session(sid,uid):
    with control() as c:
        row=c.execute('''SELECT s.uid,s.expires,m.blocked FROM sessions s
                         LEFT JOIN member_state m ON m.uid=s.uid WHERE s.sid=? AND s.uid=?''',(sid,uid)).fetchone()
        return bool(row and row['expires']>time.time() and not row['blocked'])

def current():
    if not enabled:return None
    sid=session_id.get(None); uid=identity.get(None)
    with _lock:
        entry=_values.get(sid)
    if not entry or entry[3]!=uid or entry[2]<=time.time():return None
    if not valid_session(sid,uid):
        drop(sid);return None
    with _lock:
        if _values.get(sid) is not entry:return None
    return entry

def read():
    entry=current()
    return entry[:2] if entry else None

def status():
    entry=current()
    return {'available':enabled,'username':entry[0] if entry else '', 'expires_at':int(entry[2]) if entry else None}

def candidates():
    """Scheduler receives opaque user/session IDs, not secrets."""
    now=time.time()
    with _lock:
        for sid,entry in list(_values.items()):
            if entry[2]<=now: _values.pop(sid,None)
        return [(entry[3],sid) for sid,entry in _values.items()] if enabled else []
