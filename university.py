"""A fresh browser per operation. The bounded pool propagates request identity."""
import account
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse, parse_qs
from fastapi import HTTPException

CAS = 'https://accounts.aut.ac.ir/cas/login'
FOOD = 'https://food.aut.ac.ir/Reserves'
MOODLE_HOME = 'https://courses.aut.ac.ir/'
MOODLE = MOODLE_HOME + 'my/'
MOODLE_LOGIN = MOODLE_HOME + 'login/index.php'
MOODLE_SSO = MOODLE_LOGIN + '?authCASattras=CASattras'
ROOT = Path(__file__).resolve().parent
from contextvars import copy_context
from threading import BoundedSemaphore
from storage import db
pool=ThreadPoolExecutor(max_workers=3)
capacity=BoundedSemaphore(9)

def run(job, *, courses=False):
    if not capacity.acquire(False):
        raise HTTPException(429,"صف دانشگاه پر است. کمی بعد تلاش کن.")
    try:
        return pool.submit(copy_context().run,job).result()
    except HTTPException:
        raise
    except Exception:
        if courses:
            raise HTTPException(502,"ارتباط با مودل کامل نشد. دوباره دریافت درس‌ها را بزن.") from None
        raise HTTPException(502,"پاسخ دانشگاه دریافت نشد. پیش از تکرار ثبت، منو را دوباره بگیر.") from None
    finally:
        capacity.release()

def trusted_login(url):
    parsed = urlparse(url)
    if (parsed.scheme, parsed.netloc, parsed.path.rstrip('/')) != ('https','accounts.aut.ac.ir','/cas/login'):
        return False
    for target in parse_qs(parsed.query).get('service', []):
        dest = urlparse(target)
        if dest.scheme != 'https' or dest.netloc not in ('courses.aut.ac.ir','food.aut.ac.ir'):
            return False
    return True


def sign_in(page, credentials):
    """Submit once on the canonical CAS page only. Additional challenges stay manual."""
    if not credentials or not trusted_login(page.url):
        return False
    try:
        form = page.locator('form:has(input[type=password]):visible')
        if form.count()!=1 or not trusted_login(form.evaluate('f => f.action')):
            return False
        if form.evaluate('f => f.method.toLowerCase()') != 'post':
            return False
        if page.locator('input[name*="captcha" i]:visible, iframe[src*="captcha" i]:visible, input[autocomplete="one-time-code"]:visible, input[name="otp"]:visible').count():
            return False
        name = form.locator('input[name=username]:visible, input#username:visible, input[autocomplete=username]:visible')
        pwd = form.locator('input[type=password]:visible')
        submit = form.locator('button[type=submit]:visible, input[type=submit]:visible, button:not([type]):visible')
        if any(el.count()!=1 for el in (name,pwd,submit)):
            return False
        if submit.evaluate('b => b.hasAttribute("formaction") || b.hasAttribute("formmethod")'):
            return False
        if not trusted_login(page.url):
            return False
        name.fill(credentials[0],timeout=3000)
        if not trusted_login(page.url) or not trusted_login(form.evaluate('f => f.action')):
            return False
        pwd.fill(credentials[1],timeout=3000)
        submit.click(timeout=8000)
        page.wait_for_load_state('domcontentloaded',timeout=12000)
        return True
    except Exception:
        return False


def login_screen(page):
    return trusted_login(page.url) and page.locator('input[type=password]:visible').count()>0


def _on(url, target):
    parsed = urlparse(url)
    return parsed.scheme == 'https' and parsed.netloc == urlparse(target).netloc


def _ready(page, target):
    for frame in page.frames:
        if not _on(frame.url, target):
            continue
        if target == FOOD:
            if frame.locator('#PersonGroup').count() and frame.locator('#Restaurant').count():
                return frame


def _route(page, target):
    """Use only the destination's own CAS return link or a known service URL."""
    if not (_on(page.url, target) or _on(page.url, CAS)):
        return None
    if target == FOOD and _on(page.url, FOOD) and page.locator('a.homeLink[href="/Reserves"], #menu a[href="/Reserves"]').count():
        return FOOD
    links = page.locator('a[href]').evaluate_all('els => els.map(a => a.href)')
    if target == MOODLE and _on(page.url, MOODLE):
        # The AUT identity provider shares its path with the local login form.
        if MOODLE_SSO in links and page.url != MOODLE_SSO:
            return MOODLE_SSO
    for href in links:
        if trusted_login(href):
            service = parse_qs(urlparse(href).query).get('service', [''])[0]
            if _on(service,target):
                return href
    if target == MOODLE and _on(page.url, MOODLE):
        for href in links:
            parsed = urlparse(href)
            if not _on(href, MOODLE) or href == page.url:
                continue
            if parsed.path.lower() == '/auth/cas/login.php' or (
                    parsed.path.lower() == '/login/index.php' and
                    'cas' in parse_qs(parsed.query.lower()).get('authcas', [])):
                return href
        if MOODLE_LOGIN in links and urlparse(page.url).path != '/login/index.php':
            return MOODLE_LOGIN
        if urlparse(page.url).path == '/login/index.php':
            return None
    paths = ('/reserves','/reserves/index') if target == FOOD else ('/my/courses.php','/my')
    for href in links:
        if _on(href,target) and urlparse(href).path.lower().rstrip('/') in paths and href != page.url:
            return href
    if _on(page.url,target):
        for href in links:
            if _on(href,target) and urlparse(href).path.lower().rstrip('/') in (
                    '/account/caslogin','/account/logincas','/account/ssologin','/login/index.php','/auth/cas/login.php'):
                return href
    return None


def _goto(page, url):
    page.goto(url, wait_until='domcontentloaded', timeout=35000)


def _problem(page):
    host = urlparse(page.url).hostname
    if host == 'accounts.aut.ac.ir':
        return 'ورود دانشگاه کامل نشد. اطلاعات حساب را بررسی کن. کپچا و ورود دومرحله‌ای در این نسخه پشتیبانی نمی‌شوند.'
    if host == 'food.aut.ac.ir' and page.locator('#divPersonInfo, #headerCredit').count():
        return 'ورود موفق بود اما فرم رزرو بارگذاری نشد. این مرحله را در خود سامانهٔ تغذیه بررسی کن.'
    if host == 'food.aut.ac.ir':
        return 'سامانه تغذیه باز شد اما فرم رزرو آماده نشد. این مرحله را در خود سامانهٔ تغذیه بررسی کن.'
    if host == 'courses.aut.ac.ir':
        return 'از مودل فهرستی دریافت نشد. در «درس‌های من» بررسی کن که با حساب دانشگاه وارد شده‌ای و درس‌ها نمایش داده می‌شوند. فهرست قبلی حفظ شد.'
    return 'انتقال از ورود مرکزی به سامانه دانشگاه کامل نشد. بعداً دوباره تلاش کن.'


def _visit_moodle(page, saved, attempted):
    script = (ROOT / 'portal' / 'enrolled.js').read_text(encoding='utf8')
    pending = [MOODLE_HOME, MOODLE, MOODLE + 'courses.php']
    stage = 'M-NAV'
    seen = set()
    for _ in range(7):
        if not pending:
            break
        url = pending.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            # Some dashboard assets can stall DOMContentLoaded even after the list appears.
            page.goto(url, wait_until='commit', timeout=35000)
            try:
                page.wait_for_selector(
                    'input[type=password], [data-block="course_list"] a[href*="course/view.php"], '
                    'select.cal_courses_flt option:nth-child(2), [data-region="course-content"], '
                    'a.login-identityprovider-btn, a[href*="/login/index.php"], '
                    'a[href*="/cas/login"], a[href*="/login/logout.php"]',
                    state='attached', timeout=9000)
            except Exception:
                pass
            if login_screen(page):
                if attempted or not sign_in(page, saved):
                    raise HTTPException(409, _problem(page))
                attempted = True
                # sign_in already followed the service callback. Never replay it.
                if login_screen(page):
                    raise HTTPException(409, _problem(page))
                if MOODLE not in pending:
                    seen.discard(MOODLE)
                    pending.insert(0, MOODLE)
            if _on(page.url, MOODLE) and page.locator('body.notloggedin').count():
                stage = 'M-LOGIN'
                try:
                    marker = ('a.login-identityprovider-btn, a[href*="/cas/login"]'
                              if urlparse(page.url).path == '/login/index.php'
                              else 'a[href*="/login/index.php"]')
                    page.locator(marker).first.wait_for(state='attached', timeout=3500)
                except Exception:
                    pass
                link = _route(page, MOODLE)
                if link and link not in seen and link not in pending:
                    pending.insert(0, link)
                continue
            for frame in page.frames:
                if not _on(frame.url, MOODLE):
                    continue
                try:
                    result = frame.evaluate(script)
                except Exception:
                    stage = 'M-READ'
                    continue
                if not _on(frame.url, MOODLE):
                    continue
                if result and result.get('courses'):
                    return frame, result
                stage = 'M-LOGIN' if not result else 'M-EMPTY'
            link = _route(page, MOODLE)
            if link and link not in seen and link not in pending:
                pending.insert(0, link)
        except HTTPException:
            raise
        except Exception:
            continue
    messages = {
        'M-NAV': 'صفحهٔ مودل باز نشد.',
        'M-READ': 'خواندن صفحهٔ مودل کامل نشد.',
        'M-LOGIN': 'مودل هنوز صفحهٔ ورود را نشان می‌دهد.',
        'M-EMPTY': 'میز کار مودل فهرست قابل خواندن نداشت.',
    }
    raise HTTPException(409, f"{messages[stage]} فهرست قبلی حفظ شد. ({stage})")


def _guided_moodle(ctx):
    from time import monotonic, sleep
    page = ctx.new_page()
    page.goto(MOODLE_HOME, wait_until='commit', timeout=35000)
    script = (ROOT / 'portal' / 'enrolled.js').read_text(encoding='utf8')
    deadline = monotonic() + 120
    while ctx.pages and monotonic() < deadline:
        for tab in ctx.pages:
            if not _on(tab.url, MOODLE) or not urlparse(tab.url).path.startswith('/my/'):
                continue
            try:
                if not tab.locator('a[href*="/login/logout.php"], body#page-my-index:not(.notloggedin) [data-block="course_list"]').count():
                    continue
                result = tab.main_frame.evaluate(script)
                if result and result.get('courses') and _on(tab.url, MOODLE):
                    return tab.main_frame, result
            except Exception:
                continue
        sleep(0.7)
    raise HTTPException(409, "پنجره بسته شد یا زمان ورود تمام شد. فهرست قبلی حفظ شد. (M-WINDOW)")


def visit(url,ctx,saved,*,menu_read=False):
    if url not in (FOOD,MOODLE):
        raise HTTPException(400,"سامانه نامعتبر است.")
    page=ctx.new_page()
    if url == MOODLE:
        return _visit_moodle(page, saved, False)
    attempted = False
    if saved and len(ctx.pages)==1 and page.url=='about:blank':
        _goto(page,CAS)
        attempted = sign_in(page,saved)
        if login_screen(page):
            raise HTTPException(409,_problem(page))

    _goto(page,url)
    followed = set()
    for step in range(5):
        try:
            page.wait_for_load_state('domcontentloaded',timeout=8000)
            page.wait_for_timeout(450)
            ready = _ready(page,url)
            if ready:
                break
            if login_screen(page):
                if attempted or not sign_in(page,saved):
                    raise HTTPException(409,_problem(page))
                attempted = True
                continue
            link = _route(page,url)
            if link and link not in followed:
                followed.add(link)
                _goto(page,link)
                continue
            if url not in followed:
                followed.add(url)
                _goto(page,url)
                continue
            page.wait_for_timeout(1400)
        except HTTPException:
            raise
        except Exception:
            if step == 4:
                raise HTTPException(502,_problem(page)) from None
    ready = _ready(page,url)
    if not ready:
        raise HTTPException(409,_problem(page))
    if url == FOOD and not menu_read:
        try:
            ready.wait_for_function("""() => {
              const group=document.querySelector('#PersonGroup');
              const ids=Array.from(group.options||[]).filter(o=>o.value && o.value!=='0' && !o.disabled);
              if((!group.value || group.value==='0') && ids.length===1){
                group.value=ids[0].value;
                group.dispatchEvent(new Event('change',{bubbles:true}));
              }
              return group.value && group.value!=='0' && Array.from(document.querySelectorAll('#Restaurant option')).some(o=>o.value && o.value!=='0');
            }""", timeout=12000)
        except Exception:
            raise HTTPException(422,'گروه یا رستوران آماده نیست. این مرحله را در خود سامانهٔ تغذیه بررسی کن.') from None
    return ready


def read(url,payload=None,*,guided=False,challenge=None):
    guided = guided and url == MOODLE and account.enabled and not account.hosted
    creds=account.read()
    if not creds:
        raise HTTPException(409,"در پروفایل دوباره به حساب دانشگاه متصل شو.")
    with db() as c:
        row=c.execute("SELECT value FROM settings WHERE key='linked_aut'").fetchone()
        if row and not account.matches(row["value"],creds[0]):
            raise HTTPException(409,"حساب دانشگاه تغییر کرده است.")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as driver:
        for channel in ("chrome","msedge",None):
            try:
                browser=driver.chromium.launch(channel=channel,headless=not guided)
                break
            except Exception:
                continue
        else:
            raise HTTPException(503,"مرورگر Chromium روی سرور نصب نیست.")
        try:
            editing=url==FOOD and payload and "tokenEdit" in payload
            ctx=browser.new_context(timezone_id="Asia/Tehran",**({"viewport":{"width":900,"height":850}} if editing or (url==FOOD and payload and "reservations" in payload) else {}))
            page=_guided_moodle(ctx) if guided else visit(url,ctx,creds,menu_read=url == FOOD and (payload is None or "reservations" in payload))
            if url == MOODLE:
                page, payload = page
            account.ensure_claim(creds[0],verified=True)
            with db() as c:
                c.execute("INSERT INTO settings(key,value) VALUES('linked_aut',?) ON CONFLICT(key) DO NOTHING",(account.binding(creds[0]),))
            if payload is not None and url == FOOD and not account.read():
                raise HTTPException(409,"اتصال دانشگاه قطع شده است؛ عملیات ارسال نشد.")
            if editing:
                import food_token_booking
                return food_token_booking.edit(page,payload["tokenEdit"],
                    lambda p,data:extract(p,FOOD,data),challenge,lambda:account.read()==creds)
            if url == FOOD and payload and "reservations" in payload and page.locator('#reservationCaptchaDialog').count():
                import food_token_booking
                return food_token_booking.book(page,payload["reservations"],
                    lambda p,data:extract(p,FOOD,data),challenge,lambda:account.read()==creds)
            return extract(page,url,payload)
        finally:
            browser.close()

def extract(page,url,payload):
    script = 'food.js' if url == FOOD else 'moodle.js'
    try:
        result = page.evaluate((ROOT / 'portal' / script).read_text(encoding='utf8'), payload)
    except Exception as exc:
        if url == FOOD and payload is not None and "MENU_MANUAL_RESERVE" in str(exc):
            raise HTTPException(409,"سامانه دانشگاه فرایند تأیید رزرو را تغییر داده است. فعلاً در خود سامانه رزرو کن.") from None
        if url != FOOD or payload is not None:
            raise
        # Never echo browser exceptions, response bodies or account information.
        details = str(exc)
        errors = [
            (('نشست ورود','پاسخ سامانه 401','وارد food.aut'), 'LOGIN', 'دوباره وارد سامانه تغذیه شو.'),
            (('پاسخ سامانه 403',), 'ACCESS', 'سامانه اجازه دریافت منو نداد. دسترسی صفحه رزرو را بررسی کن.'),
            (('MENU_GROUP',), 'GROUP', 'گروه فعال مشخص نیست. در صفحه رزرو دانشگاه گزینه‌های گروه دانشجویی را بررسی کن.'),
            (('MENU_LIST',), 'LIST', 'برای گروه فعال رستورانی بارگذاری نشد. فهرست را در صفحه رزرو دانشگاه بررسی کن.'),
            (('MENU_ID',), 'ID', 'قالب شناسه رستوران در سامانه دانشگاه قابل خواندن نیست.'),
            (('MENU_DISABLED',), 'DISABLED', 'گزینه‌های رستوران در سامانه دانشگاه غیرفعال‌اند.'),
            (('MENU_LOADING',), 'LOADING', 'بارگذاری گروه و رستوران‌ها کامل نشد. دوباره تلاش کن.'),
            (('MENU_VENDOR',), 'VENDOR', 'هیچ‌کدام از رستوران‌های این گروه در یونی‌دسک تعریف نشده‌اند.'),
            (('TimeoutError','timed out','Failed to fetch','پاسخ سامانه 5','پاسخ سامانه 429'), 'NETWORK', 'دریافت پاسخ از سامانه تغذیه ناموفق بود. کمی بعد دوباره تلاش کن.'),
            (('ساختار منو','تاریخ‌های این هفته','عنوان غذا'), 'FORMAT', 'ساختار منوی دانشگاه خوانده نشد. منو را در صفحه رزرو دانشگاه بررسی کن.'),
            (('غذایی خوانده نشد',), 'EMPTY', 'در پاسخ دو هفته غذایی قابل خواندن نبود. منوی دانشگاه را بررسی کن.'),
        ]
        code, message = next(((code, msg) for keys, code, msg in errors if any(k in details for k in keys)),
                             ('READ', 'خواندن منو ناموفق بود. صفحه رزرو دانشگاه را بررسی کن.'))
        raise HTTPException(422, f'{message} منوی قبلی حفظ شد. (MENU_{code})') from None
    if url == FOOD and payload is None:
        try:
            credit = page.locator('#headerCredit')
            if credit.count():
                digits = ''.join(c for c in credit.first.inner_text(timeout=1200) if c.isdecimal())
                if digits:
                    result['credit_rial'] = int(digits)
        except Exception:
            pass  # Balance is optional. Keep the successful menu.
    return result
