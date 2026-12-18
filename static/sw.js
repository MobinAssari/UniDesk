// Cache ONLY these public, static offline-shell files. Never cache pages, API responses, credentials or files.
const CACHE='ud-public-offline-v36-1';
const SHELL='/static/offline.html';
const PUBLIC=[SHELL,'/static/offline.css','/static/offline-crypto.js','/static/offline-view.js','/static/Vazir.woff2','/static/ud192.png'];
self.addEventListener('install',event=>event.waitUntil((async()=>{
 const cache=await caches.open(CACHE);
 for(const path of PUBLIC){const response=await fetch(path,{cache:'no-store',credentials:'omit',redirect:'error'});if(!response.ok)throw Error('offline shell');await cache.put(path,response);}
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{for(const name of await caches.keys())if(name.startsWith('ud-public-offline-')&&name!==CACHE)await caches.delete(name);await self.clients.claim()})()));
self.addEventListener('fetch',event=>{
 const r=event.request,u=new URL(r.url);if(r.method!=='GET'||u.origin!==self.location.origin)return;
 if(r.mode==='navigate'&&u.pathname==='/'){
   event.respondWith(fetch(r,{cache:'no-store'}).catch(async()=>{const c=await caches.open(CACHE);return await c.match(SHELL)||new Response('UniDesk offline. Reconnect.',{status:503,headers:{'Content-Type':'text/plain','Cache-Control':'no-store'}})}));return;
 }
 if(!u.search&&PUBLIC.includes(u.pathname))event.respondWith((async()=>{const c=await caches.open(CACHE);return await c.match(u.pathname)||fetch(r,{cache:'no-store'})})());
});
self.addEventListener('push',event=>{event.waitUntil(self.registration.showNotification('UniDesk',{body:'اعلان جدید داری. برای مشاهده وارد یونی‌دسک شو.',icon:'/static/ud192.png',tag:'ud-generic-push'}))});
self.addEventListener('notificationclick',event=>{event.notification.close();event.waitUntil((async()=>{const windows=await self.clients.matchAll({type:'window',includeUncontrolled:true});const home=windows.find(c=>new URL(c.url).origin===self.location.origin);if(home){if(new URL(home.url).pathname!=='/')await home.navigate('/');await home.focus();return;}await self.clients.openWindow('/')})())});
