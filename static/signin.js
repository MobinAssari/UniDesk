const form=document.getElementById('entry'), el=id=>document.getElementById(id);
let mode='login';
const hasMail=form.dataset.mail==='on';
el('reset').hidden=!hasMail;
for(const value of ['login','register','reset'])el(value).onclick=()=>selectMode(value);
function selectMode(value){
  mode=value;
  const signup=mode==='register',reset=mode==='reset';
  for(const id of ['login','register'])el(id).setAttribute('aria-pressed',String(id===mode));
  el('pw').autocomplete=mode==='login'?'current-password':'new-password';
  el('pwCaption').textContent=reset?'رمز جدید یونی‌دسک':'رمز یونی‌دسک';
  el('pw').value='';
  form.elements.code.value='';
  el('code').hidden=!(signup && form.elements.invite.dataset.mode==='required');
  form.elements.invite.required=!el('code').hidden;
  el('mailBox').hidden=!hasMail||mode==='login';
  form.elements.code.required=!el('mailBox').hidden;
  el('reset').hidden=!hasMail||mode!=='login';
  el('go').textContent=reset?'ثبت رمز جدید':signup?'ساخت حساب':'ورود به میز کار';
  el('message').textContent='';
}
async function submit(kind){
  const buttons=document.querySelectorAll('button');
  buttons.forEach(b=>b.disabled=true);
  el('message').textContent='لطفاً صبر کن…';
  try{
    const fields=Object.fromEntries(new FormData(form));
    const data=kind==='request-code'?{email:fields.email,purpose:mode,invite:fields.invite}:fields;
    const r=await fetch('/auth/'+kind,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    if(!r.ok)throw Error((await r.json()).detail);
    if(kind==='request-code')el('message').textContent='در صورت معتبر بودن درخواست، کد به ایمیلت ارسال می‌شود. اعتبار کد ۱۵ دقیقه است. پوشهٔ اسپم را هم ببین.';
    else if(kind==='reset'){selectMode('login');el('message').textContent='رمز تغییر کرد. با رمز جدید وارد شو.'}
    else {window.UDOffline?.clear();location.replace(/^#\/[a-z]+$/.test(location.hash)?'/'+location.hash:'/');}
  }catch(err){el('message').textContent=err.message||'اتصال برقرار نشد.'}
  finally{buttons.forEach(b=>b.disabled=false)}
}
form.onsubmit=e=>{e.preventDefault();submit(mode)};
el('sendCode').onclick=()=>{if(form.elements.email.reportValidity()&&form.elements.invite.reportValidity())submit('request-code')};
