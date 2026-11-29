'use strict';
// Observation only. This process never requests click, pointer, key, simulation, or mutations.
const fs=require('node:fs'),path=require('node:path'),{request}=require('./control.cjs');
async function observe(directory,durationMs=600000){
 fs.mkdirSync(directory,{recursive:true});const fd=fs.openSync(path.join(directory,'audit.jsonl'),'wx');let cursor=0,battleId,started=Date.now();
 const record=row=>fs.writeSync(fd,JSON.stringify({at:new Date().toISOString(),...row})+'\n');
 try{while(Date.now()-started<durationMs&&!fs.existsSync(path.join(directory,'audit.stop'))){
  try{const b=await request('battle');if(!b.ok)throw Error(b.error.code);const s=b.result;
   if(s.active){if(s.battleId!==battleId){battleId=s.battleId;record({kind:'initial',snapshot:s});}record({kind:'state',snapshot:s});}
   const events=await request('events',[cursor]);if(!events.ok)throw Error(events.error.code);if(events.result.gap)record({kind:'gap',cursor});
   cursor=events.result.nextSequence;for(const event of events.result.events)if(event.kind==='skill_used')record({kind:'skill_used',event});
  }catch(e){record({kind:'observation_error',message:e.message});}
  await new Promise(r=>setTimeout(r,200));
 }}finally{fs.closeSync(fd);}
}
function analyze(inputs,audit){
 const plan=inputs.find(x=>x.kind==='plan').plan,actions=inputs.filter(x=>x.kind==='input');
 const arm=inputs.find(x=>x.kind==='armed');
 const stateAtArm=arm?audit.find(x=>x.kind==='state'&&Date.parse(x.at)>=Date.parse(arm.at)):null;
 const initial=stateAtArm?audit.find(x=>x.kind==='initial'&&x.snapshot.battleId===stateAtArm.snapshot.battleId):audit.filter(x=>x.kind==='initial').at(-1);
 const battleId=initial?.snapshot.battleId;
 const events=audit.filter(x=>x.kind==='skill_used'&&x.event.battleId===battleId).map(x=>x.event);
 const comparisons=actions.map((action,index)=>{const actual=events[index],expected=plan.steps[action.step];return {step:action.step,expectedCharacter:expected.characterId,actualCharacter:actual?.data.CharacterId,actualFrame:actual?.logicFrame,expectedInputRemainingMs:expected.remainingMs,observedInputRemainingMs:action.observedRemainingMs,matched:actual?.data.CharacterId===expected.characterId,delayFromObservedInputMs:actual?(plan.durationMs-actual.logicFrame/30*1000)-action.observedRemainingMs:null};});
 const end=audit.filter(x=>x.kind==='state'&&x.snapshot.battleId===battleId).at(-1)?.snapshot;
 const firstDivergence=comparisons.find(x=>!x.matched)||null;
 return {battleId,seed:initial?.snapshot.initial.RandomSeed,inputsDispatched:actions.length,skillsObserved:events.length,plannedSteps:plan.steps.length,allInputsMatched:actions.length===plan.steps.length&&comparisons.every(x=>x.matched)&&events.length===actions.length,firstDivergence,comparisons,summary:end?.summary,finalFrame:end?.battle.CurrentFrame,boss:end?.entities.filter(x=>x.type?.endsWith('.RaidBossCharacter')).map(x=>({name:x.Name,hp:x.HitPoint})),executionReads:'timer pixels only',auditReads:'client state; no input feedback',restartRequiredForRealRewind:true,stableAcrossRuns:false};
}
if(require.main===module){const [mode,dir]=process.argv.slice(2);if(mode==='observe')observe(dir).catch(e=>{console.error(e);process.exitCode=1});else if(mode==='report'){const read=name=>fs.readFileSync(path.join(dir,name),'utf8').trim().split('\n').map(JSON.parse);const result=analyze(read('inputs.jsonl'),read('audit.jsonl'));fs.writeFileSync(path.join(dir,'report.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));}else throw Error('Use observe|report OUTPUT_DIRECTORY');}
module.exports={analyze};
