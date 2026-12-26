(()=>{
const title={login:'اتصال دانشگاه',transfer:'بررسی انتقال',menu:'دریافت منو',book:'رزرو',change:'تغییر غذا',courses:'درس‌ها'};
let page=0,term='',seq=0;
const date=t=>t?new Date(t*1000).toLocaleString('fa-IR',{dateStyle:'short',timeStyle:'short',timeZone:'Asia/Tehran'}):'—';
const row=(text,right)=>'<div class="admRow"><div>'+text+'</div>'+right+'</div>';
let incidentSeq=0;
async function loadIncidents(){
  const n=++incidentSeq, list=$('incidentRows');
  list.textContent='در حال دریافت…';
  try{
    const items=await api('/api/admin/incidents?ticket='+encodeURIComponent($('incidentCode').value.trim()));
    if(n!==incidentSeq)return;
    list.innerHTML=items.map(x=>row('<b>'+esc(title[x.kind]||x.kind)+' · '+esc(x.description)+'</b><small>'+date(x.happened)+' · '+fa(x.duration_ms)+' میلی‌ثانیه · '+esc(x.version)+'</small>', '<span><bdi>'+esc(x.ticket)+'</bdi><small dir="ltr">'+esc(x.reason)+' · HTTP '+fa(x.status)+'</small></span>')).join('')||'گزارشی برای این بازه یا کد پیدا نشد.';
  }catch(e){if(n===incidentSeq)list.textContent=e.message}
}
$('incidentPanel').ontoggle=()=>{if($('incidentPanel').open)loadIncidents()};
$('incidentSearch').onsubmit=e=>{e.preventDefault();loadIncidents()};
async function refresh(){
  if($('incidentPanel').open)loadIncidents();
  const stamp=++seq;
  $('admStamp').textContent='در حال دریافت…';
  try{
    const [data,members]=await Promise.all([api('/api/admin/summary'),api('/api/admin/members?q='+encodeURIComponent(term)+'&page='+page)]);
    if(stamp!==seq)return;
    const c=data.counts;
    $('admMetrics').innerHTML=[['کل حساب‌ها',c.total],['فعال در ۲۴ ساعت',c.daily],['فعال در ۷ روز',c.weekly],['تعلیق‌شده',c.suspended]].map(([label,v])=>'<div><small>'+label+'</small><b>'+fa(v)+'</b></div>').join('');
    $('admConnector').textContent=data.connector?'اتصال دانشگاه در تنظیمات میزبان فعال است.':'اتصال دانشگاه در تنظیمات میزبان خاموش است.';
    $('admOps').innerHTML=Object.entries(title).filter(([k])=>!['login','transfer'].includes(k)).map(([k,name])=>{
      const s=data.stats.find(t=>t.kind===k);
      return row('<b>'+name+'</b>'+(s?'<small>'+fa(s.requests)+' درخواست · '+fa(s.errors)+' خطا · میانگین '+fa(Math.round(s.mean_ms/100)/10)+' ثانیه</small>':''),s?'<span>آخرین عملیات '+date(s.latest)+(k==='book'||k==='change'?'<small>'+fa(s.confirmed)+' تأییدشده · '+fa(s.unconfirmed)+' تأییدنشده در پاسخ‌ها</small>':'')+'</span>':'<small>بدون درخواست</small>');
    }).join('');
    $('admErrors').textContent=data.errors.map(x=>title[x.kind]+' · HTTP '+x.status+' ('+fa(x.n)+' مورد)').join(' / ');
    const toggle=(path,on,label)=>'<button class="secondary" data-switch="'+path+'" data-enabled="'+!!on+'" data-label="'+esc(label)+'">'+(on?'غیرفعال کن':'فعال کن')+'</button>';
    $('admFlags').innerHTML=data.features.map(x=>row(esc(x.title)+' · '+(x.enabled?'فعال':'غیرفعال'),toggle('features/'+x.name,x.enabled,x.title))).join('');
    $('admMembers').innerHTML=members.items.map(x=>row('<bdi>'+esc(x.login)+'</bdi><small>'+(x.admin_flag?'مدیر':x.blocked?'تعلیق‌شده':'فعال')+' · '+(x.verified?'تأیید شده':'تأیید نشده')+'</small><small>عضویت '+date(x.created)+' · آخرین فعالیت '+date(x.last_seen)+'</small>',x.admin_flag?'':toggle('members/'+x.uid,!x.blocked,x.login))).join('')||'حسابی پیدا نشد.';
    $('admPage').textContent='صفحهٔ '+fa(page+1);
    $('admPrev').disabled=page===0;
    $('admNext').disabled=!members.more;
    $('admStamp').textContent='آخرین بررسی '+date(Date.now()/1000)+' · ساعت تهران';
  }catch(e){if(stamp===seq)$('admStamp').textContent=e.message}
}
$('admRefresh').onclick=refresh;
$('admFind').onsubmit=e=>{e.preventDefault();term=$('admQuery').value.trim();page=0;refresh()};
$('admPrev').onclick=()=>{if(page>0){page--;refresh()}};
$('admNext').onclick=()=>{page++;refresh()};
$('page-admin').onclick=async e=>{
  const b=e.target.closest('button[data-switch]');
  if(!b)return;
  const enabled=b.dataset.enabled!=='true';
  if(!confirm(b.dataset.label+(enabled?' فعال شود؟':' غیرفعال شود؟')+(!enabled&&b.dataset.switch.startsWith('members/')?' کاربر از همهٔ نشست‌ها خارج خواهد شد.':'')))return;
  b.disabled=true;
  try{await api('/api/admin/'+b.dataset.switch,{method:'PUT',body:JSON.stringify({enabled})});await refresh()}catch(e){toast(e.message)}finally{b.disabled=false}
};
document.addEventListener('ud-page',e=>{

  if(e.detail==='admin')refresh();
  if(innerWidth<=800)window.scrollTo(0,0);
});
for(const id of ['sendVerify','verifyNow'])$(id).onclick=async()=>{
  const send=id==='sendVerify';
  $(id).disabled=true;
  try{
    await api('/api/me/'+(send?'send-code':'verify'),{method:'POST',body:JSON.stringify(send?{}:{code:$('verifyToken').value})});
    if(send)toast('ایمیلت را بررسی کن. اعتبار کد ۱۵ دقیقه است.');else location.reload();
  }catch(e){toast(e.message)}finally{$(id).disabled=false}
};
})();
