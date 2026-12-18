const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {webcrypto}=require('node:crypto');
(async()=>{
 const store=new Map();const ctx={TextEncoder,TextDecoder,crypto:webcrypto,btoa,atob,Date,Uint8Array,localStorage:{getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)}};
 vm.createContext(ctx);vm.runInContext(fs.readFileSync('static/offline-crypto.js','utf8'),ctx);
 const api=ctx.UDOffline;assert.equal(api.record(),null);await assert.rejects(api.save({tasks:['private title']},'1234'));
 await api.save({tasks:['private title']},'my separate offline phrase');assert(!store.get(api.KEY).includes('private title'));
 const saved=store.get(api.KEY);const obj=JSON.parse(saved);assert.equal(obj.v,1);await assert.rejects(api.unlock('wrong password'));assert.equal((await api.unlock('my separate offline phrase')).data.tasks[0],'private title');
 const bad={...obj,cipher:(obj.cipher[0]==='A'?'B':'A')+obj.cipher.slice(1)};store.set(api.KEY,JSON.stringify(bad));await assert.rejects(api.unlock('my separate offline phrase'));
 store.set(api.KEY,JSON.stringify({...obj,created:Date.now()-api.MAX_AGE-1000}));assert.equal(api.record(),null);assert.equal(store.has(api.KEY),false);
 store.set(api.KEY,saved);api.clear();assert.equal(api.record(),null);
 const events={},cache=new Map();let network=true;
 const sw={self:{location:{origin:'https://desk.test'},addEventListener:(n,fn)=>events[n]=fn,clients:{claim:async()=>{}}},URL,Response,fetch:async(p)=>{if(!network)throw Error('offline');return new Response('public '+(typeof p==='string'?p:p.url))},caches:{open:async()=>({put:async(k,v)=>cache.set(k,v),match:async k=>cache.get(k)}),keys:async()=>[],delete:async()=>{}}};
 vm.runInNewContext(fs.readFileSync('static/sw.js','utf8'),sw);let wait;events.install({waitUntil:p=>wait=p});await wait;assert.equal(cache.size,6);assert([...cache.keys()].every(k=>k.startsWith('/static/')));
 function request(path,mode='cors',method='GET'){let response;events.fetch({request:{url:'https://desk.test'+path,mode,method},respondWith:p=>response=p});return response}
 assert.equal(request('/api/tasks'),undefined);assert.equal(request('/files/private.pdf'),undefined);assert.equal(request('/','navigate','POST'),undefined);assert.equal(request('/static/offline.css?other=1'),undefined);
 network=false;assert.match(await (await request('/','navigate')).text(),/offline.html/);assert.match(await (await request('/static/offline-view.js')).text(),/offline-view/);
 console.log('Passed: encrypted snapshot, wrong password, tamper, expiration, deletion; public cache allowlist and no API/write interception.');
})().catch(e=>{console.error(e);process.exitCode=1});
