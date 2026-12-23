// Offline DOM fixtures. No network is used.
const fs = require('node:fs'), assert = require('node:assert/strict');
const portal = require('node:vm').runInThisContext(fs.readFileSync('portal/food.js','utf8'));
global.location = new URL('https://food.aut.ac.ir/Reserves');
const fields={'#PersonGroup':{value:'3'},'#Restaurant':{options:[{value:'1',textContent:'ترنج'}]}};
global.document={querySelector:q=>fields[q]};
let price='۳۵۰٬۰۰۰', booked=false, posts=0, mode='';
global.fetch=async (url,opts)=>{
  if(url.endsWith('/Index')){
    posts++;
    assert.match(new URLSearchParams(opts.body).get('DataId[]'),/^testReservation1tfco1/);
    booked=mode!=='reject';
    if(mode==='lost')throw Error('offline');
  }
  return {ok:true,text:async()=>url.includes('Next')?'next':'current'};
};
global.DOMParser=class {
  parseFromString(html){
    const date={textContent:html==='next'?'۱۴۰۵\u200f/۰۱/۰۸':'۱۴۰۵/۰۱/۰۱'};
    const input={checked:booked,id:'testReservation1---x',disabled:false,hasAttribute:()=>false,getAttribute:()=>null};
    const label={cloneNode:()=>({textContent:'عدس پلو',querySelectorAll:()=>[]}),querySelector:()=>({textContent:price})};
    const food={querySelector:q=>q.startsWith('input')?input:label};
    const day={classList:{contains:()=>true},querySelector:()=>date};
    const meal={querySelector:()=>({textContent:'نهار'}),querySelectorAll:()=>[food]};
    const phone={children:[day,meal],querySelectorAll:()=>[date]};
    return {documentElement:{outerHTML:html},querySelector:q=>q.includes('PhoneView')?phone:null,querySelectorAll:()=>[input]};
  }
};
(async()=>{
  const original=global.fetch;
  const saved=fields['#Restaurant'];
  const originalGroup=fields['#PersonGroup'];
  for(const initial of ['-1','3']){
    let changes=0;
    fields['#Restaurant']={options:[{value:'-1',textContent:'انتخاب'}]};
    fields['#PersonGroup']={value:initial,options:[{value:'-1'},{value:'3'}],
      dispatchEvent(event){
        assert.equal(event.type,'change');assert.equal(this.value,'3');changes++;
        setTimeout(()=>{fields['#Restaurant']=saved},20);
      }};
    assert.equal((await portal(null)).items.length,2);
    assert.equal(changes,1);assert.equal(posts,0);
  }
  fields['#PersonGroup']=originalGroup;
  fields['#Restaurant']={options:[]};
  setTimeout(()=>{fields['#Restaurant']=saved},20);
  assert.equal((await portal(null)).items.length,2);
  assert.equal(posts,0);
  fields['#Restaurant']={options:[{value:'۴۷',textContent:'جدید'},{value:'47',textContent:'جدید'}]};
  const dynamic=await portal(null);
  assert.equal(dynamic.items.length,2);
  assert.equal(dynamic.items[0].restaurant_key,'aut_47');
  assert.equal(dynamic.items[0].restaurant_id,'47');
  fields['#Restaurant']=saved;
  const stale={...dynamic.items[0],person_group_id:'3',wallet_id:'1',week_endpoint:'current'};
  assert.equal((await portal({reservations:[stale]})).results[0].success,false);
  assert.equal(posts,0);
  // The new portal uses session-bound opaque values, never local numeric IDs.
  const groupToken='mock-group-token-'.padEnd(86,'G'), restaurantToken='mock-restaurant-token-'.padEnd(86,'R');
  fields['#PersonGroup']={value:groupToken,options:[{value:groupToken,textContent:'دانشجویان روزانه خوابگاهی'}]};
  fields['#Restaurant']={options:[{value:'',textContent:'انتخاب'},
    {value:restaurantToken,textContent:'سلف برادران دانشگاه (وعده ناهار: سلف ترنج  وعده شام: سلف مشاهیر)'}]};
  let tokenReads=0;
  global.fetch=async (u,o)=>{
    const params=new URLSearchParams(o.body);
    assert.equal(params.get('personGroupToken'),groupToken);
    assert.equal(params.get('restaurantToken'),restaurantToken);
    assert.equal(params.has('personGroupId'),false);
    assert.equal(params.has('restId'),false);tokenReads++;
    return original(u,o);
  };
  const migrated=await portal(null);
  assert.equal(tokenReads,2);assert.equal(migrated.items.length,2);
  assert.equal(migrated.items[0].restaurant_key,'toranj');
  assert.equal(migrated.items[0].restaurant_id,'1');
  assert.equal(migrated.items[0].reservation_id,'');
  assert.equal(migrated.protocol,'token');
  assert.match(migrated.person_group_id,/^g[a-f0-9]{16}$/);
  assert.equal(JSON.stringify(migrated).includes(groupToken),false);
  assert.equal(JSON.stringify(migrated).includes(restaurantToken),false);
  await assert.rejects(portal({reservations:[]}),/MENU_MANUAL_RESERVE/);
  assert.equal(posts,0);
  fields['#PersonGroup']=originalGroup;fields['#Restaurant']=saved;global.fetch=original;
  const old=fields['#Restaurant'].options;
  fields['#Restaurant'].options=['1','3','4','5','14','15'].map(value=>({value,textContent:'سلف '+value}));
  let live=0,max=0,calls=0;
  global.fetch=async (u,o)=>{
    live++;calls++;max=Math.max(max,live);
    await new Promise(resolve=>setTimeout(resolve,5));live--;
    return original(u,o);
  };
  const full=await portal(null);
  assert.equal(calls,12);assert.equal(max,3);assert.equal(full.items.length,12);
  assert.equal(posts,0);console.log('Menu: 6 venues, 12 reads, peak 3, no bookings');
  fields['#Restaurant'].options=old;
  let reads=0;
  global.fetch=async (u,o)=>++reads===1?{ok:false,status:503}:original(u,o);
  assert.equal((await portal(null)).items.length,2);
  assert.equal(reads,3);assert.equal(posts,0);
  reads=0;
  global.fetch=async (u,o)=>{reads++;return u.includes('Next')?{ok:false,status:403}:original(u,o)};
  const partial=await portal(null);
  assert.equal(reads,2);assert.equal(partial.items.length,1);
  assert.equal(partial.venue_errors[0].week_key,'next');assert.equal(posts,0);
  global.fetch=original;
  const data=await portal(null);
  assert.equal(data.items.length,2);
  assert.equal(data.items[0].service_date,'2026-03-21');
  assert.equal(data.items[0].price_value,350000);
  const x={...data.items[0],item_ref:'demo',person_group_id:'3',wallet_id:'1',week_endpoint:'current'};
  const submit=async()=> (await portal({reservations:[x]})).results[0].success;
  price='۴۵۰۰۰۰'; assert.equal(await submit(),false);assert.equal(posts,0);
  price='۳۵۰۰۰۰'; mode='reject';assert.equal(await submit(),false);assert.equal(posts,1);
  mode='lost';assert.equal(await submit(),true);assert.equal(posts,2);
  assert.equal(await submit(),true);assert.equal(posts,2);
  booked=false;mode='';assert.equal(await submit(),true);assert.equal(posts,3);
  console.log('Passed: two weeks, price change, rejection, lost response, existing and new booking.');
})().catch(err=>{console.error(err);process.exitCode=1});
