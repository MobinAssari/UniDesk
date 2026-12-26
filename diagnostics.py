"""Only allowlisted technical metadata crosses into the shared database."""
import logging
import re
import secrets
import time
from pathlib import Path
from contextlib import contextmanager
from fastapi import HTTPException
from storage import control

VERSION = (Path(__file__).parent/'static/version.txt').read_text().strip()
KINDS = {'login','menu','courses','book','change','transfer'}
REASONS = {
    'AUTH':'ورود مرکزی دانشگاه کامل نشد',
    'SESSION':'اتصال حساب دانشگاه برقرار نیست یا تغییر کرده است',
    'FORM':'فرم رزرو دانشگاه آماده نشد',
    'BROWSER':'مرورگر دانشگاه اجرا نشد',
    'NETWORK':'پاسخ دانشگاه دریافت نشد',
    'BUSY':'درخواست هم‌زمان یا محدودیت تعداد درخواست‌ها',
    'MENU_GROUP':'گروه فعال مشخص نشد',
    'MENU_LIST':'فهرست رستوران‌ها خالی بود',
    'MENU_ID':'قالب شناسه رستوران ناشناخته است',
    'MENU_DISABLED':'گزینه‌های رستوران غیرفعال‌اند',
    'MENU_LOADING':'بارگذاری گروه و رستوران‌ها به پایان نرسید',
    'MENU_VENDOR':'رستوران‌های گروه شناسایی نشدند',
    'MENU_FORMAT':'ساختار منو قابل خواندن نبود',
    'MENU_EMPTY':'غذایی در پاسخ دو هفته پیدا نشد',
    'MENU_ACCESS':'دانشگاه دسترسی به منو را رد کرد',
    'MENU_LOGIN':'نشست تغذیه معتبر نیست',
    'MENU_NETWORK':'دریافت منو از دانشگاه ناموفق بود',
    'MENU_READ':'خواندن منو کامل نشد',
    'PARTIAL':'بخشی از منوی دو هفته دریافت نشد',
    'PRICE':'غذا یا قیمت با منوی تازه تطبیق نداشت',
    'STAGE':'آماده‌سازی فرم یا تطبیق انتخاب‌ها ناموفق بود',
    'SAVE':'دانشگاه ثبت نهایی را تأیید نکرد',
    'PREPARE':'دانشگاه آماده‌سازی رزرو را نپذیرفت',
    'CAPTCHA':'کد تصویری لازم بود یا تأیید کامل نشد',
    'VERIFY':'ثبت رزرو در بازخوانی تأیید نشد',
    'UNKNOWN':'نتیجه ارسال نامشخص است',
    'TRANSFER_PAGE':'فرم یا رستوران انتقال شناسایی نشد',
    'TRANSFER_LIST':'فهرست یا شناسه رزرو انتقال شناسایی نشد',
    'TRANSFER_RECIPIENT':'اعتبار گیرنده تأیید نشد',
    'INPUT':'اطلاعات یا شرایط درخواست معتبر نیست',
    'SERVICE':'قابلیت غیرفعال یا سرویس در دسترس نیست',
    'ERROR':'خطای دسته‌بندی‌نشده'
}

def classify(message,status=0):
    text=message if isinstance(message,str) else ''
    for key in REASONS:
        if key.startswith('MENU_') and '('+key+')' in text:
            return key
    for part,key in [('ورود دانشگاه کامل','AUTH'),('انتقال از ورود مرکزی','AUTH'),
                     ('فرم رزرو','FORM'),('مرورگر','BROWSER'),('Chromium','BROWSER'),
                     ('کد تأیید','CAPTCHA'),('تأیید رزرو لغو','CAPTCHA'),
                     ('ثبت نهایی را نپذیرفت','SAVE'),('آماده‌سازی رزرو','PREPARE'),('غذا یا قیمت','PRICE'),
                     ('نتیجه رزرو مشخص','UNKNOWN'),('بازخوانی','VERIFY'),
                     ('فرم','STAGE'),('گروه،','STAGE'),('درخواست قبلی','BUSY'),
                     ('اتصال دانشگاه','SESSION'),('حساب دانشگاه','SESSION')]:
        if part in text:return key
    return {400:'INPUT',403:'SERVICE',409:'INPUT',422:'INPUT',429:'BUSY',502:'NETWORK',503:'SERVICE'}.get(status,'ERROR')

def report(kind,reason,start,status=200):
    if kind not in KINDS or reason not in REASONS:return ''
    try:
        ticket=secrets.token_hex(6).upper()
        now=int(time.time())
        ms=max(0,round(1000*(time.monotonic()-start)))
        with control() as c:
            c.execute('DELETE FROM university_incidents WHERE happened<?',(now-7*86400,))
            c.execute('INSERT INTO university_incidents VALUES(?,?,?,?,?,?,?)',
                      (ticket,now,kind,reason,ms,status,VERSION))
        return ticket
    except Exception:
        logging.warning('University diagnostic unavailable')
        return ''

def suffix(ticket):
    return ' · کد پیگیری '+ticket if ticket else ''

@contextmanager
def track(kind):
    start=time.monotonic()
    try:
        yield start
    except HTTPException as error:
        ticket=report(kind,classify(error.detail,error.status_code),start,error.status_code)
        if ticket and isinstance(error.detail,str):
            error.detail+=suffix(ticket)
        raise
    except Exception:
        ticket=report(kind,'ERROR',start,500)
        raise HTTPException(500,'عملیات کامل نشد. پیش از تکرار، وضعیت دانشگاه را بررسی کن.'+suffix(ticket)) from None

def recent(ticket=''):
    ticket=ticket.strip().upper()
    if ticket and not re.fullmatch('[A-F0-9]{12}',ticket):
        raise HTTPException(422,'کد پیگیری ۱۲ نویسه دارد.')
    args=[int(time.time())-7*86400]
    query='SELECT * FROM university_incidents WHERE happened>=?'
    if ticket:
        query+=' AND ticket=?'
        args.append(ticket)
    with control() as c:
        rows=c.execute(query+' ORDER BY happened DESC LIMIT 25',args).fetchall()
    return [dict(row,description=REASONS.get(row['reason'],REASONS['ERROR'])) for row in rows]
