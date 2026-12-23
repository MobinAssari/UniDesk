"""UniDesk 3.2 food experience. Reviews are instance-wide; preferences remain private."""
import json, threading, time
from contextlib import contextmanager
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from storage import control, db, identity
import account, dishes
from food_rules import plan, week_of

router=APIRouter(prefix='/api/food-plus')
base=None
_hold_provider=lambda:set()
KEY='food_plus_rules_v1'; LOG='food_plus_run_v1'; LAST='food_plus_last_v1'
_locks={}; _guard=threading.Lock()

def install(app, module, hold_provider=None):
    global base,_hold_provider
    base=module
    if hold_provider is not None:_hold_provider=hold_provider
    app.include_router(router)

@contextmanager
def exclusive():
    uid=identity.get()
    with _guard:
        if uid in _locks: raise HTTPException(409,'یک اجرای دیگر در حال انجام است.')
        _locks[uid]=True
    try: yield
    finally:
        with _guard: _locks.pop(uid,None)


def review_schema(c):
    c.execute('''CREATE TABLE IF NOT EXISTS food_public_reviews_v1(
        venue TEXT NOT NULL, dish TEXT NOT NULL, food_name TEXT NOT NULL,
        author TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE,
        score INTEGER NOT NULL CHECK(score BETWEEN 1 AND 5), body TEXT NOT NULL,
        modified BIGINT NOT NULL, PRIMARY KEY(venue,dish,author))''')


def catalog_names():
    with db() as c: result=dishes.names(c)
    with control() as c:
        review_schema(c)
        for r in c.execute('SELECT DISTINCT dish,food_name FROM food_public_reviews_v1').fetchall():
            result.setdefault(r['dish'],r['food_name'])
    return result


@router.get('/catalog')
def catalog():
    return {'venues':base.FOOD_VENUES,'foods':[{'key':k,'name':v} for k,v in sorted(catalog_names().items(),key=lambda x:x[1])]}


def validate_pair(venue,dish):
    if venue not in base.FOOD_VENUES: raise HTTPException(404,'رستوران معتبر نیست.')
    name=catalog_names().get(dish)
    if not name: raise HTTPException(404,'غذا در فهرست نیست.')
    return name


class Review(BaseModel):
    score:int=Field(ge=1,le=5,strict=True)
    body:str=Field(default='',max_length=500)


@router.get('/ratings')
def ratings():
    with control() as c:
        review_schema(c)
        return {'ratings':[{'venue':r['venue'],'dish':r['dish'],'average':round(float(r['avg']),1),'count':r['n']} for r in c.execute('SELECT venue,dish,AVG(score) AS avg,COUNT(*) AS n FROM food_public_reviews_v1 GROUP BY venue,dish').fetchall()]}


@router.get('/reviews/{venue}/{dish}')
def reviews(venue:str,dish:str):
    name=validate_pair(venue,dish); uid=identity.get()
    with control() as c:
        review_schema(c)
        args=(venue,dish)
        agg=c.execute('SELECT AVG(score) AS avg,COUNT(*) AS n FROM food_public_reviews_v1 WHERE venue=? AND dish=?',args).fetchone()
        rows=c.execute('SELECT author,score,body,modified FROM food_public_reviews_v1 WHERE venue=? AND dish=? ORDER BY modified DESC LIMIT 100',args).fetchall()
        own=c.execute('SELECT score,body FROM food_public_reviews_v1 WHERE venue=? AND dish=? AND author=?',(*args,uid)).fetchone()
    return {'name':name,'average':round(float(agg['avg']),1) if agg['n'] else None,'count':agg['n'],'mine':dict(own) if own else None,'comments':[{'score':r['score'],'body':r['body'],'modified':r['modified'],'mine':r['author']==uid} for r in rows]}


@router.put('/reviews/{venue}/{dish}')
def write_review(venue:str,dish:str,payload:Review):
    name=validate_pair(venue,dish); uid=identity.get()
    with control() as c:
        review_schema(c)
        c.execute('''INSERT INTO food_public_reviews_v1(venue,dish,food_name,author,score,body,modified)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(venue,dish,author) DO UPDATE SET score=excluded.score,body=excluded.body,modified=excluded.modified''', (venue,dish,name,uid,payload.score,payload.body.strip(),int(time.time())))
    import notifications
    notifications.safe(notifications.track,'review')
    return {'ok':True}


@router.delete('/reviews/{venue}/{dish}')
def delete_review(venue:str,dish:str):
    with control() as c:
        review_schema(c)
        c.execute('DELETE FROM food_public_reviews_v1 WHERE venue=? AND dish=? AND author=?',(venue,dish,identity.get()))
    return {'ok':True}


class Rules(BaseModel):
    enabled:bool=False
    venues:list[str]=Field(default_factory=list,max_length=30)
    foods:list[str]=Field(default_factory=list,max_length=300)
    days:list[int]=Field(default_factory=lambda:[0,1,2,3,4],max_length=7)
    meals:list[str]=Field(default_factory=lambda:['lunch'],max_length=2)
    weekly_limit_rial:int=Field(default=0,ge=0,le=100_000_000)


def get_rules():
    return Rules.model_validate_json(base.get_setting(KEY,'{}'))


def get_log():
    return json.loads(base.get_setting(LOG,'{}'))


def log(state, message, **extra):
    data={'state':state,'message':message,'at':int(time.time()),**extra}
    base.set_setting(LOG,json.dumps(data,ensure_ascii=False))
    import notifications
    notifications.safe(notifications.auto,data)
    return data


@router.get('/rules')
def rules():
    return {'rules':get_rules(),'last':get_log(),'local':account.enabled,'connected':bool(account.read()) if account.enabled else False}


@router.put('/rules')
def update_rules(payload:Rules):
    with exclusive():
        names=catalog_names()
        if any(v not in base.FOOD_VENUES for v in payload.venues) or any(f not in names for f in payload.foods) or any(d not in range(7) for d in payload.days) or any(m not in ('lunch','dinner') for m in payload.meals):
            raise HTTPException(422,'تنظیمات معتبر نیست.')
        for field in ('venues','foods','days','meals'):
            setattr(payload,field,list(dict.fromkeys(getattr(payload,field))))
        if payload.enabled and (not account.enabled or not all([payload.venues,payload.foods,payload.days,payload.meals,payload.weekly_limit_rial])):
            raise HTTPException(422,'برای فعال‌سازی، اتصال دانشگاه باید در محیط مجاز باشد و همه تنظیمات و سقف هزینه لازم است.')
        if payload.enabled and get_log().get('state') in ('pending','review'):
            raise HTTPException(409,'ابتدا نتیجه اجرای قبلی را بررسی و همگام‌سازی کن.')
        base.set_setting(KEY,payload.model_dump_json())
        if payload.enabled:
            import notifications
            notifications.safe(notifications.track,"rules_enabled")
        return rules()


def complete_menu(result, p):
    # Require both weeks from EVERY accessible venue, not just selected restaurants:
    # an existing booking in another restaurant must not be missed.
    accessible=set(result.get('accessible_venues',[]))
    errors=result.get('fresh_errors',[])
    if not accessible or not set(p.venues).issubset(accessible):return False
    if any(not e.get('unavailable') or e.get('restaurant_key') in accessible for e in errors):return False
    if result.get('venues_with_errors',0)!=len(errors):return False
    ranges={(r.get('restaurant_key'),r.get('week_key')) for r in result.get('fresh_ranges',[])}
    return result.get('weeks_saved',0)>=2 and all((v,w) in ranges for v in accessible for w in ('current','next'))


def make_plan(p, fresh=False):
    menu=base.get_food_menu(); today=base.datetime.now(base._tehran_timezone()).date().isoformat()
    refs=json.loads(base.get_setting('account_menu_refs','null')) if fresh else None
    if fresh and not isinstance(refs,list): raise HTTPException(409,'منوی تازه و معتبر در دسترس نیست.')
    group=base.get_setting('food_person_group_id') if fresh else None
    wallet=(base.get_setting('food_wallet_id') or '1') if fresh else None
    if fresh and not group: raise HTTPException(409,'گروه دانشجویی مشخص نیست.')
    held=_hold_provider()
    items=[x for x in menu['items'] if (x['service_date'],x['meal_type']) not in held or x.get('is_reserved') or int(x.get('data_precount') or 0)>0]
    return plan(items,menu['selections'],p.model_dump(),today,set(refs) if fresh else None,group,wallet)


@router.get('/preview')
def preview():
    data=make_plan(get_rules()); return data


@router.post('/ack')
def acknowledge():
    with exclusive():
        if not account.enabled or not account.read(): raise HTTPException(409,'اتصال دانشگاه لازم است.')
        result=base.sync_food(auto=False)
        if not complete_menu(result,get_rules()): raise HTTPException(409,'همگام‌سازی کامل نبود؛ وضعیت قبلی حفظ شد.')
        p=get_rules(); p.enabled=False; base.set_setting(KEY,p.model_dump_json())
        return log('paused','منو تازه شد. رزروها و پیش‌نویس‌های قبلی را بررسی کن؛ سپس در صورت نیاز فعال کن.')


@router.post('/run')
def run(manual:bool=False):
    with exclusive():
        p=get_rules()
        if not p.enabled or not account.enabled or get_log().get('state') in ('pending','review'): return {'skipped':True,'message':'رزرو خودکار غیرفعال یا نیازمند بررسی است.'}
        if not account.read(): return {'skipped':True,'message':'اتصال دانشگاه فعال نیست.'}
        if not manual and time.time()-int(base.get_setting(LAST,'0'))<1800: return {'skipped':True,'message':'هنوز زمان اجرای بعدی نیست.'}
        base.set_setting(LAST,str(int(time.time())))
        if base.get_setting("food_portal_protocol") == "token":
            return log("skipped","ثبت خودکار با فرایند جدید دانشگاه فعال نیست. رزرو را در سامانه تغذیه انجام بده.")
        staged=[]; attempted=False
        try:
            result=base.sync_food(auto=False)
            if result.get("manual_reservation"):
                return log("skipped","ثبت خودکار با فرایند جدید دانشگاه فعال نیست.")
            # A partial import cannot safely rule out reservations at a missing venue.
            if not complete_menu(result,p):
                return log('skipped','منوی کامل دو هفته دریافت نشد؛ هیچ رزروی ارسال نشد.')
            with base._food_change():
                choice=make_plan(p,True)
                if not choice['chosen']: return log('empty','وعده جدید مطابق تنظیمات پیدا نشد.',skipped=choice['skipped'])
                log('pending','اجرای رزرو در جریان است؛ در صورت قطع شدن، ابتدا وضعیت را بررسی کن.')
                with db() as c:
                    for x in choice['chosen']:
                        n=c.execute('''INSERT INTO food_selections(service_date,meal_type,item_ref,restaurant_key,restaurant_name,meal_site,food_name,price_value,status,is_official_reserved,updated_at)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(service_date,meal_type) DO NOTHING''',(x['service_date'],x['meal_type'],x['source_ref'],x['restaurant_key'],x['restaurant_name'],x['meal_site'],x['food_name'],x['price_value'],'planned',0,base.now_iso())).rowcount
                        if n: staged.append(x)
            wanted={x['source_ref']:x for x in staged}; rows=[x for x in base.food_registration_preview()['items'] if x['item_ref'] in wanted]
            if len(rows)!=len(wanted) or any(not r['ready'] or int(r['price_value'])!=int(wanted[r['item_ref']]['price_value']) for r in rows): raise RuntimeError('preview changed')
            batches={}
            for r in rows: batches.setdefault((week_of(r['service_date']),r['person_group_id'],r['wallet_id']),[]).append(r['item_ref'])
            confirmed=[]
            for (week,group,wallet),refs in sorted(batches.items()):
                attempted=True
                response=base.confirm_food(base.ConfirmFood(refs=refs,week=week,group=group,wallet=wallet,expected_auto_prices={r:int(wanted[r]['price_value']) for r in refs}))
                results=response['results']; confirmed.extend(x['item_ref'] for x in results if x.get('success') is True)
                if len(results)!=len(refs) or any(x.get('success') is not True for x in results):
                    return log('review','بعضی رزروها تأیید نشدند؛ اجرای خودکار متوقف شد. وضعیت دانشگاه را بررسی کن.',confirmed=len(confirmed),planned=len(staged))
            return log('done',f'{len(confirmed)} وعده در پاسخ سامانه تأیید شد.',confirmed=len(confirmed),planned=len(staged),skipped=choice['skipped'])
        except Exception:
            if staged or attempted or get_log().get('state')=='pending':
                return log('review','نتیجه اجرای رزرو قطعی نیست یا پیش‌نویس باقی مانده؛ قبل از تکرار منو را همگام کن.',planned=len(staged))
            return log('skipped','دریافت یا بررسی منو ناموفق بود؛ رزروی ارسال نشد.')


def check_auto_confirmation(payload, rows):
    """Called inside the original confirmation lock, immediately before AUT writes."""
    expected=getattr(payload,'expected_auto_prices',None)
    if expected is None:return
    p=get_rules()
    if not account.read() or not p.enabled or get_log().get('state')!='pending' or expected!={r['item_ref']:int(r['price_value']) for r in rows}:
        raise HTTPException(409,'قیمت یا وضعیت اجرای خودکار تغییر کرده است.')
    menu=base.get_food_menu()
    selections=[x for x in menu['selections'] if week_of(x['service_date'])==payload.week]
    occupied={(x['service_date'],x['meal_type']) for x in selections}
    total=sum(int(x.get('price_value') or 0) for x in selections)
    for x in menu['items']:
        slot=(x['service_date'],x['meal_type'])
        if x.get('is_reserved') and slot not in occupied and week_of(x['service_date'])==payload.week:
            total+=int(x.get('price_value') or 0);occupied.add(slot)
    if total>p.weekly_limit_rial:
        raise HTTPException(409,'سقف هزینه هفته در بررسی نهایی رد شد.')


@router.get('/insights')
def food_insight(days:int=30):
    """Private reservation history + public aggregates, computed on demand."""
    if days not in (7,30,90):raise HTTPException(422,'بازه معتبر نیست.')
    from food_insights import insights
    with control() as c:
        review_schema(c)
        reviews=[{'venue':r['venue'],'dish':r['dish'],'name':r['name'],'average':round(float(r['avg']),1),'count':int(r['n'])} for r in c.execute('SELECT venue,dish,MIN(food_name) AS name,AVG(score) AS avg,COUNT(*) AS n FROM food_public_reviews_v1 GROUP BY venue,dish').fetchall()]
        own=[dict(r) for r in c.execute('SELECT venue,dish,score FROM food_public_reviews_v1 WHERE author=?',(identity.get(),)).fetchall()]
    today=base.datetime.now(base._tehran_timezone()).date().isoformat()
    return insights(base.get_food_menu(),reviews,own,get_rules().model_dump(),base.FOOD_VENUES,today,days)
