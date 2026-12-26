const fs=require('node:fs'),assert=require('node:assert/strict');
const portal=require('node:vm').runInThisContext(fs.readFileSync('portal/food.js','utf8'));
global.location=new URL('https://food.aut.ac.ir/Reserves');
const group='mock-group-'.padEnd(80,'g'),vendor='mock-vendor-'.padEnd(80,'v'),wallet='mock-wallet-'.padEnd(80,'w'),token='mock-food-'.padEnd(80,'f');
const option=(value,textContent)=>({value,textContent});
const select=(value,name)=>({value,options:[option(value,name)],selectedOptions:[option(value,name)]});
const fields={'#PersonGroup':select(group,'دانشجویان روزانه خوابگاهی'),'#Restaurant':select(vendor,'سلف برادران دانشگاه (وعده ناهار: سلف ترنج  وعده شام: سلف مشاهیر)'),'#EWalletId':select(wallet,'کیف پول تغذیه')};
let booked=false, price='350,000', selected=null, reads=0, shown=0;
function makeInput(){return {id:'food-fresh',disabled:false,checked:booked,getAttribute:n=>({'data-food-token':token,'data-precount':booked?'1':'0'})[n]||null,closest:q=>q==='.PhoneView',dispatchEvent:()=>{}}}
global.document={querySelector:q=>fields[q]||null,getElementById:id=>id==='food-fresh'?selected:null};
global.fetch=async (url,opts)=>{
  assert.match(url,/\/Reserves\/Get(Current|Next)ReservePage$/);reads++;
  assert.equal(new URLSearchParams(opts.body).get('restaurantToken'),vendor);
  return {ok:true,text:async()=>url.includes('Next')?'next':'current'};
};
global.DOMParser=class{
 parseFromString(html){
  const date={textContent:html==='next'?'1405/10/05':'1405/09/28'};
  const input=makeInput();
  const label={cloneNode:()=>({textContent:'عدس پلو',querySelectorAll:()=>[]}),querySelector:()=>({textContent:price})};
  const food={querySelector:q=>q.startsWith('input.reserveFoodCheckBox')?input:q.startsWith('label.reserveFoodCheckBox')?label:null};
  const day={classList:{contains:()=>true},querySelector:()=>date};
  const meal={querySelector:()=>({textContent:'ناهار'}),querySelectorAll:()=>[food]};
  const phone={children:[day,meal],querySelectorAll:()=>[date]};
  return {querySelector:q=>q.includes('PhoneView')?phone:null,getElementById:()=>null};
 }
};
global.window={showReservePage:()=>{shown++;selected=makeInput();},getReserveSelections:()=>selected?.checked?[{FoodToken:token,Count:1,IsDiet:false,OptionIndexes:[]}]:[]};
(async()=>{
 const menu=await portal(null), row={...menu.items.find(x=>x.week_label==='هفته بعد'),item_ref:'ref',person_group_id:menu.person_group_id,wallet_id:menu.wallet_id,week_endpoint:'next'};
 assert.equal(row.is_selectable,true);
 price='450,000';const blocked=await portal({tokenStage:{rows:[row]}});assert.equal(blocked.ready.length,0);assert.equal(shown,0);
 price='350,000';assert.deepEqual((await portal({tokenStage:{rows:[row]}})).ready,['ref']);assert.equal(shown,1);assert.equal(selected.checked,true);
 const notYet=await portal({tokenStage:{rows:[row],verify:true}});assert.equal(notYet.results[0].success,false);assert.equal(shown,1);
 booked=true;const verified=await portal({tokenStage:{rows:[row],verify:true}});assert.equal(verified.results[0].success,true);
 assert.equal(JSON.stringify(verified).includes(token),false);
 window.getReserveSelections=()=>selected.checked?[]:[{FoodToken:token,Count:0,IsDiet:false,OptionIndexes:[]}];
 const cancel={rows:[row],removeRef:'ref'};
 assert.deepEqual((await portal({tokenStage:cancel})).ready,['ref']);
 assert.equal(selected.checked,false);
 assert.equal((await portal({tokenStage:{...cancel,verify:true}})).results[0].success,false);
 booked=false;
 assert.equal((await portal({tokenStage:{...cancel,verify:true}})).results[0].success,true);
 assert.equal((await portal({tokenStage:cancel})).ready.length,0);
 assert.equal(shown,2);console.log('Token booking: price changes, official form staging, verified read-back.');
})().catch(err=>{console.error(err);process.exitCode=1});
