"""Opt-in, session-bound Web Push. Only generic messages leave UniDesk."""
import base64, importlib.util, json, logging, os, re, time
from urllib.parse import urlsplit
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
import storage, management

router=APIRouter(prefix='/api/mobile-push')
PUBLIC=os.getenv('VAPID_PUBLIC_KEY','').strip()
PRIVATE=os.getenv('VAPID_PRIVATE_KEY','').strip()
SUBJECT=os.getenv('VAPID_SUBJECT','').strip()

def decode(s,n):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',s):raise ValueError('invalid key')
    value=base64.urlsafe_b64decode(s+'='*((-len(s))%4))
    if len(value)!=n:raise ValueError('invalid key length')
    return value

def configured():
    try:return bool(decode(PUBLIC,65)[0]==4 and decode(PRIVATE,32) and SUBJECT.startswith('mailto:') and importlib.util.find_spec('pywebpush'))
    except Exception:return False

def allowed(endpoint):
    try:
        u=urlsplit(endpoint)
        if u.scheme!='https' or u.username or u.password or u.port or u.query or u.fragment or not re.fullmatch(r'[A-Za-z0-9/_:.~%+=-]{1,1800}',u.path) or '%' in u.path or '..' in u.path:return False
        h=u.hostname or ''
        if u.netloc!=h:return False
        return ((h=='fcm.googleapis.com' and u.path.startswith(('/fcm/send/','/wp/'))) or
                (h in ('updates.push.services.mozilla.com','push.services.mozilla.com') and u.path.startswith('/wpush/')) or
                (h in ('web.push.apple.com','webpush.push.apple.com') and u.path.startswith('/')) or
                (re.fullmatch(r'[a-z0-9-]+\.notify\.windows\.com',h) is not None and u.path.startswith('/')))
    except ValueError:return False

class Keys(BaseModel):
    p256dh:str=Field(max_length=120)
    auth:str=Field(max_length=40)
class Subscription(BaseModel):
    endpoint:str=Field(max_length=2048)
    keys:Keys

def initialize():
    with storage.control() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS mobile_push_subscriptions(sid TEXT PRIMARY KEY REFERENCES sessions(sid) ON DELETE CASCADE, endpoint TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, created BIGINT NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS mobile_push_deliveries(sid TEXT NOT NULL REFERENCES mobile_push_subscriptions(sid) ON DELETE CASCADE,event TEXT NOT NULL,attempted BIGINT NOT NULL,PRIMARY KEY(sid,event))''')

@router.get('')
def status():
    with storage.control() as c:
        row=c.execute('SELECT sid FROM mobile_push_subscriptions WHERE sid=?',(storage.session_id.get(),)).fetchone()
    return {'available':configured(),'public_key':PUBLIC if configured() else '', 'enabled':bool(row)}

@router.put('')
def subscribe(p:Subscription):
    if not configured():raise HTTPException(503,'ارسال Push هنوز روی سرور تنظیم نشده است.')
    try:
        if not allowed(p.endpoint) or decode(p.keys.p256dh,65)[0]!=4:raise ValueError()
        decode(p.keys.auth,16)
    except ValueError:raise HTTPException(422,'سرویس اعلان یا کلید نامعتبر است.')
    sid=storage.session_id.get()
    with storage.control() as c:
        c.execute('DELETE FROM mobile_push_subscriptions WHERE sid=? OR endpoint=?',(sid,p.endpoint))
        c.execute('INSERT INTO mobile_push_subscriptions VALUES(?,?,?,?)',(sid,p.endpoint,p.model_dump_json(),int(time.time())))
    return {'ok':True}

@router.delete('')
def unsubscribe():
    with storage.control() as c:c.execute('DELETE FROM mobile_push_subscriptions WHERE sid=?',(storage.session_id.get(),))
    return {'ok':True}

def send(payload):
    # Deny redirects and ambient proxy config; destination is limited to known push service hosts.
    from pywebpush import webpush, WebPushException
    import requests
    if not allowed(payload['endpoint']):return 410
    class NoRedirect(requests.Session):
        def request(self,*args,**kwargs):
            kwargs['allow_redirects']=False
            return super().request(*args,**kwargs)
    try:
        with NoRedirect() as client:
            client.trust_env=False
            result=webpush(subscription_info=payload,data='{}',vapid_private_key=PRIVATE,vapid_claims={'sub':SUBJECT},ttl=60,timeout=5,requests_session=client)
            return result.status_code
    except WebPushException as e:return e.response.status_code if e.response is not None else 0
    except Exception:return 0

def deliver(p,now,reminders):
    if not configured():return
    h=now.hour;start,end=p.quiet_start,p.quiet_end
    if (start<end and start<=h<end) or (start>end and (h>=start or h<end)):return
    uid=storage.identity.get();t=int(time.time())
    with storage.control() as c:
        if management.profile(c,uid)['blocked']:return
        c.execute('DELETE FROM mobile_push_subscriptions WHERE sid IN (SELECT sid FROM sessions WHERE expires<=?)',(t,))
        rows=c.execute('''SELECT p.* FROM mobile_push_subscriptions p JOIN sessions s ON s.sid=p.sid WHERE s.uid=? AND s.expires>? ORDER BY p.created DESC LIMIT 10''',(uid,t)).fetchall()
    if not rows:return
    from notifications import timestamp
    for row in rows:
        for event in reminders:
            kind=event.get('kind') or ('meal' if event.get('task_status')=='food' else 'deadline')
            stamp=timestamp(event.get('created_at'))
            if kind not in p.kinds or event.get('read_at') or stamp<=row['created'] or stamp<t-86400:continue
            key=str(event['id'])
            with storage.control() as c:
                if not c.execute('SELECT p.sid FROM mobile_push_subscriptions p JOIN sessions s ON s.sid=p.sid WHERE p.sid=? AND s.uid=? AND s.expires>?',(row['sid'],uid,int(time.time()))).fetchone():break
                claimed=c.execute('INSERT INTO mobile_push_deliveries VALUES(?,?,?) ON CONFLICT DO NOTHING',(row['sid'],key,t)).rowcount
            if not claimed:continue
            code=send(json.loads(row['payload']))
            if code in (404,410):
                with storage.control() as c:c.execute('DELETE FROM mobile_push_subscriptions WHERE sid=? AND endpoint=?',(row['sid'],row['endpoint']))
            elif not 200<=code<300:logging.warning('UniDesk push delivery not confirmed')
            break # one per device/tick, no retry for ambiguous delivery
