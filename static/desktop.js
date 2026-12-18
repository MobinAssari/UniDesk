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
  install.onclick=async()=>{
    const version=install.dataset.version;
    if(!version||(!native&&!confirm('نسخهٔ '+version+' از مخزن عمومی یونی‌دسک نصب شود؟ ابتدا کارهایت را ذخیره کن و مطمئن شو رزروی در حال ثبت نیست. برنامه پس از پشتیبان‌گیری دوباره اجرا می‌شود و اتصال موقت دانشگاه قطع خواهد شد.')))return;
    install.disabled=check.disabled=true;
    const dialog=document.getElementById('updateWait'),label=document.getElementById('updateProgress');
    dialog.oncancel=e=>e.preventDefault();
    label.textContent=native?'تأیید در ویندوز و دریافت نسخهٔ جدید…':'در حال دریافت و بررسی فایل‌های نسخهٔ جدید…';
    dialog.showModal();
    try{
      await api('/api/desktop/install?version='+encodeURIComponent(version),{method:'POST',headers:native?{'X-UD-Confirm':'windows'}:{'X-UD-Desktop':token}});
      label.textContent='در حال پشتیبان‌گیری، نصب و راه‌اندازی دوباره…';
      for(let i=0;i<120;i++){
        await new Promise(resolve=>setTimeout(resolve,1000));
        try{
          const r=await fetch('/api/health',{cache:'no-store',headers:{'X-UD-Page':document.querySelector('meta[name=ud-page]').content},signal:AbortSignal.timeout(2500)});
          if(r.status===401){location.replace('/');return}
          if(!r.ok)continue;
          const state=await r.json();
          if(state.version!==version&&i<4)continue;
          sessionStorage.setItem('udUpdateResult',state.version===version?'نسخهٔ '+version+' نصب شد.':'نصب انجام نشد. نسخهٔ قبلی در حال اجراست.');
          location.reload();
          return;
        }catch{}
      }
      status.textContent='راه‌اندازی تأیید نشد. پنجرهٔ اجرای برنامه را بررسی کن.';
    }catch(e){status.textContent=e.message}
    finally{dialog.close();install.disabled=check.disabled=false}
  };
})();
