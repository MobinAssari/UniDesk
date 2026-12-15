const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const code=fs.readFileSync('static/ui.js','utf8');
async function check(login){
 const html=fs.readFileSync(login?'signin.html':'dashboard.html','utf8');
 const nodes=Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(([,id])=>[id,{classList:{toggle(){}},scrollIntoView(){}}]));
 let page,save;
 const root={dataset:{theme:'dark'}};
 const sandbox={document:{documentElement:root,getElementById:x=>nodes[x],querySelector:()=>({}),querySelectorAll:()=>[],addEventListener(){}},
  localStorage:{getItem(){},setItem(){}},window:{},postLocal:async(url,data)=>{assert.equal(url,'/api/experience');save=data},
  api:async()=>({food:'1700000000',courses:''}),showPage:x=>page=x};
 vm.runInNewContext(code,sandbox);
 await nodes.themeSwitch.onclick();
 assert.equal(root.dataset.theme,'light');
 if(login)return assert.equal(save,undefined);
 assert.equal(save.theme,'light');
 assert.match(nodes.stampFood.textContent,/آخرین دریافت/);
 for(const target of ['profile','food','settings']){
   nodes.stepAction.onclick();assert.equal(page,target);
   await nodes.stepNext.onclick();
 }
 assert.equal(save.guide,'closed');
 assert.equal(nodes.welcomeGuide.hidden,true);
 await nodes.replayGuide.onclick();
 assert.equal(page,'home');assert.equal(save.guide,'open');
 assert.equal(nodes.steps.value,1);
 nodes.stepNext.onclick();nodes.stepBack.onclick();assert.equal(nodes.steps.value,1);
}
check(false).then(()=>check(true)).then(()=>console.log('Guide navigation, persistence, sync stamp and themes passed'));
