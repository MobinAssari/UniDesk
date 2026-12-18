(()=>{
'use strict';
const root=document.getElementById('page-food');if(!root)return;
const panel=document.createElement('details');panel.className='panel fx-panel';
panel.innerHTML=`<summary>انتقال غذا بین دانشجوها</summary><p class="fx-note">غذای اضافه‌ات را اعلام کن یا برای غذای دلخواه درخواست بده. بدون مزایده یا پرداخت در UniDesk. تطبیق فقط هماهنگی است؛ انتقال را در سامانه رسمی دانشگاه یا طبق روال مجاز آن انجام دهید.</p><div class="fx-head"><div class="fi-tabs" role="group" aria-label="بخش‌های انتقال غذا"><button type="button" data-fx-tab="board" aria-pressed="true">فرصت‌های موجود</button><button type="button" data-fx-tab="offer" aria-pressed="false">غذای اضافه دارم</button><button type="button" data-fx-tab="request" aria-pressed="false">غذا می‌خواهم</button><button type="button" data-fx-tab="mine" aria-pressed="false">پیگیری‌های من</button></div><button type="button" class="secondary" id="fxRefresh">به‌روزرسانی</button></div><p id="fxStatus" role="status"></p><div id="fxBody"></div><dialog id="fxDialog" class="fx-dialog"><div class="fx-head"><h3>هماهنگی خصوصی انتقال</h3><button type="button" class="secondary" id="fxClose">بستن</button></div><p id="fxMatchStatus" role="status"></p><small id="fxTransport" role="status"></small><p class="fx-note">فقط دو طرف این هماهنگی پیام‌ها را می‌بینند. رمز، کد ورود، اطلاعات بانکی یا شماره دانشجویی را اینجا ارسال نکن. UniDesk انجام انتقال رسمی را بررسی نمی‌کند.</p><div id="fxMatchBody"></div></dialog>`;
root.insertBefore(panel,root.querySelector('.fi-panel')||root.querySelector('.fp-panel')||root.firstChild);
const $=id=>document.getElementById(id),E=esc;
const states={open:'در انتظار تطبیق',matched:'در حال هماهنگی',pending:'در حال هماهنگی',completed:'تأیید هر دو طرف',cancelled:'لغوشده',expired:'مهلت پایان یافته',disputed:'نیازمند بررسی'};
let data=null,tab='board',busy=false,seq=0,mid=null,matchSeq=0,matchLoading=false,matchFailures=0,nextMatch=0,matchShape='',messageNonce='',messageDraft='',dialogEpoch=0;
let liveDirty=false;
const realtime=globalThis.UDRealtime?.create('exchange',()=>{
 if(!mid||!$('fxDialog').open||document.hidden)return;
 liveDirty=true;match(mid,true);
},status=>{$('fxTransport').textContent=status==='live'?'● اتصال لحظه‌ای':status==='fallback'?'به‌روزرسانی خودکار':''});
function syncLive(){if(mid&&$('fxDialog').open&&!document.hidden)realtime?.start(mid);else realtime?.stop()}
const request=(url,options)=>globalThis.UDRealtime?.request(api,url,options)??api(url,options);
const label=x=>`${E(x.name)} · ${E(data?.venues?.[x.venue]||x.venue)} · ${E(dateOnlyLabel(x.day))} · ${x.meal==='lunch'?'ناهار':'شام'}`;
const empty=s=>`<p class="fi-empty">${E(s)}</p>`;
function payload(x,kind){return {kind,day:x.day,meal:x.meal,venue:x.venue,dish:x.dish};}
function draw(){const body=$('fxBody');if(!data)return;if(!data.enabled){body.innerHTML=empty(data.reason);return;}
 if(tab==='offer'||tab==='request'){
  const opts=data[tab+'_options'];body.innerHTML=`<p class="fx-note">${tab==='offer'?'فقط از رزروهای قطعی ذخیره‌شده در حساب خودت انتخاب کن؛ این رزرو باید هنوز در دانشگاه معتبر باشد.':'از منوی حساب خودت انتخاب کن. درخواست ممکن است برای غذای ناموجود هم ثبت شود؛ تا وقتی درخواست فعال است، رزرو خودکار از همین وعده صرف‌نظر می‌کند.'}</p>`+(opts.length?`<form id="fxPostForm"><label for="fxChoice">انتخاب غذا و وعده</label><select id="fxChoice" required><option value="">انتخاب کن</option>${opts.map((x,i)=>`<option value="${i}">${label(x)}</option>`).join('')}</select><label class="fx-consent"><input type="checkbox" id="fxConsent" required> ${tab==='offer'?'هنوز این غذا را دارم و با تطبیق خودکار موافقم.':'اگر غذای منطبق پیدا شد، با ایجاد هماهنگی خودکار موافقم.'}</label><button class="primary" type="submit">${tab==='offer'?'اعلام غذای اضافه':'ثبت درخواست غذا'}</button></form>`:empty('گزینه‌ای پیدا نشد. ابتدا منو و رزروهای دانشگاه را تازه کن.'));
  const f=$('fxPostForm');if(f)f.onsubmit=e=>{e.preventDefault();const opt=opts[Number($('fxChoice').value)];if(opt&&$('fxConsent').checked)create(opt,tab);};
 }else if(tab==='board'){
  body.innerHTML=`<p class="fx-note">فقط فرصت‌های منطبق با منو یا رزروهای حساب تو نمایش داده می‌شوند. ترتیب تطبیق بر اساس زمان ثبت است، نه قیمت. مهلت داخلی: ناهار ۱۴ و شام ۲۱ به وقت تهران؛ مهلت رسمی دانشگاه را جداگانه بررسی کن.</p>`+(data.board.length?data.board.map((x,i)=>`<article class="fi-item"><small>${x.kind==='offer'?'غذای اضافه':'درخواست غذا'}</small><h4>${label(x)}</h4><button type="button" class="secondary" data-fx-board="${i}">${x.kind==='offer'?'ثبت درخواست برای این غذا':'اعلام غذای اضافه برای این درخواست'}</button></article>`).join(''):empty('در حال حاضر فرصت منطبق با حساب تو وجود ندارد. می‌توانی درخواست یا غذای اضافه ثبت کنی.'));
 }else{
  body.innerHTML=data.mine.length?data.mine.map(x=>`<article class="fi-item"><small>${x.kind==='offer'?'غذای اضافه من':'درخواست من'} · ${E(states[x.state]||x.state)}</small><h4>${label(x)}</h4>${x.state==='open'?`<button type="button" class="secondary" data-fx-cancel="${E(x.id)}">لغو آگهی</button>`:''}${x.match_id&&data.matches[x.match_id]?`<button type="button" class="secondary" data-fx-match="${E(x.match_id)}">مشاهده هماهنگی</button>`:''}${x.state==='completed'?'<p class="fx-note">انجام انتقال به اعلام دو طرف؛ تأیید رسمی دانشگاه نیست.</p>':''}</article>`).join(''):empty('هنوز درخواست یا غذای اضافه‌ای ثبت نکرده‌ای.');
 }
}
function select(t){tab=t;panel.querySelectorAll('[data-fx-tab]').forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.fxTab===t)));draw();}
async function refresh(){const n=++seq;try{const r=await api('/api/food-exchange');if(n!==seq)return;data=r;draw();}catch(e){if(n===seq){data=null;$('fxBody').replaceChildren();$('fxStatus').textContent=e.message;}}}
async function mutate(fn){if(busy)return;busy=true;panel.setAttribute('aria-busy','true');try{await fn();await refresh();return true;}catch(e){$('fxStatus').textContent=e.message;if(mid)$('fxMatchStatus').textContent=e.message;return false;}finally{busy=false;panel.removeAttribute('aria-busy');}}
function create(x,kind){if(tab==='board'&&!confirm('با ثبت این مورد، اگر گزینه منطبق وجود داشته باشد هماهنگی خودکار ایجاد می‌شود. ادامه می‌دهی؟'))return;mutate(async()=>{const r=await api('/api/food-exchange/posts',{method:'POST',body:JSON.stringify(payload(x,kind))});select('mine');$('fxStatus').textContent=r.matched?'تطبیق انجام شد؛ هماهنگی خصوصی را بررسی کن.':'ثبت شد؛ در انتظار گزینه منطبق.';});}
async function match(id,poll=false){
 if(poll&&(!mid||mid!==id||!$('fxDialog').open||document.hidden||busy||matchLoading||Date.now()<nextMatch))return;
 if(mid!==id){realtime?.stop();liveDirty=false;dialogEpoch++;$('fxMatchBody').replaceChildren();matchShape='';messageNonce='';messageDraft='';matchFailures=0;nextMatch=0;}
 const n=++matchSeq;mid=id;matchLoading=true;liveDirty=false;
 try{
  const d=await request('/api/food-exchange/matches/'+id);
  if(n!==matchSeq||mid!==id)return;
  matchFailures=0;nextMatch=0;
  $('fxMatchStatus').textContent=states[d.state]+' · '+(d.role==='offer'?'واگذارکننده':'دریافت‌کننده');
  const shape=JSON.stringify([d.state,d.role,d.confirmed_by_me,d.confirmed_by_other]);
  const msgs=d.messages.map(m=>`<div class="fx-message ${m.mine?'mine':''}" data-seq="${Number(m.seq)}"><small>${m.mine?'من':'طرف مقابل'}</small><p>${E(m.body)}</p></div>`).join('');
  if(shape!==matchShape){
   if($('fxMessage'))messageDraft=$('fxMessage').value;
   $('fxMatchBody').innerHTML=`<p>تأیید من: ${d.confirmed_by_me?'انجام شد':'هنوز نه'} · تأیید طرف مقابل: ${d.confirmed_by_other?'انجام شد':'هنوز نه'}</p><div class="fx-messages" id="fxMessages"></div>`+(d.state==='pending'?`<form id="fxMessageForm"><label for="fxMessage">پیام خصوصی</label><textarea id="fxMessage" rows="2" maxlength="300" required></textarea><button type="submit" class="secondary">ارسال پیام</button><small id="fxSendStatus" role="status"></small></form><p class="fx-note">انتقال رسمی از طریق سامانه دانشگاه انجام می‌شود؛ UniDesk هنوز ثبت و نتیجه آن را خودکار بررسی نمی‌کند.</p><a class="secondary" href="https://food.aut.ac.ir/ReserveTransfer" target="_blank" rel="noopener noreferrer">باز کردن صفحه رسمی انتقال رزرو ↗</a><div class="fx-actions">${d.confirmed_by_me?'':'<button class="primary" type="button" data-fx-action="confirm">انتقال واقعاً انجام شد</button>'}<button type="button" class="secondary" data-fx-action="cancel">لغو هماهنگی</button><button type="button" class="secondary" data-fx-action="dispute">اعلام مشکل</button></div>`:'<p class="fx-note">این هماهنگی بسته است. وضعیت رسمی دانشگاه را جداگانه بررسی کن.</p>')+'<button type="button" class="secondary" id="fxMatchRefresh">تازه‌سازی پیام‌ها</button>';
   matchShape=shape;$('fxMatchRefresh').onclick=()=>match(id);
   const f=$('fxMessageForm');if(f){
    const input=$('fxMessage');input.value=messageDraft;
    input.oninput=()=>{messageDraft=input.value;messageNonce='';$('fxSendStatus').textContent=''};
    f.onsubmit=async e=>{e.preventDefault();if(busy||mid!==id)return;
     const body=input.value.trim();if(!body)return;
     const nonce=messageNonce||(messageNonce=crypto.randomUUID()),epoch=dialogEpoch;
     input.disabled=true;f.querySelector('button').disabled=true;const button=f.querySelector('button');button.textContent='ارسال…';$('fxSendStatus').textContent='';
     const sent=await mutate(async()=>{await request('/api/food-exchange/matches/'+id+'/messages',{method:'POST',body:JSON.stringify({body,nonce})});if(mid!==id||epoch!==dialogEpoch)return;messageDraft='';messageNonce='';input.value='';await match(id);});
     input.disabled=false;button.disabled=false;button.textContent='ارسال پیام';if(mid===id&&epoch===dialogEpoch&&$('fxSendStatus'))$('fxSendStatus').textContent=sent?'ارسال شد':'ارسال ناموفق؛ دوباره تلاش کن.';
    };
   }
  }
  const flow=$('fxMessages'),html=msgs||empty('هنوز پیامی ثبت نشده.');
  if(flow.innerHTML!==html){const bottom=!flow.innerHTML||flow.scrollHeight-flow.clientHeight-flow.scrollTop<65;flow.innerHTML=html;if(bottom)flow.scrollTop=flow.scrollHeight;}
  if(!$('fxDialog').open&&!poll)$('fxDialog').showModal();syncLive();
 }catch(e){if(n===matchSeq&&mid===id){matchFailures++;nextMatch=Date.now()+Math.min(30000,3000*2**Math.min(matchFailures,4));$('fxMatchStatus').textContent=e.message+' · تلاش دوباره…';if(!$('fxDialog').open)$('fxStatus').textContent=e.message;}}
 finally{if(n===matchSeq)matchLoading=false}
}
panel.addEventListener('click',e=>{const t=e.target.closest('button');if(!t)return;if(t.dataset.fxTab){select(t.dataset.fxTab);if(!data)refresh();return;}if(t.dataset.fxBoard!==undefined){const x=data.board[Number(t.dataset.fxBoard)];if(x)create(x,x.kind==='offer'?'request':'offer');}if(t.dataset.fxCancel&&confirm('آگهی باز لغو شود؟'))mutate(async()=>{await api('/api/food-exchange/posts/'+t.dataset.fxCancel,{method:'DELETE'});$('fxStatus').textContent='آگهی لغو شد.';});if(t.dataset.fxMatch)match(t.dataset.fxMatch);if(t.dataset.fxAction&&mid){const action=t.dataset.fxAction,id=mid;if(!confirm(action==='confirm'?'فقط اگر انتقال در سامانه دانشگاه یا روال مجاز واقعاً انجام شده، تأیید کن.':'هماهنگی بسته شود؟ این کار رزرو رسمی را تغییر نمی‌دهد.'))return;mutate(async()=>{await api('/api/food-exchange/matches/'+id+'/action',{method:'POST',body:JSON.stringify({action})});await match(id);});}});
$('fxRefresh').onclick=refresh;$('fxClose').onclick=()=>$('fxDialog').close();$('fxDialog').addEventListener('close',()=>{realtime?.stop();liveDirty=false;dialogEpoch++;mid=null;matchSeq++;matchLoading=false;matchShape='';messageDraft='';messageNonce='';$('fxMatchBody').replaceChildren();});
setInterval(()=>{if(mid&&(!realtime?.live||liveDirty||matchFailures))match(mid,true)},3000);
window.addEventListener('online',()=>{realtime?.stop();syncLive();nextMatch=0;if(mid)match(mid,true)});
window.addEventListener('offline',()=>realtime?.stop());
window.addEventListener('pagehide',()=>realtime?.stop());
window.addEventListener('pageshow',syncLive);
document.addEventListener('visibilitychange',()=>{syncLive();if(!document.hidden){nextMatch=0;if(mid)match(mid,true)}});panel.addEventListener('toggle',()=>{if(panel.open)refresh();});document.addEventListener('ud-page',e=>{if(e.detail==='food'&&panel.open)refresh();});
})();
