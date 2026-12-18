const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const run=(name,c)=>vm.runInNewContext(fs.readFileSync('static/'+name+'.js','utf8'),c);
async function check(mode,tab,ready=false,native=false){
 const nodes={},store=new Map();
 const ctx={location:{origin:'http://127.0.0.1:8766',hash:tab?'#desktop='+'A'.repeat(43):''},
  history:{replaceState(){ctx.location.hash=''}},
  sessionStorage:{setItem:(k,v)=>store.set(k,v),getItem:k=>store.get(k)},
  document:{getElementById:id=>nodes[id]},setTimeout,clearTimeout,AbortController,AbortSignal,
  fetch:async()=>({ok:true,text:async()=>'3.0.3-beta'}),
  api:async(url,opts)=>{
   assert.equal(url,'/api/desktop/check');
   assert.equal(opts.headers['X-UD-Desktop'],tab?'A'.repeat(43):'');
   return {ready,native};
  }};
 run('desktop',ctx); // Sign-in page before navigation
 assert.equal(ctx.location.hash,'');
 Object.assign(nodes,{installDesktopUpdate:{dataset:{mode},hidden:true},installReason:{},
   updateStatus:{},checkUpdate:{},currentVersion:{textContent:'3.0.2-beta'}});
 run('updates',ctx);
 run('desktop',ctx);
 await nodes.checkUpdate.onclick();
 assert.equal(nodes.installDesktopUpdate.hidden,!(ready||native));
 assert.match(nodes.updateStatus.textContent,(ready||native)?/آمادهٔ نصب/:/آمادهٔ دانلود/);
 return nodes.installReason.textContent;
}
(async()=>{
 assert.match(await check('hosted',false),/مدیر سرور/);
 assert.match(await check('direct',false),/run_windows/);
 assert.match(await check('custom',false),/سفارشی/);
 assert.match(await check('launcher',false),/معتبر نیست/);
 assert.match(await check('launcher',true),/معتبر نیست/);
 assert.equal(await check('launcher',true,true),'');
 assert.match(await check('launcher',true,false,true),/ویندوز/);
 assert.match(await check('launcher',false,false,true),/ویندوز/);
 console.log('Desktop update availability passed');
})().catch(err=>{console.error(err);process.exitCode=1});
