'use strict';
const fs=require('node:fs'),crypto=require('node:crypto');
const {pendingCalibration}=require('./grind-policy.cjs');
function compile(rows){
 const casts=rows.filter(r=>r.kind==='cast'),initial=rows.find(r=>r.kind==='initial')?.snapshot;
 if(!initial||!casts.length)throw Error('VERIFIED_INPUT_TRACE_REQUIRED');
 const durationMs=initial.initial.BattleDurationInFrame/30*1000;
 return {schemaVersion:1,inputBackend:'Windows.SendInput',width:1280,height:720,durationMs,timeoutMs:480000,
  restart:pendingCalibration(),
  timer:{roi:{x:1101,y:23,width:106,height:27},confidence:.9},
  source:{kind:'recorded_ui_axis',seed:initial.initial.RandomSeed,stageId:initial.battle.StageId,note:'Fixed slots and screen targets from a previously executed axis. Runtime reads timer only; audit does not select actions.'},
  steps:casts.map((c,index)=>{if(!c.result.accepted||c.step!==index)throw Error('INCOMPLETE_TRACE');const select=c.result.trace.find(t=>t.kind==='select')?.result.down,target=c.result.trace.find(t=>t.kind==='target_down')?.result;if(!select||!target)throw Error('MISSING_COORDINATE');const slot=Math.round((select.x-898.5946)/101.6216);if(slot<0||slot>2||Math.abs(select.x-(898.5946+slot*101.6216))>5)throw Error('UNSUPPORTED_CARD_LAYOUT');return {id:index,characterId:c.result.event.data.CharacterId,remainingMs:Math.round(durationMs-c.result.requestedLogicFrame/30*1000),key:49+slot,target:{x:Math.round(target.x),y:Math.round(target.y)},selectDelayMs:100,maxLateMs:450,referenceAcceptedFrame:c.result.acceptedLogicFrame};})};
}
if(require.main===module){const raw=fs.readFileSync(process.argv[2],'utf8'),p=compile(raw.trim().split('\n').map(JSON.parse));p.source.sha256=crypto.createHash('sha256').update(raw).digest('hex');fs.writeFileSync(process.argv[3],JSON.stringify(p,null,2),{flag:'wx'});console.log(JSON.stringify({path:process.argv[3],steps:p.steps.length}));}
module.exports={compile};
