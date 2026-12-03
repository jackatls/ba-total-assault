'use strict';
// Real, paused client required. This measures the existing native engine bridge.
const fs=require('node:fs'),path=require('node:path'),{performance}=require('node:perf_hooks');
const root=path.resolve(__dirname,'../..');
const {differences}=require('../../portable-kit/tools/ba-control/simulation.cjs');
const session=JSON.parse(fs.readFileSync(path.join(root,'portable-kit/.local/ba-control/session.json'),'utf8'));
async function rpc(method,args=[]){const r=await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},body:JSON.stringify({method,args}),signal:AbortSignal.timeout(20000)});const v=await r.json();if(!v.ok)throw Error(JSON.stringify(v.error));return v.result;}
const io=(action,options={})=>rpc('simulation',[action,options]);
const output=path.resolve(process.argv[2]);fs.mkdirSync(output,{recursive:false});
const write=(name,value)=>fs.writeFileSync(path.join(output,name),JSON.stringify(value,null,2),{flag:'wx'});
async function run(id,label){
  let state=await io('state',{id});const checkpoints=[];const start=performance.now();
  const trace=fs.openSync(path.join(output,label+'.jsonl'),'wx');
  try{
    for(let target=0;target<=5400;target+=300){
      while(state.battle.CurrentFrame<target&&state.logicState.value!==3){
        const previous=state.battle.CurrentFrame;
        state=await io('step',{id,frames:target-previous,budgetMs:50});
        if(state.battle.CurrentFrame<=previous)throw Error('NO_NATIVE_PROGRESS');
      }
      state.buffs=await io('buffs',{id});state.objects=await io('objects',{id});
      checkpoints.push(structuredClone(state));fs.writeSync(trace,JSON.stringify(state)+'\n');
      if(state.logicState.value===3)break;
    }
  }finally{fs.closeSync(trace);}
  return {id,wallMs:performance.now()-start,computeMs:state.computeMs,frame:state.battle.CurrentFrame,
    summary:state.summary,skillUses:state.skillUses,initial:state.initial,checkpoints};
}
(async()=>{
  const before=await rpc('battle');write('live-before.json',before);
  if(!before.active||(!before.scene.PauseUpdate&&before.scene.BattleState.label!=='Result'))throw Error('PAUSED_NATIVE_BATTLE_REQUIRED');
  const createOptions={resetRaidDamage:true};write('config.json',{createOptions,checkpointFrames:300,manualInputs:[],initialCards:'native BattleSetting and engine shuffle; no replacement algorithm',scope:'native client process; no standalone battle claim'});
  let first,second;
  try{
    first=await io('create',createOptions);write('initial.json',first);
    const a=await run(first.id,'run-a');
    second=await io('create',{from:first.id});
    const b=await run(second.id,'run-b');
    const diffs=a.checkpoints.map((value,i)=>b.checkpoints[i]?differences(value,b.checkpoints[i]):{sameObservedState:false,missingCheckpoint:i});
    write('diffs.json',diffs);const {checkpoints:ca,...ra}=a,{checkpoints:cb,...rb}=b;
    const report={engine:'original GameAssembly via in-process bridge',runs:[ra,rb],checkpointCounts:[ca.length,cb.length],sameObservedState:ca.length===cb.length&&diffs.every(x=>x.sameObservedState),hiddenStateEquivalenceVerified:false,uiEquivalenceVerified:false,standaloneBattleVerified:false};
    write('report.json',report);write('live-after.json',await rpc('battle'));console.log(JSON.stringify(report));
  }finally{if(second)await io('drop',{id:second.id});if(first)await io('drop',{id:first.id});}
})().catch(error=>{write('failure.json',{error:error.stack});console.error(error);process.exitCode=1;});
