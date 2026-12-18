const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('dashboard.html','utf8');
assert.match(html,/id="downloadUpdate" href="https:\/\/github.com\/MobinAssari\/UniDesk\/archive\/refs\/heads\/main.zip"/);
const nodes={checkUpdate:{},updateStatus:{},currentVersion:{textContent:'2.4.0-beta'}};
let remote,calls=0;
const fetch=async(url,options)=>{
 calls++;
 assert.equal(url.split('?')[0],'https://raw.githubusercontent.com/MobinAssari/UniDesk/main/static/version.txt');
 assert.equal(options.credentials,'omit');
 if(remote===null)throw Error('offline');
 return {ok:remote!==false,text:async()=>remote};
};
vm.runInNewContext(fs.readFileSync('static/updates.js','utf8'),{document:{getElementById:id=>nodes[id]},fetch,setTimeout,clearTimeout,AbortController});
assert.equal(calls,0);
(async()=>{
 for(const [v,expected] of [['2.4.0-beta\n',/داری/],['2.4.0',/آماده/],['2.10.0-beta',/آماده/],['2.4.0-alpha',/جدیدتر/],['2.3.9',/جدیدتر/],[null,/ممکن نشد/],[false,/ممکن نشد/],['<html>',/ممکن نشد/]]){
   remote=v;
   await nodes.checkUpdate.onclick();
   assert.match(nodes.updateStatus.textContent,expected);
   assert.equal(nodes.checkUpdate.disabled,false);
 }
 console.log('Update checks passed');
})();
