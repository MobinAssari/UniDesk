(()=>{
  const local=location.origin==='http://127.0.0.1:8766';
  const match=local && location.hash.match(/^#desktop=([a-zA-Z0-9_-]{43})$/);
  let token,blocked=false;
  if(match)history.replaceState(null,'','/');
  if(local){
    try{
      if(match)sessionStorage.setItem('udDesktop',match[1]);
      token=sessionStorage.getItem('udDesktop');
    }catch{blocked=true}
  }
  const install=document.getElementById('installDesktopUpdate');
  if(!install)return;
  const reason=document.getElementById('installReason');
  const mode=install.dataset.mode;
  const launch='برنامه را ببند، در ویندوز run_windows.bat و در مک یا لینوکس run_mac_linux.sh را اجرا کن و در تبی که باز می‌شود نسخه را بررسی کن.';
  const explain=text=>{reason.textContent=text;reason.hidden=!text};
  if(mode==='hosted')return explain('این نسخه روی سرور اجرا می‌شود. مدیر سرور به‌روزرسانی را انجام می‌دهد.');
  if(mode==='custom')return explain('مسیر ذخیرهٔ داده‌ها سفارشی است و پشتیبان‌گیری خودکار فعال نیست. از داده‌ها پشتیبان بگیر و نصب دستی را انجام بده.');
  if(mode!=='launcher')return explain('برنامه بدون ابزار راه‌اندازی اجرا شده و نصب خودکار فعال نیست. '+launch);
  if(!local)return explain('نصب خودکار فقط در آدرس محلی تب اصلی فعال است. '+launch);
  if(blocked)return explain('مرورگر اجازهٔ ذخیرهٔ مجوز نصب را نمی‌دهد. ذخیره‌سازی سایت را فعال کن و برنامه را دوباره اجرا کن.');
  let native=false;
  if(!token)explain('این تب مجوز نصب ندارد. به تب اصلی برنامه برگرد. اگر بسته شده، '+launch);
  else explain('');
  install.canInstall=async()=>{
    try{
      const data=await api('/api/desktop/check',{method:'POST',headers:{'X-UD-Desktop':token||''},signal:AbortSignal.timeout(4500)});
      native=!data.ready && data.native===true;
      if(native){
        explain('برای نصب، درخواست را در پنجرهٔ ویندوز تأیید کن.');
        return true;
      }
      explain(data.ready?'':'مجوز نصب این تب دیگر معتبر نیست. '+launch);
      return data.ready===true;
    }catch{
      explain('ارتباط با ابزار نصب برقرار نشد. صفحه را تازه کن یا از راهنمای نصب دستی استفاده کن.');
      return false;
    }
  };
  const status=document.getElementById('updateStatus');
  const check=document.getElementById('checkUpdate');
  const result=sessionStorage.getItem('udUpdateResult');
  if(result){
    sessionStorage.removeItem('udUpdateResult');
    setTimeout(()=>toast(result),800);
  }
  const panel=document.getElementById('installConfirm');
  const accept=document.getElementById('installAccept');
  const cancel=document.getElementById('installCancel');
  let phase='idle',version='';
  function report(message){
    status.textContent=message;
    status.scrollIntoView?.({block:'nearest'});
  }
  function reset(){
    phase='idle';
    check.disabled=install.disabled=false;
    if(panel)panel.hidden=true;
  }
  install.onclick=()=>{
    if(phase!=='idle')return;
    version=install.dataset.version;
    if(!version||!panel||!accept||!cancel){
      report('اطلاعات نصب کامل نیست. صفحه را تازه کن و دوباره نسخه را بررسی کن.');
      return;
    }
    phase='confirm';
    install.disabled=check.disabled=true;
    document.getElementById('installQuestion').textContent='نسخهٔ '+version+' از گیت‌هاب نصب شود؟';
    panel.hidden=false;
    accept.textContent=native?'ادامه و تأیید در ویندوز':'تأیید و نصب';
    cancel.focus();
    panel.scrollIntoView({block:'nearest'});
  };
  if(!accept||!cancel)return;
  cancel.onclick=()=>{
    if(phase!=='confirm')return;
    reset();report('نصب لغو شد.');install.focus();
  };
  accept.onclick=async()=>{
    if(phase!=='confirm')return;
    phase='install';
    panel.hidden=true;
    report(native?'پنجرهٔ تأیید ویندوز را بررسی کن. اگر پیدایش نمی‌کنی Alt + Tab را بزن. پس از تأیید، دانلود شروع می‌شود.':'در حال دریافت و بررسی فایل‌های نسخهٔ جدید…');
    const controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),120000);
    try{
      const answer=await api('/api/desktop/install?version='+encodeURIComponent(version),{method:'POST',signal:controller.signal,headers:native?{'X-UD-Confirm':'windows'}:{'X-UD-Desktop':token}});
      clearTimeout(timer);
      if(!answer?.ok)throw Error('ابزار نصب شروع به کار را تأیید نکرد. برنامه را از فایل راه‌اندازی اجرا کن.');
      report('در حال پشتیبان‌گیری و راه‌اندازی دوباره… پنجرهٔ برنامه را نبند.');
      for(let i=0;i<120;i++){
        await new Promise(resolve=>setTimeout(resolve,1000));
        try{
          const r=await fetch('/api/health',{cache:'no-store',headers:{'X-UD-Page':document.querySelector('meta[name=ud-page]').content},signal:AbortSignal.timeout(2500)});
          if(r.status===401){location.replace('/');return}
          if(!r.ok)continue;
          const state=await r.json();
          if(state.version!==version&&i<14)continue;
          sessionStorage.setItem('udUpdateResult',state.version===version?'نسخهٔ '+version+' نصب شد.':'نصب انجام نشد. نسخهٔ قبلی در حال اجراست.');
          location.reload();
          return;
        }catch{}
      }
      report('راه‌اندازی تأیید نشد. پنجرهٔ اجرای برنامه را بررسی کن و صفحه را تازه کن.');
      install.hidden=true;
    }catch(e){
      if(controller.signal.aborted){
        install.hidden=true;
        report('پاسخ نصب دریافت نشد. پیش از تلاش دوباره، پنجرهٔ ویندوز و نسخهٔ در حال اجرا را بررسی کن.');
      }else report(e.message||'نصب شروع نشد. دوباره نسخه را بررسی کن.');
    }finally{clearTimeout(timer);reset()}
  };
})();
