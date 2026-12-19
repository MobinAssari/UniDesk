(()=>{
 const id=x=>document.getElementById(x), root=document.documentElement;
 const login=!!id('entry'), toggle=id('themeSwitch');
 function paint(theme){
   root.dataset.theme=theme;
   toggle.textContent=theme==='light'?'ظاهر تیره':'ظاهر روشن';
   document.querySelector('meta[name="theme-color"]').content=theme==='light'?'#f4f7fb':'#101b2c';
 }
 if(login)try{root.dataset.theme=localStorage.getItem('ud-theme')==='light'?'light':'dark'}catch{}
 paint(root.dataset.theme||'dark');
 toggle.onclick=async()=>{
   const theme=root.dataset.theme==='dark'?'light':'dark';
   toggle.disabled=true;
   try{
     if(!login)await postLocal('/api/experience',{theme});
     paint(theme);
     try{localStorage.setItem('ud-theme',theme)}catch{}
   }catch{if(!login)toast('ظاهر ذخیره نشد. اتصال رو بررسی کن.')}
   finally{toggle.disabled=false}
 };
 if(login)return;
 const guide=id('welcomeGuide'), steps=[
   ['حساب دانشگاهت رو وصل کن','از پروفایل اتصال موقت دانشگاه رو فعال کن (در سرورهای مجاز). برای چت، ایمیل درس رو تأیید کن یا از نماینده لینک بگیر.','رفتن به پروفایل','profile'],
   ['برای هفته‌ات غذا انتخاب کن','منوی دو هفته رو بگیر و برای هر وعده یک غذا انتخاب کن. حتماً نتیجهٔ ثبت رو در خلاصهٔ هفته بررسی کن.','برنامهٔ غذا','food'],
   ['درس‌ها و تمرین‌هات رو بیار','از تنظیمات، درس‌ها رو از مودل دریافت کن. برای شروع بدون اتصال هم می‌تونی از بخش درس‌ها دستی اضافه‌شون کنی.','رفتن به تنظیمات','settings']
 ];
 let step=0;
 function renderStep(){
   const [title,help,action]=steps[step];
   id('stepTitle').textContent=title;
   id('stepHelp').textContent=help;
   id('stepAction').textContent=action;
   id('stepCount').textContent='شروع کار · '+(step+1).toLocaleString('fa-IR')+' از ۳';
   id('steps').value=step+1;
   id('stepBack').hidden=!step;
   id('stepNext').textContent=step===2?'پایان راهنما':'بعدی';
 }
 async function setGuide(open){
   try{
     await postLocal('/api/experience',{guide:open?'open':'closed'});
     guide.hidden=!open;
     if(open){step=0;renderStep();showPage('home');guide.scrollIntoView({block:'center'})}
   }catch{toast('تنظیم راهنما ذخیره نشد. دوباره امتحان کن.')}
 }
 id('stepAction').onclick=()=>showPage(steps[step][3]);
 id('stepNext').onclick=()=>{if(step===2)return setGuide(false);step++;renderStep()};
 id('stepBack').onclick=()=>{step=Math.max(0,step-1);renderStep()};
 id('dismissGuide').onclick=()=>setGuide(false);
 id('replayGuide').onclick=()=>setGuide(true);
 renderStep();
 window.connectionLabel=name=>{
   id('connectionInfo').textContent=name===null?'اتصال دانشگاه غیرفعاله':name?'اتصال موقت دانشگاه فعاله':'اتصال حساب دانشگاه';
 };
 async function refreshConnection(){
   if(document.hidden)return;
   try{
     const info=await accountAction('status');
     window.connectionLabel(info.available?info.username:null);
   }catch{ id('connectionInfo').textContent='وضعیت اتصال نامشخصه' }
 }
 document.addEventListener('visibilitychange',refreshConnection);
 document.addEventListener('ud-page',e=>{if(e.detail==='home')refreshConnection()});
 window.updateStamps=async()=>{
   try{
     const data=await api('/api/experience/sync');
     for(const [key,label,target] of [['food','منو','stampFood'],['courses','درس‌ها','stampCourses']]){
       const date=data[key]&&new Date(Number(data[key])*1000).toLocaleString('fa-IR',{timeZone:'Asia/Tehran',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
       id(target).textContent=date?(data[key+'_partial']?'دریافت ناقص ':'آخرین دریافت ')+label+' · '+date:'دریافت '+label;
     }
   }catch{ id('stampFood').textContent='زمان دریافت نامشخص · غذا';id('stampCourses').textContent='زمان دریافت نامشخص · درس‌ها' }
 };
 window.updateStamps();
 const icons={chat:'M3 4H21V17H10L4 21V17H3ZM7 9H17M7 13H14',
   home:'M3 10 12 3 21 10V21H15V14H9V21H3Z',
   tasks:'M5 4H19V21H5ZM8 12l3 3 5-6',food:'M4 3v6q3 5 6 0V3M7 3v18M19 21V3Q13 8 15 14H19',
   schedule:'M4 6H20V21H4ZM4 10H20M8 3V7M16 3V7M8 15h3',calendar:'M3 4H21V20H3ZM3 10H21M9 10V20M15 10V20',
   courses:'M2 8 12 3 22 8 12 13ZM6 11V17Q12 21 18 17V11M22 8v8',
   files:'M3 5H10L13 8H21V20H3Z',notes:'M4 20 5 15 17 3 21 7 9 19ZM14 6 18 10',
   profile:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21q0-7 8-7t8 7',
   notifications:'M4 17Q6 16 6 10A6 6 0 0 1 18 10Q18 16 20 17ZM10 21h4',
   admin:'M12 2 4 5V12Q4 18 12 22 20 18 20 12V5ZM9 11l2 2 4-4',
   settings:'M3 7h4m4 0h10M3 17h10m4 0h4M7 4h4v6H7ZM13 14h4v6h-4Z',
   more:'M5 12h1m6 0h1m6 0h1'
 };
 document.querySelectorAll('.sidebar .nav,#mobileNav button').forEach(button=>{
   const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');
   icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');
   const path=document.createElementNS(icon.namespaceURI,'path');
   path.setAttribute('d',icons[button.dataset.page||'more']);icon.append(path);
   button.querySelector('span')?.remove();button.prepend(icon);
 });
 const groups={tasks:'schedule',calendar:'schedule',files:'courses',notes:'courses',admin:'profile',settings:'profile'};
 function current(page){
   const parent=groups[page]||page;
   document.querySelectorAll('[data-section]').forEach(n=>n.hidden=n.dataset.section!==parent);
   document.querySelectorAll('.nav[data-page],.sectionLinks button,.top-actions [data-go]').forEach(b=>{
     const selected=b.dataset.page===parent||b.dataset.go===(b.closest('.sectionLinks')?page:parent);
     b.classList.toggle('active',selected);
     if(selected)b.setAttribute('aria-current',(b.dataset.page||b.dataset.go)===page?'page':'location');
     else b.removeAttribute('aria-current');
   });
 }
 current('home');
 document.addEventListener('ud-page',e=>{current(e.detail);window.scrollTo(0,0)});
 document.querySelectorAll('[data-meal-link]').forEach(b=>b.onclick=()=>{
   const target=document.querySelector('#page-food '+b.dataset.mealLink);
   if(!target)return;
   target.open=true;
   target.querySelector('summary')?.focus({preventScroll:true});
   target.scrollIntoView({block:'start'});
 });
 document.addEventListener('DOMContentLoaded',()=>{
   const from=id('chatBadge'),to=id('mobileChatBadge');
   if(!from||!to)return;
   const sync=()=>{to.hidden=from.hidden;to.textContent=from.textContent};
   new MutationObserver(sync).observe(from,{childList:true,attributes:true,characterData:true,subtree:true});
   sync();
 });
})();
