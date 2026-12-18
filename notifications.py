"""Private persistent notifications, opt-in Telegram, and server-side jobs."""
import hashlib, json, logging, os, re, secrets, threading, time, urllib.request
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StrictBool
import storage, account, management

router=APIRouter(prefix='/api/notifications')
base=None
KINDS={'menu':'منوی جدید','auto':'رزرو خودکار','moodle':'تغییرات مودل','connection':'اتصال دانشگاه','deadline':'یادآور تکلیف','meal':'یادآور غذا','rating':'امتیازدهی غذا','exchange':'انتقال غذا'}
TOKEN=os.getenv('TELEGRAM_BOT_TOKEN','').strip()
BOT=os.getenv('TELEGRAM_BOT_USERNAME','').strip().lstrip('@')
_guard=threading.RLock()
_stop=threading.Event(); _thread=None; _cursor=''; _offset=None

class Prefs(BaseModel):
    kinds:list[str]=Field(default_factory=lambda:list(KINDS),max_length=8)
    background_sync:StrictBool=False
    telegram:StrictBool=False
    quiet_start:int=Field(default=23,ge=0,le=23)
    quiet_end:int=Field(default=8,ge=0,le=23)
    analytics:StrictBool=False

def install(app,module):
    global base
    base=module;app.include_router(router)

def prefs():return Prefs.model_validate_json(base.get_setting('notify_prefs_v33','{}'))
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def configured():return bool(re.fullmatch(r'\d+:[A-Za-z0-9_-]+',TOKEN) and re.fullmatch(r'[A-Za-z0-9_]{5,32}',BOT))
def initialize():
    with storage.control() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS telegram_links(uid TEXT PRIMARY KEY REFERENCES users(uid) ON DELETE CASCADE, chat TEXT UNIQUE NOT NULL, linked BIGINT NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS telegram_codes(uid TEXT PRIMARY KEY REFERENCES users(uid) ON DELETE CASCADE, code TEXT UNIQUE NOT NULL, expires BIGINT NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS product_events(uid TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE, day TEXT NOT NULL, event TEXT NOT NULL, PRIMARY KEY(uid,day,event))''')

def emit(kind,key,title,body):
    if kind not in prefs().kinds:return False
    with storage.db() as c:
        return bool(c.execute('''INSERT INTO notification_events(id,kind,title,body,created_at) VALUES(?,?,?,?,?) ON CONFLICT(id) DO NOTHING''',('n-'+digest(kind+':'+key)[:32],kind,title[:240],body[:1000],base.now_iso())).rowcount)

def safe(fn,*args):
    try:return fn(*args)
    except Exception:logging.warning('UniDesk notification/analytics operation failed')

def menu(result):
    # Only actual newly discovered future week with a nonempty menu; never infer publication time.
    today=datetime.now(base._tehran_timezone()).date()
    with storage.db() as c:
        dates={(r['restaurant_key'],r['service_date']) for r in c.execute('SELECT DISTINCT restaurant_key,service_date FROM food_menu_items WHERE service_date>?',(str(today),)).fetchall()}
    for r in result.get('fresh_ranges',[]):
        if r.get('week_key')=='next' and any(v==r['restaurant_key'] and r['range_start']<=d<=r['range_end'] for v,d in dates):
            week=base._food_week_start(r['range_start'])
            if week:emit('menu',str(week),'منوی هفته آینده دریافت شد','منوی جدید را در بخش غذا بررسی کن.')
    track('menu_sync')

def moodle(result):
    with storage.db() as c:
        rows=c.execute("SELECT source_ref,title,due_at FROM tasks WHERE source='aut_moodle' AND source_ref LIKE 'aut-moodle:%'").fetchall()
        resources=c.execute("SELECT source_ref,title,url FROM course_resources").fetchall()
    current={r['source_ref']:digest(json.dumps([r['title'],r['due_at']],ensure_ascii=False)) for r in rows}
    current.update({'resource:'+r['source_ref']:digest(json.dumps([r['title'],r['url']],ensure_ascii=False)) for r in resources})
    previous=base.get_setting('notify_moodle_baseline','')
    if previous:
        old=json.loads(previous)
        added=sum(k not in old for k in current);changed=sum(k in old and old[k]!=v for k,v in current.items())
        if added or changed:emit('moodle',digest(json.dumps(current,sort_keys=True)),'تغییر جدید در مودل',f'{added} مورد جدید و {changed} مورد تغییر یافته. درس‌ها و تکالیف را بررسی کن.')
    base.set_setting('notify_moodle_baseline',json.dumps(current))
    track('moodle_sync')

def auto(result):
    state=result.get('state'); stamp=result.get('at')
    if state in ('done','review','error','failed','skipped') and stamp:
        emit('auto',str(stamp if state!='skipped' else stamp//86400)+':'+state,'نتیجه رزرو خودکار',result.get('message','وضعیت رزرو را بررسی کن.'))
        track('auto_'+('success' if state=='done' else 'attention'))

EVENTS={'home','food','tasks','courses','calendar','notifications','chat','notes','files','schedule','menu_sync','moodle_sync','auto_success','auto_attention','review','rules_enabled'}
def track(event):
    if event not in EVENTS:return
    with _guard:
        if not prefs().analytics:return
        with storage.control() as c:
            c.execute('INSERT INTO product_events(uid,day,event) VALUES(?,?,?) ON CONFLICT(uid,day,event) DO NOTHING',(storage.identity.get(),str(datetime.now(base._tehran_timezone()).date()),event))

@router.post('/usage/{event}')
def usage(event:str):
    if event not in {'home','food','tasks','courses','calendar','notifications','chat','notes','files','schedule'}:raise HTTPException(404,'رویداد معتبر نیست.')
    safe(track,event);return {'ok':True}

@router.get('/preferences')
def get_preferences():
    with storage.control() as c:
        link=c.execute('SELECT linked FROM telegram_links WHERE uid=?',(storage.identity.get(),)).fetchone()
    with storage.db() as c:
        delivery=c.execute('SELECT status,attempted FROM notification_delivery ORDER BY attempted DESC LIMIT 1').fetchone()
    return {'prefs':prefs(),'telegram_available':configured(),'linked':bool(link),'bot':BOT if configured() else '', 'last_delivery':dict(delivery) if delivery else None}

@router.put('/preferences')
def save_preferences(p:Prefs):
    if set(p.kinds)-KINDS.keys():raise HTTPException(422,'نوع اعلان نامعتبر است.')
    with _guard:
        old=prefs();base.set_setting('notify_prefs_v33',p.model_dump_json())
        if p.telegram and not old.telegram:base.set_setting('telegram_since',str(int(time.time())))
        if not p.analytics:
            with storage.control() as c:c.execute('DELETE FROM product_events WHERE uid=?',(storage.identity.get(),))
    return get_preferences()

@router.post('/telegram/link')
def link():
    if not configured():raise HTTPException(503,'بات هنوز روی سرور تنظیم نشده است.')
    with _guard,storage.control() as c:
        uid=storage.identity.get();now=int(time.time())
        if c.execute('SELECT chat FROM telegram_links WHERE uid=?',(uid,)).fetchone():raise HTTPException(409,'ابتدا اتصال قبلی را قطع کن.')
        c.execute('DELETE FROM telegram_codes WHERE expires<=? OR uid=?',(now,uid))
        code=secrets.token_urlsafe(24)
        c.execute('INSERT INTO telegram_codes VALUES(?,?,?)',(uid,digest(code),now+600))
    return {'url':f'https://t.me/{BOT}?start={code}','expires_in':600}

@router.post('/telegram/unlink')
def unlink():
    with _guard,storage.control() as c:
        uid=storage.identity.get();c.execute('DELETE FROM telegram_links WHERE uid=?',(uid,));c.execute('DELETE FROM telegram_codes WHERE uid=?',(uid,))
    return {'ok':True}

def telegram(method,**payload):
    # Fixed official endpoint, no caller-provided URL, no secrets in error logs.
    req=urllib.request.Request('https://api.telegram.org/bot'+TOKEN+'/'+method,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=6) as res:data=json.load(res)
    if not data.get('ok'):raise RuntimeError('Telegram API rejected request')
    return data['result']

def accept(update):
    msg=update.get('message') or {};chat=msg.get('chat') or {}; sender=msg.get('from') or {}
    if chat.get('type')!='private' or chat.get('id')!=sender.get('id') or not isinstance(chat.get('id'),int):return
    cid=str(chat['id']);text=msg.get('text','');match=re.fullmatch(r'/start(?:@\w+)? ([A-Za-z0-9_-]{32})',text)
    reply=None
    with _guard,storage.control() as c:
        if text=='/stop':
            c.execute('DELETE FROM telegram_links WHERE chat=?',(cid,));reply='اتصال قطع شد.'
        elif match:
            row=c.execute('DELETE FROM telegram_codes WHERE code=? AND expires>? RETURNING uid',(digest(match[1]),int(time.time()))).fetchone()
            if row and not management.profile(c,row['uid'])['blocked']:
                inserted=c.execute('INSERT INTO telegram_links VALUES(?,?,?) ON CONFLICT DO NOTHING',(row['uid'],cid,int(time.time()))).rowcount
                reply='اتصال برقرار شد. ارسال اعلان را در تنظیمات UniDesk فعال کن.' if inserted else 'این حساب یا چت قبلاً متصل است.'
            else:reply='کد نامعتبر یا منقضی شده است.'
    if reply:send(cid,reply)

def send(cid,text):
    try:telegram('sendMessage',chat_id=cid,text=text);return True
    except Exception:logging.warning('UniDesk Telegram delivery failed');return False

def poll():
    global _offset
    args={'timeout':0,'allowed_updates':['message'],'limit':50}
    if _offset is not None:args['offset']=_offset
    for item in telegram('getUpdates',**args):
        accept(item);_offset=int(item['update_id'])+1

def timestamp(s):
    try:return datetime.fromisoformat(s).timestamp()
    except (TypeError,ValueError):return 0

def deliver(p,now):
    if not configured() or not p.telegram:return
    h=now.hour;start,end=p.quiet_start,p.quiet_end
    if (start<end and start<=h<end) or (start>end and (h>=start or h<end)):return
    uid=storage.identity.get()
    with _guard:
        if not prefs().telegram:return
        with storage.control() as c:
            row=c.execute('SELECT chat,linked FROM telegram_links WHERE uid=?',(uid,)).fetchone()
            if not row or management.profile(c,uid)['blocked']:return
        since=max(row['linked'],int(base.get_setting('telegram_since','0')),int(time.time())-86400)
        for r in reversed(base.list_reminders()):
            if r['read_at'] or timestamp(r['created_at'])<since:continue
            kind=r.get('kind') or ('meal' if r['task_status']=='food' else 'deadline')
            if kind not in p.kinds:continue
            key=str(r['id'])+':'+r['created_at']
            with storage.db() as c:
                claimed=c.execute('INSERT INTO notification_delivery(id,attempted,status) VALUES(?,?,?) ON CONFLICT(id) DO NOTHING',(key,int(time.time()),'attempting')).rowcount
            if not claimed:continue
            # Generic body avoids leaking student-specific data to Telegram.
            ok=send(row['chat'],'UniDesk · '+KINDS[kind]+'\nبرای مشاهده جزئیات وارد یونی‌دسک شو.')
            with storage.db() as c:c.execute('UPDATE notification_delivery SET status=? WHERE id=?',('sent' if ok else 'failed',key))
            # At most one send per user per tick; uncertain deliveries are not retried.
            break

def scan():
    global _cursor
    from online import principal
    with storage.control() as c:
        rows=c.execute('''SELECT u.uid FROM users u LEFT JOIN member_state m ON u.uid=m.uid WHERE u.uid>? AND COALESCE(m.blocked,0)=0 ORDER BY u.uid LIMIT 30''',(_cursor,)).fetchall()
        if not rows:_cursor='';return
        c.execute('DELETE FROM product_events WHERE day<?',(str(datetime.now(base._tehran_timezone()).date()-timedelta(days=30)),))
    connected=dict(account.candidates())
    for row in rows:
        if _stop.is_set():break
        uid=row['uid'];_cursor=uid;sid=connected.get(uid)
        with principal(uid,sid):safe(scan_user,sid)

def scan_user(sid):
    p=prefs();now=datetime.now(base._tehran_timezone());base.check_reminders()
    if sid and account.read():
        expires=account.status()['expires_at']
        if expires and expires-time.time()<900:emit('connection',str(expires),'اتصال دانشگاه رو به پایان است','برای ادامه رزرو یا همگام‌سازی دوباره متصل شو.')
        if expires:base.set_setting('notify_last_lease',str(expires))
        if p.background_sync and not _stop.is_set():
            # Throttle independently; failed sync does not erase previous content.
            t=int(time.time())
            if t-int(base.get_setting('notify_moodle_attempt','0'))>=1800:
                base.set_setting('notify_moodle_attempt',str(t));safe(base.sync_aut_moodle)
            if not _stop.is_set() and t-int(base.get_setting('menu_attempt_v22','0'))>=1800:safe(base.sync_food,False)
    else:
        lease=base.get_setting('notify_last_lease','')
        if lease and int(lease)<=time.time():emit('connection','expired:'+lease,'اتصال دانشگاه منقضی شد','برای ادامه همگام‌سازی یا رزرو دوباره متصل شو.')
    with storage.db() as c:
        c.execute('DELETE FROM notification_delivery WHERE attempted<?',(int(time.time())-30*86400,))
        rows=c.execute('''SELECT service_date,meal_type,food_name,restaurant_name FROM food_selections WHERE service_date=? AND is_official_reserved=1 AND registration_message!='checking_change' ''',(str(now.date()),)).fetchall()
    for r in rows:
        if now.hour >= (14 if r['meal_type']=='lunch' else 21):emit('rating',r['service_date']+r['meal_type'],'غذای امروز چطور بود؟',r['food_name']+' · '+r['restaurant_name']+'؛ اگر غذا را خوردی، امتیاز بده.')
    if not _stop.is_set():deliver(p,now)
    if not _stop.is_set():
        import mobile_push
        if mobile_push.configured():safe(mobile_push.deliver,p,now,base.list_reminders())

def loop():
    while not _stop.wait(30):
        if configured():safe(poll)
        safe(scan)

def start():
    global _thread
    if _thread and _thread.is_alive():return
    _stop.clear();_thread=threading.Thread(target=loop,daemon=True,name='unidesk-notifications');_thread.start()
def stop():
    _stop.set()
    if _thread:_thread.join(timeout=5)

@router.get('/analytics')
def analytics():
    management.ensure_admin()
    today=datetime.now(base._tehran_timezone()).date()
    with storage.control() as c:
        count=c.execute('SELECT COUNT(DISTINCT uid) AS n FROM product_events WHERE day>=?',(str(today-timedelta(days=6)),)).fetchone()['n']
        events=c.execute('SELECT event,COUNT(DISTINCT uid) AS users,COUNT(*) AS user_days FROM product_events WHERE day>=? GROUP BY event ORDER BY users DESC,event',(str(today-timedelta(days=6)),)).fetchall()
    return {'active_opt_in':count,'events':[dict(x) for x in events],'period_days':7}
