const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const entries=[{hash:'#/tasks',state:null}],events={},nodes={},state={};
let i=0,shown;
const current=()=>entries[i];
const location={get hash(){return current().hash}};
const history={
 get state(){return current().state},
 replaceState(state,_,hash){entries[i]={state,hash}},
 pushState(state,_,hash){entries.splice(++i,entries.length,{state,hash})}
};
const listen=(type,fn)=>events[type]=fn;
const window={addEventListener:listen,scrollY:0,scrollTo({top}){window.scrollY=top}};
const select=(...list)=>({value:list[0],options:list.map(value=>({value}))});
nodes.taskFilter=select('all','done');
nodes.taskCourseFilter=select('all','7');
nodes.autSecret={value:'private'};
const pages={tasks:'Tasks',home:'Home',calendar:'Calendar',food:'Food',admin:'Admin'};
const ctx={window,history,location,document:{addEventListener:listen,querySelector:()=>null},
 $:key=>nodes[key]||{},pages,state,renderPage:n=>shown=n,toast(){},clearTimeout(){},setTimeout(){},
 cancelAnimationFrame(){},requestAnimationFrame:fn=>fn(),parseDateKey:v=>new Date(v),dateKey:d=>d.toISOString().slice(0,10)};
function start(){
 vm.runInNewContext(fs.readFileSync('static/navigation.js','utf8'),ctx);
 window.UDNavigation.start();
}
start();
const go=n=>window.UDNavigation.go(n);
assert.equal(shown,'tasks');
nodes.taskFilter.value='done';nodes.taskCourseFilter.value='7';
window.scrollY=370;events.change();
go('food');state.foodWeekOffset=1;events.change();
go('food');assert.equal(entries.length,2);
nodes.taskFilter.value='all';nodes.taskCourseFilter.value='all';
i--;events.popstate();
assert.equal(window.scrollY,370);
assert.equal(nodes.taskFilter.value,'done');assert.equal(nodes.taskCourseFilter.value,'7');
assert.ok(!JSON.stringify(entries).includes('private'));
state.foodWeekOffset=0;i++;events.popstate();assert.equal(state.foodWeekOffset,1);
go('admin');assert.equal(shown,'food');
for(const hash of ['#/admin','#/missing','#/constructor']){
 history.pushState(null,'',hash);events.popstate();assert.equal(shown,'home');
}
state.calendarAnchor=new Date('2026-12-10');state.calendarSelectedKey='2026-12-12';
go('calendar');events.pagehide();state.calendarSelectedKey=null;start();
assert.equal(state.calendarSelectedKey,'2026-12-12');
console.log('Navigation, access fallback, scoped state and history passed');
