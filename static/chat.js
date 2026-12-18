(()=>{
const el=$, safe=esc, digits=fa, base='/api/chat';
let noticeUntil=0,rooms=[],room='',feed=null,pane='messages',reply=0,edit=0,nonce='',pic='',waiting=false,active=false,
 generation=0,first=true,lastFloat='',cursor=0,oldPage=false,lastHTML='',menuId=0,sending=false;
let readPending=false,readAck=0,roomListPending=false,feedFailures=0,nextFeed=0;
let liveDirty=false;
const realtime=globalThis.UDRealtime?.create('class',()=>{
 if(!room||!active||document.hidden)return;
 liveDirty=true;if(!waiting)refresh();
},status=>{el('roomTransport').textContent=status==='live'?'● اتصال لحظه‌ای':status==='fallback'?'به‌روزرسانی خودکار':''});
function syncLive(){if(room&&active&&!document.hidden)realtime?.start(room);else realtime?.stop()}
const notices=new Set(),drafts=new Map(),emotes=['😂','❤️','💀','👍','📝','🔥'];
const path=(sub,id=room)=>base+'/'+id+'/'+sub;
const request=(url,options)=>globalThis.UDRealtime?.request(api,url,options)??api(url,options);
const post=(url,obj)=>request(url,{method:'POST',body:JSON.stringify(obj)});
const act=(op,data={},rid=room)=>post(path('act',rid),{op,...data});
const btn=(title,op,val='',sel=false)=>'<button type="button" class="'+(sel?'selected':'')+'" data-cmd="'+op+'" data-val="'+safe(val)+'">'+safe(title)+'</button>';
const card=(title,html)=>'<div class="chcard"><h3>'+safe(title)+'</h3>'+html+'</div>';
const hint=t=>'<p class="chhint">'+safe(t)+'</p>';
const fail=e=>toast(e.message||'اتصال برقرار نشد');
const localDate=t=>new Date(t*1000).toLocaleDateString('fa-IR',{timeZone:'Asia/Tehran'});
const time=t=>new Date(t*1000).toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Tehran'});
const set=(id,html)=>{if(el(id).innerHTML!==html)el(id).innerHTML=html};
function announce(key,text){if(!notices.has(key)){notices.add(key);toast(text)}}
function list(){
 const n=rooms.reduce((s,r)=>s+(r.unread||0),0);
 el('chatBadge').hidden=!n;el('chatBadge').textContent=digits(n);
 set('roomList',rooms.map(r=>'<button data-cmd="open" data-val="'+r.id+'" class="'+(r.id===room?'selected':'')+'" '+(r.pending?'disabled':'')+'><b>'+safe(r.title)+'</b><small>'+(r.pending?'منتظر تأیید نماینده':(r.live?'🔴 در حال برگزاری · ':'')+digits(r.online)+' آنلاین · '+digits(r.unread)+' نخوانده'+(r.mute?' · بی‌صدا':''))+'</small></button>').join('')||hint('هنوز کلاسی نداری. ایمیل ثبت‌شده در درس را تأیید کن، لینک دعوت بگیر یا در نسخهٔ شخصی درس‌ها را دریافت کن.'));
 const available=rooms.filter(x=>!x.pending);
 el('chatWidget').hidden=!available.length;
 set('chatWidget','<b>گفتگوی کلاس‌ها</b>'+available.sort((a,b)=>Number(b.live)-Number(a.live)||b.unread-a.unread).slice(0,3).map(r=>btn((r.live?'🔴 ':'')+r.title+(r.unread?' · '+digits(r.unread):''),'open',r.id)).join(''));
 for(const r of available){
   if(r.mute)continue;
   if(r.live)announce(r.id+r.period,'کلاس '+r.title+' شروع شده');
   if(r.reply)announce(r.id+'-'+r.reply,'پاسخ جدید در '+r.title);
 }
 const r=rooms.find(x=>x.id===room);
 if(r) el('roomStatus').textContent=(r.live?'🔴 در حال برگزاری · ':'')+digits(r.online)+' آنلاین از '+digits(r.count)+' نفر';
}
async function refreshRooms(){
 if(roomListPending)return;roomListPending=true;
 try{const data=await api(base+'/rooms');
 rooms=data.rooms;list();
 if(room&&!rooms.some(x=>x.id===room&&!x.pending))leave();
 }finally{roomListPending=false}
}
function leave(){
 realtime?.stop();liveDirty=false;waiting=false;readAck=0;feedFailures=0;nextFeed=0;
 if(room)drafts.set(room,{text:el('messageText').value,reply,edit,nonce,pic,anon:el('asAnon').checked,board:el('isBoard').checked});
 generation++;room='';feed=null;first=true;oldPage=false;cursor=0;lastHTML='';lastFloat='';
 el('chatLayout').classList.remove('open');el('conversation').hidden=true;el('chooseRoom').hidden=false;
 for(const item of blobs.values())item.then(x=>URL.revokeObjectURL(x)).catch(()=>{});blobs.clear();
 el('messageMenu').close();el('chatFlow').replaceChildren();el('chatExtra').replaceChildren();
 el('messageFile').value='';el('fileName').textContent='';el('roomNotice').textContent='';list();
}
function openRoom(id){
 if(sending)return;
 const r=rooms.find(x=>x.id===id&&!x.pending);if(!r)return;
 if(!active)showPage('chat');
 leave();room=id;pane='messages';el('roomName').textContent=r.title;
 const d=drafts.get(room)||{};reply=d.reply||0;edit=d.edit||0;nonce=d.nonce||'';pic=d.pic||'';
 el('messageText').value=d.text||'';el('isBoard').checked=!!d.board;
 el('chatLayout').classList.add('open');el('chooseRoom').hidden=true;el('conversation').hidden=false;
 el('messagePane').hidden=true;el('chatExtra').hidden=true;
 el('roomNotice').textContent='دریافت گفتگو…';list();refresh(true);syncLive();
}
function icon(id){return /^[a-f0-9]{32}$/.test(id)?'<img alt="" class="chicon" data-img="'+id+'">':safe(id||'👤')}
const blobs=new Map();
async function images(){
 const id=room;
 for(const img of el('conversation').querySelectorAll('img[data-img]:not([src])')){
   const url=path('image/'+img.dataset.img,id);
   try{
    if(!blobs.has(url))blobs.set(url,fetch(url,{headers:{'X-UD-Page':document.querySelector('meta[name=ud-page]').content}}).then(r=>{if(!r.ok)throw Error();return r.blob()}).then(b=>URL.createObjectURL(b)));
    img.src=await blobs.get(url);
    if(blobs.size>130){const key=blobs.keys().next().value;blobs.get(key).then(x=>URL.revokeObjectURL(x)).catch(()=>{});blobs.delete(key)}
   }catch{blobs.delete(url);img.alt='دریافت تصویر ناموفق بود'}
 }
}
function message(x){
 const replies=x.reply?'<blockquote>'+safe(x.reply.name)+' · '+safe(x.reply.text||'عکس')+'</blockquote>':'';
 const react=emotes.filter(v=>x.react[v]).map(v=>btn(v+' '+digits(x.react[v]),'react',x.seq+'|'+v,x.react.mine===v)).join('');
 return '<article class="bubble '+(x.mine?'mine':'')+'" data-id="'+x.seq+'"><header>'+icon(x.icon)+'<b>'+safe(x.name)+'</b><small>'+(x.anon?'ناشناس · ':'')+time(x.time)+(x.edited?' · ویرایش':'')+'</small>'+btn('•••','menu',x.seq)+'</header>'+replies+
 (x.pic?'<img loading="lazy" alt="عکس کلاس" class="chphoto" data-img="'+x.pic+'">':'')+'<p dir="auto">'+safe(x.text)+'</p><div class="chwrap">'+react+btn('پاسخ','reply',x.seq)+'</div></article>';
}
function compose(){
 const p=feed.prefs,anon=el('asAnon');
 if(!feed.anon)anon.checked=false;
 anon.disabled=!feed.anon||!!edit;
 el('postingAs').textContent=edit?'ویرایش با هویت اولیه':anon.checked?feed.alias:p.name||'';
 el('replyLine').innerHTML=reply||edit?(edit?'ویرایش پیام':'در پاسخ به '+safe(feed.messages.find(x=>x.seq===reply)?.name||digits(reply)))+' '+btn('لغو','cancel'):'';
 el('fileName').textContent=el('messageFile').files[0]?.name|| (pic?'تصویر پیوست شده':'');
}
function drawFlow(){
 const flow=el('chatFlow'),bottom=flow.scrollHeight-flow.clientHeight-flow.scrollTop<65;
 let day='',html=feed.first>1?btn('پیام‌های قبلی','older'):'';
 for(const x of feed.messages){
   if(day!==localDate(x.time)){day=localDate(x.time);html+='<div class="day">'+day+'</div>'}
   if(x.seq===feed.reading+1&&first)html+='<div class="day">پیام‌های خوانده‌نشده</div>';
   html+=message(x);
 }
 if(feed.last<feed.seq)html+=btn('بعدی','newer')+btn('آخرین پیام','latest');
 if(html!==lastHTML){
   lastHTML=html;flow.innerHTML=html||hint('هنوز پیامی نیست. اولین پیام رو بنویس.');
   if(first&&feed.reading&&feed.seq>feed.reading){
    const target=flow.querySelector('[data-id="'+(feed.reading+1)+'"]');if(target)flow.scrollTop=target.offsetTop;
   }else if(bottom||first)flow.scrollTop=oldPage?0:flow.scrollHeight;
 }
 el('pinned').innerHTML=feed.pin?'📌 '+safe(feed.pin.name)+' · '+safe(feed.pin.text||'عکس')+(feed.manager?btn('برداشتن','pin','0'):''):'';
 const tired=feed.stats.tired;
 set('quickPulse',btn('🙏 خسته نباشید '+digits(tired.counts.yes||0),'vote','tired|yes',!!tired.mine)+emotes.map(x=>btn(x,'vote','float|'+x)).join(''));
 const last=feed.stats.last;
 if(last&&last[0]!==lastFloat&&Date.now()/1000-last[2]<5){
   lastFloat=last[0];const item=document.createElement('span');item.className='chfloat';item.textContent=last[1];document.body.append(item);setTimeout(()=>item.remove(),1900);
 }
 compose();
}
async function mark(){
 const f=el('chatFlow');
 if(!room||!feed||readPending||pane!=='messages'||document.hidden||!active||f.scrollHeight-f.scrollTop-f.clientHeight>70||feed.last<=Math.max(feed.reading,readAck))return;
 const id=room,last=feed.last;readPending=true;
 try{await act('read',{num:last},id);if(room===id)readAck=Math.max(readAck,last)}catch{}finally{readPending=false}
}
function vote(k,title,options){
 const v=feed.stats[k];
 return card(title,'<div class="chwrap">'+options.map(x=>btn((x==='yes'?'منم':x)+' · '+digits(v.counts[x]||0),'vote',k+'|'+x,v.mine===x)).join('')+'</div>');
}
function pulse(){
 const q=feed.stats.question;
 return vote('mood','حال کلاس',['😴','💀','🤯','😎','🔥'])+vote('understand','چقدر متوجه شدی؟',['۰٪','۲۵٪','۵۰٪','۷۵٪','۱۰۰٪'])+vote('lost','منم نفهمیدم',['yes'])+vote('teacher','وضعیت استاد',['نیومده','شروع شده','تموم شده'])+vote('attendance','حضور و غیاب',['نامشخص','انجام شده','انجام نشده'])+
 (q?vote('poll',q.title+(q.until<Date.now()/1000?' · پایان یافته':''),q.options):'')+btn('ساخت نظرسنجی ده دقیقه‌ای','question')+hint('وضعیت‌ها رأی دانشجوهاست. رأی دوباره انتخابت رو برمی‌داره. در زمان کلاس، رأی‌ها مخصوص همون بازه هستن.');
}
function people(){
 const mod=feed.manager;
 return (mod?card('مدیریت کلاس',btn('کپی لینک دعوت','invite')+btn('تغییر لینک','rotate')+btn(feed.anon?'بستن ارسال ناشناس':'فعال کردن ناشناس','toggle')):'')+
 feed.members.map(x=>'<div class="chrow">'+icon(x.avatar)+'<b>'+safe(x.name)+'</b><small>'+safe([x.major,x.cohort].filter(Boolean).join(' · '))+'</small>'+(x.role==='mod'?' نماینده':x.role==='pending'?' درخواست عضویت':'')+
 (mod&&x.role!=='mod'?(x.role==='pending'?btn('تأیید','approve',x.mid)+btn('رد','reject',x.mid):x.suspended>Date.now()/1000?btn('رفع تعلیق','unpause',x.mid):btn('تعلیق یک ساعت','pause',x.mid)+btn('اخراج','ban',x.mid)):'')+'</div>').join('');
}
function profile(){
 const p=feed.prefs;
 return '<form id="personalChat">'+card('پروفایل همین کلاس',
 '<label>نام نمایشی<input required minlength="2" maxlength="35" id="chName" value="'+safe(p.name||state.profileName||'')+'"></label><label>عکس پروفایل '+icon(p.avatar)+'<input type="file" id="chAvatar" accept="image/jpeg,image/png,image/webp"></label>'+
 '<label>رشته (اختیاری)<input id="chMajor" maxlength="60" value="'+safe(p.major||'')+'"></label><label>ورودی (اختیاری)<input id="chCohort" maxlength="12" value="'+safe(p.cohort||'')+'"></label><label>نام مستعار<input required id="chAlias" value="'+safe((p.aliases||[]).join('، '))+'" placeholder="مثلاً سیاره آبی"></label>'+hint('برای تغییر روزانه تا شش اسم را با ویرگول جدا کن. نام‌ها به ترتیب و با ساعت تهران عوض می‌شن.')+
 '<label>نماد دلخواه<input id="chIcon" maxlength="8" value="'+safe(p.icon?.length>8?'':p.icon||'🎭')+'"></label><label>یا عکس مخصوص حالت ناشناس '+icon(p.icon)+'<input type="file" id="chMask" accept="image/jpeg,image/png,image/webp"></label>'+
 '<label class="chcheck"><input id="defaultAnon" type="checkbox" '+(p.defaultAnon?'checked':'')+'>ارسال ناشناس به‌صورت پیش‌فرض</label>'+
 hint('نام نمایشی در فهرست اعضا دیده می‌شه. نام مستعار و تصویر را طوری انتخاب کن که هویتت مشخص نشه. حساب نویسنده برای رسیدگی به تخلف در پایگاه داده ثبت می‌شه. پیام‌های قبلی با نام قبلی می‌مونن.')+
 '<label class="chcheck"><input required type="checkbox" id="chatRules" '+(p.rules?'checked':'')+'>به حریم خصوصی دیگران احترام می‌ذارم. توهین، جعل هویت و انتشار عکس دیگران بدون اجازه ممنوعه.</label><button class="primary">ذخیره و ورود به گفتگو</button> '+btn('رفع همهٔ مسدودیت‌های شخصی','unblock'))+'</form>';
}
async function panel(next){
 pane=next;
 if(!feed.prefs.rules)pane='prefs';
 el('messagePane').hidden=pane!=='messages';el('chatExtra').hidden=pane==='messages';
 for(const b of el('chatTabs').children)b.classList.toggle('selected',b.dataset.pane===pane);
 const id=room;
 if(pane==='messages'){drawFlow();mark()}
 else if(pane==='prefs')el('chatExtra').innerHTML=profile();
 else if(pane==='pulse'||pane==='people')el('chatExtra').innerHTML=pane==='pulse'?pulse():people();
 else{
  const data=await api(path(pane));if(room!==id||pane!==next)return;
  el('chatExtra').innerHTML=pane==='boards'?data.map(x=>card(localDate(Date.parse(x.day)/1000),'<img class="chphoto" alt="عکس تخته" data-img="'+x.id+'">')).join('')||hint('عکس تخته‌ای ثبت نشده.'):
   data.map(x=>card(x.name+' · '+digits(x.count)+' واکنش',safe(x.text||'عکس'))).join('')||hint('هنوز پیامی از امروز واکنش نگرفته.');
 }
 images();
}
async function refresh(force=false){
 if(!room||(!force&&(waiting||Date.now()<nextFeed))||!active)return;
 const id=room,gen=++generation;waiting=true;liveDirty=false;
 try{
  let data=await request(path('feed'+(cursor?'?before='+cursor:'')));
  if(gen!==generation)return;
  if(first&&!cursor&&data.first>data.reading+1){
   cursor=data.reading+81;oldPage=true;
   data=await request(path('feed?before='+cursor));if(gen!==generation)return;
  }
  feed=data;feedFailures=0;nextFeed=0;
  if(Date.now()>noticeUntil)el('roomNotice').textContent=feed.suspended>Date.now()/1000?'ارسال تا ساعت '+time(feed.suspended)+' متوقف شده.':'';
  el('muteRoom').textContent=feed.prefs.mute?'فعال کردن اعلان':'بی‌صدا';
  if(first){el('asAnon').checked=drafts.get(room)?.anon??!!feed.prefs.defaultAnon;drafts.delete(room);await panel(pane);first=false}
  else if(pane==='messages'){drawFlow();images();mark()}
  else if(pane==='pulse'||pane==='people')set('chatExtra',pane==='pulse'?pulse():people());
 }catch(e){if(gen===generation){feedFailures++;nextFeed=Date.now()+Math.min(30000,2500*2**Math.min(feedFailures,4));el('roomNotice').textContent=e.message+' · تلاش دوباره…'}}
 finally{if(gen===generation)waiting=false}
}
async function upload(file,id){
 if(file.size>5000000)throw Error('حداکثر حجم عکس ۵ مگابایت است.');
 const body=new FormData();body.append('file',file);
 return (await api(path('photo',id),{method:'POST',body})).id;
}
function reset(){
 nonce='';reply=edit=0;pic='';el('messageText').value='';el('messageFile').value='';el('isBoard').checked=false;
 compose();
}
el('sendChat').onsubmit=async e=>{
 e.preventDefault();if(sending||!feed)return;
 const text=el('messageText').value.trim(),file=el('messageFile').files[0],id=room;
 if(!text&&!file&&!pic&&!edit)return;
 sending=true;el('sendNow').textContent='ارسال…';
 for(const x of el('sendChat').elements)x.disabled=true;
 try{
  noticeUntil=0;nonce=nonce||crypto.randomUUID();
  if(file&&!pic)pic=await upload(file,id);
  await act(edit?'edit':'send',{text,num:edit,reply,anon:el('asAnon').checked,image:pic,board:el('isBoard').checked,nonce},id);
  if(room!==id)return;
  noticeUntil=Date.now()+3000;el('roomNotice').textContent=edit?'ویرایش شد':'ارسال شد';
  reset();cursor=0;oldPage=false;lastHTML='';await refresh(true);
  el('chatFlow').scrollTop=el('chatFlow').scrollHeight;mark();
 }catch(e){noticeUntil=Date.now()+10000;if(room===id)el('roomNotice').textContent=e.message+' · برای تلاش دوباره ارسال را بزن.';fail(e)}
 finally{
  sending=false;el('sendNow').textContent='ارسال';
  for(const x of el('sendChat').elements)x.disabled=false;
  if(feed)compose();
 }
};
el('chatExtra').onsubmit=async e=>{
 e.preventDefault();const p=feed.prefs,id=room;
 const values=el('chAlias').value.split(/[،,]/).map(s=>s.trim()).filter(Boolean);
 const obj={text:el('chName').value,major:el('chMajor').value,cohort:el('chCohort').value,values,anon:el('defaultAnon').checked,num:Number(el('chatRules').checked),target:el('chIcon').value.trim()||p.icon||'🎭',image:p.avatar||''};
 const avatar=el('chAvatar').files[0],mask=el('chMask').files[0];
 const submit=e.target.querySelector('button.primary');submit.disabled=true;
 try{
  if(avatar)obj.image=await upload(avatar,id);
  if(mask)obj.target=await upload(mask,id);
  await act('profile',obj,id);
  if(room===id){pane='messages';first=true;await refresh(true)}
 }catch(e){fail(e)}finally{submit.disabled=false}
};
el('joinForm').onsubmit=async e=>{
 e.preventDefault();
 try{
  const target=el('inviteInput').value.trim().split('#join=').pop();
  await post(base+'/join',{op:'join',target,text:el('joinName').value});el('joinBox').open=false;
  sessionStorage.removeItem('udInvite');await refreshRooms();toast('درخواست برای بررسی ثبت شد.');
 }catch(e){fail(e)}
};
function menu(num){
 const x=feed.messages.find(y=>y.seq===num);if(!x)return;
 menuId=num;
 el('menuItems').innerHTML=emotes.map(v=>btn(v,'react',num+'|'+v,x.react.mine===v)).join('')+btn('پاسخ','reply',num)+
 (x.mine?btn('ویرایش','edit',num)+btn('حذف','delete',num):btn('گزارش','report',num)+btn('مسدود کردن','block',num))+
 (feed.manager?btn('سنجاق','pin',num)+btn('حذف مدیریتی','hide',num):'');
 el('messageMenu').showModal();
}
async function admin(){
 const data=await api(base+'/moderation');
 el('chatReports').innerHTML=data.reports.map(x=>card(x.title+' · '+x.reason,safe(x.body||'عکس یا پیام حذف‌شده')+
 '<div class="chwrap">'+['hide','pause','ban','close'].map((op,i)=>btn(['حذف','تعلیق نویسنده','اخراج','بستن گزارش'][i],'moderate',x.rid+'|'+x.seq+'|'+op)).join('')+'</div>')).join('')||hint('گزارش بازی وجود ندارد.');
 const titles={hide:'حذف',pause:'تعلیق',ban:'اخراج',approve:'تأیید',reject:'رد',close:'بستن گزارش',pin:'سنجاق',toggle:'تغییر حالت ناشناس',rotate:'تغییر لینک',provision:'ثبت کلاس',unpause:'رفع تعلیق'};
 el('chatReports').innerHTML+='<details><summary>آخرین اقدامات مدیریتی</summary>'+data.log.map(x=>hint(x.title+' · '+(titles[x.action]||x.action)+' · '+localDate(x.stamp)+' '+time(x.stamp))).join('')+'</details>';
}
async function command(op,v){
 if(op==='open')return openRoom(v);
 if(op==='moderate'){
  const [id,n,cmd]=v.split('|');if(confirm('اقدام مدیریتی اجرا شود؟')){await act(cmd,{num:+n},id);await admin()}return;
 }
 if(!feed)return;
 if(op==='menu')return menu(+v);
 el('messageMenu').close();
 if(op==='invite'){
  await navigator.clipboard.writeText(location.origin+'/#join='+feed.invite);toast('لینک دعوت کپی شد');return;
 }
 if(op==='reply'||op==='edit'){
  if(op==='edit'){
   const x=feed.messages.find(y=>y.seq===+v);if(!x)return;
   reset();edit=+v;el('messageText').value=x.text;
  }else{if(edit)reset();reply=+v;nonce=''}
  compose();el('messageText').focus();return;
 }
 if(op==='cancel')return reset();
 if(op==='older'||op==='newer'||op==='latest'){
  cursor=op==='older'?feed.first:op==='newer'?Math.min(feed.seq+1,feed.last+81):0;
  oldPage=op!=='latest';lastHTML='';await refresh(true);
  el('chatFlow').scrollTop=oldPage?0:el('chatFlow').scrollHeight;return;
 }
 if(['hide','delete','ban','reject','block','pause','rotate','toggle','unblock'].includes(op)&&!confirm('این تغییر انجام شود؟'))return;
 if(op==='question'){
  const text=prompt('سؤال نظرسنجی');if(!text)return;
  const values=(prompt('۲ تا ۵ گزینه با ویرگول')||'').split(/[،,]/).map(x=>x.trim()).filter(Boolean);
  await act(op,{text,values});
 }else if(op==='react'||op==='vote'){
  const cut=v.indexOf('|'),key=v.slice(0,cut),text=v.slice(cut+1);
  if(op==='react')await act(op,{num:+key,text});
  else await act(key,{text,target:feed.stats.question?.id||''});
 }else if(op==='report'){
  const text=prompt('دلیل گزارش');if(!text)return;
  await act(op,{num:+v,text});toast('گزارش ثبت شد');
 }else if(['reject','approve','pause','ban','unpause'].includes(op))await act(op,{target:v});
 else await act(op,{num:+v||0});
 await refresh(true);await refreshRooms();
}
for(const id of ['page-chat','messageMenu','chatReports','chatWidget']){
 el(id).addEventListener('click',e=>{
  const b=e.target.closest('button[data-cmd]');if(!b)return;
  command(b.dataset.cmd,b.dataset.val).catch(fail);
 });
}
el('closeMessageMenu').onclick=()=>el('messageMenu').close();
el('chatTabs').onclick=e=>{if(e.target.dataset.pane&&feed)panel(e.target.dataset.pane).catch(fail)};
el('muteRoom').onclick=()=>command('mute','').catch(fail);
el('leaveRoom').onclick=()=>{if(!sending)leave()};
el('asAnon').onchange=()=>{nonce='';compose()};
el('isBoard').onchange=()=>{nonce=''};
el('messageFile').onchange=()=>{pic='';nonce='';compose()};
el('messageText').oninput=()=>{nonce=''};
el('messageText').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&innerWidth>760){e.preventDefault();el('sendChat').requestSubmit()}};
let hold,readTimer;
el('chatFlow').onscroll=()=>{clearTimeout(readTimer);readTimer=setTimeout(mark,400)};
el('chatFlow').onpointerdown=e=>{
 const x=e.target.closest('[data-id]');if(x&&!e.target.closest('button'))hold=setTimeout(()=>menu(+x.dataset.id),530);
};
for(const ev of ['pointermove','pointerup','pointercancel'])el('chatFlow').addEventListener(ev,()=>clearTimeout(hold));
document.addEventListener('ud-page',e=>{
 active=e.detail==='chat';syncLive();
 if(active){refreshRooms().catch(fail);if(room)refresh(true)}
 if(e.detail==='admin')admin().catch(fail);
});
setInterval(()=>{if(!document.hidden&&active&&room&&(!realtime?.live||liveDirty||feedFailures))refresh()},2500);
setInterval(()=>{if(!document.hidden)refreshRooms().catch(()=>{})},14000);
document.addEventListener('ud-courses-synced',()=>refreshRooms().catch(fail));
document.addEventListener('visibilitychange',()=>{syncLive();if(!document.hidden){refreshRooms().catch(fail);refresh(true)}});
globalThis.window?.addEventListener('online',()=>{realtime?.stop();syncLive();refreshRooms().catch(()=>{});refresh(true)});
globalThis.window?.addEventListener('offline',()=>realtime?.stop());
globalThis.window?.addEventListener('pagehide',()=>realtime?.stop());
globalThis.window?.addEventListener('pageshow',syncLive);
refreshRooms().catch(fail);
if(location.hash.startsWith("#join="))sessionStorage.setItem("udInvite",location.hash.slice(6));const invite=sessionStorage.getItem('udInvite');
if(invite){showPage('chat');el('inviteInput').value=invite;el('joinBox').open=true}
})();
$('classSetup').onsubmit=async e=>{
 e.preventDefault();
 const form=e.target,fields=Object.fromEntries(new FormData(form)),out=$('classSetupStatus');
 try{
  const time=s=>{if(!/^([01]?\d|2[0-3]):[0-5]\d$/.test(s))throw Error('ساعت را با اعداد انگلیسی وارد کن.');const [h,m]=s.split(':');return +h*60+Number(m)};
  fields.slots=fields.slots.trim().split(/\n/).filter(Boolean).map(line=>{
   const [day,a,b]=line.trim().split(',').map(s=>s.trim());
   return [+day,time(a),time(b)];
  });
  fields.emails=fields.emails.trim()?fields.emails.trim().split(/\s+/):null;
  if(!confirm('برنامه و نمایندهٔ این گروه ثبت شود؟ اگر ایمیل وارد کردی، عضویت خودکار قبلی با همین فهرست جایگزین می‌شود.'))return;
  await api('/api/chat/provision',{method:'POST',body:JSON.stringify(fields)});
  out.textContent='کلاس ثبت شد. فهرست کلاس‌های نماینده تا چند ثانیهٔ دیگر به‌روز می‌شود.';form.reset();
 }catch(e){out.textContent=e.message}
};
