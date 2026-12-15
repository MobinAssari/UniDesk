(()=>{
  if(location.origin!=='http://127.0.0.1:8766')return;
  const match=location.hash.match(/^#desktop=([a-zA-Z0-9_-]{43})$/);
  if(match){
    history.replaceState(null,'','/');
    try{sessionStorage.setItem('udDesktop',match[1])}catch{}
  }
  const install=document.getElementById('installDesktopUpdate');
  if(!install)return;
  const token=sessionStorage.getItem('udDesktop');
  if(!token)return;
  const status=document.getElementById('updateStatus');
  const check=document.getElementById('checkUpdate');
  const result=sessionStorage.getItem('udUpdateResult');
  if(result){
    sessionStorage.removeItem('udUpdateResult');
    setTimeout(()=>toast(result),800);
  }
  install.onclick=async()=>{
    const version=install.dataset.version;
    if(!version||!confirm('نسخهٔ '+version+' از مخزن عمومی یونی‌دسک نصب شود؟ ابتدا کارهایت را ذخیره کن و مطمئن شو رزروی در حال ثبت نیست. برنامه پس از پشتیبان‌گیری دوباره اجرا می‌شود و اتصال موقت دانشگاه قطع خواهد شد.'))return;
    install.disabled=check.disabled=true;
    const dialog=document.getElementById('updateWait'),label=document.getElementById('updateProgress');
    dialog.oncancel=e=>e.preventDefault();
    label.textContent='در حال دریافت و بررسی فایل‌های نسخهٔ جدید…';
    dialog.showModal();
    try{
      await api('/api/desktop/install?version='+encodeURIComponent(version),{method:'POST',headers:{'X-UD-Desktop':token}});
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
