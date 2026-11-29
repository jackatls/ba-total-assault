'use strict';
function validate(plan){
 if(plan.schemaVersion!==1||plan.inputBackend!=='Windows.SendInput'||!Array.isArray(plan.steps)||!plan.steps.length)throw Error('INVALID_VISION_PLAN');
 if(![plan.width,plan.height].every(n=>Number.isInteger(n)&&n>0))throw Error('INVALID_VIEWPORT');
 let last=Infinity;
 for(const s of plan.steps){if(!Number.isFinite(s.remainingMs)||s.remainingMs<0||s.remainingMs>last)throw Error('INVALID_STEP_TIME');last=s.remainingMs;
  if(!Number.isInteger(s.key)||s.key<49||s.key>51)throw Error('INVALID_CARD_KEY');
  if(!s.target||![s.target.x,s.target.y].every(Number.isFinite)||s.target.x<0||s.target.y<0||s.target.x>=plan.width||s.target.y>=plan.height)throw Error('INVALID_TARGET');
 }
}
class TimerGate {
 constructor({confidence=.9,maxRate=3.5}={}){this.confidence=confidence;this.maxRate=maxRate;this.last=null;this.candidate=null;}
 accept(reading,now){
  if(!Number.isFinite(reading.remainingMs)||!Number.isFinite(reading.confidence)||reading.confidence<this.confidence)return {accepted:false,reason:'LOW_CONFIDENCE'};
  const current={ms:reading.remainingMs,time:now};
  if(!this.last){if(!this.candidate){this.candidate=current;return {accepted:false,reason:'CONFIRM_INITIAL'}}const elapsed=now-this.candidate.time,delta=this.candidate.ms-current.ms;if(delta<0||delta>elapsed*this.maxRate+150){this.candidate=current;return {accepted:false,reason:'CONFIRM_INITIAL'}}this.last=current;return {accepted:true,...current};}
  const delta=this.last.ms-current.ms,elapsed=now-this.last.time;
  if(delta<0||delta>elapsed*this.maxRate+150)return {accepted:false,reason:'TIME_DISCONTINUITY'};
  this.last=current;return {accepted:true,...current};
 }
}
async function run(plan,io,readTimer,{record=()=>{},signal,now=()=>performance.now(),sleep=ms=>new Promise(r=>setTimeout(r,ms)),onStart,verifier}={}){
 validate(plan);const gate=new TimerGate(plan.timer),began=now();let next=0,lastGood=began,lastProgress=began,lastMs=null,armed=false,firstSeen=null,recovery=null;
 while(now()-began<(plan.timeoutMs??480000)){
  if(signal?.aborted)throw Error('CANCELLED');
  const audit=verifier?.status();
  if(audit?.ended){if(next!==plan.steps.length)throw Error('BATTLE_ENDED_BEFORE_PLAN');return {inputsDispatched:next,complete:true,verifiedSkills:audit.confirmed,firstSeen};}
  await io('guard');
  const reading=await readTimer(),stamp=now(),accepted=gate.accept(reading,stamp);
  record({kind:'timer',...reading,inferenceMs:reading.elapsedMs,elapsedMs:stamp-began,accepted:accepted.accepted,reason:accepted.reason});
  if(!accepted.accepted){recovery=null;if(armed&&stamp-lastGood>(plan.timer?.hiddenTimeoutMs??15000))throw Error('TIMER_LOST');if(!armed&&stamp-began>90000)throw Error('BATTLE_START_TIMEOUT');await sleep(15);continue;}
  if(armed&&stamp-lastGood>250){
   if(!recovery){recovery={ms:accepted.ms,time:stamp};record({kind:'timer_recovery_pending',remainingMs:accepted.ms,hiddenMs:stamp-lastGood});await sleep(15);continue;}
   if(accepted.ms>recovery.ms||recovery.ms-accepted.ms>(stamp-recovery.time)*3.5+150){recovery=null;await sleep(15);continue;}
   record({kind:'timer_recovered',remainingMs:accepted.ms,hiddenMs:stamp-lastGood});recovery=null;lastProgress=stamp;
  }
  lastGood=stamp;if(lastMs!==accepted.ms){lastProgress=stamp;lastMs=accepted.ms;}
  if(!armed){
   // Retry/loading can leave the previous attempt's timer visible. Only arm near full time.
   if(accepted.ms<plan.durationMs-2000||accepted.ms>plan.durationMs){if(stamp-began>90000)throw Error('BATTLE_START_TIMEOUT');gate.last=null;gate.candidate=null;await sleep(20);continue;}
   armed=true;firstSeen=accepted.ms;record({kind:'armed',remainingMs:accepted.ms});verifier?.arm();onStart?.();
  }
  if(stamp-lastProgress>8000)throw Error('TIMER_STALLED');
  const step=plan.steps[next];
  if(step&&accepted.ms<=step.remainingMs){
   const lateMs=step.remainingMs-accepted.ms;if(lateMs>(step.maxLateMs??450))throw Error('STEP_LATE_'+next);
   verifier?.status();verifier?.expect({step:next,characterId:step.characterId});
   const sent=now();record({kind:'input_begin',step:next,observedRemainingMs:accepted.ms});await io('key',{key:step.key});await sleep(step.selectDelayMs??100);
   verifier?.status();if(signal?.aborted)throw Error('CANCELLED');
   await io('click',{x:Math.round(step.target.x),y:Math.round(step.target.y)});
   record({kind:'input',step:next,characterId:step.characterId,plannedRemainingMs:step.remainingMs,observedRemainingMs:accepted.ms,lateMs,dispatchMs:now()-sent,key:step.key,target:step.target});next++;
   if(next===plan.steps.length&&plan.stopAfterSteps){if(verifier){const until=now()+1200;while(now()<until){if(verifier.status().confirmed===next)break;await sleep(30);}if(verifier.status().confirmed!==next)throw Error('UNVERIFIED_LAST_SKILL');}return {inputsDispatched:next,complete:false,reason:'probe_limit',firstSeen};}
  }
  if(next===plan.steps.length&&accepted.ms<=100&&!verifier)return {inputsDispatched:next,complete:true,firstSeen,visualOutcomeVerified:false};
  await sleep(15);
 }
 throw Error('VISION_TIMELINE_TIMEOUT');
}
module.exports={validate,TimerGate,run};
