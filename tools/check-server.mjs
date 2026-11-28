import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createDecipheriv} from 'node:crypto';
const base='http://127.0.0.1:5000';
const checks=[];
async function check(name,run){try{const detail=await run();checks.push({name,passed:true,detail});}catch(error){checks.push({name,passed:false,error:error.message});}}
async function json(route){const response=await fetch(base+route,{signal:AbortSignal.timeout(10000)});assert.equal(response.status,200,route+' HTTP');return response.json();}
const source=fs.readFileSync('E:/bawork/Shittim-Server/Shittim-Server/Utils.cs','utf8');
const key=Buffer.from(source.match(/COMMON_AES_KEY = "([a-f0-9]+)"/)[1],'hex');
async function sdk(route,encrypted=true){const response=await fetch(base+route,{method:'POST',signal:AbortSignal.timeout(10000)});assert.equal(response.status,200,route+' HTTP');if(!encrypted)return response.json();const cipher=createDecipheriv('aes-128-ecb',key,null);return JSON.parse(Buffer.concat([cipher.update(Buffer.from(await response.arrayBuffer())),cipher.final()]).toString('utf8'));}
await check('Server status',async()=>{const r=await json('/api/admin/status');assert.equal(r.gameVersion,'1.96.480345');return {gameVersion:r.gameVersion};});
await check('Platform config',async()=>{const r=await json('/pcc/gid/2079.json');assert.equal(r.gid,'2079');assert.equal(r.toy_service_id,2079);return {gid:r.gid};});
await check('Game table',async()=>{const r=await json('/gid/2079.json');assert.equal(r.gid,'2079');assert.equal(r.toy_service_id,2079);return {gid:r.gid};});
await check('SDK enterToy response and linked table',async()=>{const r=await sdk('/toy/sdk/enterToy.nx',false);assert.equal(r.errorCode,0);assert.ok(Array.isArray(r.result.termsAgree));const url=new URL(r.result.gtable_url);assert.equal(url.origin,base);assert.equal((await json(url.pathname)).gid,'2079');return {table:url.pathname,termsArray:true};});
await check('SDK promotion response',async()=>{const r=await sdk('/toy/sdk/getPromotion.nx');assert.equal(r.errorCode,0);assert.ok(Array.isArray(r.result.bannerList));return {bannerCount:r.result.bannerList.length};});
await check('SDK country response',async()=>{const r=await sdk('/toy/sdk/getCountry.nx');assert.equal(r.errorCode,0,'SDK country reports an application error');return {};});
await check('Time synchronization response',async()=>{const r=await json('/v2/configurations/na_time_sync');assert.equal(r.errorCode,0);assert.ok(Math.abs(r.result.timestamp-Date.now())<30000);return {clockWithin30Seconds:true};});
await check('Selected local account initialized',async()=>{const selection=await json('/api/admin/account/selected');assert.equal(selection.selectedAccountId,2);const r=await json('/api/admin/account/2/detail');assert.equal(r.nickname,'RaidLocal');assert.ok(r.characterCount>=6);return {nickname:r.nickname,characterCount:r.characterCount,level:r.level};});
await check('Total Assault seasons',async()=>{const r=await json('/api/admin/events/seasons?uid=2');assert.ok(r.total.some(s=>s.boss==='Binah'));return {count:r.total.length};});
const report={checkedAt:new Date().toISOString(),scope:'Local HTTP service and response structure only; does not validate client login or gameplay',checks};
fs.writeFileSync('E:/bawork/runtime/server-checks.json',JSON.stringify(report,null,2));
console.log(JSON.stringify(report,null,2));
if(checks.some(c=>!c.passed))process.exitCode=1;
