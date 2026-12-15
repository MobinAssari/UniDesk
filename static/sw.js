// No authentication, account data or API responses in Cache Storage.
self.addEventListener('fetch',event=>{
  if(event.request.mode!=='navigate'||event.request.method!=='GET'||new URL(event.request.url).pathname!=='/')return;
  event.respondWith(fetch(event.request).catch(()=>new Response(
    '<!doctype html><html dir="rtl" lang="fa"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>UniDesk</title><body style="font:16px/2 Tahoma;background:#101b2c;color:white;text-align:center;padding:16vh 20px"><h1>UniDesk</h1><p>ارتباط با سرور برقرار نشد.</p><p>برای مشاهدهٔ اطلاعات و بررسی وضعیت رزرو دوباره متصل شو.</p><a style="color:#7eeacf" href="/">تلاش دوباره</a></body></html>',
    {headers:{'Content-Type':'text/html;charset=utf-8','Cache-Control':'no-store'}})));
});
