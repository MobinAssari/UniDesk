const $ = (id) => document.getElementById(id);
const state = {courses:[],tasks:[],materials:[],resources:[],notes:[],schedule:[],events:[],reminders:[],foodItems:[],foodSelections:[],foodSyncs:[],foodWeeks:[],foodWeekOffset:0,foodLoadError:'',foodVisibleVenues:['polyfood','toranj','naser','clean_food'],foodPrefsError:'',profileName:'',reminderOffsets:[7,3,1,0],selectedFiles:[],editingNote:null,calendarAnchor:new Date(),calendarSelectedKey:null,scheduleMode:'day'};
const pages = {chat:'گفتگوی کلاس‌ها',admin:"مدیریت سامانه",home:'خانه',tasks:'تمرین‌ها و ددلاین‌ها',calendar:'تقویم شمسی',food:'غذا و رزرو',schedule:'برنامه هفته',notifications:'اعلان‌ها',courses:'درس‌های من',files:'فایل‌ها و منابع',notes:'یادداشت و خلاصه‌ها',profile:'پروفایل من',settings:'اتصال‌ها و تنظیمات'};
const fa = n => new Intl.NumberFormat('fa-IR').format(Number(n||0));
const esc = s => String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(url, options={}) { if(typeof navigator!=='undefined'&&navigator.onLine===false)throw Error('آفلاین هستی؛ هیچ درخواستی ارسال نشد.');let r;try{r=await fetch(url,{...options,cache:'no-store',headers:{'X-UD-Page':document.querySelector('meta[name=ud-page]').content,...(options.body instanceof FormData?{}:{'Content-Type':'application/json'}),...(options.headers||{})}})}catch(error){document.dispatchEvent(new CustomEvent('ud-network-failure'));throw Error('ارتباط قطع شد؛ اگر عملیاتی در حال ثبت بود، نتیجه را پس از اتصال بررسی کن.')}if(r.ok)document.dispatchEvent(new CustomEvent('ud-network-ok')); if(r.status===401 || r.headers.get('x-session-ended')){window.UDOffline?.clear();location.replace('/');throw Error('نشست پایان یافت')}const raw=await r.text(); let data={}; try{data=raw?JSON.parse(raw):{}}catch{} if(!r.ok) throw new Error(data.detail||raw.slice(0,240)||`خطای سرور ${r.status}`); return data; }
function toast(text){const t=$('toast');t.textContent=text;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2800)}
function showPage(name){
  if(window.UDNavigation)return window.UDNavigation.go(name);
  renderPage(name);
}
function renderPage(name){document.dispatchEvent(new CustomEvent('ud-page',{detail:name}));if(name!=='profile')$('autSecret').value='';document.querySelectorAll('.page').forEach(p=>p.classList.toggle('active',p.id==='page-'+name));$('pageTitle').textContent=pages[name];$('quickAdd').hidden=!['schedule','calendar'].includes(name);if(name==='home')renderHome();if(name==='tasks')renderTasks();if(name==='calendar')renderCalendar();if(name==='food')renderFood();if(name==='schedule')renderSchedule();if(name==='notifications')renderNotifications();if(name==='courses')renderCourses();if(name==='files')renderMaterials();if(name==='notes')renderNotes();if(name==='profile')renderProfile();}
document.querySelectorAll('.nav[data-page]').forEach(b=>b.addEventListener('click',()=>showPage(b.dataset.page)));
document.querySelectorAll('[data-go]').forEach(b=>b.addEventListener('click',()=>showPage(b.dataset.go)));
function courseOptions(selectId,includeAll=false){const s=$(selectId);if(!s)return;const first=includeAll?'<option value="all">همه درس‌ها</option>':'<option value="">بدون درس مشخص</option>';const old=s.value;s.innerHTML=first+state.courses.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('');if([...s.options].some(o=>o.value===old))s.value=old;}
const jalaliDateFormatter = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {year:'numeric',month:'long',day:'numeric'});
const jalaliDateTimeFormatter = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
function dateLabel(v){if(!v)return 'بدون مهلت';const d=new Date(v);if(Number.isNaN(d.getTime()))return v;return jalaliDateTimeFormatter.format(d)}
function dateOnlyLabel(v){if(!v)return 'بدون تاریخ';const d=new Date(v);if(Number.isNaN(d.getTime()))return v;return jalaliDateFormatter.format(d)}
function isOverdue(v){return v&&new Date(v)<new Date()}
function remainingLabel(v,status='todo'){
  if(status==='done')return 'انجام‌شده';
  if(!v)return 'بدون ددلاین';
  const diff=new Date(v).getTime()-Date.now();
  if(!Number.isFinite(diff))return 'زمان نامشخص';
  const abs=Math.abs(diff), days=Math.floor(abs/86400000), hours=Math.floor((abs%86400000)/3600000), mins=Math.floor((abs%3600000)/60000);
  const parts=[]; if(days)parts.push(`${fa(days)} روز`); if(hours)parts.push(`${fa(hours)} ساعت`); if(!days&&!hours)parts.push(`${fa(Math.max(mins,1))} دقیقه`);
  return diff<0?`مهلت گذشته · ${parts.join(' و ')}`:`مانده · ${parts.join(' و ')}`;
}
function dateKey(date){const y=date.getFullYear(),m=String(date.getMonth()+1).padStart(2,'0'),d=String(date.getDate()).padStart(2,'0');return `${y}-${m}-${d}`}
function taskDateKey(task){if(!task.due_at)return null;const d=new Date(task.due_at);return Number.isNaN(d.getTime())?null:dateKey(d)}
const weekDays=['شنبه','یکشنبه','دوشنبه','سه‌شنبه','چهارشنبه','پنجشنبه','جمعه'];
function weekdayIndex(date=new Date()){return (date.getDay()+1)%7;}
function parseDateKey(key){const [y,m,d]=String(key).split('-').map(Number);return new Date(y,m-1,d,12,0,0,0)}
function dateTimeOnDay(day,time){const [h=0,m=0]=String(time||'00:00').split(':').map(Number);return new Date(day.getFullYear(),day.getMonth(),day.getDate(),h,m,0,0)}
function datetimeLocalValue(date){const pad=n=>String(n).padStart(2,'0');return `${date.getFullYear()}-${pad(date.getMonth()+1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`}
function eventOccurrence(event,day){
  const base=new Date(event.starts_at), baseEnd=new Date(event.ends_at);
  if(Number.isNaN(base.getTime())||Number.isNaN(baseEnd.getTime()))return null;
  const targetKey=dateKey(day),baseKey=dateKey(base),until=event.recurrence_until||'';
  if(targetKey<baseKey||(until&&targetKey>until))return null;
  const baseDay=parseDateKey(baseKey),targetDay=parseDateKey(targetKey);
  const deltaDays=Math.round((targetDay-baseDay)/86400000);
  let occurs=false;
  if(event.recurrence==='none')occurs=targetKey===baseKey;
  else if(event.recurrence==='daily')occurs=deltaDays>=0;
  else if(event.recurrence==='weekly')occurs=deltaDays>=0&&deltaDays%7===0;
  else if(event.recurrence==='monthly'){
    const deltaMonths=(day.getFullYear()-base.getFullYear())*12+(day.getMonth()-base.getMonth());
    occurs=deltaMonths>=0&&day.getDate()===base.getDate();
  }
  if(!occurs)return null;
  const start=new Date(day.getFullYear(),day.getMonth(),day.getDate(),base.getHours(),base.getMinutes(),base.getSeconds(),0);
  const duration=baseEnd.getTime()-base.getTime();
  const end=new Date(start.getTime()+duration);
  return {...event,occurrenceDateKey:targetKey,occurrenceStart:start,occurrenceEnd:end};
}
function eventsForDate(day){return state.events.map(e=>eventOccurrence(e,day)).filter(Boolean).sort((a,b)=>a.occurrenceStart-b.occurrenceStart)}
function recurrenceLabel(value){return ({none:'یک‌باره',daily:'هر روز',weekly:'هر هفته',monthly:'هر ماه'})[value]||'یک‌باره'}
function sessionMarkup(session,compact=false){const color=session.course_color||'#756ed6';const tag=session.session_type==='makeup'?'جبرانی':session.session_type==='other'?'جلسه دیگر':'کلاس';return `<article class="schedule-session ${compact?'compact':''}" style="--session-color:${esc(color)}"><div class="session-time">${esc(session.start_time)}<span>تا</span>${esc(session.end_time)}</div><div class="session-body"><b>${esc(session.title)}</b><small>${esc(session.instructor||'مدرس مشخص نشده')}${session.location?' · '+esc(session.location):''}</small>${session.notes?`<p>${esc(session.notes)}</p>`:''}<span class="session-tag ${session.session_type==='makeup'?'makeup':''}">${tag}</span></div><button class="session-delete" data-session-delete="${session.id}" title="حذف کلاس هفتگی" aria-label="حذف کلاس">×</button></article>`;}
function eventMarkup(event,compact=false){const start=event.occurrenceStart,end=event.occurrenceEnd;const color=event.color||'#8b80f8';const time=`${start.toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit'})} تا ${end.toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit'})}`;return `<article class="schedule-event ${compact?'compact':''}" style="--event-color:${esc(color)}"><div class="event-time">${esc(time)}</div><div class="event-body"><b>${esc(event.title)}</b><small>${esc(event.course_name||'رویداد شخصی')}${event.location?' · '+esc(event.location):''}</small>${event.description?`<p>${esc(event.description)}</p>`:''}<span class="event-repeat-tag">${recurrenceLabel(event.recurrence)}</span></div><button class="session-delete" data-event-delete="${event.id}" title="حذف ${event.recurrence==='none'?'رویداد':'سری رویداد'}" aria-label="حذف رویداد">×</button></article>`;}
function bindSessionDelete(){document.querySelectorAll('[data-session-delete]').forEach(b=>b.onclick=async()=>{if(confirm('این کلاس هفتگی از برنامه حذف شود؟')){await api('/api/schedule/'+b.dataset.sessionDelete,{method:'DELETE'});state.schedule=await api('/api/schedule');renderSchedule();renderTodaySchedule();toast('کلاس حذف شد')}})}
function bindEventDelete(){document.querySelectorAll('[data-event-delete]').forEach(b=>b.onclick=async()=>{const event=state.events.find(e=>String(e.id)===b.dataset.eventDelete);const msg=event?.recurrence==='none'?'این رویداد حذف شود؟':'کل این رویداد تکرارشونده و تمام نوبت‌های آینده آن حذف شود؟';if(confirm(msg)){await api('/api/events/'+b.dataset.eventDelete,{method:'DELETE'});state.events=await api('/api/events');renderSchedule();renderCalendar();renderTodaySchedule();toast('رویداد حذف شد')}})}
function renderTodaySchedule(){
  if(!$('homeTodaySchedule'))return;
  const d=new Date(),day=weekdayIndex(d),classes=state.schedule.filter(x=>x.day_of_week===day).map(x=>({...x,is_event:false,sortTime:dateTimeOnDay(d,x.start_time)}));
  const events=eventsForDate(d).map(x=>({...x,is_event:true,start_time:x.occurrenceStart.toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'}),end_time:x.occurrenceEnd.toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'}),sortTime:x.occurrenceStart}));
  const items=[...classes,...events].sort((a,b)=>a.sortTime-b.sortTime);
  $('homeScheduleDate').textContent=`${weekDays[day]} · ${dateOnlyLabel(d)}`;
  if(!items.length){$('homeTodaySchedule').innerHTML='<div class="empty">برای امروز کلاس یا رویدادی ثبت نشده است.</div>';return;}
  const now=new Date();
  $('homeTodaySchedule').innerHTML=items.map(x=>{const start=x.is_event?x.occurrenceStart:dateTimeOnDay(d,x.start_time),end=x.is_event?x.occurrenceEnd:dateTimeOnDay(d,x.end_time);const live=now>=start&&now<end,past=now>=end;const title=esc(x.title);const detail=esc(x.is_event?(x.course_name||'رویداد شخصی')+(x.location?' · '+x.location:''):(x.instructor||'')+(x.location?' · '+x.location:''));return `<button type="button" class="today-session ${live?'is-live':''} ${past?'is-past':''} ${x.is_event?'today-event':''}" data-open-schedule><span class="today-session-time">${esc(x.start_time)} – ${esc(x.end_time)}</span><span class="today-session-copy"><b>${title}</b><small>${detail}</small></span><span class="today-session-state">${live?'در حال برگزاری':past?'پایان‌یافته':x.is_event?'رویداد':'پیش رو'}</span></button>`}).join('');
  document.querySelectorAll('[data-open-schedule]').forEach(b=>b.onclick=()=>{state.scheduleMode='day';$('scheduleDateSelect').value=dateKey(new Date());showPage('schedule')});
}
function renderSchedule(){
  if(!$('scheduleView'))return;
  const selectedDate=parseDateKey($('scheduleDateSelect').value||dateKey(new Date()));
  $('scheduleModeDay').classList.toggle('active',state.scheduleMode==='day');$('scheduleModeWeek').classList.toggle('active',state.scheduleMode==='week');
  const view=$('scheduleView');
  const itemsForDay=day=>{
    const weekday=weekdayIndex(day);
    const classes=state.schedule.filter(s=>s.day_of_week===weekday).map(s=>({...s,is_event:false,sortTime:dateTimeOnDay(day,s.start_time)}));
    const events=eventsForDate(day).map(e=>({...e,is_event:true,sortTime:e.occurrenceStart}));
    return [...classes,...events].sort((a,b)=>a.sortTime-b.sortTime);
  };
  if(state.scheduleMode==='day'){
    const items=itemsForDay(selectedDate),weekday=weekdayIndex(selectedDate);
    view.className='schedule-view schedule-day-view';
    view.innerHTML=`<div class="schedule-day-heading"><h3>${weekDays[weekday]} · ${dateOnlyLabel(selectedDate)}</h3><span>${fa(items.length)} مورد</span></div>${items.length?items.map(x=>x.is_event?eventMarkup(x):sessionMarkup(x)).join(''):'<div class="empty">برای این روز کلاس یا رویدادی ثبت نشده است.</div>'}`;
  }else{
    const start=new Date(selectedDate);start.setDate(start.getDate()-weekdayIndex(start));
    view.className='schedule-view schedule-week-grid';
    view.innerHTML=weekDays.map((name,index)=>{const day=new Date(start);day.setDate(start.getDate()+index);const items=itemsForDay(day);return `<section class="schedule-day-column"><header><b>${name}</b><small>${dateOnlyLabel(day)}</small><small>${fa(items.length)} مورد</small></header><div class="schedule-day-column-body">${items.length?items.map(x=>x.is_event?eventMarkup(x,true):sessionMarkup(x,true)).join(''):'<div class="schedule-column-empty">موردی نیست</div>'}</div></section>`}).join('');
  }
  bindSessionDelete();bindEventDelete();
}
function updateReminderBadge(){const count=state.reminders.filter(r=>!r.read_at).length;const badge=$('reminderBadge');if(badge){badge.textContent=fa(count);badge.style.display=count?'inline-flex':'none';}}
function renderNotifications(){if(!$('notificationsList'))return;const arr=state.reminders;$('notificationsList').innerHTML=arr.length?arr.map(r=>`<article class="notification-item ${r.read_at?'is-read':''}"><div class="notification-symbol">♧</div><div class="notification-copy"><b>${esc(r.title)}</b><p>${esc(r.body)}</p><small>${esc(dateLabel(r.created_at))}</small></div><div class="notification-actions">${r.read_at?'<span class="note-type">خوانده‌شده</span>':`<button class="small-btn" data-reminder-read="${r.id}">خواندم</button>`}</div></article>`).join(''):'<div class="empty">هنوز اعلانی ثبت نشده است. ددلاین‌ها در زمان‌های انتخاب‌شده بررسی می‌شوند.</div>';document.querySelectorAll('[data-reminder-read]').forEach(b=>b.onclick=async()=>{await api('/api/reminders/'+b.dataset.reminderRead+'/read',{method:'POST'});state.reminders=await api('/api/reminders');renderNotifications();updateReminderBadge()});}
async function dispatchDesktopReminders(){if(!('Notification' in window)||Notification.permission!=='granted')return;try{const result=await api('/api/reminders/dispatch',{method:'POST'});for(const item of (result.items||[])){try{const opts={body:item.body,tag:'unidesk-reminder-'+item.id,icon:'/static/ud192.png'};const reg=await navigator.serviceWorker?.getRegistration();if(reg?.active)await reg.showNotification(item.title,opts);else new Notification(item.title,opts)}catch{}}}catch(e){console.warn('Desktop reminders:',e)}}
async function checkReminders(){try{const result=await api('/api/reminders/check',{method:'POST'});state.reminders=result.reminders||await api('/api/reminders');updateReminderBadge();await dispatchDesktopReminders();if($('page-notifications').classList.contains('active'))renderNotifications();if(result.created)toast(`${fa(result.created)} یادآور جدید ثبت شد`)}catch(e){console.warn('Reminder check:',e)}}
function showBootStatus(title, message, visible=true){
  const box=$('appBootStatus');if(!box)return;
  box.hidden=!visible;
  $('appBootTitle').textContent=title;
  $('appBootMessage').textContent=message;
}
async function loadAll(){
  const endpoints=[
    ['courses','/api/courses'],['tasks','/api/tasks'],['materials','/api/materials'],
    ['resources','/api/course-resources'],['notes','/api/notes'],['schedule','/api/schedule'],
    ['events','/api/events'],['reminders','/api/reminders']
  ];
  const labels={courses:'درس‌ها',tasks:'تمرین‌ها',materials:'فایل‌ها',resources:'منابع',notes:'یادداشت‌ها',schedule:'برنامهٔ هفتگی',events:'رویدادها',reminders:'یادآورها'};
  const results=await Promise.allSettled(endpoints.map(([,url])=>api(url,{signal:AbortSignal.timeout(15000)})));
  const errors=[];
  results.forEach((result,index)=>{
    const [key]=endpoints[index];
    if(result.status==='fulfilled'&&Array.isArray(result.value))state[key]=result.value;
    else errors.push(labels[key]);
  });
  await loadFoodData();
  try{
    const prefs=await api('/api/reminder-settings');
    state.reminderOffsets=prefs.offsets||[7,3,1,0];
  }catch(error){errors.push('تنظیمات یادآورها')}
  ['taskCourse','noteCourse','materialCourse','scheduleCourse','eventCourse'].forEach(id=>courseOptions(id));
  ['taskCourseFilter','fileCourseFilter','noteCourseFilter'].forEach(id=>courseOptions(id,true));
  if($('scheduleDateSelect')&&!$('scheduleDateSelect').value)$('scheduleDateSelect').value=dateKey(new Date());
  renderHome();updateReminderBadge();
  if($('page-food')?.classList.contains('active'))renderFood();
  if(errors.length){
    showBootStatus('بعضی اطلاعات به‌روز نشدند',errors.join('، ')+'؛ ممکن است اطلاعات قبلی را ببینی. اتصال را بررسی کن و دوباره تلاش کن.',true);
  }else{
    try{
      const health=await api('/api/health');
      if(!health.ok)showBootStatus('اتصال دیتابیس نیاز به بررسی دارد','سرور اجرا شده اما دیتابیس آماده نیست.',true);
      else showBootStatus('', '', false);
    }catch(error){showBootStatus('بررسی سلامت سرور انجام نشد',error.message,true)}
  }
  if('Notification' in window && Notification.permission==='granted')await dispatchDesktopReminders();
  return errors;
}
async function bootUniDesk(){
  showBootStatus('در حال اتصال به UniDesk','در حال دریافت اطلاعات حساب…',true);
  const focus=$('dayFocus');
  focus?.classList.add('pending');
  let errors;
  try { errors=await loadAll() }
  finally { focus?.classList.remove('pending'); focus?.setAttribute('aria-busy','false') }
  try{await getSettings()}catch(error){showBootStatus('اطلاعات اصلی بارگذاری شد، اما تنظیمات در دسترس نیست',error.message,true)}
  await loadProfile();
  renderHome();
  window.UDNavigation?.start();
  if(!errors.length){
    try{await checkReminders()}catch(error){console.warn('Reminder startup check:',error)}
  }
}
$('appBootRetry')?.addEventListener('click',async()=>{
  const button=$('appBootRetry');
  button.disabled=true;
  try{await bootUniDesk()}catch{showBootStatus('اتصال برقرار نشد','اجرای برنامه و اتصال شبکه را بررسی کن.',true)}
  finally{button.disabled=false}
});

const foodVenueOrder = [
  {key:'polyfood_brothers2',name:'پلی‌فود برادران ۲ (سلف بالای اساتید)'},
  {key:'polyfood_takeaway',name:'بیرون‌بر پلی‌فود - برادران'},
  {key:'polyfood_sisters_takeaway',name:'بیرون‌بر پلی‌فود - خواهران'},
  {key:'polyfood_sisters',name:'پلی‌فود - خواهران'},
  {key:'polyfood',name:'پلی‌فود - برادران'},
  {key:'klana',name:'کلانا (Klana)'},
  {key:'toranj',name:'سلف برادران دانشگاه'},
  {key:'brothers_west_takeaway',name:'بیرون‌بر برادران - ضلع غربی نساجی'},
  {key:'sisters_takeaway',name:'بیرون‌بر خواهران - جنب سلف مشاهیر'},
  {key:'naser',name:'سلف خوابگاه موقوفه ناصرالاسلامی'},
  {key:'sisters_university',name:'سلف خواهران دانشگاه'},
  {key:'sisters_naft',name:'سلف خواهران نفت'},
  {key:'brothers_dorm_dinner',name:'سلف شام خوابگاه برادران'},
  {key:'sisters_dorm_dinner',name:'سلف شام خوابگاه خواهران'},
  {key:'clean_food',name:'کلین فود (Clean Food)'}
];
const foodMealNames = {lunch:'ناهار', dinner:'شام'};
const foodMealOrder = ['lunch','dinner'];
async function loadFoodData(){
  try{
    const data=await api('/api/food/menu');
    state.tokenEdit=!!data.token_edit;
    state.foodItems=data.items||[];
    for(let i=foodVenueOrder.length-1;i>=0;i--)
      if(foodVenueOrder[i].key.startsWith('aut_'))foodVenueOrder.splice(i,1);
    for(const [key,name] of Object.entries(data.venues||{}))
      if(/^aut_(?:[1-9][0-9]{0,8}|name_[a-f0-9]{16})$/.test(key))foodVenueOrder.push({key,name});
    state.changes=data.changes||[];
    state.foodSelections=data.selections||[];
    state.foodSyncs=data.syncs||[];
    state.foodWeeks=data.available_weeks||[];
    state.foodLoadError='';
    try{const pref=await api('/api/food/preferences');state.foodVisibleVenues=pref.visible_venues||foodVenueOrder.map(x=>x.key);state.foodPrefsError=''}catch(prefError){state.foodPrefsError=prefError.message||'تنظیمات نمایش در دسترس نیست'}
  }catch(error){
    console.warn('Food menu is not available yet:',error);
    state.foodLoadError=error.message||'خطا در دریافت منوی غذا';
    // Keep the last snapshot on a temporary network failure.
  }
}
function foodSelectionFor(date,meal){return state.foodSelections.find(x=>x.service_date===date&&x.meal_type===meal)||null}
function foodItemByRef(ref){return state.foodItems.find(x=>x.source_ref===ref)||null}
function foodSourceName(item){
  if(item.restaurant_key==='toranj'&&item.meal_type==='dinner')return 'سلف مشاهیر';
  return item.meal_site||item.restaurant_name||foodVenueOrder.find(x=>x.key===item.restaurant_key)?.name||'';
}
function foodShortDate(key){return dateOnlyLabel(parseDateKey(key))}
function tehranCalendarDate(){
  const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Tehran',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
  const get=t=>Number(parts.find(x=>x.type===t)?.value||0);
  return new Date(get('year'),get('month')-1,get('day'),12,0,0,0);
}
function foodWeekRange(offset=0){
  const start=tehranCalendarDate();
  start.setDate(start.getDate()-weekdayIndex(start)+(Number(offset)||0)*7);
  const end=new Date(start);end.setDate(end.getDate()+6);
  return {start,end,startKey:dateKey(start),endKey:dateKey(end)};
}
function renderFoodWeekNavigation(range,visibleCount){
  const host=$('foodWeekNavigation');if(!host)return;
  const fmt=d=>new Intl.DateTimeFormat('fa-IR-u-ca-persian',{day:'numeric',month:'long'}).format(d);
  const selected=state.foodWeekOffset===0?'current':'next';
  host.innerHTML=`<div class="food-week-nav" role="group" aria-label="انتخاب هفته منو"><div class="food-week-tabs"><button type="button" data-food-week="0" class="food-week-tab ${selected==='current'?'active':''}" aria-pressed="${selected==='current'}">هفته جاری</button><button type="button" data-food-week="1" class="food-week-tab ${selected==='next'?'active':''}" aria-pressed="${selected==='next'}">هفته بعد</button></div><div class="food-week-range"><b>${fmt(range.start)} تا ${fmt(range.end)}</b><span>${fa(visibleCount)} گزینه ثبت‌شده در این هفته</span></div><small class="food-week-hint"></small></div>`;
  host.querySelectorAll('[data-food-week]').forEach(button=>button.addEventListener('click',()=>{state.foodWeekOffset=Number(button.dataset.foodWeek)||0;renderFood()}));
}
function renderHomeFood(){
  if(!$('homeFoodSummary'))return;
  const today=dateKey(tehranCalendarDate());
  const todays=foodMealOrder.map(meal=>({meal,selection:foodSelectionFor(today,meal)}));
  $('homeFoodDate').textContent=foodShortDate(today);
  $('homeFoodSummary').innerHTML=todays.map(({meal,selection})=>{
    const official=!!selection?.is_official_reserved && selection.registration_message!=='checking_change';
    return `<div class="home-food-meal ${selection?'has-food':''}"><span class="home-food-meal-label">${foodMealNames[meal]}</span>${selection?`<div class="home-food-meal-copy"><b>${esc(selection.food_name)}</b><small>${esc(foodSourceName(selection))}</small></div><span class="food-status ${official?'confirmed':'planned'}">${selection.registration_message==='checking_change'?'نیاز به بررسی':official?'رزرو شده':'انتخاب شخصی'}</span>`:`<div class="home-food-meal-copy"><b>هنوز انتخاب نشده</b><small>از منو یک گزینه انتخاب کن</small></div><button class="small-btn" data-go="food">انتخاب غذا</button>`}</div>`;
  }).join('');
  document.querySelectorAll('#homeFoodSummary [data-go="food"]').forEach(b=>b.onclick=()=>showPage('food'));
}
function renderFoodVenuePrefs(){
  const host=$('foodVenuePrefs');if(!host)return;
  host.innerHTML=foodVenueOrder.map(v=>`<label class="food-venue-pref"><input type="checkbox" value="${v.key}" ${state.foodVisibleVenues.includes(v.key)?'checked':''}><span>${esc(v.name)}</span></label>`).join('');
  if($('foodPrefsStatus'))$('foodPrefsStatus').textContent=state.foodPrefsError||'رستوران‌هایی را که می‌خواهی در جدول ببینی انتخاب کن.';
}
$('saveFoodPrefs')?.addEventListener('click',async()=>{
  const selected=[...document.querySelectorAll('#foodVenuePrefs input:checked')].map(x=>x.value);
  if(!selected.length){toast('حداقل یک رستوران را برای نمایش انتخاب کن');return;}
  const btn=$('saveFoodPrefs');btn.disabled=true;
  try{const result=await api('/api/food/preferences',{method:'PUT',body:JSON.stringify({visible_venues:selected})});state.foodVisibleVenues=result.visible_venues||selected;state.foodPrefsError='';$('venueDialog').close();renderFood();toast('تنظیمات نمایش رستوران‌ها ذخیره شد');}
  catch(error){toast(error.message)}finally{btn.disabled=false;}
});
function renderFoodSyncs(){
  if(!$('foodSyncStatus'))return;
  $('foodSyncStatus').innerHTML=foodVenueOrder.map(v=>{
    const s=state.foodSyncs.find(x=>x.restaurant_key===v.key);
    return `<div class="food-sync-row"><b>${esc(v.name)}</b><span class="${s&&!s.error?'sync-ok':'sync-muted'}">${s?esc(s.error||`${fa(s.menu_count)} گزینه دریافت‌شده`):'هنوز همگام‌سازی نشده'}</span><small>${s?.synced_at?esc(dateLabel(s.synced_at)):'—'}</small></div>`;
  }).join('');
}
let selectedDate='', foodBusy=false;
const price=x=>x.price_value?fa(x.price_value/10)+' تومان':'قیمت نامشخص';
const mealTitle=x=>foodShortDate(x.service_date)+' · '+foodMealNames[x.meal_type];
const total=rows=>fa(rows.reduce((n,x)=>n+x.price_value,0)/10)+' تومان';
const postLocal=(url,body={})=>api(url,{method:'POST',headers:{'X-UniDesk-Local':'1'},body:JSON.stringify(body)});
const inWeek=(x,r)=>x.service_date>=r.startKey && x.service_date<=r.endKey;
function unavailable(x){
  if(x.service_date<dateKey(tehranCalendarDate()))return 'گذشته';
  if(x.data_food_options)return 'فقط در سامانه';
  if(!x.is_selectable||(!state.tokenEdit&&!x.reservation_id)||!x.price_label||!x.price_value)return 'غیرقابل ثبت';
  return '';
}
function line(x,extra=''){
  return `<div class="ud-line ud-row"><div><small>${mealTitle(x)}</small><b>${esc(x.food_name)}</b><small>${esc(foodSourceName(x))}</small></div><div>${price(x)} ${extra}</div></div>`;
}
function renderMealWeek(days,picks){
  const host=$('weekMeals');
  if(state.foodLoadError&&!picks.length){
    host.innerHTML='<p role="alert">برنامهٔ هفته خوانده نشد. دریافت منو را دوباره امتحان کن.</p>';
    $('weekMealCount').textContent='';
    return;
  }
  const today=dateKey(tehranCalendarDate());
  const fmt=new Intl.DateTimeFormat('fa-IR-u-ca-persian',{day:'numeric',month:'short'});
  const unknown=x=>x.registration_message==='checking_change';
  const confirmed=picks.filter(x=>x.is_official_reserved&&!unknown(x)).length;
  const drafts=picks.filter(x=>!x.is_official_reserved&&!unknown(x)).length;
  const pending=picks.filter(unknown).length;
  $('weekMealCount').textContent=fa(confirmed)+' رزرو قطعی · '+fa(drafts)+' پیش‌نویس'+(pending?' · '+fa(pending)+' نیازمند بررسی':'');
  function mealCell(day,meal){
    const x=picks.find(v=>v.service_date===day&&v.meal_type===meal);
    const label=weekDays[days.indexOf(day)]+'، '+foodMealNames[meal];
    const attrs='type="button" data-week-day="'+day+'" data-week-meal="'+meal+'"';
    if(!x)return `<td><button ${attrs} class="wm-slot wm-empty" aria-label="${label}، بدون انتخاب">${day<today?'—':'＋ انتخاب'}</button></td>`;
    const [kind,status]=unknown(x)?['check','نیاز به بررسی']:x.is_official_reserved?['booked','قطعی']:['draft','پیش‌نویس'];
    const place=foodSourceName(x)||'محل نامشخص';
    return `<td><button ${attrs} class="wm-slot"><span class="wm-text"><b>${esc(x.food_name)}</b><span class="wm-place">${esc(place)}</span></span><span class="wm-state wm-${kind}">${status}</span></button></td>`;
  }
  host.innerHTML=`<table aria-label="برنامهٔ هفتگی غذا"><colgroup><col class="wm-date"><col><col></colgroup>
    <thead><tr><th scope="col">روز</th><th scope="col">ناهار</th><th scope="col">شام</th></tr></thead>
    <tbody>${days.map((day,i)=>`<tr class="${day===today?'wm-today':''}"><th scope="row">${weekDays[i]}${day===today?'<span class="wm-now">امروز</span>':''}<small>${fmt.format(parseDateKey(day))}</small></th>${foodMealOrder.map(m=>mealCell(day,m)).join('')}</tr>`).join('')}</tbody></table>`;
  host.onclick=e=>{
    const button=e.target.closest('button[data-week-day]');
    if(!button||foodBusy)return;
    selectedDate=button.dataset.weekDay;
    const index=foodMealOrder.indexOf(button.dataset.weekMeal);
    renderFood();
    const menu=$('foodComparison');
    const target=menu.querySelectorAll('section')[index]||menu;
    target.tabIndex=-1;
    target.focus({preventScroll:true});
    target.scrollIntoView({block:'start'});
  };
}

function renderFood(){
  const range=foodWeekRange(state.foodWeekOffset);
  const items=state.foodItems.filter(x=>inWeek(x,range)&&state.foodVisibleVenues.includes(x.restaurant_key));
  const picks=state.foodSelections.filter(x=>inWeek(x,range)).sort((a,b)=>a.service_date.localeCompare(b.service_date)||b.meal_type.localeCompare(a.meal_type));
  const drafts=picks.filter(x=>!x.is_official_reserved);
  const days=Array.from({length:7},(_,i)=>{const d=new Date(range.start); d.setDate(d.getDate()+i);return dateKey(d)});
  if(!days.includes(selectedDate)){
    selectedDate=days.find(d=>items.some(x=>x.service_date===d&&!unavailable(x)))||picks[0]?.service_date||days.find(d=>items.some(x=>x.service_date===d))||days[0];
  }
  const last=state.foodSyncs.map(s=>s.synced_at).sort().pop();
  $('lastMenu').textContent=last?'آخرین بررسی · '+dateLabel(last):'برای دریافت منوی زنده، حساب دانشگاه را در پروفایل متصل کن.';
  if(state.foodLoadError&&state.foodItems.length)$('lastMenu').textContent+=' · آخرین داده‌های ذخیره‌شده';
  renderFoodWeekNavigation(range,items.length);
  renderMealWeek(days,picks);
  $('days').innerHTML=days.map(d=>{
    const chosen=picks.filter(x=>x.service_date===d);
    const count=items.filter(x=>x.service_date===d).length;
    const fmt=opt=>new Intl.DateTimeFormat('fa-IR',opt).format(parseDateKey(d));
    return `<button data-day="${d}" aria-pressed="${selectedDate===d}">${fmt({weekday:'long'})}<b>${fmt({day:'numeric',month:'short'})}</b><small>${chosen.length?fa(chosen.length)+' وعده':count?fa(count)+' گزینه':'—'}</small></button>`
  }).join('');
  $('days').querySelectorAll('button').forEach(b=>b.onclick=()=>{selectedDate=b.dataset.day;renderFood()});
  $('cutoff').textContent=selectedDate<dateKey(tehranCalendarDate())?'این روز گذشته است.':'برای انتخاب یا تغییر، روی غذا بزن. امکان ثبت را دانشگاه تعیین می‌کند.';
  $('filters').textContent='رستوران‌ها ('+fa(state.foodVisibleVenues.length)+')';
  $('foodComparison').innerHTML=state.foodLoadError&&!items.length?esc(state.foodLoadError):!items.length?
    `<div class="ud-blank">${state.foodItems.some(x=>inWeek(x,range))?'فیلتر رستوران‌ها را تغییر بده.':'برای این هفته منویی موجود نیست. منو را دریافت کن یا هفتهٔ دیگر را ببین.'}</div>`:
    foodMealOrder.map(m=>{
      const pick=foodSelectionFor(selectedDate,m);
      const opts=items.filter(x=>x.service_date===selectedDate&&x.meal_type===m).sort((a,b)=>Number(!!unavailable(a))-Number(!!unavailable(b))||a.price_value-b.price_value);
      const venues=new Map();
      for(const dish of opts){
        const place=foodSourceName(dish)||'محل نامشخص';
        if(!venues.has(place))venues.set(place,[]);
        venues.get(place).push(dish);
      }
      return `<section><h3>${foodMealNames[m]} <small> · ${fa(opts.length)} گزینه</small></h3>${Array.from(venues,([place,dishes])=>`
        <div class="meal-venue" role="group" aria-label="${esc(place)}">
          <h4>${esc(place)} <small>${fa(dishes.length)} غذا</small></h4>
          <div class="venue-options">${dishes.map(x=>{
        const active=pick?.item_ref===x.source_ref;
        const reason=unavailable(x);
        const pending=(state.changes||[]).some(c=>c.item_ref===x.source_ref);
        const locked=!Number(x.is_selectable)||reason==='گذشته';
        const label=active?(pick.registration_message==='checking_change'?'نیاز به بررسی':pick.is_official_reserved?'✓ رزرو قطعی':'✓ ذخیره شد'):
          locked?(reason==='گذشته'?reason:'غیرفعال در دانشگاه'):pending?'بررسی جایگزین':pick?'تغییر به این غذا':reason?'فقط پیش‌نویس':'انتخاب';
        return `<div class="dishCard"><button class="ud-dish" data-ref="${esc(x.source_ref)}" aria-pressed="${active}" ${active||locked||foodBusy?'disabled':''}><span><b>${esc(x.food_name)}</b></span><span>${price(x)}<small>${label}</small></span></button>${window.dishButton?.(x)||""}</div>`
      }).join('')}</div></div>`).join('')||'<p>برای این وعده غذایی پیدا نشد.</p>'}</section>`
    }).join('');
  $('totals').textContent=fa(picks.filter(x=>x.is_official_reserved&&x.registration_message!=='checking_change').length)+' رزرو قطعی · '+fa(drafts.length)+' پیش‌نویس';
  $('basket').innerHTML=picks.map(x=>{
    const change=(state.changes||[]).find(c=>c.original_ref===x.item_ref);
    if(x.registration_message==='checking_change')return line(x,'وضعیت نامشخص · منو را دوباره بگیر');
    const edit=x.service_date>=dateKey(tehranCalendarDate())?`<button class="text-btn" data-edit="${esc(x.item_ref)}">تغییر غذا</button>`:'';
    const cancel=edit&&state.tokenEdit&&x.is_official_reserved&&foodItemByRef(x.item_ref)?.is_selectable?`<button class="text-btn" data-cancel-booking="${esc(x.item_ref)}">لغو رزرو</button>`:'';
    const current=line(x,(x.is_official_reserved?'<strong>✓ قطعی</strong>':`<small>${esc(x.registration_message||'پیش‌نویس')}</small><button class="text-btn" data-remove="${x.service_date}/${x.meal_type}">حذف</button>`)+edit+cancel);
    const target=change&&foodItemByRef(change.item_ref);
    return current+(change?`<div class="ud-proposal"><b>پیشنهاد قبلی · ${esc(change.food_name)}</b>${esc(change.restaurant_name)} · ${price(change)}<p>هنوز به دانشگاه ارسال نشده است.</p>${target?`<button class="primary" data-portal="${esc(change.item_ref)}">بررسی تغییر</button>`:'منو را دوباره بگیر.'} <button class="text-btn" data-undo="${esc(change.item_ref)}">حذف پیشنهاد</button></div>`:'');
  }).join('')||'<p>از منوی بالا برای هر وعده یک غذا انتخاب کن.</p>';
  $('review').disabled=foodBusy||!drafts.length;
  $('review').textContent=drafts.length?'مرور و رزرو · '+total(drafts):'مرور و ثبت';
  renderFoodSyncs();
}
async function working(message,fn,output='foodInfo'){
  if(foodBusy)return;
  foodBusy=true;
  const box=$(output);
  box.classList.remove('ud-error');box.textContent=message;
  $('page-food').inert=true;
  $('foodRefresh').textContent='در حال انجام…';
  const wait=output==='foodInfo'?$('foodWait'):null;
  let timer;
  try{
    if(wait){
      $('waitTitle').textContent=message;
      wait.oncancel=e=>e.preventDefault();
      const start=Date.now();
      const tick=()=>{ $('waitTime').textContent=fa(Math.floor((Date.now()-start)/1000))+' ثانیه گذشته' };
      tick();
      wait.showModal();
      timer=setInterval(tick,1000);
    }
    box.textContent=await fn()||'';
  }
  catch(e){box.classList.add('ud-error');box.textContent=e.message;toast(e.message)}
  finally{
    if(timer!=null)clearInterval(timer);
    if(wait?.open)wait.close();
    foodBusy=false;$('foodRefresh').textContent='دریافت منوی دو هفته';$('page-food').inert=false;renderFood();renderHomeFood()}
}
$('filters').onclick=()=>{renderFoodVenuePrefs();$('venueDialog').showModal()};

function syncCourses(guided=false){
  const progress=guided?'تا دو دقیقه فرصت داری در پنجرهٔ مودل با همان حساب دانشگاه وارد «میز کار» شوی. پنجره را نبند تا دریافت تمام شود.':'در حال خواندن درس‌ها و تکالیف از مودل…';
  return working(progress,async()=>{
    $('guidedCourses').hidden=true;
    $('syncCourses').disabled=true;
    try{
      const data=await postLocal('/api/connectors/aut/sync'+(guided?'?guided=true':''));
      document.dispatchEvent(new CustomEvent('ud-courses-synced'));
      window.updateStamps?.();
      await loadAll();
      return data.message;
    }catch(error){
      $('guidedCourses').hidden=$('installDesktopUpdate').dataset.mode==='hosted';
      throw error;
    }finally{$('syncCourses').disabled=false}
  },'uniStatus');
}
$('syncCourses').onclick=()=>syncCourses();
$('guidedCourses').onclick=()=>syncCourses(true);
$('foodRefresh').onclick=()=>working('در حال دریافت منوی دو هفته از دانشگاه…',async()=>{
  const data=await postLocal('/api/food/sync');window.updateStamps?.();await loadFoodData();await window.refreshBook?.();selectedDate='';
  $('credit').textContent=data.credit_rial!=null?'اعتبار هنگام دریافت · '+fa(data.credit_rial/10)+' تومان':'';
  const hasOptions=offset=>state.foodItems.some(x=>inWeek(x,foodWeekRange(offset))&&state.foodVisibleVenues.includes(x.restaurant_key)&&!unavailable(x));
  if(!hasOptions(state.foodWeekOffset)&&hasOptions(1-state.foodWeekOffset))state.foodWeekOffset=1-state.foodWeekOffset;
  return data.message+(data.partial?' دریافت ناقص بود. بازه‌های قبلی را در بخش وضعیت بررسی کن.':'');
});
$('foodComparison').onclick=e=>{
  const b=e.target.closest('button[data-ref]');if(!b||b.disabled)return;
  return editDish(foodItemByRef(b.dataset.ref));
};
function editDish(x){
  if(!x||foodBusy)return;
  const old=foodSelectionFor(x.service_date,x.meal_type);
  const official=!!old?.is_official_reserved;
  $('editTitle').textContent=official?'انتخاب جایگزین برای رزرو قطعی':old?'تغییر غذا':'انتخاب غذا';
  $('changeSummary').innerHTML=(old?line(old,'فعلی'):'')+line(x,'انتخاب جدید');
  const cross=official && old.restaurant_key!==x.restaurant_key;
  const delta=official?x.price_value-old.price_value:0;
  const cost=delta===0?'بدون تغییر قیمت':fa(Math.abs(delta)/10)+(delta>0?' تومان گران‌تر':' تومان ارزان‌تر');
  const unknown=old?.registration_message==='checking_change';
  const unsupported=official && (unknown || x.data_food_options || !x.price_value || (!state.tokenEdit && !x.reservation_id));
  $('changeNote').textContent=unknown?'نتیجهٔ قبلی مشخص نیست. منو را دوباره بگیر.':
    unsupported?'این گزینه به بررسی در سامانه نیاز دارد.':
    official?cost+(cross?' · تغییر رستوران دو مرحله دارد. قبل از لغو، هر دو غذا دوباره بررسی می‌شوند.':' · فقط غذای همین وعده جایگزین می‌شود.'):
    unavailable(x)?'این غذا فعلاً فقط در برنامه ذخیره می‌شود.':'فقط همین انتخاب برای این وعده ذخیره می‌شود.';
  $('crossNotice').hidden=!cross||!!unsupported;
  const consent=$('allowTwoSteps');
  consent.checked=false;
  consent.onchange=()=>{$('saveMeal').disabled=!!(unsupported||!Number(x.is_selectable)||(cross&&!consent.checked))};
  consent.onchange();
  $('saveMeal').textContent=cross?'لغو قبلی و ثبت جدید':official?'تأیید و ذخیره در دانشگاه':'ذخیره انتخاب';
  $('saveMeal').onclick=()=>{
    if(foodBusy||$('saveMeal').disabled)return;
    $('editMeal').close();
    return working(official?'ثبت و بررسی تغییر در دانشگاه…':'در حال ذخیره…',async()=>{
      let result;
      try{result=official&&state.tokenEdit?
        await confirmWithChallenge({action:'replace',original_ref:old.item_ref,target_ref:x.source_ref,allow_two_steps:!!(cross&&consent.checked)},'/api/food/edit/start'):
        await postLocal(official?'/api/food/apply-change':'/api/food/selection',{service_date:x.service_date,meal_type:x.meal_type,item_ref:x.source_ref,original_ref:old?.item_ref,allow_two_steps:!!(cross&&consent.checked)});}
      catch(err){
        if(official && err.message==='Not Found')throw Error('سرویس تغییر رزرو در دسترس نیست.');
        throw err;
      }finally{await loadFoodData()}
      if(official){
        $('credit').textContent='';
        $('foodRegistrationReport').textContent=mealTitle(x)+' · '+x.food_name+' · '+result.message;
        toast(result.message);
        return result.message;
      }
      return 'انتخاب ذخیره شد. برای ثبت قطعی «مرور و رزرو» را بزن.';
    });
  };
  if(official)$('foodRegistrationReport').textContent='';
  $('editMeal').showModal();
}
$('foodWindow').onclick=()=>window.open('https://food.aut.ac.ir/Reserves','_blank','noopener,noreferrer');
$('basket').onclick=e=>{
  const {edit,undo,portal,cancelBooking}=e.target.dataset;
  if(cancelBooking){
    const row=state.foodSelections.find(x=>x.item_ref===cancelBooking&&x.is_official_reserved);
    if(!row||foodBusy)return;
    $('editTitle').textContent='لغو رزرو در دانشگاه';
    $('changeSummary').innerHTML=line(row,"رزرو فعلی");
    $('crossNotice').hidden=true;
    $('changeNote').textContent='ممکن است امکان رزرو دوباره نباشد. پس از لغو، رزرو خودکار این وعده را رد می‌کند.';
    $('saveMeal').textContent='تأیید لغو رزرو';
    $('saveMeal').disabled=false;
    $('saveMeal').onclick=()=>{
      $('editMeal').close();
      working('در حال بررسی لغو رزرو…',async()=>{
        $('foodRegistrationReport').textContent='';
        try{
          const result=await confirmWithChallenge({action:'cancel',original_ref:cancelBooking},'/api/food/edit/start');
          $('credit').textContent='';
          return result.message;
        }finally{await loadFoodData()}
      });
    };
    $('editMeal').showModal();return;
  }
  if(portal)return editDish(foodItemByRef(portal));
  if(undo)return working('حذف پیشنهاد…',async()=>{
    await postLocal('/api/food/discard-change',state.changes.find(x=>x.item_ref===undo));await loadFoodData();
  });
  if(edit){
    const row=state.foodSelections.find(x=>x.item_ref===edit);
    selectedDate=row.service_date;renderFood();
    const col=$('foodComparison').querySelectorAll('section')[foodMealOrder.indexOf(row.meal_type)];
    (col||$('foodComparison')).scrollIntoView({block:'center'});
    toast('برای جایگزینی، غذای جدید را انتخاب کن');return;
  }
  const key=e.target.dataset.remove;if(!key)return;
  working('حذف…',async()=>{await api('/api/food/selection/'+key,{method:'DELETE'});await loadFoodData()});
};
async function confirmWithChallenge(payload,path='/api/food/confirm/start'){
  const {job}=await postLocal(path,payload);
  const form=$('foodCaptcha'), image=$('foodCaptchaImage'), field=$('foodCaptchaCode');
  const submit=$('foodCaptchaSubmit'), cancel=$('foodCaptchaCancel'), feedback=$('foodCaptchaStatus');
  const dialog=$('foodWait'), ring=dialog.querySelector('.wait-ring');
  let current=null, sending=false, generation=0;
  const reset=()=>{
    form.hidden=true;image.removeAttribute('src');field.value='';feedback.textContent='';
    submit.disabled=cancel.disabled=false;ring.hidden=false;current=null;
  };
  async function respond(path,code){
    if(sending||!current)return;
    const challenge_id=current;
    sending=true;generation++;submit.disabled=cancel.disabled=true;
    try{
      await postLocal('/api/food/confirm/'+path,{job,challenge_id,...(path==='answer'?{code}:{})});
      reset();$('waitTitle').textContent='در حال بررسی نتیجه رزرو…';$('waitHelp').textContent='صفحه را نبند.';
    }catch(e){if(current===challenge_id)feedback.textContent=e.message}
    finally{generation++;sending=false;submit.disabled=cancel.disabled=false}
  }
  form.onsubmit=e=>{e.preventDefault();if(!/^[A-Za-z0-9]{6}$/.test(field.value.trim())){feedback.textContent='شش نویسه انگلیسی تصویر را وارد کن.';return;}respond('answer',field.value.trim())};
  cancel.onclick=()=>respond('cancel');
  try{
    while(true){
      const before=generation;
      const state=await postLocal('/api/food/confirm/status',{job});
      if(before!==generation || sending){await new Promise(resolve=>setTimeout(resolve,300));continue}
      if(state.state==='done')return state;
      if(state.state==='error')throw Error(state.message);
      if(state.state==='challenge' && !sending && current!==state.challenge_id){
        if(!/^[A-Za-z0-9+/=]+$/.test(state.image||'')||state.image.length>1000000)throw Error('تصویر کد دانشگاه دریافت نشد.');
        current=state.challenge_id;ring.hidden=true;form.hidden=false;field.value='';
        image.src='data:image/png;base64,'+state.image;
        $('waitTitle').textContent='تأیید درخواست دانشگاه';
        $('waitHelp').textContent='برای ارسال درخواست به دانشگاه کد تصویر را وارد کن.';
        $('foodCaptchaVenue').textContent=state.venue+' · '+fa(state.count)+' وعده';
        feedback.textContent='مهلت ورود کد پس از نمایش آن در دانشگاه دو دقیقه است.';
        field.focus();
      }else if(state.state==='running' && current && !sending){reset();$('waitTitle').textContent='در حال بررسی نتیجه رزرو…'}
      await new Promise(resolve=>setTimeout(resolve,900));
    }
  }finally{reset();form.onsubmit=null;cancel.onclick=null;$('waitHelp').textContent='لطفاً صبر کن و صفحه رو نبند یا رفرش نکن.';}
}
$('review').onclick=()=>working('بررسی انتخاب‌ها…',async()=>{
  const r=foodWeekRange(state.foodWeekOffset);
  const rows=(await api('/api/food/registration-preview')).items.filter(x=>inWeek(x,r));
  const ready=rows.filter(x=>x.ready);
  if(!rows.length){await loadFoodData();return 'پیش‌نویس دیگری در این هفته نیست.'}
  $('reviewRows').innerHTML=rows.map(x=>line(x,x.ready?
    '<label><input type="checkbox" checked data-book="'+esc(x.item_ref)+'"> رزرو</label>':
    '<small>ارسال نمی‌شود · '+esc(x.reason)+'</small>')).join('');
  const chosen=()=>ready.filter(x=>Array.from($('reviewRows').querySelectorAll('[data-book]:checked')).some(b=>b.dataset.book===x.item_ref));
  function recalc(){
    const selected=chosen();
    $('charge').textContent=selected.length?fa(selected.length)+' وعده · '+total(selected)+' از اعتبار حساب فعال دانشگاه کسر می‌شود.':ready.length?'حداقل یک وعده را انتخاب کن.':'وعدهٔ آماده‌ای وجود ندارد. منو را به‌روز کن.';
    $('confirmFood').disabled=!selected.length;
  }
  $('reviewRows').onchange=recalc;
  recalc();
  $('confirmFood').onclick=()=>{
    const selected=chosen();
    if(!selected.length)return;
    $('reviewDialog').close();
    working('در حال ثبت و بررسی '+fa(selected.length)+' وعده در دانشگاه…',async()=>{
      const report=$('foodRegistrationReport');report.textContent='';
      const data=await confirmWithChallenge({week:r.startKey,refs:selected.map(x=>x.item_ref),group:selected[0].person_group_id,wallet:selected[0].wallet_id});
      await loadFoodData();
      report.innerHTML=data.results.map(x=>`<p>${x.success?'✓':'⚠'} ${mealTitle(x)} · ${esc(x.food_name)} — ${esc(x.message)}</p>`).join('');
      report.scrollIntoView({block:'center'});
      return fa(data.results.filter(x=>x.success).length)+' رزرو تأیید شد. جزئیات را زیر برنامه ببین.';
    });
  };
  $('reviewDialog').showModal();
});

function renderHome(){
  const openTasks=state.tasks.filter(x=>x.status!=='done').sort((a,b)=>{
    if(!a.due_at&&!b.due_at)return 0;if(!a.due_at)return 1;if(!b.due_at)return -1;return new Date(a.due_at)-new Date(b.due_at);
  });
  $('shortcutTaskCount').textContent=fa(openTasks.length);
  $('shortcutFileCount').textContent=fa(state.materials.length+state.resources.length);
  $('shortcutNoteCount').textContent=fa(state.notes.length);
  $('dashboardDate').textContent=new Intl.DateTimeFormat('fa-IR',{weekday:'long',day:'numeric',month:'long'}).format(new Date());
  if($('dashboardGreeting'))$('dashboardGreeting').textContent=state.profileName?`سلام، ${state.profileName}`:'سلام، امروز چه خبر؟';
  const upcoming=openTasks.slice(0,5);
  $('upcomingTasks').innerHTML=upcoming.length?upcoming.map(taskHTML).join(''):'<div class="empty">در حال حاضر تمرین بازی برای پیگیری وجود ندارد.</div>';
  bindTaskChecks();bindTaskDetails();
  $('homeCourses').innerHTML=state.courses.length?state.courses.slice(0,8).map(c=>`<button type="button" class="course-mini" data-home-course="${c.id}"><span class="course-dot" style="background:${esc(c.color)}"></span><b>${esc(c.name)}</b><small>${fa(state.tasks.filter(t=>t.course_id===c.id&&t.status!=='done').length)} کار باز</small><span class="course-mini-arrow">←</span></button>`).join(''):'<div class="empty">هنوز درسی اضافه نکرده‌ای.</div>';
  document.querySelectorAll('[data-home-course]').forEach(b=>b.onclick=()=>{showPage('tasks');$('taskCourseFilter').value=b.dataset.homeCourse;renderTasks()});
  renderTodaySchedule();renderHomeFood();updateReminderBadge();window.renderFocus?.();
}

function taskHTML(t){const isDone=t.status==='done';return `<div class="task-row"><input class="task-check" type="checkbox" data-task-check="${t.id}" ${isDone?'checked':''}><div class="task-main"><b style="${isDone?'text-decoration:line-through;color:#9ba2b1':''}">${esc(t.title)}</b><small>${esc(t.course_name||'بدون درس')} · ${esc((t.source==='moodle'||t.source==='aut_moodle')?'سامانه دانشگاه':'دستی')}</small></div><span class="due ${isOverdue(t.due_at)&&!isDone?'overdue':''}">${esc(dateLabel(t.due_at))}</span><span class="countdown ${isOverdue(t.due_at)&&!isDone?'overdue':''}">${esc(remainingLabel(t.due_at,t.status))}</span><button class="small-btn" data-task-details="${t.id}">جزئیات</button></div>`}
function bindTaskChecks(){document.querySelectorAll('[data-task-check]').forEach(el=>el.addEventListener('change',async()=>{await api('/api/tasks/'+el.dataset.taskCheck,{method:'PATCH',body:JSON.stringify({status:el.checked?'done':'todo'})});await loadAll();if($('page-tasks').classList.contains('active'))renderTasks()}));}
function taskCardHTML(t){
  const files=Array.isArray(t.attachments)?t.attachments:[];
  const description=String(t.description||'').replace(/\n?لینک در سامانه دانشگاه:\s*https:\/\/courses\.aut\.ac\.ir\/[^\n]*/g,'').replace(/\n?موعد درج‌شده در سایت:\s*[^\n]*/g,'').trim();
  const fileLinks=files.length?files.map(file=>`<a class="task-file-chip" href="${esc(file.url)}" target="_blank" rel="noopener noreferrer" title="باز کردن فایل در Moodle"><span>▤</span>${esc(file.title||'فایل ضمیمه')}</a>`).join(''):'<span class="no-attachments">فایلی برای این تمرین شناسایی نشده است.</span>';
  const isDone=t.status==='done';
  return `<article class="task-card"><div class="task-card-top"><input class="task-check" type="checkbox" data-task-check="${t.id}" ${isDone?'checked':''}><div class="task-main"><b>${esc(t.title)}</b><small>${esc(t.course_name||'بدون درس')} · ${esc((t.source==='moodle'||t.source==='aut_moodle')?'سامانه دانشگاه':'دستی')}</small></div><div class="task-deadline"><span class="due ${isOverdue(t.due_at)&&!isDone?'overdue':''}">${esc(dateLabel(t.due_at))}</span><span class="countdown ${isOverdue(t.due_at)&&!isDone?'overdue':''} ">${esc(remainingLabel(t.due_at,t.status))}</span></div></div><div class="task-card-description ${description?'':'muted'}">${description?esc(description.slice(0,320))+(description.length>320?'…':''):'توضیحی برای این تمرین ثبت نشده است.'}</div><div class="task-card-files"><b>فایل‌ها (${fa(files.length)})</b><div class="task-file-list">${fileLinks}</div></div><div class="task-card-actions"><select class="status-select" data-task-status="${t.id}"><option value="todo" ${t.status==='todo'?'selected':''}>انجام‌نشده</option><option value="doing" ${t.status==='doing'?'selected':''}>در حال انجام</option><option value="done" ${t.status==='done'?'selected':''}>انجام‌شده</option></select><button class="small-btn" data-task-details="${t.id}">توضیحات کامل</button><button class="small-btn" data-task-delete="${t.id}">حذف</button></div></article>`;
}
function bindTaskDetails(){document.querySelectorAll('[data-task-details]').forEach(b=>b.onclick=()=>openTaskDetails(Number(b.dataset.taskDetails)));}
function renderTasks(){const f=$('taskFilter').value,course=$('taskCourseFilter').value;const arr=state.tasks.filter(t=>(f==='all'||t.status===f)&&(course==='all'||String(t.course_id||'')===course));$('allTasks').innerHTML=arr.length?arr.map(taskCardHTML).join(''):'<div class="empty">موردی برای نمایش وجود ندارد.</div>';bindTaskChecks();bindTaskDetails();document.querySelectorAll('[data-task-status]').forEach(s=>s.onchange=async()=>{await api('/api/tasks/'+s.dataset.taskStatus,{method:'PATCH',body:JSON.stringify({status:s.value})});await loadAll();renderTasks()});document.querySelectorAll('[data-task-delete]').forEach(b=>b.onclick=async()=>{if(confirm('این تمرین حذف شود؟')){await api('/api/tasks/'+b.dataset.taskDelete,{method:'DELETE'});await loadAll();renderTasks()}})}
function openTaskDetails(taskId){const t=state.tasks.find(x=>x.id===taskId);if(!t)return;const files=Array.isArray(t.attachments)?t.attachments:[];$('taskDetailTitle').textContent=t.title;$('taskDetailMeta').textContent=[t.course_name||'بدون درس',dateLabel(t.due_at)].join(' · ');$('taskDetailCountdown').textContent=remainingLabel(t.due_at,t.status);$('taskDetailCountdown').className='detail-countdown '+(isOverdue(t.due_at)&&t.status!=='done'?'overdue':'');$('taskDetailDescription').textContent=(t.description||'توضیحی برای این تمرین ثبت نشده است.').replace(/\n?لینک در سامانه دانشگاه:\s*https:\/\/courses\.aut\.ac\.ir\/[^\n]*/g,'').replace(/\n?موعد درج‌شده در سایت:\s*[^\n]*/g,'').trim()||'توضیحی برای این تمرین ثبت نشده است.';$('taskDetailFiles').innerHTML=files.length?files.map(f=>`<a class="attachment-item" href="${esc(f.url)}" target="_blank" rel="noopener noreferrer"><span class="file-icon">▤</span><span>${esc(f.title||'فایل ضمیمه')}</span><span class="attachment-open">باز کردن ↗</span></a>`).join(''):'<div class="empty">در اطلاعات دریافت‌شده، فایل ضمیمه‌ای برای این تمرین وجود ندارد.</div>';$('taskDetailSource').href=(t.description||'').match(/https:\/\/courses\.aut\.ac\.ir\/[^\s]+/)?.[0]||'#';$('taskDetailSource').style.display=$('taskDetailSource').href==='#'?'none':'inline-flex';$('taskDetailDialog').showModal();}
$('closeTaskDetail').onclick=$('closeTaskDetail2').onclick=()=>$('taskDetailDialog').close();
function jalaliParts(date){
  const parts=new Intl.DateTimeFormat('en-US-u-ca-persian-nu-latn',{year:'numeric',month:'numeric',day:'numeric'}).formatToParts(date);
  const pick=t=>Number(parts.find(p=>p.type===t)?.value||0);
  return {year:pick('year'),month:pick('month'),day:pick('day')};
}
function findJalaliMonthStart(anchor){
  const target=jalaliParts(anchor);const start=new Date(anchor.getFullYear(),anchor.getMonth(),anchor.getDate()-35,12,0,0);
  for(let i=0;i<72;i++){const d=new Date(start);d.setDate(start.getDate()+i);const p=jalaliParts(d);if(p.year===target.year&&p.month===target.month&&p.day===1)return d;}
  return new Date(anchor.getFullYear(),anchor.getMonth(),1,12,0,0);
}
function renderCalendar(){
  if(!$('calendarDays'))return;
  const first=findJalaliMonthStart(state.calendarAnchor);const jp=jalaliParts(first);
  $('calendarMonthTitle').textContent=new Intl.DateTimeFormat('fa-IR-u-ca-persian',{year:'numeric',month:'long'}).format(first);
  const offset=(first.getDay()+1)%7;const monthTasks=state.tasks.filter(t=>taskDateKey(t));
  const monthDates=[];let d=new Date(first);for(let i=0;i<32;i++){const p=jalaliParts(d);if(p.year!==jp.year||p.month!==jp.month)break;monthDates.push(new Date(d));d.setDate(d.getDate()+1);}
  const cells=[];for(let i=0;i<offset;i++)cells.push('<div class="calendar-empty"></div>');
  const todayKey=dateKey(new Date());
  for(const day of monthDates){
    const key=dateKey(day),dayTasks=monthTasks.filter(t=>taskDateKey(t)===key),dayEvents=eventsForDate(day);
    const isToday=key===todayKey,selected=key===(state.calendarSelectedKey||todayKey);
    const items=[...dayTasks.map(t=>({kind:'task',id:t.id,title:t.title,done:t.status==='done',sortAt:t.due_at?new Date(t.due_at).getTime():0})),...dayEvents.map(e=>({kind:'event',id:e.id,title:e.title,done:false,sortAt:e.occurrenceStart.getTime()}))].sort((a,b)=>a.sortAt-b.sortAt);
    const openCount=dayTasks.filter(t=>t.status!=='done').length+dayEvents.length;
    const preview=items.slice(0,4).map(it=>`<span class="calendar-day-item ${it.kind==='event'?'event':'task'} ${it.done?'done':''}" title="${esc(it.title)}"><i class="calendar-dot ${it.kind==='event'?'event-dot':''} ${it.done?'done':''}"></i><span>${esc(it.title)}</span></span>`).join('');
    const more=items.length>4?`<small class="calendar-more">+ ${fa(items.length-4)} مورد دیگر</small>`:'';
    cells.push(`<button class="calendar-day ${isToday?'today':''} ${selected?'selected':''} ${items.length?'has-events':''}" data-calendar-day="${key}" aria-label="${esc(dateOnlyLabel(day))}؛ ${fa(items.length)} مورد"><span class="calendar-day-number">${fa(jalaliParts(day).day)}</span><span class="calendar-day-items">${preview}${more}</span>${openCount?`<span class="calendar-day-open">${fa(openCount)} مورد باز</span>`:''}</button>`);
  }
  while(cells.length%7)cells.push('<div class="calendar-empty"></div>');
  $('calendarDays').innerHTML=cells.join('');
  if(!state.calendarSelectedKey)state.calendarSelectedKey=todayKey;
  if(!monthDates.some(x=>dateKey(x)===state.calendarSelectedKey))state.calendarSelectedKey=dateKey(first);
  const selectedDate=parseDateKey(state.calendarSelectedKey);
  $('calendarSelectedTitle').textContent='برنامه '+dateOnlyLabel(selectedDate);
  const selectedTasks=state.tasks.filter(t=>taskDateKey(t)===state.calendarSelectedKey).sort((a,b)=>new Date(a.due_at)-new Date(b.due_at));
  const selectedEvents=eventsForDate(selectedDate);
  const taskRows=selectedTasks.map(t=>`<div class="task-row calendar-task-row"><div class="task-main"><b>${esc(t.title)}</b><small>${esc(t.course_name||'بدون درس')} · ${esc(dateLabel(t.due_at))}</small></div><span class="countdown ${isOverdue(t.due_at)&&t.status!=='done'?'overdue':''}">${esc(remainingLabel(t.due_at,t.status))}</span><button class="small-btn" data-task-details="${t.id}">جزئیات</button></div>`);
  const eventRows=selectedEvents.map(e=>`<div class="calendar-event-row"><div class="event-color" style="background:${esc(e.color||'#8b80f8')}"></div><div class="task-main"><b>${esc(e.title)}</b><small>${esc(e.occurrenceStart.toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit'}))} تا ${esc(e.occurrenceEnd.toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit'}))} · ${esc(e.course_name||'رویداد شخصی')} · ${recurrenceLabel(e.recurrence)}</small>${e.location?`<small>${esc(e.location)}</small>`:''}</div><button class="small-btn" data-event-delete="${e.id}">حذف</button></div>`);
  $('calendarSelectedTasks').innerHTML=(taskRows.length||eventRows.length)?[...taskRows,...eventRows].join(''):'<div class="empty">برای این روز تمرین یا رویدادی ثبت نشده است.</div>';
  document.querySelectorAll('[data-calendar-day]').forEach(b=>b.onclick=()=>{state.calendarSelectedKey=b.dataset.calendarDay;renderCalendar()});bindTaskDetails();bindEventDelete();
}
$('calendarPrev').onclick=()=>{const first=findJalaliMonthStart(state.calendarAnchor);state.calendarAnchor=new Date(first);state.calendarAnchor.setDate(first.getDate()-1);renderCalendar()};
$('calendarNext').onclick=()=>{const first=findJalaliMonthStart(state.calendarAnchor);state.calendarAnchor=new Date(first);state.calendarAnchor.setDate(first.getDate()+40);renderCalendar()};
$('calendarToday').onclick=()=>{state.calendarAnchor=new Date();state.calendarSelectedKey=dateKey(new Date());renderCalendar()};
$('calendarAddTask').onclick=()=>openTask();
$('calendarAddEvent').onclick=()=>openEvent(state.calendarSelectedKey||dateKey(new Date()));

$('scheduleModeDay').onclick=()=>{state.scheduleMode='day';renderSchedule()};
$('scheduleModeWeek').onclick=()=>{state.scheduleMode='week';renderSchedule()};
$('scheduleDateSelect').onchange=renderSchedule;
$('addScheduleSession').onclick=()=>{$('scheduleForm').reset();$('scheduleDay').value=String(weekdayIndex(parseDateKey($('scheduleDateSelect').value||dateKey(new Date()))));$('scheduleStart').value='08:00';$('scheduleEnd').value='09:30';$('scheduleType').value='normal';$('scheduleDialog').showModal()};
$('scheduleForm').onsubmit=async e=>{if(e.submitter?.value==='cancel')return;e.preventDefault();const body={title:$('scheduleTitle').value,course_id:$('scheduleCourse').value?Number($('scheduleCourse').value):null,day_of_week:Number($('scheduleDay').value),start_time:$('scheduleStart').value,end_time:$('scheduleEnd').value,instructor:$('scheduleInstructor').value,location:$('scheduleLocation').value,session_type:$('scheduleType').value,notes:$('scheduleNotes').value};if(body.end_time<=body.start_time){toast('ساعت پایان باید بعد از ساعت شروع باشد');return;}try{await api('/api/schedule',{method:'POST',body:JSON.stringify(body)});$('scheduleDialog').close();state.schedule=await api('/api/schedule');renderSchedule();renderTodaySchedule();toast('کلاس هفتگی اضافه شد')}catch(e){toast(e.message)}};
function openEvent(baseDateKey=dateKey(new Date())){
  $('eventForm').reset();const base=parseDateKey(baseDateKey),now=new Date();
  let start=baseDateKey===dateKey(now)?new Date(now.getFullYear(),now.getMonth(),now.getDate(),now.getHours()+1,0,0,0):new Date(base.getFullYear(),base.getMonth(),base.getDate(),10,0,0,0);
  if(start<now){start=new Date(now.getFullYear(),now.getMonth(),now.getDate(),now.getHours()+1,0,0,0)}
  const end=new Date(start.getTime()+3600000);
  $('eventStart').value=datetimeLocalValue(start);$('eventEnd').value=datetimeLocalValue(end);$('eventCourse').value='';$('eventRecurrence').value='none';$('eventRepeatUntilWrap').hidden=true;$('eventRepeatUntil').value='';$('eventDialog').showModal();
}
$('addCalendarEvent').onclick=()=>openEvent($('scheduleDateSelect').value||dateKey(new Date()));
$('eventRecurrence').onchange=()=>{$('eventRepeatUntilWrap').hidden=$('eventRecurrence').value==='none';if(!$('eventRepeatUntil').value){const d=new Date($('eventStart').value||Date.now());d.setMonth(d.getMonth()+3);$('eventRepeatUntil').value=dateKey(d)}};
$('eventStart').onchange=()=>{if($('eventStart').value){const s=new Date($('eventStart').value),end=new Date($('eventEnd').value);if(!end||end<=s){s.setHours(s.getHours()+1);$('eventEnd').value=datetimeLocalValue(s)}if($('eventRecurrence').value!=='none'&&$('eventRepeatUntil').value<$('eventStart').value.slice(0,10))$('eventRepeatUntil').value=$('eventStart').value.slice(0,10)}};
$('eventForm').onsubmit=async e=>{if(e.submitter?.value==='cancel')return;e.preventDefault();const start=$('eventStart').value,end=$('eventEnd').value,recurrence=$('eventRecurrence').value,until=$('eventRepeatUntil').value;if(!start||!end||new Date(end)<=new Date(start)){toast('زمان پایان باید بعد از زمان شروع باشد');return;}if(recurrence!=='none'&&(!until||until<start.slice(0,10))){toast('تاریخ پایان تکرار را درست انتخاب کن');return;}const body={title:$('eventTitle').value,course_id:$('eventCourse').value?Number($('eventCourse').value):null,starts_at:start,ends_at:end,location:$('eventLocation').value,description:$('eventDescription').value,recurrence,recurrence_until:recurrence==='none'?null:until};try{await api('/api/events',{method:'POST',body:JSON.stringify(body)});$('eventDialog').close();await loadAll();renderSchedule();renderCalendar();renderTodaySchedule();toast('رویداد ذخیره شد')}catch(err){toast(err.message)}};
$('saveReminderSettings').onclick=async()=>{const offsets=[...document.querySelectorAll('.reminder-options input:checked')].map(x=>Number(x.value));try{const r=await api('/api/reminder-settings',{method:'PUT',body:JSON.stringify({offsets})});state.reminderOffsets=r.offsets;toast('زمان‌بندی اعلان‌ها ذخیره شد');await checkReminders()}catch(e){toast(e.message)}};
$('enableNotifications').onclick=async()=>{const status=$('notificationPermissionStatus');if(!('Notification' in window)){status.textContent='این مرورگر اعلان دسکتاپ را پشتیبانی نمی‌کند.';return;}const permission=await Notification.requestPermission();status.textContent=permission==='granted'?'اعلان دسکتاپ فعال شد.':permission==='denied'?'مجوز اعلان رد شده؛ از تنظیمات سایت در Chrome آن را فعال کن.':'مجوز اعلان هنوز داده نشده است.';if(permission==='granted')await checkReminders()};
$('readAllReminders').onclick=async()=>{await api('/api/reminders/read-all',{method:'POST'});state.reminders=await api('/api/reminders');renderNotifications();updateReminderBadge();toast('همه اعلان‌ها خوانده شدند')};
$('checkRemindersNow').onclick=checkReminders;
function renderCourses(){$('coursesGrid').innerHTML=state.courses.length?state.courses.map(c=>`<div class="course-card"><div class="course-card-head"><span class="course-dot" style="background:${esc(c.color)}"></span><h3>${esc(c.name)}</h3></div><p>${esc(c.code||'بدون کد')}</p><div class="card-actions"><button class="small-btn" data-course-task="${c.id}">تمرین‌های درس</button><button class="small-btn" data-course-delete="${c.id}">حذف درس</button></div></div>`).join(''):'<div class="empty">برای شروع، درس‌هایت را اضافه کن.</div>';document.querySelectorAll('[data-course-task]').forEach(b=>b.onclick=()=>{showPage('tasks');$('taskCourseFilter').value=b.dataset.courseTask;renderTasks()});document.querySelectorAll('[data-course-delete]').forEach(b=>b.onclick=async()=>{if(confirm('درس حذف شود؟ فایل‌ها و تمرین‌های مرتبط باقی می‌مانند اما از درس جدا می‌شوند.')){await api('/api/courses/'+b.dataset.courseDelete,{method:'DELETE'});await loadAll();renderCourses()}})}
function extName(n){return (n.split('.').pop()||'FILE').toUpperCase().slice(0,4)}
function renderMaterials(){const kind=$('fileKindFilter').value,course=$('fileCourseFilter').value;const arr=state.materials.filter(m=>(kind==='all'||m.kind===kind)&&(course==='all'||String(m.course_id||'')===course));$('materialsGrid').innerHTML=arr.length?arr.map(m=>`<div class="material-card"><div class="material-head"><div class="file-icon">${esc(extName(m.filename))}</div><div style="min-width:0"><h3>${esc(m.title)}</h3><p>${esc(m.course_name||'بدون درس')} · ${esc({assignment:'تمرین',lecture:'جزوه',presentation:'ارائه',other:'سایر'}[m.kind]||'سایر')}</p></div></div><div class="material-meta">${(m.size/1024).toFixed(0)} KB · ${esc(dateLabel(m.uploaded_at))}</div><div class="material-actions"><a class="small-btn" href="/files/${encodeURIComponent(m.stored_name)}" target="_blank">باز کردن / دانلود</a><button class="small-btn" data-summarize="${m.id}">خلاصه با Ollama</button><button class="small-btn" data-material-delete="${m.id}">حذف</button></div></div>`).join(''):'<div class="empty">هنوز فایلی به‌صورت محلی بارگذاری نکرده‌ای.</div>';const remote=state.resources.filter(r=>course==='all'||String(r.course_id||'')===course);$('resourcesGrid').innerHTML=remote.length?remote.map(r=>`<div class="material-card"><div class="material-head"><div class="file-icon">↗</div><div style="min-width:0"><h3>${esc(r.title)}</h3><p>${esc(r.course_name||'بدون درس')} · ${esc({presentation:'ارائه',lecture:'منبع درس',resource:'منبع درس',file:'فایل',folder:'پوشه'}[r.kind]||'منبع Moodle')}</p></div></div><div class="material-actions"><a class="small-btn" href="${esc(r.url)}" target="_blank" rel="noopener">باز کردن در Moodle</a></div></div>`).join(''):'<div class="empty">هنوز لینکی از Moodle استخراج نشده است.</div>';document.querySelectorAll('[data-material-delete]').forEach(b=>b.onclick=async()=>{if(confirm('فایل از برنامه حذف شود؟')){await api('/api/materials/'+b.dataset.materialDelete,{method:'DELETE'});await loadAll();renderMaterials()}});document.querySelectorAll('[data-summarize]').forEach(b=>b.onclick=async()=>{b.disabled=true;b.textContent='در حال خلاصه‌سازی…';try{await api('/api/materials/'+b.dataset.summarize+'/summarize',{method:'POST'});await loadAll();toast('خلاصه در بخش یادداشت‌ها ذخیره شد')}catch(e){toast(e.message)}finally{b.disabled=false;b.textContent='خلاصه با Ollama'}})}
function renderNotes(){const kind=$('noteKindFilter').value,course=$('noteCourseFilter').value;const arr=state.notes.filter(n=>(kind==='all'||n.kind===kind)&&(course==='all'||String(n.course_id||'')===course));$('notesGrid').innerHTML=arr.length?arr.map(n=>`<article class="note-card" data-note-edit="${n.id}"><span class="note-type">${esc({note:'یادداشت شخصی',lesson_summary:'خلاصه درس',presentation_summary:'خلاصه ارائه'}[n.kind]||'یادداشت')}</span><h3>${esc(n.title)}</h3><p>${esc(n.content||'متن خالی')}</p><div class="note-foot"><span>${esc(n.course_name||'بدون درس')}</span><span>${esc(dateLabel(n.updated_at))}</span></div></article>`).join(''):'<div class="empty">یادداشت یا خلاصه‌ای ثبت نشده است.</div>';document.querySelectorAll('[data-note-edit]').forEach(card=>card.onclick=()=>openNote(state.notes.find(n=>n.id==card.dataset.noteEdit)))}
function openNote(n=null){state.editingNote=n?.id||null;$('noteDialogTitle').textContent=n?'ویرایش یادداشت':'یادداشت جدید';$('noteTitle').value=n?.title||'';$('noteKind').value=n?.kind||'note';$('noteCourse').value=n?.course_id||'';$('noteContent').value=n?.content||'';$('noteDialog').showModal()}
function openTask(){ $('taskForm').reset();$('taskCourse').value='';$('taskDialog').showModal() }
$('quickAdd').onclick=$('addTask').onclick=$('homeAddTask').onclick=openTask;
$('homeAddNote').onclick=()=>openNote();
$('homeUploadFile').onclick=()=>$('fileInput').click();
$('taskForm').onsubmit=async e=>{if(e.submitter?.value==='cancel')return;e.preventDefault();try{await api('/api/tasks',{method:'POST',body:JSON.stringify({title:$('taskTitle').value,course_id:$('taskCourse').value?Number($('taskCourse').value):null,due_at:$('taskDue').value||null,description:$('taskDescription').value})});$('taskDialog').close();await loadAll();if($('page-tasks').classList.contains('active'))renderTasks();toast('تمرین ثبت شد')}catch(e){toast(e.message)}};
$('addCourse').onclick=()=>{$('courseForm').reset();$('courseColor').value='#64748b';$('courseDialog').showModal()};
$('courseForm').onsubmit=async e=>{if(e.submitter?.value==='cancel')return;e.preventDefault();try{await api('/api/courses',{method:'POST',body:JSON.stringify({name:$('courseName').value,code:$('courseCode').value,color:$('courseColor').value})});$('courseDialog').close();await loadAll();renderCourses();toast('درس اضافه شد')}catch(e){toast(e.message)}};
$('addNote').onclick=()=>openNote();
$('noteForm').onsubmit=async e=>{if(e.submitter?.value==='cancel')return;e.preventDefault();const body={title:$('noteTitle').value,kind:$('noteKind').value,course_id:$('noteCourse').value?Number($('noteCourse').value):null,content:$('noteContent').value};try{await api(state.editingNote?'/api/notes/'+state.editingNote:'/api/notes',{method:state.editingNote?'PUT':'POST',body:JSON.stringify(body)});$('noteDialog').close();await loadAll();renderNotes();toast('یادداشت ذخیره شد')}catch(e){toast(e.message)}};
$('noteKindFilter').onchange=renderNotes;$('noteCourseFilter').onchange=renderNotes;$('taskFilter').onchange=renderTasks;$('taskCourseFilter').onchange=renderTasks;$('fileKindFilter').onchange=renderMaterials;$('fileCourseFilter').onchange=renderMaterials;
$('uploadButton').onclick=()=>$('fileInput').click();$('dropZone').onclick=()=>$('fileInput').click();$('fileInput').onchange=()=>{state.selectedFiles=[...$('fileInput').files];if(state.selectedFiles.length){$('selectedFiles').textContent=state.selectedFiles.map(f=>f.name).join('، ');$('materialTitle').value=state.selectedFiles.length===1?state.selectedFiles[0].name.replace(/\.[^.]+$/,''):'';$('uploadDialog').showModal()}};
$('dropZone').ondragover=e=>{e.preventDefault();$('dropZone').style.background='#f8f7ff'};$('dropZone').ondragleave=()=>$('dropZone').style.background='';$('dropZone').ondrop=e=>{e.preventDefault();$('dropZone').style.background='';state.selectedFiles=[...e.dataTransfer.files];if(state.selectedFiles.length){$('selectedFiles').textContent=state.selectedFiles.map(f=>f.name).join('، ');$('materialTitle').value=state.selectedFiles.length===1?state.selectedFiles[0].name.replace(/\.[^.]+$/,''):'';$('uploadDialog').showModal()}};
$('uploadForm').onsubmit=async e=>{if(e.submitter?.value==='cancel')return;e.preventDefault();const btn=$('saveUpload');btn.disabled=true;try{for(const f of state.selectedFiles){const fd=new FormData();fd.append('file',f);fd.append('title',state.selectedFiles.length===1?$('materialTitle').value:f.name.replace(/\.[^.]+$/,''));fd.append('kind',$('materialKind').value);fd.append('course_id',$('materialCourse').value);await api('/api/materials',{method:'POST',body:fd})}$('uploadDialog').close();$('fileInput').value='';state.selectedFiles=[];await loadAll();renderMaterials();toast('فایل‌ها ذخیره شدند')}catch(e){toast(e.message)}finally{btn.disabled=false}};
const accountAction=(action,body)=>postLocal('/api/profile/university/'+action,body);
function accountState(name){
  window.connectionLabel?.(name);
  $('autName').value=name||'';
  $('autSecret').value='';
  $('autSecret').placeholder=name?'برای تغییر رمز، رمز جدید را وارد کن':'';
  $('forgetAut').hidden=!name;
  $('autStatus').textContent=name?'اتصال موقت فعال است.':'اتصال دانشگاه فعال نیست.';
}
async function accountInfo(){
  if($('onlineStatus')) api('/api/online/status').then(s=>{$('onlineStatus').textContent=(s.mode==='hosted'?'حالت سرور · PostgreSQL':'حالت شخصی · SQLite')+' · رزرو پس‌زمینه: '+(s.scheduler_running?'آماده':'متوقف')}).catch(()=>{});
  try{
    const info=await accountAction('status');
    if($('autName').value||$('autSecret').value)return;
    accountState(info.username);
    if(info.expires_at) $('autStatus').textContent='اتصال موقت تا '+new Date(info.expires_at*1000).toLocaleString('fa-IR')+' معتبر است.';
    if(!info.available){
      window.connectionLabel?.(null);
      $('autStatus').textContent='اتصال دانشگاه روی این سرور فعال نیست.';
      for(const id of ['autName','autSecret','saveAut','foodRefresh','syncCourses'])$(id).disabled=true;
    }
  }catch(e){$('autStatus').textContent=e.message; if($('connectionInfo'))$('connectionInfo').textContent='بررسی اتصال دانشگاه ناموفق بود'}
}
async function accountChange(forget){
  if(foodBusy||$('saveAut').disabled)return;
  $('saveAut').disabled=$('forgetAut').disabled=true;
  $('autStatus').textContent='در حال انجام…';
  let saved=false;
  try{
    if(forget){
      await accountAction('forget');
      accountState('');
      $('autStatus').textContent='اتصال این نشست قطع شد.';
    }else{
      const data=await accountAction('save',{username:$('autName').value.trim(),password:$('autSecret').value,consent:$('autConsent').checked});
      accountState(data.username);
      window.backgroundMenu?.(true);
      saved=true;
      $('autStatus').textContent='اطلاعات موقت دریافت شد. اعتبار هنگام دریافت منو یا درس‌ها بررسی می‌شود.'+(data.expires_at?' پایان اتصال: '+new Date(data.expires_at*1000).toLocaleString('fa-IR'):'');
    }
  }catch(e){$('autStatus').textContent=(saved?'حساب ذخیره شد. ':'')+e.message}
  finally{$('autSecret').value='';$('saveAut').disabled=$('forgetAut').disabled=false}
}
$('autForm').onsubmit=e=>{e.preventDefault();accountChange(false)};
$('forgetAut').onclick=()=>{if(confirm('اتصال دانشگاه در این نشست قطع شود؟'))accountChange(true)};

async function loadProfile(){
  accountInfo();
  try{const profile=await api('/api/profile');state.profileName=profile.display_name||'';if($('profileDisplayName'))$('profileDisplayName').value=state.profileName;renderProfile();}catch(error){console.warn('Profile could not be loaded:',error)}
}
function renderProfile(){
  if($('profileDisplayName')&&document.activeElement!==$('profileDisplayName'))$('profileDisplayName').value=state.profileName||'';
  if($('profileStatus'))$('profileStatus').textContent=state.profileName?`نام فعلی در داشبورد: ${state.profileName}`:'هنوز نام نمایشی تنظیم نشده است.';
}
$('saveProfile')?.addEventListener('click',async()=>{
  const name=$('profileDisplayName').value.trim();
  if(!name){toast('نام نمایشی را وارد کن');return;}
  try{const result=await api('/api/profile',{method:'PUT',body:JSON.stringify({display_name:name})});state.profileName=result.display_name||'';renderProfile();renderHome();toast('پروفایل ذخیره شد');}catch(error){toast(error.message)}
});

async function getSettings(){const prefs=await api('/api/reminder-settings');state.reminderOffsets=prefs.offsets||[7,3,1,0];document.querySelectorAll('.reminder-options input').forEach(x=>x.checked=state.reminderOffsets.includes(Number(x.value)));if($('notificationPermissionStatus'))$('notificationPermissionStatus').textContent=('Notification' in window)?(Notification.permission==='granted'?'اعلان دسکتاپ فعال است.':Notification.permission==='denied'?'مجوز اعلان در Chrome مسدود شده است.':'برای اعلان دسکتاپ، مجوز بده.'):'اعلان دسکتاپ در این مرورگر پشتیبانی نمی‌شود.'}
$('todayLabel').textContent=new Intl.DateTimeFormat('fa-IR',{weekday:'long',day:'numeric',month:'long'}).format(new Date());
setInterval(()=>{if($('page-home').classList.contains('active'))renderHome();if($('page-tasks').classList.contains('active'))renderTasks();if($('page-calendar').classList.contains('active'))renderCalendar();if($('page-home').classList.contains('active'))renderHomeFood();checkReminders()},60000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkReminders()});
document.querySelectorAll('[data-close-dialog]').forEach(button=>button.onclick=()=>button.closest('dialog').close());
$('logoutAll').onclick=async()=>{
  if(foodBusy)return toast('تا پایان عملیات صبر کن.');
  if(!confirm('از حساب یونی‌دسک در تمام دستگاه‌ها خارج می‌شوی. ادامه می‌دهی؟'))return;
  try{await api('/api/me/logout-all',{method:'POST'});window.UDOffline?.clear(); location.replace('/')}catch(e){toast(e.message)}
};
$('logout').onclick=async()=>{
  if(foodBusy)return toast('تا پایان عملیات صبر کن.');
  try{await api('/auth/logout',{method:'POST'});window.UDOffline?.clear(); location.replace('/')}catch(e){toast(e.message)}
};
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
bootUniDesk().catch(e=>{console.error('UniDesk boot error:',e);showBootStatus('UniDesk نتوانست راه‌اندازی شود',e.message||'خطای نامشخص در اتصال به سرور محلی',true)});
