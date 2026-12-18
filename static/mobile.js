(()=>{
 const id=x=>document.getElementById(x),status=id('networkStatus'),bar=id('mobileNav');
 if(!bar)return;
 let failed=false;
 function network(){const offline=navigator.onLine===false;status.hidden=!offline&&!failed;status.textContent=offline?'آفلاین هستی؛ اطلاعات ممکن است قدیمی باشد. هیچ تغییر یا رزروی ارسال نمی‌شود.':'ارتباط با سرور ناموفق بود؛ نتیجه عملیات را بررسی کن و دوباره ارسال نکن.';document.body.classList.toggle('ud-offline',offline)}
 window.addEventListener('offline',network);window.addEventListener('online',()=>{failed=false;network()});document.addEventListener('ud-network-failure',()=>{failed=true;network()});document.addEventListener('ud-network-ok',()=>{failed=false;network()});network();
 const more=id('moreNav'),sidebar=document.querySelector('.sidebar');
 function closeMore(){if(document.body.classList.contains('moreOpen'))more.click()}
 document.addEventListener('ud-page',()=>{closeMore();if(matchMedia('(max-width:760px)').matches)window.scrollTo({top:0,behavior:'instant'})});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&document.body.classList.contains('moreOpen')){closeMore();more.focus()}});
 // A fixed mobile shortcut leads to the existing review dialog, never to a write action.
 const review=id('review'),shortcut=id('mobileReview');
 function updateReview(){shortcut.disabled=review.disabled;shortcut.hidden=!id('page-food').classList.contains('active')||review.disabled;shortcut.textContent='مرور و ثبت · '+id('totals').textContent;}
 new MutationObserver(updateReview).observe(review,{attributes:true,childList:true,subtree:true});new MutationObserver(updateReview).observe(id('totals'),{childList:true,subtree:true});new MutationObserver(updateReview).observe(id('page-food'),{attributes:true,attributeFilter:['class']});
 shortcut.onclick=()=>review.click();updateReview();
 const offlineStatus=id('offlineSettingsStatus'),form=id('offlineSaveForm');
 function offlineState(){const r=UDOffline.record();offlineStatus.textContent=r?'خلاصه موجود است · '+new Date(r.created).toLocaleString('fa-IR',{timeZone:'Asia/Tehran'}):'خلاصه‌ای روی این دستگاه ذخیره نشده است.';id('openOffline').hidden=!r;id('removeOffline').disabled=!r}
 async function snapshot(){
   const [schedule,tasks,food]=await Promise.all([api('/api/schedule'),api('/api/tasks'),api('/api/food/menu')]);
   if(!Array.isArray(schedule)||!Array.isArray(tasks)||!Array.isArray(food.selections))throw Error('اطلاعات کامل دریافت نشد.');
   const today=dateKey(tehranCalendarDate()),end=new Date(tehranCalendarDate());end.setDate(end.getDate()+6);const last=dateKey(end);
   const text=s=>String(s||'').slice(0,160);
   return {schedule:schedule.slice(0,50).map(x=>[weekDays[x.day_of_week]||'',text(x.title||x.course_name),text(x.start_time)+'–'+text(x.end_time),text(x.location)].filter(Boolean).join(' · ')),tasks:tasks.filter(x=>x.status!=='done').sort((a,b)=>String(a.due_at||'9999').localeCompare(String(b.due_at||'9999'))).slice(0,15).map(x=>text(x.title)+' · '+text(x.course_name)+' · '+dateLabel(x.due_at)),meals:food.selections.filter(x=>x.service_date>=today&&x.service_date<=last).slice(0,14).map(x=>[foodShortDate(x.service_date),foodMealNames[x.meal_type],text(x.food_name),text(foodSourceName(x)),x.registration_message==='checking_change'?'نیاز به بررسی':x.is_official_reserved?'رزرو ثبت‌شده در زمان ذخیره':'پیش‌نویس'].join(' · '))};
 }
 form.addEventListener('submit',async e=>{e.preventDefault();const pw=id('offlinePin').value,confirm=id('offlinePinConfirm').value;id('offlinePin').value=id('offlinePinConfirm').value='';if(pw!==confirm||pw.length<10){offlineStatus.textContent='رمزها باید یکسان و حداقل ۱۰ نویسه باشند.';return;}const btn=form.querySelector('button');btn.disabled=true;try{if(!window.isSecureContext||!crypto.subtle||!navigator.serviceWorker)throw Error('برای این قابلیت به HTTPS یا localhost نیاز است.');const reg=await navigator.serviceWorker.getRegistration();if(!reg?.active)throw Error('آماده‌سازی آفلاین کامل نشده؛ صفحه را دوباره باز کن.');const data=await snapshot();await UDOffline.save(data,pw);offlineState()}catch(e){offlineStatus.textContent=e.message}finally{btn.disabled=false}});
 id('removeOffline').onclick=()=>{UDOffline.clear();offlineState()};window.addEventListener('storage',e=>{if(e.key===UDOffline.KEY||e.key===null)offlineState()});offlineState();
 // Private pages restored from browser history must revalidate the session.
 window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
})();
