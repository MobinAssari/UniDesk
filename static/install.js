(()=>{
  if('serviceWorker' in navigator&&window.isSecureContext)navigator.serviceWorker.register('/sw.js',{updateViaCache:'none'}).catch(()=>{});
  const btn=document.getElementById('install'),hint=document.getElementById('installHint');
  if(!btn)return;
  let promptEvent;
  if(!window.isSecureContext){hint.textContent='نصب و حالت آفلاین نیازمند HTTPS یا localhost هستند.';btn.disabled=true;return;}
  hint.textContent='برای نصب در مرورگرهای پشتیبانی‌شده از دکمه یا منوی مرورگر استفاده کن.';
  const installed=()=>{btn.hidden=true;hint.textContent='یونی‌دسک روی این دستگاه نصب شده است.'};
  if(matchMedia('(display-mode: standalone)').matches||navigator.standalone)installed();
  window.addEventListener('appinstalled',installed);
  window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();promptEvent=e;btn.hidden=false});
  btn.onclick=async()=>{
    if(promptEvent){const event=promptEvent;promptEvent=null;try{await event.prompt();const result=await event.userChoice;if(result?.outcome==='accepted')hint.textContent='درخواست نصب پذیرفته شد.';else hint.textContent='نصب انجام نشد؛ هر زمان می‌توانی دوباره امتحان کنی.'}catch{hint.textContent='از منوی مرورگر برای نصب استفاده کن.'}return}
    hint.textContent='در آیفون از منوی اشتراک‌گذاری Safari گزینهٔ Add to Home Screen و در اندروید از منوی Chrome گزینهٔ Install app یا افزودن به صفحهٔ اصلی را انتخاب کن. اگر این گزینه‌ها را نمی‌بینی، نصب در مرورگر فعلی در دسترس نیست یا برنامه قبلاً نصب شده است.';
  };
})();

function rememberClassInvite(){
 const link=location.hash.match(/^#join=([A-Za-z0-9_-]{32})$/);
 if(link){sessionStorage.setItem('udInvite',link[1]);history.replaceState(null,'','/')}
}
rememberClassInvite();
