> 3.10.0-beta · [تاریخچهٔ تغییرات](CHANGELOG.md) · در تنظیمات، بخش به‌روزرسانی را باز کن تا تغییرات نسخهٔ فعلی و نسخه‌های قبلی را ببینی.

> 3.9.0-beta — Chat change signals now share a fixed 120 ms refresh window.

> Version 3.8.0-beta: authenticated WebSocket chat signals, HTTP fallback, reconnect and bounded connections. See `CHAT_FA.md`.

> Version 3.6.1-beta: official transfer handoff and local read-only portal schema diagnostic; no automated official transfer yet. See `TRANSFER_REAL_FA.md`.

> Version 3.6.0-beta: mobile refinement, encrypted optional offline snapshot and session-bound optional Web Push. See `MOBILE_FA.md`.

> Version 3.5.0-beta: peer meal coordination, exact FIFO matching and private messages; no official transfer or payment. See `FOOD_EXCHANGE_FA.md`.

> Version 3.4.0-beta: food discovery and private booking-cost insights. See `FOOD_INSIGHTS_FA.md`.

> نسخه 3.3.0-beta: راهنمای قابلیت‌های جدید و تنظیم بات در `NOTIFICATIONS_FA.md`.

# UniDesk

میز کار دانشجویی فارسی برای مدیریت برنامهٔ هفتگی، درس‌ها، تمرین‌ها، یادداشت‌ها و رزرو غذا در دانشگاه امیرکبیر.

[دانلود آخرین کد](https://github.com/MobinAssari/UniDesk/archive/refs/heads/main.zip) · [راهنمای نصب، ارتقا و راه‌اندازی سرور](README_FA.md)

## گفتگوی کلاس‌ها در نسخهٔ ۳.۰ بتا

گفتگوی دائمی، نام و تصویر مستعار انتخابی، عکس تخته، نظرسنجی و وضعیت زندهٔ کلاس برای اعضای هر گروه در دسترس است. برای استفادهٔ مشترک یک سرور و فهرست معتبر کلاس یا دعوت نماینده لازم است. در ۳.۲ اتصال سروری به‌صورت پیش‌فرض غیرفعال است و برای پایلوت با رضایت کاربر و تنظیمات امنیتی قابل فعال‌سازی است؛ رمز دانشگاه روی دیسک ذخیره نمی‌شود. [راه‌اندازی کلاس‌ها](README_FA.md)

## نسخهٔ ۳.۲ بتا

نظرات مشترک، زمان‌بند رزرو مستقل از تب مرورگر، حالت SQLite محلی و PostgreSQL سروری، تنظیمات ثبت‌نام دعوتی یا عمومی با تأیید ایمیل. [راهنمای نسخه ۳.۲](ONLINE_FA.md).

## شروع روی کامپیوتر شخصی

۱. پایتون ۳.۱۱ یا بالاتر را نصب کن و فایل ZIP را از حالت فشرده خارج کن.

۲. در ویندوز `run_windows.bat` و در لینوکس یا مک `bash run_mac_linux.sh` را اجرا کن.

۳. در [یونی‌دسک محلی](http://127.0.0.1:8766) حساب بساز. برای اتصال اختیاری دانشگاه، راهنمای نصب مرورگر در [مستندات](README_FA.md) را ببین.

## به‌روزرسانی

در «اتصال‌ها و تنظیمات» می‌توانی شمارهٔ نسخه را بررسی و فایل کامل شاخهٔ main را دانلود کنی. پیش از جایگزین کردن فایل‌ها از داده‌ها پشتیبان بگیر. نصب روی سرور به عهدهٔ مدیر است.

ارتقا از ۲.۵ به ۳.۰ به خاطر تغییر پیش‌نیازها دستی است. برای نسخه‌های سازگار، در تب بازشده با اجرای محلی، پس از بررسی نسخهٔ جدید می‌توانی «نصب و اجرای دوباره» را انتخاب کنی. فایل‌های محلی و محدودیت‌های پشتیبان‌گیری در [راهنما](README_FA.md) توضیح داده شده‌اند.

برای توسعه، تغییرات آزمایشی را در شاخه‌ای جدا نگه دار و هنگام انتشار شمارهٔ نسخهٔ `static/version.txt` را تغییر بده و سپس `python updater.py --manifest` را اجرا کن و فایل `update-files.json` را همراه نسخه ثبت کن. قالب‌های قابل پشتیبانی شامل `2.4.0-beta`، `2.4.0-rc.1` و `2.4.0` هستند.

این پروژه آزمایشی و مستقل از دانشگاه است. فایل‌های شخصی، اطلاعات ورود و پایگاه داده را در گیت‌هاب قرار نده. پیش از راه‌اندازی عمومی، محدودیت‌های نسخه و تنظیمات سرور را در راهنما بخوان.
