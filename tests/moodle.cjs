const assert=require('node:assert/strict'),fs=require('fs'),vm=require('vm');
const origin='https://courses.aut.ac.ir';
const location=new URL(origin+'/my/courses.php');
const document={body:{classList:{contains:()=>false}},querySelector:()=>null,querySelectorAll:()=>[]};
const window={M:{cfg:{userid:54}}};
const context={document,location,URL,window,setTimeout,clearTimeout,AbortSignal,fetch:async()=>({ok:false})};
const script=name=>vm.runInNewContext(fs.readFileSync('portal/'+name+'.js','utf8'),context);
const discover=script('enrolled');
(async()=>{
 const offsets=[];
 window.require=(_,ok)=>ok({call:([{args}])=>{
   offsets.push(args.offset);
   return [Promise.resolve({courses:Array.from({length:args.offset?1:50},(_,i)=>({id:i+2+args.offset,fullname:'درس'}))})]
 }});
 let data=await discover();
 assert.deepEqual(offsets,[0,50]);
 assert.equal(data.courses.length,51);
 assert.equal(data.complete,true);
 const result=await script('moodle')(data);
 assert.equal(result.courses.length,51);
 assert.equal(result.incomplete,true);
 window.require=(_,ok,fail)=>fail();
 const a=href=>({href,dataset:{},title:'درس دوم',matches:()=>true,querySelector:()=>null});
 let calls=0;
 document.querySelectorAll=()=>++calls<2?[]:[
   a(origin+'/course/view.php?lang=fa&id=42'),a(origin+'/course/view.php?id=42'),
   a(origin+'/course/view.php?id=1'),a('https://example.org/course/view.php?id=55'),
   {dataset:{courseId:'37',courseName:'درس اول'},matches:()=>false,querySelector:()=>null}
 ];
 data=await discover();
 assert.equal(data.complete,false);
 assert.equal(data.courses.length,2);
 assert.equal(data.courses[0].url,origin+'/course/view.php?id=42');
 assert.equal(data.courses[1].external_id,'37');
 window.M.cfg.userid=0;
 assert.equal(await discover(),null);
 console.log('Moodle discovery and fallback OK');
})().catch(err=>{console.error(err);process.exitCode=1});
