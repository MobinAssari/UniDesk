(()=>{
  const check=document.getElementById('checkUpdate');
  const status=document.getElementById('updateStatus');
  const current=document.getElementById('currentVersion').textContent.trim();
  function parts(value){
    const m=/^(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})(?:-(alpha|beta|rc)(?:\.(\d{1,6}))?)?$/.exec(value);
    if(!m)throw Error('version');
    return [+m[1],+m[2],+m[3],['alpha','beta','rc','stable'].indexOf(m[4]||'stable'),Number(m[5]||0)];
  }
  const next=document.getElementById('releaseNext');
  const compare=(x,y)=>{
    const b=parts(y);
    return parts(x).map((n,i)=>n-b[i]).find(n=>n!==0)||0;
  };
  function catalog(rows,version){
    if(!Array.isArray(rows)||!rows.length||rows.length>500||rows[0]?.[0]!==version)throw Error('catalog');
    rows.forEach((row,i)=>{
      if(!Array.isArray(row)||row.length<3||row.length>10||
        row.some(x=>typeof x!=='string'||!x.trim()||x.length>600)||
        (i&&compare(rows[i-1][0],row[0])<=0))throw Error('row');
    });
    return rows;
  }
  function add(parent,tag,text){
    const node=document.createElement(tag);
    if(text)node.textContent=text;
    parent.append(node);
    return node;
  }
  function render(parent,[version,title,...items],currentRow=false){
    const block=add(parent,currentRow?'div':'details');
    if(currentRow)add(block,'strong',title);
    else{
      block.className='releaseRow';
      const summary=add(block,'summary');
      add(summary,'bdi',version).dir='ltr';
      add(summary,'span',title);
    }
    const list=add(block,'ul');
    items.forEach(item=>add(list,'li',item));
    return block;
  }
  if(next){
    const box=document.getElementById('releaseCurrent');
    try{
      const [now,...past]=catalog(JSON.parse(document.getElementById('releaseData').textContent),current);
      render(box,now,true);
      past.forEach(row=>render(document.getElementById('releaseHistory'),row));
    }catch{
      box.textContent='توضیحات این نسخه در دسترس نیست.';
      document.getElementById('releaseArchive').hidden=true;
    }
  }
  let pending;
  async function preview(version){
    const controller=pending=new AbortController();
    const timer=setTimeout(()=>controller.abort(),5000);
    next.textContent='در حال دریافت تغییرات…';
    try{
      const res=await fetch('https://raw.githubusercontent.com/MobinAssari/UniDesk/main/static/releases.json?check='+Date.now(),{
        credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store',redirect:'error',signal:controller.signal
      });
      if(!res.ok)throw Error('notes');
      const rows=catalog(await res.json(),version).filter(row=>compare(row[0],current)>0);
      if(controller.signal.aborted)return;
      next.replaceChildren();
      add(next,'strong','با این به‌روزرسانی چه تغییر می‌کند؟');
      rows.forEach((row,i)=>render(next,row).open=i===0);
    }catch{
      if(pending===controller)next.textContent='دریافت توضیحات نسخه ممکن نشد. می‌توانی دوباره بررسی کنی.';
    }finally{clearTimeout(timer)}
  }
  check.onclick=async()=>{
    if(check.disabled)return;
    pending?.abort();
    pending=null;
    if(next)next.replaceChildren();
    const install=document.getElementById('installDesktopUpdate');
    if(install)install.hidden=true;
    check.disabled=true;
    status.textContent='در حال بررسی گیت‌هاب…';
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),9000);
    try{
      const response=await fetch('https://raw.githubusercontent.com/MobinAssari/UniDesk/main/static/version.txt?check='+Date.now(),{
        credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store',redirect:'error',signal:controller.signal
      });
      if(!response.ok)throw Error('unavailable');
      const latest=(await response.text()).trim();
      const diff=compare(latest,current);
      if(diff>0 && next)void preview(latest);
      const ready=diff>0 && install?.onclick && await install.canInstall();
      if(ready){
        install.dataset.version=latest;
        install.hidden=false;
      }
      status.textContent=diff>0?'نسخهٔ جدید \u2066'+latest+'\u2069 آمادهٔ '+(ready?'نصب':'دانلود')+' است.':diff<0?'نسخهٔ در حال اجرا از نسخهٔ گیت‌هاب جدیدتر است.':'آخرین نسخه را داری.';
    }catch{
      status.textContent='بررسی نسخه ممکن نشد. اتصال به گیت‌هاب را بررسی کن یا از لینک دانلود مستقیم استفاده کن.';
    }finally{
      clearTimeout(timeout);
      check.disabled=false;
    }
  };
})();
