const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('static/chat.js','utf8');
const html=fs.readFileSync('dashboard.html','utf8');
const nodes=Object.fromEntries([...(html+source).matchAll(/ id="([^"]+)"/g)].map(([,id])=>[id,{
 classList:{toggle(){},remove(){},add(){}},children:[],elements:[],files:[],value:'',close(){},focus(){},
 replaceChildren(){},querySelectorAll:()=>[],querySelector:()=>null,addEventListener(key,fn){this[key]=fn}
}]));
for(const [,id] of source.matchAll(/el\('([^']+)'\)/g))assert.ok(nodes[id],id);
const events={},sent=[],doc={hidden:false,addEventListener(k,f){events[k]=f}};
const room={id:'a',title:'Testing',online:2,count:2,unread:1};
const feed={seq:1,last:1,first:1,reading:0,prefs:{name:'Alice',defaultAnon:true,rules:true},alias:'Alias',
 anon:true,stats:{tired:{counts:{}}},messages:[{name:'Alias',text:'<img onerror=alert()>',seq:1,react:{},time:1730000000}]};
const context={document:doc,$:id=>nodes[id],esc:s=>String(s).replaceAll('<','&lt;'),fa:n=>n,toast(){},
 setInterval(){},setTimeout(){},sessionStorage:{getItem(){}},location:{hash:''},crypto:require('node:crypto'),
 api:async(url,params)=>{if(url.endsWith('/rooms'))return {rooms:[room]};if(params)sent.push(JSON.parse(params.body));return feed},
 showPage:name=>events['ud-page']({detail:name})};
let onUpdate,live=false;
context.UDRealtime={request:(fetcher,url,opts)=>fetcher(url,opts),create:(kind,update)=>{onUpdate=update;return {start(){},stop(){live=false},get live(){return live}}}};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 vm.runInNewContext(source,context);await tick();
 nodes['page-chat'].click({target:{closest:()=>({dataset:{cmd:'open',val:'a'}})}});await tick();
 assert.match(nodes.chatFlow.innerHTML,/&lt;img/);
 assert.equal(nodes.asAnon.checked,true);
 live=true;feed.messages.push({name:'Other',text:'instant',seq:2,react:{},time:1730000001});feed.seq=feed.last=2;onUpdate();await tick();assert.match(nodes.chatFlow.innerHTML,/instant/);
 nodes.messageText.value='sample';
 await nodes.sendChat.onsubmit({preventDefault(){}});
 const msg=sent.find(x=>x.op==='send');assert.equal(msg.anon,true);assert.equal(msg.text,'sample');
 console.log('Room navigation, escaping, alias default and sending passed');
})();
