import os, re, time, threading, secrets, hashlib
from collections import deque
from urllib.parse import urlsplit
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse,HTMLResponse
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from storage import BASE, control, identity, session_id, provision, URL
import account, management, mailer
from fastapi import BackgroundTasks

origin=os.getenv("PUBLIC_ORIGIN","").rstrip("/")
invite=os.getenv("INVITE_CODE","")
remote=bool(origin)
signup_mode=os.getenv("SIGNUP_MODE","invite")
if remote and signup_mode not in ("invite","public"):
    raise RuntimeError("SIGNUP_MODE must be invite or public")
if remote and signup_mode=="public":
    if not mailer.enabled: raise RuntimeError("Public registration requires working SMTP configuration")
    invite=""
if remote and (not origin.startswith("https://") or not URL or (signup_mode=="invite" and len(invite)<16) or urlsplit(origin).path):
    raise RuntimeError("Set PUBLIC_ORIGIN=https://host, DATABASE_URL and INVITE_CODE (16+ characters)")
cookie="__Host-ud2" if remote else "ud2"
ttl=12*3600
attempts={}
guard=threading.Lock()
slots=threading.BoundedSemaphore(3)

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def csrf(sid):
    return digest("page:"+sid)

def derive(pw,salt):
    return hashlib.scrypt(pw.encode(),salt=bytes.fromhex(salt),n=2**15,r=8,p=3,maxmem=64*1024**2).hex()

def authenticate(mode,body,ip,jobs=None):
    login=str(body.get("email","")).strip().lower()
    pw=body.get("password","")
    if mode not in ("register","login","request-code","reset") or not isinstance(pw,str) or (mode!="request-code" and not 12<=len(pw)<=256) or len(login)>190 or not re.fullmatch(r"[a-z0-9._+-]+@[a-z0-9.-]+\.[a-z]{2,}",login):
        raise HTTPException(400,"ایمیل معتبر و رمز ۱۲ تا ۲۵۶ حرفی وارد کن.")
    now=int(time.time())
    with guard:
        for key in list(attempts):
            if attempts[key][-1]<=now-60:
                del attempts[key]
        for key,limit in (("ip:"+ip,30),("user:"+login,8)):
            q=attempts.setdefault(key,deque())
            while q and q[0]<=now-60:
                q.popleft()
            if len(q)>=limit:
                raise HTTPException(429,"یک دقیقه بعد دوباره تلاش کن.")
            q.append(now)
    purpose=body.get("purpose")
    if mode=="register" or (mode=="request-code" and purpose=="register"):
        management.require_feature("signup")
    if (mode=="register" or (mode=="request-code" and purpose=="register")) and invite and not secrets.compare_digest(str(body.get("invite","")).encode(),invite.encode()):
        raise HTTPException(403,"کد دعوت معتبر نیست.")
    if mode=="request-code":
        if not mailer.enabled or purpose not in ("register","reset"):
            raise HTTPException(400,"ارسال ایمیل فعال نیست.")
        jobs.add_task(mailer.issue,login,purpose)
        return
    if not slots.acquire(False):
        raise HTTPException(429,"چند لحظه بعد دوباره تلاش کن.")
    try:
        with control() as c:
            user=c.execute("SELECT * FROM users WHERE login=?",(login,)).fetchone()
            salt=user["password_hash"].split(":")[0] if user else secrets.token_hex(16)
            hashed=salt+":"+derive(pw,salt)
            if mode=="reset":
                mailer.reset(c,user,login,body.get("code",""),hashed)
                return
            if mode=="register":
                if mailer.enabled:
                    mailer.consume(c,login,"register",body.get("code",""))
                uid=secrets.token_hex(16)
                if user or not c.execute("INSERT INTO users VALUES(?,?,?,?) ON CONFLICT(login) DO NOTHING",(uid,login,hashed,now)).rowcount:
                    raise HTTPException(409,"امکان ثبت این ایمیل وجود ندارد. ورود را امتحان کن.")
                provision(uid)
                if mailer.enabled:
                    management.state_update(c,uid,"verified",1)
            elif user and secrets.compare_digest(user["password_hash"],hashed):
                uid=user["uid"]
            else:
                raise HTTPException(401,"ایمیل یا رمز درست نیست.")
            if management.profile(c,uid)["blocked"]:
                raise HTTPException(403,"دسترسی این حساب تعلیق شده است.")
            raw=secrets.token_urlsafe(32)
            c.execute("DELETE FROM sessions WHERE expires<=?",(now,))
            c.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(raw),uid,now+ttl))
        return raw
    finally:
        slots.release()

def lookup(sid):
    with control() as c:
        now=int(time.time())
        user=c.execute("""SELECT users.uid,login,expires FROM sessions JOIN users ON sessions.uid=users.uid
        WHERE sid=? AND expires>?""",(sid,now)).fetchone()
        if not user:
            return None
        state=management.profile(c,user["uid"])
        if state["blocked"]:
            return None
        if state["last_seen"]<=now-300:
            management.state_update(c,user["uid"],"last_seen",now)
        return dict(user,**state)

def install(app):
    @app.middleware("http")
    async def protect(req,call_next):
        path=req.url.path
        expected=origin or "http://"+req.headers["host"]
        if req.method not in ("GET","HEAD") and req.headers.get("origin")!=expected:
            return JSONResponse({"detail":"مبدأ درخواست معتبر نیست."},403)
        if path.startswith("/static/") or path in ("/auth/login","/auth/register","/auth/request-code","/auth/reset","/sw.js","/healthz"):
            response=await call_next(req)
        else:
            raw=req.cookies.get(cookie)
            sid=digest(raw) if raw else ""
            user=await run_in_threadpool(lookup,sid) if sid else None
            if not user:
                if path!="/":
                    return JSONResponse({"detail":"دوباره وارد شو."},401)
                response=HTMLResponse((BASE/"signin.html").read_text(encoding="utf8").replace("MAIL_MODE","on" if mailer.enabled else "off").replace("INVITE_MODE","required" if invite else "off"))
            else:
                if (path.startswith("/api/") or path=="/auth/logout") and req.headers.get("x-ud-page")!=csrf(sid):
                    return JSONResponse({"detail":"نشست تغییر کرده. صفحه را تازه کن."},403,headers={"X-Session-Ended":"1"})
                a=identity.set(user["uid"])
                b=session_id.set(sid)
                req.state.member=user
                req.state.email=user["login"]
                req.state.expires=user["expires"]
                try:
                    response=await call_next(req)
                finally:
                    session_id.reset(b)
                    identity.reset(a)
        # Explicit WebSocket source for browsers where connect-src 'self'
        # does not cover the equivalent ws/wss scheme.
        host = req.headers["host"]
        socket_origin = ("wss://" + urlsplit(origin).netloc if remote else
                         "ws://" + host if re.fullmatch(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?", host) else "")
        response.headers.update({"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
            "Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'self'; connect-src 'self' " + socket_origin + " https://raw.githubusercontent.com/MobinAssari/UniDesk/main/static/version.txt https://raw.githubusercontent.com/MobinAssari/UniDesk/main/static/releases.json; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"})
        return response

    app.add_middleware(TrustedHostMiddleware,allowed_hosts=[urlsplit(origin).hostname] if remote else ["127.0.0.1","localhost","[::1]"])

    @app.get("/healthz")
    def healthz():
        with control() as c:
            c.execute("SELECT 1")
        return {"ok":True}

    @app.post("/api/me/logout-all")
    def logout_all():
        with control() as c:
            rows=c.execute("DELETE FROM sessions WHERE uid=? RETURNING sid",(identity.get(),)).fetchall()
        for row in rows:
            account.drop(row["sid"])
        r=JSONResponse({"ok":True})
        r.delete_cookie(cookie,secure=remote,httponly=True,samesite="lax")
        return r

    @app.post("/auth/logout")
    def logout():
        with control() as c:
            c.execute("DELETE FROM sessions WHERE sid=?",(session_id.get(),))
        account.update()
        r=JSONResponse({"ok":True})
        r.delete_cookie(cookie,secure=remote,httponly=True,samesite="lax")
        return r

    @app.post("/api/me/send-code")
    def send_code(request:Request,jobs:BackgroundTasks):
        if not mailer.enabled:
            raise HTTPException(503,"ارسال ایمیل فعال نیست.")
        jobs.add_task(mailer.issue,request.state.email,"verify")
        return {"ok":True}

    @app.post("/api/me/verify")
    def verify(request:Request,body:dict):
        with control() as c:
            mailer.consume(c,request.state.email,"verify",body.get("code",""))
            management.state_update(c,identity.get(),"verified",1)
        return {"ok":True}

    @app.post("/auth/{mode}")
    async def entry(mode:str,request:Request,jobs:BackgroundTasks):
        try:
            if not 0<int(request.headers.get("content-length","0"))<=4096:
                raise ValueError
            body=await request.json()
            if not isinstance(body,dict):
                raise ValueError
        except ValueError:
            raise HTTPException(400,"درخواست نامعتبر")
        raw=await run_in_threadpool(authenticate,mode,body,request.headers.get("x-desk-peer","proxy") if remote else (request.client.host if request.client else "local"),jobs)
        if raw is None:
            return {"ok":True}
        old=request.cookies.get(cookie)
        if old:
            with control() as c:
                c.execute("DELETE FROM sessions WHERE sid=?",(digest(old),))
            account.drop(digest(old))
        r=JSONResponse({"ok":True})
        r.set_cookie(cookie,raw,max_age=ttl,httponly=True,secure=remote,samesite="lax")
        return r
