const assert=require('node:assert/strict');
const portal=require('node:vm').runInThisContext(require('node:fs').readFileSync('portal/food.js','utf8'));
global.location=new URL('https://food.aut.ac.ir/Reserves');
let crossMode=false;
const fields={'#PersonGroup':{value:'28'},'#Restaurant':{options:[{value:'1',textContent:'ترنج'}]},'#EWalletId':{value:'1'}};
global.document={querySelector:q=>fields[q]};
let mask=1, mode='',posts=[],disabled=false;
const names=['قرمه سبزی','عدس پلو'];
global.DOMParser=class{
 parseFromString(html){
  const date={textContent:'۱۴۰۵/۰۱/۰۱'};
  const foods=names.map((name,i)=>{
    const checked=!!(mask&(1<<i));
    const input={id:'mockReservation'+i+'---z',checked,disabled,
     getAttribute:key=>key==='data-precount'?String(+checked):''};
    const label={cloneNode:()=>({textContent:name,querySelectorAll:()=>[]}),querySelector:()=>({textContent:i?'۳۵۰٬۰۰۰':'۲۵۰٬۰۰۰'})};
    return {querySelector:q=>q.startsWith('input')?input:label};
  });
  const children=[{classList:{contains:()=>true},querySelector:()=>date},{querySelector:()=>({textContent:'ناهار'}),querySelectorAll:()=>crossMode?[foods[html==='1'?0:1]]:foods}];
  return {querySelector:()=>({children,querySelectorAll:()=>[date]})};
 }
};
global.fetch=async(url,opt)=>{
 if(url.endsWith('/Index')){
  const body=new URLSearchParams(opt.body);
  posts.push(body);
  if(crossMode){
    const first=body.get('restId')==='1';
    if(!first)assert.equal(mask,0);
    if(mode!=='reject')mask=first?0:2;
    return {ok:true,text:async()=>''};
  }
  mask=mode==='partial'?0:mode==='reject'?1:2;
  if(mode==='lost')throw Error('offline');
 }else assert.ok(url.endsWith('/GetNextReservePage'));
 return {ok:true,text:async()=>new URLSearchParams(opt.body).get('restId')};
};
const meal={restaurant_key:'toranj',restaurant_id:'1',wallet_id:'1',person_group_id:'28',service_date:'2026-03-21',meal_type:'lunch'};
const old={...meal,food_name:names[0],price_value:250000};
const next={...meal,food_name:names[1],price_value:350000};
const swap=async(x=next)=>(await portal({replace:{old,next:x,week:'next'}})).status;
(async()=>{
 assert.equal(await swap({...next,price_value:360000}),'blocked');
 assert.equal(await swap({...next,restaurant_id:'2'}),'blocked');
 disabled=true;assert.equal(await swap(),'blocked');disabled=false;
 assert.equal(posts.length,0);
 assert.equal(await swap(),'confirmed');
 assert.deepEqual(posts[0].getAll('DataId[]'),['mockReservation0ffco1pco1options||diet:0','mockReservation1tfco1pco0options||diet:0']);
 assert.equal(posts[0].get('restId'),'1');
 assert.equal(await swap(),'confirmed');assert.equal(posts.length,1);
 mask=1;mode='reject';assert.equal(await swap(),'blocked');
 mask=1;mode='lost';assert.equal(await swap(),'confirmed');
 mask=1;mode='partial';assert.equal(await swap(),'unknown');
 assert.equal(posts.length,4);
 crossMode=true;mask=1;mode='';posts=[];
 fields['#Restaurant'].options.push({value:'14',textContent:'پلی فود'});
 const target={...next,restaurant_id:'14',restaurant_key:'polyfood'};
 const change=async allowTwoSteps=>(await portal({replace:{old,next:target,week:'next',allowTwoSteps}})).status;
 assert.equal(await change(false),'blocked');
 assert.equal(posts.length,0);
 mode='reject';assert.equal(await change(true),'blocked');assert.equal(posts.length,1);
 mode='';posts=[];assert.equal(await change(true),'confirmed');
 assert.deepEqual(posts.map(p=>p.get('restId')),['1','14']);
 assert.equal(mask,2);
 console.log('Passed: change restaurant with consent, verified release, failed release.');
 console.log('Passed: paired form, no duplicate, price, disabled, wrong venue, reject, lost and partial response.');
})().catch(err=>{console.error(err);process.exitCode=1});
