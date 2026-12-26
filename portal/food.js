(async function foodPortal(request) {
  const host = location.hostname.toLowerCase();
  if (location.origin !== 'https://food.aut.ac.ir' || !document.querySelector('#PersonGroup')) throw new Error('برای خواندن منو، وارد food.aut.ac.ir شو.');
  const digitMap = {'۰':'0','۱':'1','۲':'2','۳':'3','۴':'4','۵':'5','۶':'6','۷':'7','۸':'8','۹':'9','٠':'0','١':'1','٢':'2','٣':'3','٤':'4','٥':'5','٦':'6','٧':'7','٨':'8','٩':'9'};
  const ascii = value => String(value || '').replace(/[۰-۹٠-٩]/g, ch => digitMap[ch] || ch);
  const clean = value => String(value || '').replace(/\u00a0/g,' ').replace(/[\t\r]+/g,' ').replace(/\s{2,}/g,' ').trim();
  const optionId=o=>ascii(o?.value).trim();
  const numeric=o=>/^[1-9][0-9]{0,8}$/.test(optionId(o));
  const opaque=o=>/^[A-Za-z0-9_-]{20,512}$/.test(String(o?.value||''));
  const validId=o=>numeric(o)||opaque(o);
  const nameKey=value=>ascii(clean(value)).normalize('NFKC').toLowerCase()
    .replace(/[يى]/g,'ی').replace(/ك/g,'ک').replace(/[\s\u200c\u200d\u200e\u200f()،:\-]/g,'');
  const fingerprint=async name=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(nameKey(name)))))
    .slice(0,8).map(n=>n.toString(16).padStart(2,'0')).join('');
  const usable=o=>!o.disabled && validId(o) && clean(o.textContent);
  const start=Date.now();
  let refreshed=false, stableSince=start, signature='', personGroup, restaurantSelect;
  while(true){
    const group=document.querySelector('#PersonGroup');
    const select=document.querySelector('#Restaurant');
    const options=Array.from(select?.options||[]);
    const groups=Array.from(group?.options||[]).filter(o=>!o.disabled && validId(o));
    const active=group && validId(group) && (!group.options || groups.some(o=>o.value===group.value));
    const loader=document.querySelector('#ajaxLoader');
    const style=loader && getComputedStyle(loader);
    const busy=loader && style.display!=='none' && style.visibility!=='hidden' &&
      style.opacity!=='0' && loader.getClientRects?.().length!==0;
    const ready=active && options.some(o=>usable(o) && opaque(o)===opaque(group));
    const now=Date.now();
    const key=JSON.stringify([group?.value,options.filter(usable).map(optionId)]);
    if(key!==signature){signature=key;stableSince=now}
    // An initial selection may never have fired the portal's change handler.
    // Trigger it at most once on reads, never guess between multiple groups.
    if(!request && !ready && !refreshed && now-start>=1000 &&
       (active || groups.length===1) && !globalThis.jQuery?.active && group?.dispatchEvent){
      if(!active) group.value=groups[0].value;
      refreshed=true;
      group.dispatchEvent(new Event('change',{bubbles:true}));
      stableSince=now;
    }else if(ready && (!loader && !refreshed || now-stableSince>=300) &&
        (!busy || (!request && now-stableSince>=3000 && !globalThis.jQuery?.active))){
      personGroup=group;
      restaurantSelect=select;
      break;
    }
    if(now-start>=15000){
      if(!active)throw Error('MENU_GROUP');
      if(busy)throw Error('MENU_LOADING');
      if(options.some(o=>validId(o) && o.disabled))throw Error('MENU_DISABLED');
      if(options.some(o=>o.value && !['0','-1'].includes(optionId(o))))throw Error('MENU_ID');
      throw Error('MENU_LIST');
    }
    await new Promise(resolve=>setTimeout(resolve,200));
  }

  const tokenMode=opaque(personGroup);
  if(request && !request.tokenStage && (tokenMode || document.querySelector('#reservationCaptchaDialog')))
    throw Error('MENU_MANUAL_RESERVE');
  const dateKey = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  const jalaliToGregorian = (raw) => {
    const m = ascii(raw).replace(/[\u200e\u200f\u061c]/g,'').match(/(\d{4})\s*[\/\-]\s*(\d{1,2})\s*[\/\-]\s*(\d{1,2})/);
    if (!m) return '';
    const jy=Number(m[1]), jm=Number(m[2]), jd=Number(m[3]);
    if (jm<1||jm>12||jd<1||jd>31) return '';
    const fmt = new Intl.DateTimeFormat('en-US-u-ca-persian-nu-latn',{year:'numeric',month:'numeric',day:'numeric'});
    const parts = d => { const p=fmt.formatToParts(d); return {y:Number(p.find(x=>x.type==='year')?.value),m:Number(p.find(x=>x.type==='month')?.value),d:Number(p.find(x=>x.type==='day')?.value)}; };
    // Find Farvardin 1, then apply the Jalali month offset.
    let first = null;
    const approx = jy + 621;
    for (let delta=-5; delta<=8; delta++) {
      const candidate = new Date(approx,2,20+delta,12,0,0,0);
      const q=parts(candidate);
      if(q.y===jy&&q.m===1&&q.d===1){first=candidate;break;}
    }
    if(!first) return '';
    const offset = (jm<=6 ? (jm-1)*31 : 186+(jm-7)*30) + jd-1;
    first.setDate(first.getDate()+offset);
    return dateKey(first);
  };
  // ID -> stable UniDesk key. Names are taken from the live <select> populated
  // by /Reserves/GetRestaurantByPersonGroup, not from a guessed fixed list.
  const vendorCatalog = {
    '15':{key:'polyfood_brothers2',name:'پلی‌فود برادران ۲ (سلف بالای اساتید)'},
    '23':{key:'polyfood_takeaway',name:'بیرون‌بر پلی‌فود - برادران'},
    '29':{key:'polyfood_sisters_takeaway',name:'بیرون‌بر پلی‌فود - خواهران'},
    '28':{key:'polyfood_sisters',name:'پلی‌فود - خواهران'},
    '14':{key:'polyfood',name:'پلی‌فود - برادران'},
    '30':{key:'klana',name:'کلانا (Klana)'},
    '1':{key:'toranj',name:'سلف برادران دانشگاه'},
    '18':{key:'brothers_west_takeaway',name:'بیرون‌بر برادران - ضلع غربی نساجی'},
    '19':{key:'sisters_takeaway',name:'بیرون‌بر خواهران - جنب سلف مشاهیر'},
    '4':{key:'naser',name:'سلف خوابگاه موقوفه ناصرالاسلامی'},
    '5':{key:'sisters_university',name:'سلف خواهران دانشگاه'},
    '22':{key:'sisters_naft',name:'سلف خواهران نفت'},
    '3':{key:'brothers_dorm_dinner',name:'سلف شام خوابگاه برادران'},
    '9':{key:'sisters_dorm_dinner',name:'سلف شام خوابگاه خواهران'},
    '2':{key:'clean_food',name:'کلین فود (Clean Food)'}
  };
  // The token portal's options change between sessions. Map known names to existing
  // local restaurant IDs; use a stable name digest for new venues. Never export tokens.
  const aliases = new Map([
    ['15','رستوران پلی فود برادران 2 (سلف بالای اساتید)'],
    ['23','رستوران پلی فود- بیرون بر برادران'],
    ['29','رستوران پلی فود- بیرون بر خواهران'],
    ['28','رستوران پلی فود- خواهران'],
    ['14','رستوران پلی‌فود- برادران'],
    ['30','رستوران کلانا klana'],
    ['1','سلف برادران دانشگاه (وعده ناهار: سلف ترنج  وعده شام: سلف مشاهیر)'],
    ['18','سلف بیرون بر برادران (ضلع غربی دانشکده نساجی)'],
    ['19','سلف بیرون بر خواهران (جنب سلف مشاهیر)'],
    ['4','سلف خوابگاه موقوفه ناصرالاسلامی'],
    ['5','سلف خواهران دانشگاه (وعده ناهار: سلف مشاهیر)'],
    ['22','سلف خواهران نفت'],
    ['3','سلف شام خوابگاه برادران'],
    ['9','سلف شام خوابگاه خواهران'],
    ['2','کلین فود Clean food']
  ].map(([id,name])=>[nameKey(name),id]));
  for(const [id,v] of Object.entries(vendorCatalog))aliases.set(nameKey(v.name),id);
  const uniqueOptions=new Map();
  for(const o of restaurantSelect.options){
    const value=optionId(o), name=clean(o.textContent);
    if(usable(o) && opaque(o)===tokenMode && !uniqueOptions.has(value))
      uniqueOptions.set(value,{value,name});
  }
  const availableOptions=[...uniqueOptions.values()];
  const candidates=[];
  for(const {value,name} of availableOptions){
    if(tokenMode && nameKey(name).includes('دیلیمارکت'))continue; // breakfast shop is outside lunch/dinner scope
    const id=tokenMode?(aliases.get(nameKey(name))||'n'+await fingerprint(name)):value;
    candidates.push({id,name,key:vendorCatalog[id]?.key || (tokenMode?'aut_name_'+id.slice(1):'aut_'+id),value});
  }
  // Never attach two different options to the same local restaurant identity.
  const vendors=candidates.filter(v=>candidates.filter(o=>o.key===v.key).length===1);
  if(!vendors.length && !request) throw Error('MENU_VENDOR');
  if(!vendors.length) throw Error('فهرست رستوران‌های گروه فعلی هنوز بارگذاری نشده است.');
  const groupName=clean(personGroup.selectedOptions?.[0]?.textContent || [...(personGroup.options||[])].find(o=>o.value===personGroup.value)?.textContent);
  const wallet=document.querySelector('#EWalletId');
  if(tokenMode && !groupName)throw Error('MENU_GROUP');
  const result = {
    platform:'aut_food', page_url:location.origin + location.pathname, page_title:'سامانه تغذیه AUT',
    captured_at:new Date().toISOString(), items:[], venues_checked:[], venue_errors:[], week_ranges:[],
    range_start:'',range_end:'', preview_text:'', person_group_id:tokenMode?'g'+await fingerprint(groupName):String(personGroup.value),
    wallet_id:tokenMode?'w'+await fingerprint(wallet?.selectedOptions?.[0]?.textContent || 'کیف پول تغذیه'):String(wallet?.value || '1'),
    protocol:tokenMode?'token':'legacy'
  };
  const endpoints = [
    {key:'current',label:'هفته جاری',path:'/Reserves/GetCurrentReservePage'},
    {key:'next',label:'هفته بعد',path:'/Reserves/GetNextReservePage'}
  ];
  const parseMenuHtml = (html, vendor, weekLabel) => {
    const doc = new DOMParser().parseFromString(html,'text/html');
    const phone = doc.querySelector('#mainTable .PhoneView, .PhoneView');
    if(!phone) throw new Error('ساختار منوی رستوران در پاسخ سامانه پیدا نشد.');
    const children=[...phone.children];
    // Some views wrap the entire week in one additional element.
    if(children.length===1 && children[0].querySelector?.('.dayContainer')){
      children.splice(0,1,...children[0].children);
    }
    let currentDate='', currentDateLabel='';
    const rows=[];
    const dateKeys=[...phone.querySelectorAll('.dayContainer .date')].map(el=>jalaliToGregorian(clean(el.textContent||''))).filter(Boolean);
    for(let i=0;i<children.length;i++){
      const child=children[i];
      if(child.classList?.contains('dayContainer')){
        currentDateLabel=clean(child.querySelector('.date')?.textContent||'');
        currentDate=jalaliToGregorian(currentDateLabel);
        continue;
      }
      if(!currentDate) continue;
      const mealLabel=clean(child.querySelector('.reserveFoodMeal .TimeMeal, .TimeMeal')?.textContent||'');
      const mealType=/ناهار|نهار/.test(mealLabel)?'lunch':(/شام/.test(mealLabel)?'dinner':'');
      if(!mealType) continue;
      const foods=[...child.querySelectorAll('.WeekMeal .foodMainCnt, #MealDiv .foodMainCnt')];
      for(const food of foods){
        const input=food.querySelector('input.reserveFoodCheckBox[type="checkbox"]');
        const label=food.querySelector('label.reserveFoodCheckBox[for]')||food.querySelector('label.reserveFoodCheckBox');
        if(!label && input) throw new Error('عنوان غذا خوانده نشد.');
        if(!label) continue;
        const labelClone=label.cloneNode(true);
        labelClone.querySelectorAll('.reserveFoodType,.countLabel').forEach(x=>x.remove());
        const foodName=clean(labelClone.textContent);
        if(!foodName) continue;
        const priceNode=label.querySelector('.reserveFoodType');
        const priceLabel=clean(ascii(priceNode?.textContent||'')).replace(/[^0-9,.]/g,'');
        const priceValue=Number(priceLabel.replace(/[^0-9]/g,''))||0;
        const isReserved=!!(input?.checked || String(input?.getAttribute('data-prechecked')||'').toLowerCase()==='true');
        const mealSite=vendor.key==='toranj'?(mealType==='dinner'?'سلف مشاهیر':'سلف ترنج'):vendor.name;
        rows.push({
          service_date:currentDate, jalali_date:currentDateLabel, meal_type:mealType,
          restaurant_key:vendor.key, restaurant_id:vendor.id,
          restaurant_name:vendor.name, meal_site:mealSite,
          food_name:foodName, price_value:priceValue, price_label:priceLabel,
          is_reserved:isReserved, is_selectable:!!input&&!input.disabled&&(!tokenMode||opaque({value:input.getAttribute('data-food-token')})),
          // Reservation item identifiers are not authentication data. Cookies and tokens are never read.
          reservation_id:!tokenMode && input?.id ? input.id.split('---')[0] : '',
          data_precount:Number(input?.getAttribute('data-precount')||0)||0,
          data_food_options:tokenMode?(food.querySelector('.foodOptionCheckBox')?'manual':''):(input?.getAttribute('data-food-options')||''),
          diet_active:doc.getElementById?.('dietTypeSelect--'+(input?.getAttribute('data-diet-food')||'').split('---')[1])?.value==='diet',
          diet_food_id:tokenMode?'':(input?.getAttribute('data-diet-food')||''),
          ...(request?.tokenStage?{dom_id:input?.id||'', has_diet:input?.getAttribute('data-prediet')==='true'||!!food.querySelector('.dietTypeSelect')}:{}),
          week_label:weekLabel
        });
      }
    }
    return {rows,dateKeys:[...new Set(dateKeys)].sort()};
  };


  // Token-mode writes use the university's own registered UI handler (including its
  // PrepareReservation, CAPTCHA and SaveReservations flow). This stage only reads
  // and selects verified checkboxes. No token, HTML or CAPTCHA secret is returned.
  async function stageToken({rows,verify=false,removeRef=null}){
    if(!tokenMode || !Array.isArray(rows) || !rows.length || rows.length>14)
      throw Error('TOKEN_STAGE');
    const first=rows[0], vendor=vendors.find(v=>v.key===first.restaurant_key && v.id===first.restaurant_id);
    const failed=(item,message)=>({item_ref:item.item_ref,service_date:item.service_date,meal_type:item.meal_type,
      food_name:item.food_name,success:false,message});
    const passed=(item,message)=>({...failed(item,message),success:true});
    const stop=message=>({ready:[],results:rows.map(x=>failed(x,message))});
    if(!vendor || !['current','next'].includes(first.week_endpoint) ||
       rows.some(x=>x.restaurant_key!==vendor.key || x.restaurant_id!==vendor.id ||
        x.week_endpoint!==first.week_endpoint || x.person_group_id!==result.person_group_id ||
        x.wallet_id!==result.wallet_id) ||
       (removeRef ? (rows.length>2 || first.item_ref!==removeRef ||
         rows.some(x=>x.service_date!==first.service_date || x.meal_type!==first.meal_type) ||
         new Set(rows.map(x=>x.item_ref)).size!==rows.length) :
         new Set(rows.map(x=>x.service_date+'|'+x.meal_type)).size!==rows.length))
      return stop('گروه، کیف پول، وعده یا رستوران تغییر کرده است. منو را دوباره بگیر.');
    const endpoint=endpoints.find(x=>x.key===first.week_endpoint);
    const body=new URLSearchParams({personGroupToken:String(personGroup.value),restaurantToken:vendor.value,isKiosk:'false'});
    const response=await fetch(new URL(endpoint.path,location.origin).href,{
      method:'POST',credentials:'include',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(20000),
      headers:{'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8','X-Requested-With':'XMLHttpRequest'},
      body:body.toString()
    });
    if(!response.ok)return stop('خواندن منوی تازه دانشگاه ناموفق بود.');
    const html=await response.text();
    const fresh=parseMenuHtml(html,vendor,endpoint.label).rows;
    const pending=[],results=[];
    for(const item of rows){
      const matches=fresh.filter(x=>x.service_date===item.service_date && x.meal_type===item.meal_type &&
        x.food_name===item.food_name && x.price_value===item.price_value && !!x.price_label);
      if(matches.length!==1){
        results.push(failed(item,'غذا یا قیمت آن تغییر کرده است. منو را دوباره بگیر.'));continue;
      }
      const row=matches[0];
      if(removeRef && item.item_ref===removeRef){
        if(verify){
          results.push(!row.is_reserved && row.data_precount===0
            ?passed(item,'لغو رزرو تأیید شد.'):failed(item,'لغو رزرو تأیید نشد.'));
          continue;
        }
        if(!row.is_reserved || !row.is_selectable || row.data_precount!==1 ||
           row.data_food_options || row.has_diet || !row.dom_id ||
           fresh.some(x=>x!==row && x.service_date===item.service_date && x.meal_type===item.meal_type && x.is_reserved))
          return stop('رزرو قبلی قابل لغو نیست. منو را دوباره بگیر.');
        pending.push({item,row,remove:true});
        continue;
      }
      if(row.is_reserved){
        results.push(passed(item,'رزرو در منوی تازه دانشگاه تأیید شد.'));continue;
      }
      if(verify){
        results.push(failed(item,'رزرو در بازخوانی تأیید نشد. وضعیت سامانه را بررسی کن.'));continue;
      }
      if(!row.is_selectable || row.data_precount!==0 || row.data_food_options || row.has_diet ||
        !row.dom_id || fresh.some(x=>x.service_date===item.service_date && x.meal_type===item.meal_type && x.is_reserved && !(removeRef && x===pending[0]?.row && pending[0].remove))){
        results.push(failed(item,'مهلت یا شرایط رزرو تغییر کرده است. از صفحه تغذیه بررسی کن.'));continue;
      }
      pending.push({item,row});
    }
    if(removeRef && !verify && pending.length!==rows.length)
      return stop('هر دو انتخاب باید قابل تغییر باشند. هیچ تغییری ارسال نشد.');
    if(!pending.length)return {ready:[],results};
    if(typeof window.showReservePage!=='function' || typeof window.getReserveSelections!=='function')
      return stop('فرم جدید دانشگاه هنوز آماده نیست.');
    restaurantSelect.value=vendor.value;
    window.showReservePage(html);
    const freshWallet=document.querySelector('#EWalletId');
    if(personGroup.value!==body.get('personGroupToken') || restaurantSelect.value!==vendor.value ||
       !opaque(freshWallet) || !freshWallet.selectedOptions?.[0]?.textContent ||
       'w'+await fingerprint(freshWallet.selectedOptions[0].textContent)!==result.wallet_id)
      return stop('گروه، رستوران یا کیف پول هنگام دریافت منو تغییر کرد.');
    const selectedTokens=new Map();
    for(const {row,remove=false} of pending){
      const input=document.getElementById(row.dom_id);
      if(!input || input.disabled || input.checked!==remove || !input.closest('.PhoneView') || !opaque({value:input.getAttribute('data-food-token')}))
        return stop('فرم غذا تغییر کرد؛ هیچ رزروی ارسال نشد.');
      selectedTokens.set(input.getAttribute('data-food-token'),remove?0:1);
      input.checked=!remove;
      input.dispatchEvent(new Event('change',{bubbles:true}));
    }
    const picks=window.getReserveSelections();
    if(selectedTokens.size!==pending.length || !Array.isArray(picks) || picks.length!==pending.length ||
       new Set(picks.map(x=>x.FoodToken)).size!==pending.length ||
       picks.some(x=>!selectedTokens.has(x.FoodToken) || Number(x.Count)!==selectedTokens.get(x.FoodToken) || x.IsDiet || (x.OptionIndexes||[]).length))
      return stop('انتخاب‌های فرم دانشگاه تطبیق نداشت؛ هیچ رزروی ارسال نشد.');
    return {ready:pending.map(x=>x.item.item_ref),results};
  }
  if(request?.tokenStage)return stageToken(request.tokenStage);

  // UniDesk uses the two changed checkboxes from the same AUT form in one POST.
  async function replaceMeal({old, next, week, allowTwoSteps}) {
    const stop = message => ({status:'blocked',message});
    const uncertain = () => ({status:'unknown', message:'نتیجه تغییر مشخص نیست. منو را دوباره بگیر و وضعیت هر دو غذا را بررسی کن.'});
    const vendor=vendors.find(v=>v.key===old.restaurant_key && v.id===old.restaurant_id);
    const target=vendors.find(v=>v.key===next.restaurant_key && v.id===next.restaurant_id);
    const cross=old.restaurant_id!==next.restaurant_id;
    const endpoint=endpoints.find(e=>e.key===week);
    const sameAccount=()=>personGroup.value===old.person_group_id &&
      document.querySelector('#EWalletId')?.value===old.wallet_id;
    if(!vendor || !target || !endpoint || !sameAccount() || (cross && allowTwoSteps!==true) || next.service_date!==old.service_date ||
        next.meal_type!==old.meal_type || next.person_group_id!==old.person_group_id || next.wallet_id!==old.wallet_id)
      return stop('رستوران، گروه یا کیف پول تغییر کرده است. منو را دوباره بگیر.');
    const form={personGroupId:old.person_group_id,restId:vendor.id};
    async function send(path,body) {
      const response=await fetch(new URL(path,location.origin).href,{
        method:'POST',credentials:'include',redirect:'error',cache:'no-store',
        signal:AbortSignal.timeout(20000),headers:{'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8','X-Requested-With':'XMLHttpRequest'},
        body:body.toString()
      });
      if(!response.ok)throw Error('HTTP '+response.status);
      return response.text();
    }
    async function menu(v){
      const html=await send(endpoint.path,new URLSearchParams({...form,restId:v.id,isKiosk:'false'}));
      return parseMenuHtml(html,v,endpoint.label).rows.filter(r=>r.service_date===old.service_date && r.meal_type===old.meal_type);
    }
    const usable=row=>row.is_selectable && !row.data_food_options && !row.diet_active &&
      /^[A-Za-z0-9_:-]{10,500}$/.test(row.reservation_id);
    async function inspect() {
      const rows=await menu(vendor);
      if(cross)rows.push(...await menu(target));
      const find=x=>{
        const matches=rows.filter(r=>r.restaurant_id===x.restaurant_id && r.food_name===x.food_name && r.price_value===x.price_value && r.price_label);
        return matches.length===1 ? matches[0] : null;
      };
      const a=find(old), b=find(next);
      if(!a || !b || a===b || !a.reservation_id || !b.reservation_id || a.reservation_id===b.reservation_id ||
          rows.some(r=>r!==a && r!==b && r.is_reserved))return null;
      return {a,b};
    }
    async function write(v,changes){
      const body=new URLSearchParams({...form,restId:v.id,type:'Index',firstEWalletId:old.wallet_id});
      for(const [row,checked] of changes)
        body.append('DataId[]',row.reservation_id+checked+'fco1pco'+row.data_precount+'options||diet:0');
      // A transport failure may occur after commit. Re-read instead of retrying.
      try{await send('/Reserves/Index',body)}catch{}
    }
    const success={status:'confirmed',message:'تغییر رزرو با بازخوانی منوی دانشگاه تأیید شد.'};
    let before;
    try{before=await inspect()}catch{return stop('خواندن منوی تازه ناموفق بود. درخواستی ارسال نشد.')}
    if(!before)return stop('غذا، قیمت یا مشخصات رزرو عوض شده است. منو را دوباره بگیر.');
    const {a,b}=before;
    if(!a.is_reserved && b.is_reserved)return success;
    if(!a.is_reserved || b.is_reserved)return uncertain();
    if(!sameAccount() || !usable(a) || !usable(b) || a.data_precount!==1 || b.data_precount!==0)
      return stop('دانشگاه تغییر یکی از این دو غذا را نمی‌پذیرد یا تعداد آن متفاوت است. منو را دوباره بگیر.');
    if(cross){
      await write(vendor,[[a,'f']]);
      let checked;
      try{checked=await inspect()}catch{return uncertain()}
      if(!checked)return uncertain();
      if(checked.a.is_reserved && !checked.b.is_reserved)return stop('رزرو قبلی هنوز برقرار است. غذای دیگری ثبت نشد.');
      if(checked.a.is_reserved)return uncertain();
      if(checked.b.is_reserved)return success;
      if(!sameAccount() || !usable(checked.b) || checked.b.data_precount!==0)
        return {status:'unknown',message:'رزرو قبلی لغو شد ولی غذای جدید دیگر قابل ثبت نیست. منو را دوباره بگیر.'};
      await write(target,[[checked.b,'t']]);
    }else{
      await write(vendor,[[a,'f'],[b,'t']]);
    }
    try{
      const after=await inspect();
      if(after && !after.a.is_reserved && after.b.is_reserved)return success;
      if(cross && after && !after.a.is_reserved && !after.b.is_reserved)
        return {status:'unknown',message:'رزرو قبلی لغو شد، ولی رزرو جدید ثبت نشد. منو را دوباره بگیر و یک غذا انتخاب کن.'};
      if(after && after.a.is_reserved && !after.b.is_reserved)
        return stop('دانشگاه تغییر را تأیید نکرد. در بازخوانی، غذای قبلی هنوز رزرو است.');
    }catch{}
    return uncertain();
  }
  if(request?.replace)return replaceMeal(request.replace);
  if(request) return submitFoodReservationsOnPortal(request);
  // Only menu reads share this small pool. Reservation writes stay sequential.
  const queue=vendors.slice();
  result.accessible_venues=vendors.map(v=>v.key);
  async function loadVendor(vendor){
    const option=availableOptions.find(x=>x.value===vendor.value);
    if(!option){
      result.venue_errors.push({restaurant_key:vendor.key,unavailable:true,error:`این رستوران در فهرست قابل‌دسترسی حساب فعلی نیست (${vendor.name}).`});
      return;
    }
    let venueOk=false;
    for(const week of endpoints){
      try{
        const body=new URLSearchParams(tokenMode?
          {personGroupToken:String(personGroup.value),restaurantToken:vendor.value,isKiosk:'false'}:
          {personGroupId:String(personGroup.value),restId:vendor.id,isKiosk:'false'});
        const readMenu=()=>fetch(new URL(week.path,location.origin).href,{
          method:'POST',credentials:'include',redirect:'follow',
          headers:{'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8','X-Requested-With':'XMLHttpRequest'},
          signal:AbortSignal.timeout(15000), body:body.toString()
        });
        // A single retry for transient failures on the read-only menu endpoints.
        let response;
        try{response=await readMenu()}
        catch(error){
          if(!['TimeoutError','TypeError'].includes(error.name))throw error;
        }
        if(!response||[502,503,504].includes(response.status)){
          await new Promise(resolve=>setTimeout(resolve,350));
          response=await readMenu();
        }
        if(!response.ok) throw new Error(`پاسخ سامانه ${response.status}`);
        const html=await response.text();
        if(/name=["']password["']|ورود به سامانه|صفحه ورود/i.test(html)&&!html.includes('PhoneView')) throw new Error('نشست ورود معتبر نیست؛ دوباره در سامانه غذا وارد شو.');
        const parsed=parseMenuHtml(html,vendor,week.label);
        if(!parsed.rows.length) throw new Error('غذایی خوانده نشد؛ منوی قبلی حفظ شد.');
        if(parsed.dateKeys.length){
          result.items.push(...parsed.rows);
          result.week_ranges.push({restaurant_key:vendor.key,week_key:week.key,week_label:week.label,range_start:parsed.dateKeys[0],range_end:parsed.dateKeys[parsed.dateKeys.length-1]});
          venueOk=true;
        }else{
          throw new Error('تاریخ‌های این هفته در پاسخ سامانه پیدا نشد.');
        }
      }catch(error){
        const message=String(error?.message||error);
        const safe=tokenMode&&!/^(پاسخ سامانه [0-9]{3}|نشست ورود معتبر نیست؛ دوباره در سامانه غذا وارد شو\.|ساختار منوی رستوران در پاسخ سامانه پیدا نشد\.|غذایی خوانده نشد؛ منوی قبلی حفظ شد\.|تاریخ‌های این هفته در پاسخ سامانه پیدا نشد\.|عنوان غذا خوانده نشد\.)$/.test(message)?'دریافت منو ناموفق بود.':message.slice(0,180);
        result.venue_errors.push({restaurant_key:vendor.key,week_key:week.key,error:`${week.label}: ${safe}`});
      }
    }
    if(venueOk) result.venues_checked.push(vendor.key);
  }
  async function worker(){
    while(queue.length)await loadVendor(queue.shift());
  }
  await Promise.all(Array.from({length:Math.min(tokenMode?1:3,queue.length)},worker));
  const order=new Map(vendors.map((v,i)=>[v.key,i]));
  for(const list of [result.items,result.week_ranges,result.venue_errors])list.sort((a,b)=>order.get(a.restaurant_key)-order.get(b.restaurant_key));
  const unique=new Map();
  for(const item of result.items){
    const key=[item.service_date,item.meal_type,item.restaurant_key,item.food_name,item.price_value].join('|');
    unique.set(key,item);
  }
  result.items=[...unique.values()];
  result.venues_checked=[...new Set(result.venues_checked)];
  const dates=result.items.map(x=>x.service_date).filter(Boolean).sort();
  result.range_start=dates[0]||''; result.range_end=dates[dates.length-1]||'';
  const lunch=result.items.filter(x=>x.meal_type==='lunch').length;
  const dinner=result.items.filter(x=>x.meal_type==='dinner').length;
  const currentVenues=new Set(result.week_ranges.filter(x=>x.week_key==='current').map(x=>x.restaurant_key)).size;
  const nextVenues=new Set(result.week_ranges.filter(x=>x.week_key==='next').map(x=>x.restaurant_key)).size;
  result.preview_text=`${result.items.length} گزینه غذا دریافت شد؛ ${lunch} ناهار و ${dinner} شام. هفته جاری: ${currentVenues} رستوران؛ هفته بعد: ${nextVenues} رستوران. منوی هر دو هفته جداگانه ذخیره می‌شود.`;
  if(!result.items.length && !result.venues_checked.length) throw new Error(result.venue_errors.map(x=>x.error).join(' | ')||'هیچ منویی دریافت نشد.');
  return result;


// UniDesk reservation worker. Authentication remains inside the already logged-in
// AUT Food page; this worker never reads or transfers cookies or tokens.
async function submitFoodReservationsOnPortal(payload) {
  const reservations = Array.isArray(payload?.reservations) ? payload.reservations : [];
  const blocked = Array.isArray(payload?.blocked) ? payload.blocked.map(x => ({
    ...x, success: false, message: x.reason || 'این انتخاب آماده ثبت نیست.'
  })) : [];
  const results = [];
  const allowedRestaurantIds = new Map(vendors.map(v=>[v.key,v.id]));
  const clean = value => String(value || '').replace(/\s+/g, ' ').trim();

  const fail = (item, message) => results.push({
    item_ref: item.item_ref, service_date: item.service_date, meal_type: item.meal_type,
    restaurant_key: item.restaurant_key, restaurant_name: item.restaurant_name,
    food_name: item.food_name, success: false, message: clean(message).slice(0, 500)
  });
  const pass = (item, message) => results.push({
    item_ref: item.item_ref, service_date: item.service_date, meal_type: item.meal_type,
    restaurant_key: item.restaurant_key, restaurant_name: item.restaurant_name,
    food_name: item.food_name, success: true, message: clean(message).slice(0, 500)
  });

  if (!reservations.length) return { results, blocked };

  const personGroupId = String(reservations[0].person_group_id || '');
  const walletId = String(reservations[0].wallet_id || '1');
  if (!/^\d+$/.test(personGroupId) || !/^\d+$/.test(walletId)) {
    reservations.forEach(item => fail(item, 'شناسه گروه یا کیف پول معتبر نیست؛ منوی غذا را دوباره از سامانه همگام‌سازی کن.'));
    return { results, blocked };
  }
  if (reservations.some(item => String(item.person_group_id || '') !== personGroupId || String(item.wallet_id || '1') !== walletId)) {
    reservations.forEach(item => fail(item, 'گروه دانشجویی یا کیف پول انتخاب‌ها یکسان نیست.'));
    return { results, blocked };
  }
  if (!document.querySelector('#PersonGroup') || !document.querySelector('#Restaurant')) {
    reservations.forEach(item => fail(item, 'صفحه رزرو غذا در این تب باز نیست؛ در سامانه وارد صفحه رزرو شو.'));
    return { results, blocked };
  }
  const currentGroup = String(document.querySelector('#PersonGroup')?.value || '');
  const currentWallet = String(document.querySelector('#EWalletId')?.value || '1');
  const activeRestaurantIds = new Set([...document.querySelector('#Restaurant').options].filter(o=>!o.disabled).map(optionId) );
  if (currentGroup !== personGroupId) {
    reservations.forEach(item => fail(item, 'گروه فعال سامانه با گروهی که منو از آن دریافت شده یکسان نیست؛ گروه را در سامانه انتخاب و منو را دوباره همگام‌سازی کن.'));
    return { results, blocked };
  }
  if (currentWallet !== walletId) {
    reservations.forEach(item => fail(item, 'کیف پول فعال سامانه با کیف پول انتخاب‌شده هنگام همگام‌سازی یکسان نیست؛ منو را دوباره همگام‌سازی کن.'));
    return { results, blocked };
  }

  const groups = new Map();
  for (const item of reservations) {
    const restId = String(item.restaurant_id || '');
    if (allowedRestaurantIds.get(item.restaurant_key) !== restId) {
      fail(item, 'شناسه رستوران با فهرست واقعی UniDesk تطبیق ندارد؛ منو را دوباره همگام‌سازی کن.');
      continue;
    }
    if (!item.reservation_id || !/^[A-Za-z0-9_:-]{10,500}$/.test(String(item.reservation_id))) {
      fail(item, 'شناسه ثبت این غذا موجود یا معتبر نیست؛ منوی رستوران را دوباره همگام‌سازی کن.');
      continue;
    }
    if (item.data_food_options) {
      fail(item, 'این غذا گزینه جانبی یا ترکیبی دارد که در این نسخه پشتیبانی نمی‌شود؛ آن را مستقیماً در سامانه ثبت کن.');
      continue;
    }
    const endpoint = item.week_endpoint === 'next' ? '/Reserves/GetNextReservePage' : '/Reserves/GetCurrentReservePage';
    const key = `${restId}|${endpoint}`;
    if (!groups.has(key)) groups.set(key, { restId, endpoint, items: [] });
    groups.get(key).items.push(item);
  }

  async function getMenuPage(group) {
    const params = new URLSearchParams({ personGroupId, restId: group.restId, isKiosk: 'false' });
    const response = await fetch(new URL(group.endpoint, location.origin).href, {
      method: 'POST', signal: AbortSignal.timeout(20000), credentials: 'include', redirect: 'error', cache: 'no-store',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest' },
      body: params.toString()
    });
    const html = await response.text();
    if (!response.ok) throw new Error(`دریافت منوی به‌روز ناموفق بود (HTTP ${response.status}).`);
    if (/name=["']password["']|ورود به سامانه|صفحه ورود/i.test(html) && !html.includes('PhoneView')) {
      throw new Error('نشست ورود معتبر نیست یا منقضی شده؛ در Chrome دوباره وارد سامانه تغذیه شو.');
    }
    const doc = new DOMParser().parseFromString(html, 'text/html');
    if (!doc.querySelector('.PhoneView')) throw new Error('ساختار منوی جدید از سامانه دریافت نشد.');
    return doc;
  }

  for (const group of groups.values()) {
    const unavailableForActiveGroup = group.items.filter(item => !activeRestaurantIds.has(String(item.restaurant_id || '')));
    unavailableForActiveGroup.forEach(item => fail(item, 'این رستوران در فهرست گروه فعال فعلی سامانه وجود ندارد؛ گروه را بررسی و منو را دوباره همگام‌سازی کن.'));
    group.items = group.items.filter(item => activeRestaurantIds.has(String(item.restaurant_id || '')));
    if (!group.items.length) continue;
    let doc;
    try {
      doc = await getMenuPage(group);
    } catch (error) {
      group.items.forEach(item => fail(item, error?.message || 'دریافت منوی به‌روز ناموفق بود.'));
      continue;
    }

    const vendor = vendors.find(v=>v.id===group.restId);
    if(!vendor || personGroup.value!==personGroupId || String(document.querySelector('#EWalletId')?.value||'1')!==walletId){
      group.items.forEach(item=>fail(item,'گروه، رستوران یا کیف پول تغییر کرد.'));
      continue;
    }
    const fresh = parseMenuHtml(doc.documentElement.outerHTML,vendor,'').rows;
    const eligible = [];
    for (const item of group.items) {
      const checkbox = [...doc.querySelectorAll('.PhoneView input.reserveFoodCheckBox[type="checkbox"]')]
        .find(input => String(input.id || '').split('---')[0] === String(item.reservation_id));
      if (!checkbox) {
        fail(item, 'غذا در منوی تازه سامانه پیدا نشد؛ ممکن است منو تغییر کرده باشد.');
        continue;
      }
      const matches=fresh.filter(x=>x.reservation_id===item.reservation_id);
      const row=matches[0];
      if(matches.length!==1 || row.food_name!==item.food_name || row.service_date!==item.service_date ||
         row.meal_type!==item.meal_type || row.price_value!==item.price_value || !row.price_label ||
         row.data_food_options || row.data_precount!==item.data_precount){
        fail(item,'مشخصات یا قیمت غذا تغییر کرده یا قابل بررسی نیست. منو را دوباره بگیر.');
        continue;
      }
      if(fresh.some(x=>x.service_date===item.service_date && x.meal_type===item.meal_type && x.is_reserved && x.reservation_id!==item.reservation_id)){
        fail(item,'این وعده رزرو دیگری دارد. منو را دوباره بگیر.');
        continue;
      }
      const alreadyReserved = checkbox.checked || String(checkbox.getAttribute('data-prechecked') || '').toLowerCase() === 'true' || checkbox.hasAttribute('checked');
      if (alreadyReserved) {
        pass(item, 'این غذا هنگام بررسی در سامانه از قبل رزرو شده بود.');
        continue;
      }
      if (checkbox.disabled) {
        fail(item, 'گزینه غذا در سامانه غیرفعال است یا مهلت رزرو آن گذشته است.');
        continue;
      }
      const precount = Math.max(0, Math.min(20, Number(item.data_precount || checkbox.getAttribute('data-precount') || 0)));
      // Each selected meal is one package. The AUT form's count field is fco1.
      const count = 1;
      const options = '';
      const diet = item.diet_selected ? '1' : '0';
      const dataId = `${item.reservation_id}tfco${count}pco${precount}options|${options}|diet:${diet}`;
      eligible.push({ item, dataId });
    }
    if (!eligible.length) continue;

    const form = new URLSearchParams();
    eligible.forEach(x => form.append('DataId[]', x.dataId));
    form.set('type', 'Index');
    form.set('personGroupId', personGroupId);
    form.set('restId', group.restId);
    form.set('firstEWalletId', walletId);

    let submitError = '';
    try {
      const response = await fetch(new URL('/Reserves/Index', location.origin).href, {
        method: 'POST', signal: AbortSignal.timeout(20000), credentials: 'include', redirect: 'error', cache: 'no-store',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest' },
        body: form.toString()
      });
      const responseHtml = await response.text();
      if (!response.ok) submitError = `سامانه ثبت را نپذیرفت (HTTP ${response.status}).`;
      if (/name=["']password["']|ورود به سامانه|صفحه ورود/i.test(responseHtml) && !responseHtml.includes('PhoneView')) {
        submitError = 'نشست ورود هنگام ثبت منقضی شد؛ نتیجه سفارش را در سامانه بررسی کن.';
      }
      if (!submitError) {
        const responseDoc = new DOMParser().parseFromString(responseHtml, 'text/html');
        const inlineError = clean(responseDoc.querySelector('.alert-danger, .text-danger, .field-validation-error')?.textContent || '');
        if (inlineError) submitError = inlineError;
      }
    } catch (error) {
      submitError = error?.message || 'ارتباط هنگام ارسال درخواست ثبت قطع شد.';
    }

    // Even when the POST response errors or is lost, re-read the menu first.
    // The server may have committed the reservation before the connection failed;
    // checking avoids asking the user to submit a possible duplicate.
    if (submitError) {
      let afterErrorDoc = null;
      try { afterErrorDoc = await getMenuPage(group); } catch { /* retain an explicit unknown outcome below */ }
      for (const { item } of eligible) {
        const checkbox = afterErrorDoc && [...afterErrorDoc.querySelectorAll('.PhoneView input.reserveFoodCheckBox[type="checkbox"]')]
          .find(input => String(input.id || '').split('---')[0] === String(item.reservation_id));
        const reserved = !!checkbox && (checkbox.checked || checkbox.hasAttribute('checked') || String(checkbox.getAttribute('data-prechecked') || '').toLowerCase() === 'true');
        if (reserved) pass(item, 'پاسخ ثبت خطا داشت، اما رزرو پس از بازخوانی در سامانه تأیید شد.');
        else fail(item, `${submitError} ${afterErrorDoc ? 'رزرو در بازخوانی تأیید نشد؛ وضعیت را در سامانه بررسی کن.' : 'وضعیت رزرو نامشخص است؛ پیش از تلاش دوباره، سامانه را بررسی و همگام‌سازی کن.'}`);
      }
      continue;
    }

    // Verify the server's persisted state instead of assuming HTTP 200 means booked.
    let verifiedDoc;
    try {
      verifiedDoc = await getMenuPage(group);
    } catch (error) {
      eligible.forEach(x => fail(x.item, `درخواست ارسال شد اما تأیید رزرو از سامانه قابل دریافت نبود: ${error?.message || error}`));
      continue;
    }
    for (const { item } of eligible) {
      const checkbox = [...verifiedDoc.querySelectorAll('.PhoneView input.reserveFoodCheckBox[type="checkbox"]')]
        .find(input => String(input.id || '').split('---')[0] === String(item.reservation_id));
      const reserved = !!checkbox && (checkbox.checked || checkbox.hasAttribute('checked') || String(checkbox.getAttribute('data-prechecked') || '').toLowerCase() === 'true');
      if (reserved) pass(item, 'رزرو توسط سامانه تأیید شد.');
      else {
        const alertText = clean(verifiedDoc.querySelector('.alert-danger, .text-danger, .field-validation-error')?.textContent || '');
        fail(item, alertText || 'درخواست ارسال شد اما سامانه رزرو را در بازخوانی تأیید نکرد؛ برای جلوگیری از ثبت تکراری، وضعیت را در سامانه بررسی کن.');
      }
    }
  }

  return { results, blocked };
}


})
