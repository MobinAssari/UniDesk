const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('dashboard.html','utf8');
const nodes=Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(([,id])=>[id,{value:'',classList:{remove(){},add(){},contains(){return false}},addEventListener(key,fn){this[key]=fn},querySelectorAll:()=>[],focus(){},showModal(){this.open=true},close(){this.open=false}}]));
const sandbox={setTimeout(){},document:{getElementById:id=>nodes[id],querySelectorAll:()=>[],addEventListener(){}},console,setInterval(){},assert};
sandbox.window=sandbox;sandbox.addEventListener=()=>{};
const code=fs.readFileSync('static/app.js','utf8').split('\nbootUniDesk().catch')[0];
vm.runInNewContext(code+`
const comments=[];
api=async(url,o={})=>{
 if(url==='/api/food/options')return {sync:false};
 if(o.method==='POST')comments.push({id:'1',body:JSON.parse(o.body).body,modified:1000,created:1000});
 return {foods:[{key:'one',name:'لوبیا پلو',comments}]};
};
`+fs.readFileSync('static/dishes.js','utf8')+`
(async()=>{
 await refreshBook();
 const day=foodWeekRange(0).startKey;
 const x={service_date:day,dish_key:'one',source_ref:'example',food_name:'لوبیا پلو',meal_type:'lunch',restaurant_key:'toranj',is_selectable:false};
 state.foodItems=[x];selectedDate=day;renderFood();
 assert.match($('foodComparison').innerHTML,/data-comment="one"/);
 $('dishSearch').value='لوبياپلو';$('dishSearch').oninput();
 assert.match($('dishResults').innerHTML,/لوبیا پلو/);
 await $('page-food').click({target:{closest:()=>({dataset:{comment:'one'}})}});
 assert.equal($('dishDialog').open,true);
 $('dishText').value='<img src=x>'; $('dishForm').onsubmit({preventDefault(){}});
 await Promise.resolve();await Promise.resolve();await Promise.resolve();await Promise.resolve();
 assert.match($('commentList').innerHTML,/&lt;img/);
 assert.equal(state.foodSelections.length,0);
 console.log('Private review on unavailable dish, Persian search, escaping and draft independence passed');
})();
`,sandbox);
