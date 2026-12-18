(()=>{
 const id=x=>document.getElementById(x),status=id('pushStatus'),on=id('enablePush'),off=id('disablePush');if(!status)return;
 let server=null;
 const capable=()=>window.isSecureContext&&'serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window;
 async function refresh(){try{server=await api('/api/mobile-push');on.disabled=!server.available||!capable()||server.enabled;off.disabled=!server.enabled;status.textContent=server.enabled?'Push برای این نشست فعال است؛ پس از خروج یا انقضا دوباره فعالش کن.':!server.available?'ارسال Push هنوز توسط مدیر سرور تنظیم نشده است.':!capable()?'این مرورگر Push را پشتیبانی نمی‌کند؛ در آیفون ابتدا برنامه را به صفحه اصلی اضافه کن.':'آماده فعال‌سازی اختیاری است.'}catch(e){status.textContent=e.message}}
 function key(s){return Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0))}
 on.onclick=async()=>{if(!server?.available||!capable())return;on.disabled=true;try{if(await Notification.requestPermission()!=='granted')throw Error('مجوز اعلان داده نشد.');const reg=await navigator.serviceWorker.getRegistration();if(!reg?.active)throw Error('برنامه را دوباره باز کن تا سرویس‌ورکر آماده شود.');let sub=await reg.pushManager.getSubscription();if(sub){await sub.unsubscribe();}sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key(server.public_key)});try{await api('/api/mobile-push',{method:'PUT',body:JSON.stringify(sub.toJSON())})}catch(e){await sub.unsubscribe();throw e}await refresh()}catch(e){status.textContent=e.message;on.disabled=false}};
 off.onclick=async()=>{off.disabled=true;try{await api('/api/mobile-push',{method:'DELETE'});const reg=await navigator.serviceWorker?.getRegistration();const sub=await reg?.pushManager?.getSubscription();if(sub)await sub.unsubscribe();await refresh()}catch(e){status.textContent=e.message;off.disabled=false}};
 document.addEventListener('ud-page',e=>{if(e.detail==='notifications')refresh()});
})();
