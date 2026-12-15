(()=>{
let book=new Map(), active=null, editing='', saving=false, revision=0;
const dialog=$('dishDialog');
const normalize=s=>String(s).normalize('NFKC').replaceAll('ك','ک').replaceAll('ي','ی').replace(/[\s\u200cـ]/g,'').toLowerCase();
const fmt=t=>new Date(t).toLocaleString('fa-IR',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Tehran'});
function drawList(){
  const query=normalize($('dishSearch').value),mine=$('myDishes').checked;
  const items=Array.from(book.values()).filter(f=>(!mine||f.comments.length)&&
    (normalize(f.name).includes(query)||f.comments.some(c=>normalize(c.body).includes(query))));
  items.sort((a,b)=>(b.comments[0]?.modified||0)-(a.comments[0]?.modified||0)||a.name.localeCompare(b.name,'fa'));
  $('dishCount').textContent=fa(book.size)+' غذا · '+fa([...book.values()].filter(x=>x.comments.length).length)+' دارای نظر';
  $('dishResults').innerHTML=items.map(f=>`<button type="button" data-comment="${f.key}"><b>${esc(f.name)}</b><span>${f.comments.length?fa(f.comments.length)+' نظر':'＋ نظر'}</span>${f.comments.length?'<small>'+esc(f.comments[0].body)+'</small>':''}</button>`).join('')||'<p>غذایی با این مشخصات پیدا نشد.</p>';
}
window.refreshBook=async()=>{
  const current=++revision;
  try{
    const data=await api('/api/food/catalog');
    if(current!==revision)return;
    book=new Map(data.foods.map(f=>[f.key,f]));
    drawList();
  }catch(e){$('dishCount').textContent='بارگذاری نشد؛ برای تلاش دوباره فهرست را باز کن.';return false}
  return true;
};
window.dishButton=x=>{
  if(!x.dish_key)return '';
  const c=book.get(x.dish_key)?.comments||[];
  return `<button class="dishNote" type="button" data-comment="${esc(x.dish_key)}" aria-label="نظر خصوصی برای ${esc(x.food_name)}">${c.length?'<small>'+esc(c[0].body)+'</small>'+fa(c.length)+' نظر من':'＋ نظر خصوصی'}</button>`;
};
function edit(c){
  editing=c?.id||'';
  $('dishText').value=c?.body||'';
  $('dishText').oninput();
  $('saveDish').textContent=editing?'ذخیرهٔ ویرایش':'ثبت نظر';
  $('cancelEdit').hidden=!editing;
}
function comments(){
  const entry=book.get(active);
  $('dishTitle').textContent=entry?.name||'نظرهای من';
  $('commentList').innerHTML=(entry?.comments||[]).map(c=>`<article><p>${esc(c.body)}</p><div class="ud-line"><small>${fmt(c.modified)}${c.modified!==c.created?' · ویرایش شده':''}</small><div><button class="text-btn" data-edit-note="${c.id}">ویرایش</button><button class="text-btn" data-del-note="${c.id}">حذف</button></div></div></article>`).join('')||'<small>هنوز نظری برای این غذا ننوشتی.</small>';
}
$('dishText').oninput=()=>$('dishLen').textContent=fa($('dishText').value.length)+' / ۱٬۰۰۰';
$('cancelEdit').onclick=()=>edit();
$('dishSearch').oninput=drawList;
$('myDishes').onchange=drawList;
$('dishBook').ontoggle=()=>{if($('dishBook').open)refreshBook()};
$('page-food').addEventListener('click',async e=>{
  const b=e.target.closest('button[data-comment]');
  if(!b||dialog.open)return;
  const key=b.dataset.comment;
  if(!book.has(key))await refreshBook();
  if(!book.has(key))return toast('فهرست غذا در دسترس نیست.');
  active=key;edit();comments();$('dishNotice').textContent='';dialog.showModal();$('dishText').focus();
});
function mayClose(){return !saving&&(!$('dishText').value.trim()||confirm('نظر ذخیره نشده است. بسته شود؟'))}
dialog.oncancel=e=>{if(!mayClose())e.preventDefault()};
$('closeDish').onclick=()=>{if(mayClose())dialog.close()};
async function mutate(method,id){
  if(saving)return;
  const body=$('dishText').value.trim();
  if(method!=='DELETE'&&!body)return $('dishNotice').textContent='متن نظر را بنویس.';
  saving=true; $('dishForm').inert=true; $('commentList').inert=true;
  $('dishNotice').textContent='در حال ذخیره…';
  try{
    await api(id?'/api/food/comments/'+id:'/api/food/catalog/'+active+'/comments',
      {method,body:method==='DELETE'?undefined:JSON.stringify({body})});
    if(method!=='DELETE'||editing===id)edit();
    const ok=await refreshBook();
    $('dishNotice').textContent=ok?(method==='DELETE'?'نظر حذف شد.':'نظر ذخیره شد.'):'عملیات انجام شد. فهرست را دوباره بارگذاری کن.';
    if(ok){comments();renderFood()}
  }catch(e){$('dishNotice').textContent=e.message}
  finally{saving=false;$('dishForm').inert=false;$('commentList').inert=false}
}
$('dishForm').onsubmit=e=>{e.preventDefault();mutate(editing?'PUT':'POST',editing)};
$('commentList').onclick=e=>{
  const b=e.target.closest('button');
  if(!b||saving)return;
  const id=b.dataset.editNote;
  if(id){
    if($('dishText').value.trim()&&!confirm('متن فعلی جایگزین شود؟'))return;
    edit(book.get(active)?.comments.find(c=>c.id===id));$('dishText').focus();
  }else if(b.dataset.delNote&&confirm('این نظر حذف شود؟'))mutate('DELETE',b.dataset.delNote);
};
window.renderFocus=()=>{
  const now=new Date();
  const events=[...eventsForDate(now).map(e=>({title:e.title,start:e.occurrenceStart,end:e.occurrenceEnd})),
    ...state.schedule.filter(s=>s.day_of_week===weekdayIndex(now)).map(s=>({title:s.title,start:dateTimeOnDay(now,s.start_time),end:dateTimeOnDay(now,s.end_time)}))]
    .filter(x=>x.end>now).sort((a,b)=>a.start-b.start);
  const event=events[0], task=state.tasks.filter(t=>t.status!=='done'&&t.due_at&&new Date(t.due_at)>=now).sort((a,b)=>new Date(a.due_at)-new Date(b.due_at))[0];
  const picks=state.foodSelections.filter(x=>inWeek(x,foodWeekRange(0)));
  const booked=picks.filter(x=>x.is_official_reserved&&x.registration_message!=='checking_change').length;
  $('nextSession').textContent=event?.title||'برنامه‌ای باقی نمانده';
  $('nextTime').textContent=event?(event.start<=now?'در حال برگزاری':'شروع '+event.start.toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit'})):'مشاهدهٔ هفته';
  $('nextTask').textContent=task?.title||'مهلت پیش رو نداری';
  $('nextDue').textContent=task?dateLabel(task.due_at):'همهٔ تمرین‌ها';
  $('weekBooked').textContent=fa(booked)+' وعدهٔ قطعی';
  $('weekDraft').textContent=fa(picks.filter(x=>!x.is_official_reserved).length)+' پیش‌نویس · مشاهدهٔ غذاها';
};
let prefs, pending=false, nextTry=0;
const opts=[...document.querySelectorAll('[data-save-options]')];
const line=t=>{for(const id of ['homeSync','foodSyncLine'])$(id).textContent=t};
$('pingDay').innerHTML=weekDays.map((name,i)=>`<option value="${i}">${name}</option>`).join('');
$('pingHour').innerHTML=Array.from({length:24},(_,i)=>`<option value="${i}">${fa(i)}:۰۰</option>`).join('');
async function initialize(){
  opts.forEach(b=>b.disabled=true);
  try{
    prefs=await api('/api/food/options');
    $('syncAuto').checked=prefs.sync;$('weeklyPing').checked=prefs.remind;
    $('pingDay').value=prefs.weekday;$('pingHour').value=prefs.hour;$('urgentTask').checked=prefs.urgent;
    opts.forEach(b=>b.disabled=false);
  }catch(e){line(e.message)}
}
for(const btn of opts)btn.onclick=async()=>{
  opts.forEach(b=>b.disabled=true);
  try{
    const body=btn.closest('#page-food')?{...prefs,sync:$('syncAuto').checked,remind:$('weeklyPing').checked,weekday:+$('pingDay').value,hour:+$('pingHour').value}:{...prefs,urgent:$('urgentTask').checked};
    prefs=await api('/api/food/options',{method:'PUT',body:JSON.stringify(body)});
    toast('تنظیمات ذخیره شد');checkReminders();if(!prefs.sync)line('');else background(true);
  }catch(e){toast(e.message)}finally{opts.forEach(b=>b.disabled=false)}
};
async function background(force=false){
  if(!prefs?.sync||pending||foodBusy||document.querySelector('dialog[open]')||(!force&&Date.now()<nextTry))return;
  pending=true;nextTry=Date.now()+60000;
  try{
    const status=await accountAction('status');
    if(!status.username){line('برای دریافت خودکار منو، اتصال دانشگاه را در پروفایل فعال کن.');return}
    if(foodBusy||document.querySelector('dialog[open]'))return;
    line('در حال بررسی منو در پس‌زمینه…');
    const data=await postLocal('/api/food/sync?auto=true');
    window.updateStamps?.();
    nextTry=Date.now()+Math.max(60,data.retry_after||1800)*1000;
    if(!data.skipped){
      if(data.credit_rial!=null)$('credit').textContent='اعتبار هنگام دریافت · '+fa(data.credit_rial/10)+' تومان';
      line(data.venues_with_errors?'بعضی سلف‌ها به‌روز نشدند.':'منو به‌روز شد · '+fmt(Date.now()));
    }else line('');
    await loadFoodData();await refreshBook();
    renderHomeFood();renderFocus();if(!foodBusy&&!document.querySelector('dialog[open]'))renderFood();
  }catch(e){line('دریافت خودکار انجام نشد. '+e.message);nextTry=Date.now()+300000}
  finally{pending=false}
}
window.backgroundMenu=background;
initialize().then(()=>background());
refreshBook().then(()=>{if(!foodBusy)renderFood()});
renderFocus();
setInterval(()=>background(),60000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)background()});
})();
