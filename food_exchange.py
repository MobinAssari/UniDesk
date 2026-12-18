"""No auction, payment or university writes. Shared coordination, not official transfer."""
import os, secrets, time
from contextlib import contextmanager
from datetime import datetime, date, timedelta
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
import storage, account, dishes, notifications
from storage import control, db, identity

router=APIRouter(prefix='/api/food-exchange')
base=None

def install(app,module):
    global base
    base=module;app.include_router(router)

def enabled():
    return os.getenv('ENABLE_FOOD_EXCHANGE','0' if account.hosted else '1')=='1'

def initialize(c):
    for query in (storage.BASE/'migrations/005_exchange.sql').read_text(encoding='utf-8').split(';'):
        if query.strip():c.execute(query)

def require(c,uid):
    if not enabled():raise HTTPException(403,'انتقال غذا در این محیط فعال نیست.')
    if account.hosted and not c.execute('SELECT uid FROM aut_claims WHERE uid=?',(uid,)).fetchone():
        raise HTTPException(403,'ابتدا حساب دانشگاهت را تأیید و متصل کن.')

def clock():return datetime.now(base._tehran_timezone())

def expiry(day,meal):
    try:d=date.fromisoformat(day)
    except ValueError:raise HTTPException(422,'تاریخ نامعتبر است.')
    if str(d)!=day:raise HTTPException(422,'تاریخ نامعتبر است.')
    return int(datetime(d.year,d.month,d.day,14 if meal=='lunch' else 21,tzinfo=base._tehran_timezone()).timestamp())

def expire(c,now):
    c.execute("UPDATE exchange_posts SET state='expired' WHERE state='open' AND expires<=?",(now,))
    c.execute("UPDATE exchange_matches SET state='disputed',updated=? WHERE state='pending' AND expires+86400<=?",(now,now))
    c.execute("""UPDATE exchange_posts SET state='disputed' WHERE state='matched' AND match_id IN
       (SELECT id FROM exchange_matches WHERE state='disputed')""")

@contextmanager
def transaction():
    with control() as c:
        # First statement is a write: serializes exchange mutations across SQLite/PG workers.
        c.execute('UPDATE exchange_guard SET revision=revision+1 WHERE id=1')
        now=int(clock().timestamp());expire(c,now)
        yield c,now

@contextmanager
def as_user(uid):
    token=identity.set(uid)
    try:yield
    finally:identity.reset(token)

def public_post(r):
    return {k:r[k] for k in ('id','kind','day','meal','venue','dish','name','state','created','expires','match_id')}

def allowed_user(c,uid):
    row=c.execute('SELECT blocked FROM member_state WHERE uid=?',(uid,)).fetchone()
    return not (row and row['blocked']) and (not account.hosted or bool(c.execute('SELECT uid FROM aut_claims WHERE uid=?',(uid,)).fetchone()))

def options(uid):
    with as_user(uid):
        menu=base.get_food_menu()
    now=clock();today=now.date();limit=str(today+timedelta(days=13));t=str(today)
    selections={(r['service_date'],r['meal_type']):r for r in menu['selections']}
    changed={(r['service_date'],r['meal_type']) for r in menu['changes']}
    def valid(day,meal):return t<=day<=limit and expiry(day,meal)>now.timestamp()
    def pack(r):return dict(day=r['service_date'],meal=r['meal_type'],venue=r['restaurant_key'],dish=r['dish_key'],name=dishes.clean(r['food_name'])[:240])
    offers=[]; requests={}
    for slot,r in selections.items():
        if valid(*slot) and slot not in changed and r['restaurant_key'] in base.FOOD_VENUES and r['is_official_reserved'] and r['status']=='reserved' and r.get('registration_message')!='checking_change':offers.append(pack(r))
    # A request requires a matching dish in the student's own saved menu. It may be sold out.
    occupied=set(selections)|{(r['service_date'],r['meal_type']) for r in menu['items'] if r.get('is_reserved') or int(r.get('data_precount') or 0)>0}
    for r in menu['items']:
        slot=(r['service_date'],r['meal_type'])
        if valid(*slot) and slot not in occupied and slot not in changed and r['restaurant_key'] in base.FOOD_VENUES:
            x=pack(r);requests[(x['day'],x['meal'],x['venue'],x['dish'])]=x
    return offers,list(requests.values())

def key(r):return tuple(r[k] for k in ('day','meal','venue','dish'))

def validate_option(uid,p):
    o,r=options(uid)
    return next((x for x in (o if p['kind']=='offer' else r) if key(x)==key(p)),None)

class Post(BaseModel):
    kind:Literal['offer','request']
    day:str=Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    meal:Literal['lunch','dinner']
    venue:str=Field(min_length=1,max_length=80)
    dish:str=Field(pattern=r'^[a-f0-9]{32}$')

class Message(BaseModel):
    body:str=Field(min_length=1,max_length=300)
    nonce:str=Field(default='',max_length=64,pattern=r'^(?:[A-Za-z0-9_-]{12,64})?$')

class Action(BaseModel):
    action:Literal['confirm','cancel','dispute']


def match_view(c,r,uid):
    offer=r['giver']==uid
    return dict(id=r['id'],role='offer' if offer else 'request',state=r['state'],confirmed_by_me=bool(r['giver_ok'] if offer else r['receiver_ok']),confirmed_by_other=bool(r['receiver_ok'] if offer else r['giver_ok']),created=r['created'],updated=r['updated'],expires=r['expires'])

def participant(c,mid,uid):
    r=c.execute('SELECT * FROM exchange_matches WHERE id=? AND (giver=? OR receiver=?)',(mid,uid,uid)).fetchone()
    if not r:raise HTTPException(404,'هماهنگی پیدا نشد.')
    return r

def notify(uids,mid,status):
    for uid in uids:
        with as_user(uid):
            notifications.safe(notifications.emit,'exchange',mid+':'+status,'وضعیت انتقال غذا تغییر کرد',{'matched':'یک هماهنگی جدید برای غذا پیدا شد. بخش انتقال غذا را بررسی کن.','completed':'هر دو نفر انجام انتقال را اعلام کردند.','cancelled':'هماهنگی لغو شد. وضعیت سامانه دانشگاه را جداگانه بررسی کن.','disputed':'هماهنگی نیازمند بررسی است. وضعیت سامانه دانشگاه را جداگانه بررسی کن.','partial':'طرف مقابل انجام انتقال را اعلام کرد. فقط در صورت انجام واقعی تأیید کن.'}[status])

@router.get('')
def board():
    uid=identity.get()
    if not enabled():return {'enabled':False,'reason':'انتقال غذا در این محیط غیرفعال است.'}
    with control() as c:
        if not allowed_user(c,uid):return {'enabled':False,'reason':'ابتدا حساب دانشگاهت را تأیید و متصل کن.'}
    o,r=options(uid);ok_offer={key(x) for x in o};ok_request={key(x) for x in r}
    with transaction() as (c,now):
        require(c,uid)
        own=c.execute('SELECT * FROM exchange_posts WHERE owner=? ORDER BY created DESC,id DESC LIMIT 100',(uid,)).fetchall()
        busy={(x['day'],x['meal']) for x in own if x['state'] in ('open','matched','completed','disputed')}
        offers=[x for x in o if (x['day'],x['meal']) not in busy];requests=[x for x in r if (x['day'],x['meal']) not in busy]
        available=c.execute("""SELECT p.* FROM exchange_posts p LEFT JOIN member_state m ON m.uid=p.owner
            WHERE p.state='open' AND p.expires>? AND p.owner<>? AND COALESCE(m.blocked,0)=0 ORDER BY p.queue_order LIMIT 1000""",(now,uid)).fetchall()
        visible=[public_post(x) for x in available if (x['day'],x['meal']) not in busy and key(x) in (ok_request if x['kind']=='offer' else ok_offer)][:100]
        matches={x['match_id']:match_view(c,participant(c,x['match_id'],uid),uid) for x in own if x['match_id']}
        return {'enabled':True,'venues':base.FOOD_VENUES,'offer_options':offers,'request_options':requests,'board':visible,'mine':[public_post(x) for x in own],'matches':matches}

@router.post('/posts')
def create(p:Post):
    uid=identity.get();params=p.model_dump();matched=None
    if not enabled():raise HTTPException(403,'انتقال غذا غیرفعال است.')
    with base._food_change():
        with transaction() as (c,now):
            require(c,uid)
            existing=c.execute("SELECT id FROM exchange_posts WHERE owner=? AND day=? AND meal=? AND state IN ('open','matched','completed','disputed')",(uid,p.day,p.meal)).fetchone()
            if existing:raise HTTPException(409,'برای این وعده یک هماهنگی فعال یا نهایی داری.')
            if c.execute('SELECT COUNT(*) AS n FROM exchange_posts WHERE owner=? AND created>?',(uid,now-86400)).fetchone()['n']>=30:raise HTTPException(429,'تعداد درخواست‌های امروز بیش از حد مجاز است.')
            selected=validate_option(uid,params)
            if not selected:raise HTTPException(409,'این وعده در رزروهای قطعی یا منوی معتبر ذخیره‌شده حساب تو پیدا نشد.')
            pid=secrets.token_hex(16);until=expiry(p.day,p.meal)
            position=c.execute('SELECT revision FROM exchange_guard WHERE id=1').fetchone()['revision']
            c.execute('INSERT INTO exchange_posts(id,owner,kind,day,meal,venue,dish,name,state,created,expires,queue_order) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(pid,uid,p.kind,p.day,p.meal,p.venue,p.dish,selected['name'],'open',now,until,position))
            rows=c.execute("""SELECT * FROM exchange_posts WHERE state='open' AND owner<>? AND kind=? AND day=? AND meal=? AND venue=? AND dish=? AND expires>? ORDER BY queue_order""",(uid,'request' if p.kind=='offer' else 'offer',*key(params),now)).fetchall()
            for other in rows:
                if not allowed_user(c,other['owner']):continue
                if not validate_option(other['owner'],other):
                    c.execute("UPDATE exchange_posts SET state='cancelled' WHERE id=?",(other['id'],));continue
                giver,receiver=(uid,other['owner']) if p.kind=='offer' else (other['owner'],uid)
                offer,request=(pid,other['id']) if p.kind=='offer' else (other['id'],pid)
                mid=secrets.token_hex(16)
                c.execute('INSERT INTO exchange_matches(id,offer_id,request_id,giver,receiver,state,created,updated,expires) VALUES(?,?,?,?,?,?,?,?,?)',(mid,offer,request,giver,receiver,'pending',now,now,until))
                c.execute("UPDATE exchange_posts SET state='matched',match_id=? WHERE id IN (?,?)",(mid,pid,other['id']))
                matched=(mid,giver,receiver);break
    if matched:notify(matched[1:],matched[0],'matched')
    return {'id':pid,'matched':bool(matched),'match_id':matched[0] if matched else None}

@router.delete('/posts/{pid}')
def cancel_post(pid:str):
    uid=identity.get()
    with transaction() as (c,now):
        require(c,uid)
        if not c.execute("UPDATE exchange_posts SET state='cancelled' WHERE id=? AND owner=? AND state='open'",(pid,uid)).rowcount:raise HTTPException(404,'آگهی باز پیدا نشد.')
    return {'ok':True}

@router.get('/matches/{mid}')
def detail(mid:str):
    uid=identity.get()
    # Chat polling is read-only; never take the global exchange mutation lock.
    with control() as c:
        require(c,uid);r=dict(participant(c,mid,uid))
        if r['state']=='pending' and r['expires']+86400<=int(clock().timestamp()):
            r['state']='disputed'
        messages=c.execute('SELECT seq,author,body,created FROM exchange_messages WHERE match_id=? ORDER BY seq LIMIT 100',(mid,)).fetchall()
        return {**match_view(c,r,uid),'messages':[{'seq':x['seq'],'mine':x['author']==uid,'body':x['body'],'created':x['created']} for x in messages]}

def message(mid:str,p:Message):
    uid=identity.get();body=p.body.strip()
    if not body:raise HTTPException(422,'پیام خالی است.')
    with transaction() as (c,now):
        require(c,uid);r=participant(c,mid,uid)
        if p.nonce:
            prior=c.execute('''SELECT m.seq,m.body FROM exchange_message_receipts r JOIN exchange_messages m ON m.match_id=r.match_id AND m.seq=r.seq WHERE r.match_id=? AND r.author=? AND r.nonce=?''',(mid,uid,p.nonce)).fetchone()
            if prior:
                if prior['body']!=body:raise HTTPException(409,'شناسه پیام قبلاً برای متن دیگری استفاده شده است.')
                return {'ok':True,'seq':prior['seq']}
        if r['state']!='pending':raise HTTPException(409,'هماهنگی بسته شده است.')
        if not allowed_user(c,r['receiver'] if r['giver']==uid else r['giver']):raise HTTPException(409,'حساب طرف مقابل در دسترس نیست.')
        recent=c.execute('SELECT COUNT(*) AS n FROM exchange_messages WHERE match_id=? AND author=? AND created>?',(mid,uid,now-10)).fetchone()['n']
        if recent>=6:raise HTTPException(429,'کمی صبر کن و دوباره ارسال کن.')
        n=c.execute('SELECT COUNT(*) AS n FROM exchange_messages WHERE match_id=?',(mid,)).fetchone()['n']
        if n>=100:raise HTTPException(429,'سقف پیام‌های این هماهنگی پر شده است.')
        seq=n+1
        c.execute('INSERT INTO exchange_messages(match_id,seq,author,body,created) VALUES(?,?,?,?,?)',(mid,seq,uid,body,now))
        if p.nonce:c.execute('INSERT INTO exchange_message_receipts(match_id,author,nonce,seq) VALUES(?,?,?,?)',(mid,uid,p.nonce,seq))
    return {'ok':True,'seq':seq}

def action(mid:str,p:Action):
    uid=identity.get()
    with transaction() as (c,now):
        require(c,uid);r=participant(c,mid,uid)
        if r['state']!='pending':raise HTTPException(409,'هماهنگی قبلاً بسته شده است.')
        if p.action=='confirm':
            field='giver_ok' if r['giver']==uid else 'receiver_ok'
            if r[field]:return {'state':'pending','ok':True}
            c.execute('UPDATE exchange_matches SET '+field+'=1,updated=? WHERE id=?',(now,mid))
            state='completed' if r['receiver_ok' if field=='giver_ok' else 'giver_ok'] else 'pending'
        else:state='disputed' if p.action=='dispute' or r['giver_ok'] or r['receiver_ok'] else 'cancelled'
        if state!='pending':
            c.execute('UPDATE exchange_matches SET state=?,updated=? WHERE id=?',(state,now,mid))
            c.execute('UPDATE exchange_posts SET state=? WHERE match_id=?',(state,mid))
        other=r['receiver'] if uid==r['giver'] else r['giver']
    notify([other] if state=='pending' else [r['giver'],r['receiver']],mid,'partial' if state=='pending' else state)
    return {'state':state,'ok':True}

@router.post('/matches/{mid}/messages')
def message_endpoint(mid: str, p: Message):
    result = message(mid, p)
    from realtime import publish
    publish('exchange', mid)
    return result

@router.post('/matches/{mid}/action')
def action_endpoint(mid: str, p: Action):
    result = action(mid, p)
    from realtime import publish
    publish('exchange', mid)
    return result

def reserved_request_slots():
    """Exclude standing requests from auto-booking. Does not change official reservations."""
    with control() as c:
        return {(r['day'],r['meal']) for r in c.execute("SELECT day,meal FROM exchange_posts WHERE owner=? AND kind='request' AND state IN ('open','matched','completed','disputed') AND expires>?",(identity.get(),int(clock().timestamp()))).fetchall()}
