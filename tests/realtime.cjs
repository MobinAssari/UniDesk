const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const timers=new Map(),sockets=[],states=[];
let sequence=0,updates=0;
class Socket{
 constructor(url){this.url=url;sockets.push(this)}
 send(value){this.frame=value}
 close(){this.closed=true}
 message(type){this.onmessage?.({data:JSON.stringify({type})})}
}
const document={hidden:false,querySelector:()=>({content:'a'.repeat(64)})};
const c={AbortController,document,navigator:{onLine:true},location:{protocol:'https:',host:'desk.example'},
 WebSocket:Socket,setTimeout:(fn,ms)=>{timers.set(++sequence,{fn,ms});return sequence},
 clearTimeout:id=>timers.delete(id)};
vm.runInNewContext(fs.readFileSync('static/realtime.js','utf8'),c);
const channel=c.UDRealtime.create('class',()=>updates++,s=>states.push(s));
const fire=()=>{const [id,t]=timers.entries().next().value;timers.delete(id);t.fn();return t.ms};
channel.start('room1');assert.equal(sockets.length,1);const first=sockets[0];
assert.equal(first.url,'wss://desk.example/api/realtime/class/room1');
assert.equal(channel.live,false);first.onopen();assert.equal(first.frame,'a'.repeat(64));
assert.ok(!first.url.includes(first.frame));
first.message('changed');assert.equal(updates,0);
first.message('ready');assert.equal(channel.live,true);assert.equal(updates,1);
first.onmessage({data:'null'});
for(let i=0;i<100;i++)first.message('changed');
assert.equal(updates,1);assert.equal(timers.size,2);
assert.equal(fire(),120);assert.equal(updates,2);
first.message('changed');first.message('ping');assert.equal(updates,3);
assert.equal(timers.size,1);
first.message('changed');
channel.start('room1');assert.equal(sockets.length,1);
const stale=first.onmessage;first.onclose();assert.equal(first.closed,true);assert.equal(channel.live,false);
assert.ok(fire()<=1000);assert.equal(sockets.length,2);
const second=sockets[1];second.onopen();second.message('ready');assert.equal(updates,4);
stale({data:'{"type":"changed"}'});assert.equal(updates,4);
assert.equal(fire(),45000);assert.equal(second.closed,true);assert.equal(channel.live,false);
assert.equal(timers.size,1);channel.stop();assert.equal(timers.size,0);
document.hidden=true;channel.start('room2');assert.equal(sockets.length,2);
document.hidden=false;channel.start('room2');assert.equal(sockets.length,3);
channel.stop();assert.equal(sockets[2].closed,true);assert.equal(timers.size,0);
c.navigator.onLine=false;channel.start('room3');assert.equal(sockets.length,3);
c.navigator.onLine=true;c.location.protocol='http:';channel.start('room3');assert.equal(sockets.length,4);
assert.equal(sockets[3].url,'ws://desk.example/api/realtime/class/room3');
sockets[3].message('ready');sockets[3].message('changed');
channel.start('room4');assert.equal(timers.size,1);
assert.equal(updates,5);
channel.stop();assert.equal(timers.size,0);
(async()=>{
 const pending=c.UDRealtime.request((url,opts)=>new Promise((resolve,reject)=>opts.signal.addEventListener('abort',()=>reject(Error('aborted')))),'/test');
 assert.equal(fire(),20000);await assert.rejects(pending,/aborted/);
 assert.equal(timers.size,0);
 assert.equal(await c.UDRealtime.request(async()=>42,'/test'),42);assert.equal(timers.size,0);
 console.log('Realtime client: authentication frame, secure URL, push, reconnect, heartbeat watchdog, disposal and request timeout passed');
})().catch(e=>{console.error(e);process.exit(1)});
