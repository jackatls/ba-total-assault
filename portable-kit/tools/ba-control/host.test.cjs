'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const net = require('node:net');
const {createHost} = require('./host.cjs');
function directory(t) {const p=fs.mkdtempSync(path.join(os.tmpdir(),'ba-cli-test-'));t.after(()=>fs.rmSync(p,{recursive:true,force:true}));return p;}
function bridge() {return {call:async name=>name==='info'?{pid:123}:{value:name},close:async()=>{}};}
async function rpc(dir,method,authorization) {const s=JSON.parse(fs.readFileSync(path.join(dir,'session.json'),'utf8'));const r=await fetch(s.url+'/rpc',{method:'POST',headers:{authorization:authorization??'Bearer '+s.token},body:JSON.stringify({method,args:[]})});return {status:r.status,body:await r.json()};}
test('startup failure releases the bound port and publishes no session',async t=>{
 const dir=directory(t);const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 await assert.rejects(createHost({directory:dir,port,connect:async()=>{throw Error('LOAD_FAILED')}}),/LOAD_FAILED/);
 assert.equal(fs.existsSync(path.join(dir,'session.json')),false);
 const host=await createHost({directory:dir,port,connect:async()=>bridge()});t.after(host.close);
 assert.equal((await rpc(dir,'state')).body.ok,true);
});
test('a duplicate host fails before attaching and leaves the original usable',async t=>{
 const dir=directory(t),host=await createHost({directory:dir,port:0,connect:async()=>bridge()});t.after(host.close);let attached=false;
 await assert.rejects(createHost({directory:directory(t),port:Number(new URL(host.url).port),connect:async()=>{attached=true;return bridge()}}),/CONTROL_PORT_BUSY/);
 assert.equal(attached,false);assert.equal((await rpc(dir,'state')).body.ok,true);
});
test('authentication is required even for stopping and unsupported methods are rejected',async t=>{
 const dir=directory(t),host=await createHost({directory:dir,port:0,connect:async()=>bridge()});t.after(host.close);
 assert.equal((await rpc(dir,'stop','Bearer wrong')).status,403);
 assert.equal((await rpc(dir,'activate')).body.error.code,'UNKNOWN_COMMAND');
 assert.equal((await rpc(dir,'state')).body.ok,true);
});
test('concurrent cleanup runs native cleanup once and removes its session',async t=>{
 const dir=directory(t);let closes=0;const b=bridge();b.close=async()=>{closes++;await new Promise(r=>setTimeout(r,20))};
 const host=await createHost({directory:dir,port:0,connect:async()=>b});
 await Promise.all([host.close(),host.close()]);assert.equal(closes,1);assert.equal(fs.existsSync(path.join(dir,'session.json')),false);
});
