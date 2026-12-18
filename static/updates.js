(()=>{
  const check=document.getElementById('checkUpdate');
  const status=document.getElementById('updateStatus');
  const current=document.getElementById('currentVersion').textContent.trim();
  function parts(value){
    const m=/^(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})(?:-(alpha|beta|rc)(?:\.(\d{1,6}))?)?$/.exec(value);
    if(!m)throw Error('version');
    return [+m[1],+m[2],+m[3],['alpha','beta','rc','stable'].indexOf(m[4]||'stable'),Number(m[5]||0)];
  }
  check.onclick=async()=>{
    if(check.disabled)return;
    const install=document.getElementById('installDesktopUpdate');
    if(install)install.hidden=true;
    check.disabled=true;
    status.textContent='در حال بررسی گیت‌هاب…';
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),9000);
    try{
      const response=await fetch('https://raw.githubusercontent.com/MobinAssari/UniDesk/main/static/version.txt?check='+Date.now(),{
        credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store',redirect:'error',signal:controller.signal
      });
      if(!response.ok)throw Error('unavailable');
      const latest=(await response.text()).trim();
      const a=parts(latest),b=parts(current);
      const diff=a.map((n,i)=>n-b[i]).find(n=>n!==0)||0;
      const ready=diff>0 && install?.onclick && await install.canInstall();
      if(ready){
        install.dataset.version=latest;
        install.hidden=false;
      }
      status.textContent=diff>0?'نسخهٔ جدید \u2066'+latest+'\u2069 آمادهٔ '+(ready?'نصب':'دانلود')+' است.':diff<0?'نسخهٔ در حال اجرا از نسخهٔ گیت‌هاب جدیدتر است.':'آخرین نسخه را داری.';
    }catch{
      status.textContent='بررسی نسخه ممکن نشد. اتصال به گیت‌هاب را بررسی کن یا از لینک دانلود مستقیم استفاده کن.';
    }finally{
      clearTimeout(timeout);
      check.disabled=false;
    }
  };
})();
