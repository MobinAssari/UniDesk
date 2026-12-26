"""Private recipient book and assisted direct AUT transfer. Never submits a transfer."""
import base64, hashlib, hmac, json, os, re, secrets, threading, time
from datetime import date, datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from cryptography.fernet import Fernet, InvalidToken
import storage, account, university
from storage import db, identity, control

router = APIRouter(prefix='/api/direct-transfer')
OFFICIAL = 'https://food.aut.ac.ir/ReserveTransfer'
base = None
_key_lock = threading.Lock()

def install(app, module):
    global base
    base = module
    app.include_router(router)

def enabled():
    return os.getenv('ENABLE_DIRECT_TRANSFER', '0' if account.hosted else '1') == '1'

def require():
    if not enabled():
        raise HTTPException(403, 'انتقال مستقیم در این محیط فعال نیست.')
    if account.hosted and not os.getenv('TRANSFER_CONTACT_KEY'):
        raise HTTPException(503, 'کلید امن دفترچه گیرندگان روی سرور تنظیم نشده است.')

def cipher():
    raw = os.getenv('TRANSFER_CONTACT_KEY', '')
    if raw:
        try:
            key = bytes.fromhex(raw)
            if len(key) != 32: raise ValueError()
        except ValueError:
            raise HTTPException(503, 'کلید دفترچه گیرندگان نامعتبر است.') from None
    else:
        if account.hosted:
            raise HTTPException(503, 'کلید دفترچه گیرندگان روی سرور تنظیم نشده است.')
        path = storage.DATA / '.transfer-contacts.key'
        with _key_lock:
            if not path.exists():
                try:
                    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    with os.fdopen(fd, 'w') as f: f.write(secrets.token_hex(32))
                except FileExistsError: pass
            try:
                key = bytes.fromhex(path.read_text(encoding='ascii').strip())
                if len(key) != 32: raise ValueError()
            except (ValueError, OSError):
                raise HTTPException(503, 'کلید محلی دفترچه گیرندگان در دسترس نیست.') from None
    return Fernet(base64.urlsafe_b64encode(hmac.new(key, ('direct-transfer:'+identity.get()).encode(), hashlib.sha256).digest()))

def decode(row):
    try:
        result = json.loads(cipher().decrypt(row['encrypted'].encode()))
    except (InvalidToken, ValueError, KeyError):
        raise HTTPException(503, 'بازیابی اطلاعات گیرنده ممکن نیست؛ کلید اصلی را بررسی کن.') from None
    return {'id': row['id'], **result}

class Recipient(BaseModel):
    label: str = Field(max_length=80)
    student_number: str = Field(max_length=32)
    national_code: str = Field(max_length=32)
    consent: bool = False

class Preflight(BaseModel):
    item_ref: str = Field(min_length=1, max_length=500)
    recipient: Recipient
    authorized: bool = False

def digits(value):
    return value.strip().translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789'))

def normalized(p, *, saving=False):
    label = p.label.strip()
    student, national = digits(p.student_number), digits(p.national_code)
    if not re.fullmatch(r'[0-9]{3,20}',student) or not re.fullmatch(r'[0-9]{10}',national):
        raise HTTPException(422, 'شماره دانشجویی عددی و کد ملی ۱۰ رقمی وارد کن.')
    if saving and (not label or not p.consent):
        raise HTTPException(422, 'نام گیرنده و اجازه نگهداری مشخصات لازم است.')
    return {'label': label, 'student_number': student, 'national_code': national}

def masked(value): return '••••'+value[-4:]

def options():
    today = datetime.now(ZoneInfo('Asia/Tehran')).date().isoformat()
    with db() as c:
        rows = c.execute('''SELECT s.item_ref,s.service_date,s.meal_type,s.food_name,s.restaurant_name,
            m.restaurant_id,m.reservation_id FROM food_selections s JOIN food_menu_items m ON m.source_ref=s.item_ref
            WHERE s.is_official_reserved=1 AND s.status='reserved' AND s.service_date>=?
            AND COALESCE(s.registration_message,'')<>'checking_change'
            AND NOT EXISTS(SELECT 1 FROM food_changes f WHERE f.service_date=s.service_date AND f.meal_type=s.meal_type)
            ORDER BY s.service_date,s.meal_type''',(today,)).fetchall()
    with control() as c:
        busy = {(r['day'],r['meal']) for r in c.execute("SELECT day,meal FROM exchange_posts WHERE owner=? AND state IN ('open','matched','disputed','completed')",(identity.get(),)).fetchall()}
    return [dict(r) for r in rows if (r['service_date'],r['meal_type']) not in busy]

@router.get('')
def overview():
    if not enabled(): return {'enabled':False,'reason':'انتقال مستقیم در این محیط فعال نیست.'}
    require()
    with db() as c:
        rows=c.execute('SELECT * FROM transfer_recipients ORDER BY updated DESC,id LIMIT 100').fetchall()
    contacts=[]
    for row in rows:
        p=decode(row)
        contacts.append({'id':p['id'],'label':p['label'],'student_number':masked(p['student_number']),'national_code':masked(p['national_code'])})
    return {'enabled':True,'contacts':contacts,'reservations':[{k:v for k,v in r.items() if k not in ('reservation_id','restaurant_id')} for r in options()], 'official_url':OFFICIAL}

@router.get('/recipients/{rid}')
def get_recipient(rid:str):
    require()
    with db() as c: row=c.execute('SELECT * FROM transfer_recipients WHERE id=?',(rid,)).fetchone()
    if not row: raise HTTPException(404,'گیرنده پیدا نشد.')
    return decode(row)

@router.post('/recipients')
def save_recipient(p:Recipient):
    require(); data=normalized(p,saving=True); enc=cipher(); now=int(time.time())
    with db() as c:
        # Serializes contact writes in both supported engines.
        c.execute("UPDATE transfer_guard SET revision=revision+1 WHERE id=1")
        rows=c.execute('SELECT * FROM transfer_recipients').fetchall()
        existing=next((r for r in rows if decode(r)['student_number']==data['student_number']),None)
        if not existing and len(rows)>=100: raise HTTPException(409,'سقف دفترچه گیرندگان ۱۰۰ نفر است.')
        rid=existing['id'] if existing else secrets.token_hex(16)
        c.execute('''INSERT INTO transfer_recipients(id,encrypted,updated) VALUES(?,?,?)
          ON CONFLICT(id) DO UPDATE SET encrypted=excluded.encrypted,updated=excluded.updated''',
          (rid,enc.encrypt(json.dumps(data,ensure_ascii=False).encode()).decode(),now))
    return {'id':rid}

@router.delete('/recipients/{rid}')
def delete_recipient(rid:str):
    require()
    with db() as c:
        if not c.execute('DELETE FROM transfer_recipients WHERE id=?',(rid,)).rowcount: raise HTTPException(404,'گیرنده پیدا نشد.')
    return {'ok':True}

# The two exact routes below come from transfer-schema.json; no final write route is known.
JS = r'''async p => {
 const root='https://food.aut.ac.ir';
 if(location.origin!==root || location.pathname.replace(/\/$/,'')!=='/ReserveTransfer' || !document.querySelector('#Restaurant') || !document.querySelector('#Date')) return {state:'unrecognized_page'};
 const allowed=[...document.querySelectorAll('#Restaurant option')].map(x=>x.value);
 if(!allowed.includes(p.restaurant))return {state:'unrecognized_restaurant'};
 const post=async(path,fields)=>{const r=await fetch(root+path,{method:'POST',credentials:'same-origin',redirect:'error',cache:'no-store',headers:{'X-Requested-With':'XMLHttpRequest','Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'},body:new URLSearchParams(fields),signal:AbortSignal.timeout(15000)});return r;};
 const list=await post('/ReserveTransfer/GetReservesListForTransfer',{date:p.day,restaurantId:p.restaurant});
 if(!list.ok)return {state:'list_failed',http_status:list.status};
 const text=await list.text();if(text.length>1000000)return {state:'unrecognized_list'};
 const ids=new Set();
 function scan(x,depth=0){if(depth>12||!x||typeof x!=='object')return;for(const [k,v] of Object.entries(x)){if(k.toLowerCase()==='reserveid'&&(typeof v==='number'||typeof v==='string'))ids.add(String(v));else if(v&&typeof v==='object')scan(v,depth+1);}}
 try{scan(JSON.parse(text));}catch{const doc=new DOMParser().parseFromString(text,'text/html');for(const x of doc.querySelectorAll('[data-reserve-id],input[name="reserveId" i]')){const v=x.getAttribute('data-reserve-id')||x.value;if(v)ids.add(v);}}
 if(!ids.has(p.reserve))return {state:'unrecognized_reservation'};
 const result=await post('/ReserveTransfer/ValidateRecipientPersonInfo',{identificationNumber:p.student,nationalCode:p.national,reserveId:p.reserve});
 // The response body is not understood yet. HTTP 200 cannot prove recipient validity.
 return {state:result.ok?'response_unverified':'validation_http_error',http_status:result.status};
}'''

def check_live(r,person):
    creds=account.read()
    if not creds:raise HTTPException(409,'ابتدا در پروفایل به حساب دانشگاه وصل شو.')
    with db() as c:
        bound=c.execute("SELECT value FROM settings WHERE key='linked_aut'").fetchone()
        if bound and not account.matches(bound['value'],creds[0]):raise HTTPException(409,'حساب دانشگاه تغییر کرده است.')
    import jdatetime
    day=jdatetime.date.fromgregorian(date=date.fromisoformat(r['service_date'])).strftime('%Y/%m/%d')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as driver:
        for channel in ('chrome','msedge',None):
            try:
                browser=driver.chromium.launch(channel=channel,headless=True);break
            except Exception:continue
        else:raise HTTPException(503,'مرورگر قابل اجرا نیست.')
        try:
            ctx=browser.new_context(timezone_id='Asia/Tehran')
            frame=university.visit(university.FOOD,ctx,creds)
            account.ensure_claim(creds[0],verified=True)
            page=frame.page
            page.goto(OFFICIAL,wait_until='domcontentloaded',timeout=35000)
            page.wait_for_selector('#Restaurant',timeout=10000)
            if account.read()!=creds:raise HTTPException(409,'اتصال دانشگاه قطع شده است.')
            return page.evaluate(JS,dict(restaurant=str(r['restaurant_id']),day=day,reserve=str(r['reservation_id']),student=person['student_number'],national=person['national_code']))
        finally:browser.close()

@router.post('/preflight')
def preflight(p:Preflight):
    import diagnostics
    with diagnostics.track("transfer") as started:
        result=_preflight(p)
        state=result["state"]
        reason={"unrecognized_page":"TRANSFER_PAGE","unrecognized_restaurant":"TRANSFER_PAGE",
                "unrecognized_list":"TRANSFER_LIST","unrecognized_reservation":"TRANSFER_LIST",
                "list_failed":"TRANSFER_LIST","validation_http_error":"TRANSFER_RECIPIENT",
                "response_unverified":"TRANSFER_RECIPIENT"}.get(state,"ERROR")
        status=result.get("http_status")
        result["ticket"]=diagnostics.report("transfer",reason,started,status if type(status) is int and 100<=status<=599 else 200)
        return result

def _preflight(p:Preflight):
    require()
    if not p.authorized:raise HTTPException(422,'اجازه ارسال مشخصات به دانشگاه لازم است.')
    person=normalized(p.recipient)
    with base._food_change():
        row=next((r for r in options() if r['item_ref']==p.item_ref),None)
        if not row or not row['reservation_id'] or not row['restaurant_id']:raise HTTPException(409,'رزرو قطعی قابل بررسی پیدا نشد؛ ابتدا منو را تازه کن.')
        now=int(time.time())
        with db() as c:
            c.execute('UPDATE transfer_guard SET revision=revision+1 WHERE id=1')
            c.execute('DELETE FROM transfer_checks WHERE stamp<=?',(now-3600,))
            if c.execute('SELECT COUNT(*) AS n FROM transfer_checks WHERE stamp>?',(now-60,)).fetchone()['n']>=3:raise HTTPException(429,'یک دقیقه بعد دوباره بررسی کن.')
            if c.execute('SELECT COUNT(*) AS n FROM transfer_checks').fetchone()['n']>=15:raise HTTPException(429,'سقف بررسی ساعتی پر شده است.')
            c.execute('INSERT INTO transfer_checks(id,stamp) VALUES(?,?)',(secrets.token_hex(16),now))
        result=university.run(lambda:check_live(row,person))
        return {'state':result['state'],'http_status':result.get('http_status'),'official_transfer':False,'recipient_verified':False}
