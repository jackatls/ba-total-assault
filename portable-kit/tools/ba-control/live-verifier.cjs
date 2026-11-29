'use strict';
const fs=require('node:fs'),path=require('node:path'),{request}=require('./control.cjs');
const wait=ms=>new Promise(r=>setTimeout(r,ms));
class AcceptanceCheck {
 constructor(timeoutMs=800){this.timeoutMs=timeoutMs;this.expected=[];this.observed=[];this.confirmed=0;this.failure=null;}
 expect(step,time){this.expected.push({...step,time});}
 event(event){this.observed.push(event);}
 check(now){
  if(this.failure)return this.failure;
  while(this.confirmed<this.expected.length){const e=this.expected[this.confirmed],a=this.observed[this.confirmed];
   if(a){if(String(a.data.CharacterId)!==String(e.characterId))return this.failure={code:'WRONG_SKILL',step:e.step,expected:e.characterId,actual:a.data.CharacterId,frame:a.logicFrame};this.confirmed++;}
   else {if(now-e.time>this.timeoutMs)return this.failure={code:'SKILL_NOT_ACCEPTED',step:e.step,expected:e.characterId};break;}
  }return null;
 }
}
function startVerifier(directory){
 const fd=fs.openSync(path.join(directory,'audit.jsonl'),'wx'),check=new AcceptanceCheck();let closed=false,cursor=0,battleId,last,active=false,failure,lastSuccess=Date.now();
 const record=row=>fs.writeSync(fd,JSON.stringify({at:new Date().toISOString(),...row})+'\n');
 const loop=(async()=>{while(!closed){try{
  const reply=await request('battle');if(!reply.ok)throw Error(reply.error.code);last=reply.result;lastSuccess=Date.now();
  if(last.active){if(last.battleId!==battleId){if(active)failure={code:'BATTLE_CHANGED'};battleId=last.battleId;record({kind:'initial',snapshot:last});}record({kind:'state',snapshot:last});}
  const events=await request('events',[cursor]);if(!events.ok)throw Error(events.error.code);cursor=events.result.nextSequence;
  if(events.result.gap&&active)failure={code:'AUDIT_EVENT_GAP'};
  for(const event of events.result.events)if(event.kind==='skill_used'){record({kind:'skill_used',event});if(active&&event.battleId===battleId)check.event(event);}
  if(active){failure=failure||check.check(Date.now());if(failure)record({kind:'first_divergence',...failure});}
 }catch(e){record({kind:'observation_error',message:e.message});if(active&&Date.now()-lastSuccess>1500)failure={code:'AUDIT_UNAVAILABLE'};}
 await wait(40);
 }})();
 return {
  arm(){active=true;},expect(step){check.expect(step,Date.now());},
  status(){const f=failure||check.check(Date.now());if(f){const e=Error(f.code+'_STEP_'+f.step);e.detail=f;throw e;}return {ended:active&&last?.scene?.BattleState?.label==='ShowResult',confirmed:check.confirmed,snapshot:last};},
  async close(){closed=true;await loop;fs.closeSync(fd);},
 };
}
async function pauseAndVerify(io,record){
 const deadline=Date.now()+15000;
 while(Date.now()<deadline){
  const r=await request('battle');if(!r.ok)throw Error('PAUSE_STATE_UNAVAILABLE');const b=r.result;
  if(!b.active||b.scene.BattleState.label==='ShowResult'){record({kind:'pause_not_needed'});return;}
  if(b.scene.PauseUpdate){record({kind:'failure_pause',confirmed:true});return;}
  if(b.scene.BattleState.label==='InBattle')await io.call('key',{key:27});await wait(350);
 }
 const r=await request('battle');if(r.result?.scene?.PauseUpdate){record({kind:'failure_pause',confirmed:true});return;}throw Error('PAUSE_NOT_CONFIRMED');
}
module.exports={AcceptanceCheck,startVerifier,pauseAndVerify};
