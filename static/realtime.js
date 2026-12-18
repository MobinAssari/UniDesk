/* A disposable, read-only WebSocket signal channel. HTTP is source of truth. */
(()=>{
'use strict';
globalThis.UDRealtime={
 async request(fetcher,url,options={},timeout=20000){
  if(typeof AbortController==='undefined')return fetcher(url,options);
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeout);
  try{return await fetcher(url,{...options,signal:controller.signal})}
  finally{clearTimeout(timer)}
 },
 create(kind,onUpdate,onState=()=>{}){
  let key='',socket=null,retry=null,watchdog=null,batch=null,failures=0,live=false;
  const state=v=>{live=v;onState(v?'live':key?'fallback':'idle');};
  function clear(){
   clearTimeout(batch);batch=null;
   clearTimeout(retry);clearTimeout(watchdog);retry=watchdog=null;
   const old=socket;socket=null;
   if(old){old.onopen=old.onmessage=old.onerror=old.onclose=null;try{old.close()}catch{}}
  }
  function stop(){key='';clear();failures=0;state(false)}
  function schedule(){
   if(!key||retry!==null||document.hidden||globalThis.navigator?.onLine===false)return;
   const delay=Math.min(30000,1000*2**Math.min(failures++,5))*(.8+Math.random()*.2);
   retry=setTimeout(()=>{retry=null;connect()},delay);
  }
  function lost(current){
   if(socket!==current)return;
   clear();state(false);schedule();
  }
  function arm(current,ms){clearTimeout(watchdog);watchdog=setTimeout(()=>lost(current),ms)}
  function connect(){
   if(!key||socket||document.hidden||globalThis.navigator?.onLine===false||typeof WebSocket==='undefined')return;
   const token=document.querySelector('meta[name=ud-page]')?.content;
   if(!token)return;
   let current;
   try{current=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/api/realtime/'+kind+'/'+encodeURIComponent(key))}catch{schedule();return}
   socket=current;arm(current,8000);
   current.onopen=()=>{if(socket===current){try{current.send(token)}catch{lost(current)}}};
   current.onmessage=e=>{
    if(socket!==current)return;
    let data;try{data=JSON.parse(e.data)}catch{return}
    if(!data||!['ready','changed','ping'].includes(data.type)||(!live&&data.type!=='ready'))return;
    if(data.type==='ready'){failures=0;state(true)}
    arm(current,45000);
    // A fixed window bounds latency even under continuous traffic.
    if(data.type==='changed'){
     if(batch===null)batch=setTimeout(()=>{
      if(socket!==current)return;
      batch=null;onUpdate();
     },120);
     return;
    }
    clearTimeout(batch);batch=null;
    // Reconcile on connect and heartbeat as well as mutations. Missed signals
    // are harmless, and existing classroom presence timestamps keep updating.
    onUpdate();
   };
   current.onclose=current.onerror=()=>lost(current);
  }
  function start(id){
   if(!id)return stop();
   if(key===id){if(!socket&&retry===null)connect();return}
   stop();key=id;state(false);connect();
  }
  return {start,stop,get live(){return live}};
 }
};
})();
