/* Explicit, encrypted, device-local snapshot. Never save a plaintext copy. */
(function(root){
 'use strict';
 const KEY='ud-offline-v36',MAX_AGE=24*60*60*1000,ITER=600000;
 const enc=new TextEncoder(),dec=new TextDecoder();
 const b64=a=>btoa(String.fromCharCode(...new Uint8Array(a)));
 const un64=s=>Uint8Array.from(atob(s),x=>x.charCodeAt(0));
 async function key(password,salt){
   const material=await crypto.subtle.importKey('raw',enc.encode(password),'PBKDF2',false,['deriveKey']);
   return crypto.subtle.deriveKey({name:'PBKDF2',salt,iterations:ITER,hash:'SHA-256'},material,{name:'AES-GCM',length:256},false,['encrypt','decrypt']);
 }
 function clear(){try{localStorage.removeItem(KEY)}catch{}}
 function record(){try{const raw=localStorage.getItem(KEY);if(!raw)return null;const r=JSON.parse(raw);if(r.v!==1||!Number.isFinite(r.created)||r.created>Date.now()+60000||Date.now()-r.created>=MAX_AGE){clear();return null;}return r}catch{clear();return null}}
 async function save(data,password){
   if(typeof password!=='string'||password.length<10||password.length>128)throw Error('رمز آفلاین باید ۱۰ تا ۱۲۸ نویسه باشد.');
   const created=Date.now(),salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12));
   const plain=enc.encode(JSON.stringify({created,data}));if(plain.length>32000)throw Error('حجم خلاصه زیاد است.');
   const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv},await key(password,salt),plain);
   localStorage.setItem(KEY,JSON.stringify({v:1,created,salt:b64(salt),iv:b64(iv),cipher:b64(cipher)}));return created;
 }
 async function unlock(password){
   const r=record();if(!r)throw Error('خلاصه آفلاین موجود نیست یا منقضی شده است.');
   if(typeof password!=='string'||password.length>128)throw Error('رمز نامعتبر است.');
   try{const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:un64(r.iv)},await key(password,un64(r.salt)),un64(r.cipher));const value=JSON.parse(dec.decode(plain));if(value.created!==r.created||!record()||localStorage.getItem(KEY)!==JSON.stringify(r))throw Error();return value;}catch{throw Error('رمز اشتباه است یا خلاصه دیگر معتبر نیست.');}
 }
 root.UDOffline={KEY,MAX_AGE,record,save,unlock,clear};
})(globalThis);
