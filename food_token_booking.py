"""Use the official AUT form, with optional human entry of the university CAPTCHA."""
import base64
import time
from collections import defaultdict

HOST = 'https://food.aut.ac.ir/Reserves/'
UNKNOWN = 'نتیجه رزرو مشخص نیست. منو را دوباره بگیر و وضعیت را بررسی کن.'
CAPTCHA = 'دانشگاه کد تأیید خواست. رزرو بدون ورود کد انجام نشد.'


def outcome(row, message, success=False):
    return {k: row[k] for k in ('item_ref', 'service_date', 'meal_type', 'food_name')} | {
        'success': success, 'message': message}


def _submit(frame, challenge, active, count, venue):
    """One click on the university form; never retry a write on a lost response."""
    page = getattr(frame, 'page', frame)
    seen = []

    def observe(response):
        if response.url in (HOST+'PrepareReservation', HOST+'SaveReservations') and response.request.method == 'POST':
            seen.append(response)

    page.on('response', observe)
    try:
        if not active():
            return False, 'اتصال دانشگاه قطع شده است.'
        frame.locator('#btnReg2').click(timeout=5000)
        end = time.monotonic()+35
        code_sent = False
        while time.monotonic() < end:
            save = next((r for r in seen if r.url.endswith('/SaveReservations')), None)
            if save:
                # The response alone does not establish a booking. Caller re-reads.
                try:
                    save.finished()
                    if not save.ok or save.json().get("success") is False:
                        return True, "دانشگاه ثبت نهایی را نپذیرفت. وضعیت رزرو را بررسی کن."
                except Exception:
                    pass
                return True, UNKNOWN
            prepare = next((r for r in seen if r.url.endswith('/PrepareReservation')), None)
            if prepare and not prepare.ok:
                return False, 'دانشگاه درخواست آماده‌سازی رزرو را نپذیرفت.'
            dialog = frame.locator('#reservationCaptchaDialog')
            if not code_sent and dialog.count() and dialog.is_visible():
                if challenge is None:
                    return False, CAPTCHA
                image = frame.locator('#reservationCaptchaContent')
                field = frame.locator('#ReservationCaptchaCode')
                field.wait_for(state='visible',timeout=8000)
                # Screenshot only the challenge area, never the account or hidden values.
                image.locator('img').first.wait_for(state='visible',timeout=8000)
                shot = image.screenshot(type='png', timeout=8000)
                if len(shot)>750_000:
                    return False, 'نمایش کد تأیید دانشگاه ممکن نشد.'
                answer = challenge(base64.b64encode(shot).decode('ascii'), count, venue)
                if not answer or not active():
                    return False, 'تأیید رزرو لغو شد یا مهلت ورود کد به پایان رسید.'
                field.fill(answer,timeout=3000)
                code_sent=True
                frame.locator('#confirmReservationCaptcha').click(timeout=5000)
                end=time.monotonic()+35
            page.wait_for_timeout(150)
        return True, UNKNOWN
    except Exception:
        # A click can have succeeded even if its response was lost.
        return True, UNKNOWN
    finally:
        page.remove_listener('response', observe)


def book(frame, rows, extract, challenge, active):
    batches = defaultdict(list)
    for row in rows:
        batches[(row['restaurant_key'], row['week_endpoint'])].append(row)
    results = []
    halted = False
    for batch in batches.values():
        if halted or not active():
            results.extend(outcome(x,'درخواست بعدی ارسال نشد. ابتدا نتیجه رزرو قبلی را بررسی کن.') for x in batch)
            continue
        try:
            staged = extract(frame, {'tokenStage': {'rows': batch}})
            ready = set(staged['ready'])
            done = staged['results']
            if ready | {x['item_ref'] for x in done} != {x['item_ref'] for x in batch} or ready & {x['item_ref'] for x in done}:
                raise ValueError('incomplete stage')
        except Exception:
            results.extend(outcome(x,'بررسی فرم تازه دانشگاه ناموفق بود؛ رزروی ارسال نشد.') for x in batch)
            continue
        results.extend(done)
        pending = [x for x in batch if x['item_ref'] in ready]
        if not pending:
            continue
        attempted,message = _submit(frame,challenge,active,len(pending),batch[0]['restaurant_name'])
        if not attempted:
            results.extend(outcome(x,message) for x in pending)
            halted=True
            continue
        try:
            verified=extract(frame,{'tokenStage':{'rows':pending,'verify':True}})['results']
            if sorted(x['item_ref'] for x in verified)!=sorted(x['item_ref'] for x in pending):
                raise ValueError('incomplete check')
            if message!=UNKNOWN:
                for item in verified:
                    if not item["success"]:
                        item["message"]=message
            results.extend(verified)
            halted=any(not x['success'] for x in verified)
        except Exception:
            results.extend(outcome(x,UNKNOWN) for x in pending)
            halted=True
    return {'results':results}


def edit(frame, edit_request, extract, challenge, active):
    """Confirm each write independently. Never repeat a cancellation."""
    old, new = edit_request['old'], edit_request['new']
    cross = new is not None and new['restaurant_key'] != old['restaurant_key']
    def result(status, message):
        return {'status':status, 'message':message}

    def stage(rows, remove=None, verify=False):
        data = extract(frame, {'tokenStage':dict(rows=rows,removeRef=remove,verify=verify)})
        if verify:
            return (sorted(x['item_ref'] for x in data['results'])==sorted(x['item_ref'] for x in rows)
                    and all(x['success'] is True for x in data['results']))
        return data['ready']==[x['item_ref'] for x in rows] and not data['results']

    rows = [old] if not new or cross else [old,new]
    try:
        if cross and (edit_request.get('consent') is not True or not stage([new])):
            return result('blocked','رستوران مقصد آماده نیست یا اجازه لغو داده نشده است. درخواستی ارسال نشد.')
        if not stage(rows,old['item_ref']) or not active():
            return result('blocked','امکان تغییر یا لغو تأیید نشد. قیمت و وضعیت غذا را در منوی تازه بررسی کن.')
    except Exception:
        return result('blocked','بررسی فرم دانشگاه ناموفق بود. درخواستی برای تغییر ارسال نشد.')
    label = ('تغییر غذا' if new and not cross else 'لغو رزرو')+' · '+old['restaurant_name']
    attempted,message = _submit(frame,challenge,active,1,label)
    if not attempted:
        return result('blocked',message)
    try:
        if not stage(rows,old['item_ref'],True):
            return result('unknown',UNKNOWN)
    except Exception:
        return result('unknown',UNKNOWN)
    if not new:
        return result('cancelled','لغو رزرو در دانشگاه تأیید شد.')
    if cross:
        prefix='رزرو قبلی لغو شد. '
        try:
            if not active() or not stage([new]):
                return result('partial',prefix+'ثبت جدید ارسال نشد. منو را دوباره بگیر.')
            attempted,message=_submit(frame,challenge,active,1,'ثبت غذای جایگزین · '+new['restaurant_name'])
            if not attempted:
                return result('partial',prefix+message)
            if not stage([new],verify=True):
                return result('unknown',prefix+'ثبت جدید تأیید نشد. منو را دوباره بگیر.')
        except Exception:
            return result('unknown',prefix+UNKNOWN)
    return result('confirmed','غذای جایگزین در دانشگاه تأیید شد.')
