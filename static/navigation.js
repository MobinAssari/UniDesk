// Each browser entry owns its view settings. Never serialize forms or account data.
window.UDNavigation=(()=>{
  const filters={
    tasks:['taskFilter','taskCourseFilter'],
    files:['fileKindFilter','fileCourseFilter'],
    notes:['noteKindFilter','noteCourseFilter']
  };
  let active='',ready=false,timer,frame;
  const allowed=name=>Object.hasOwn(pages,name)&&!!$('page-'+name)&&
    (name!=='admin'||!!document.querySelector('[data-go="admin"]:not([hidden])'));
  const hash=name=>'#/'+name;
  function snapshot(name){
    const view={page:name,y:Math.max(0,window.scrollY)};
    for(const key of filters[name]||[])view[key]=$(key).value;
    if(name==='food')view.week=state.foodWeekOffset;
    if(name==='schedule'){view.day=$('scheduleDateSelect').value;view.mode=state.scheduleMode}
    if(name==='calendar'){view.anchor=dateKey(state.calendarAnchor);view.selected=state.calendarSelectedKey}
    return view;
  }
  function save(){
    clearTimeout(timer);
    if(!ready||!active||location.hash!==hash(active))return;
    history.replaceState(snapshot(active),'',hash(active));
  }
  function restore(name,view){
    if(!view||view.page!==name)return;
    const valid=s=>typeof s==='string'&&/^20\d\d-\d\d-\d\d$/.test(s)&&dateKey(parseDateKey(s))===s;
    for(const key of filters[name]||[]){
      const select=$(key);
      if(Array.from(select.options).some(o=>o.value===view[key]))select.value=view[key];
    }
    if(name==='food'&&[0,1].includes(view.week))state.foodWeekOffset=view.week;
    if(name==='schedule'){
      if(valid(view.day))$('scheduleDateSelect').value=view.day;
      if(['day','week'].includes(view.mode))state.scheduleMode=view.mode;
    }
    if(name==='calendar'&&valid(view.anchor)){
      state.calendarAnchor=parseDateKey(view.anchor);
      state.calendarSelectedKey=valid(view.selected)?view.selected:null;
    }
  }
  function display(name,view){
    cancelAnimationFrame(frame);
    active=name;
    restore(name,view);
    renderPage(name);
    document.title=pages[name]+' | UniDesk';
    const y=view?.page===name&&Number.isFinite(view.y)?view.y:0;
    window.scrollTo({top:y,behavior:'instant'});
    frame=requestAnimationFrame(()=>{
      if(active!==name)return;
      window.scrollTo({top:y,behavior:'instant'});
      save();
    });
  }
  function fromURL(){
    if(!ready)return;
    clearTimeout(timer);
    const target=location.hash.slice(2);
    const valid=location.hash.startsWith('#/')&&allowed(target);
    const name=valid?target:'home';
    if(!valid&&location.hash)toast('این صفحه در دسترس نیست. به خانه برگشتی.');
    const view=valid?history.state:null;
    history.replaceState(view,'',hash(name));
    display(name,view);
  }
  function go(name){
    if(!allowed(name))return;
    if(!ready){history.replaceState(null,'',hash(name));renderPage(name);return}
    save();
    if(active!==name)history.pushState(null,'',hash(name));
    display(name,null);
  }
  window.addEventListener('popstate',()=>{if(ready)fromURL()});
  window.addEventListener('hashchange',()=>{if(ready&&location.hash!==hash(active))fromURL()});
  window.addEventListener('pagehide',save);
  window.addEventListener('scroll',()=>{clearTimeout(timer);timer=setTimeout(save,125)},{passive:true});
  document.addEventListener('change',save);
  document.addEventListener('click',()=>{clearTimeout(timer);timer=setTimeout(save,50)});
  return {go,start(){
    if(ready){save();display(active,history.state);return}
    ready=true;
    history.scrollRestoration='manual';
    fromURL();
  }};
})();
