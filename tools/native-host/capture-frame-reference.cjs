'use strict';
// Original isolated in-client engine trace; default every frame, optional observation stride.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {run}=require('../../portable-kit/tools/ba-control/simulation.cjs');
async function main(){
  const [output,planFile,seedText,observation,createOptionsFile,strideText,buffBudgetText]=process.argv.slice(2);
  const buffBudgetMs=buffBudgetText===undefined?80:Number(buffBudgetText);
  if(!Number.isSafeInteger(buffBudgetMs)||buffBudgetMs<1||buffBudgetMs>5000)throw Error('Buff observation budget must be 1..5000 ms');
  const observationStride=strideText===undefined?1:Number(strideText);
  if(!Number.isSafeInteger(observationStride)||observationStride<1||observationStride>300)throw Error('Observation stride must be 1..300');
  const modes=new Set((observation||'').split(','));
  if(!output)throw Error('Usage: capture-frame-reference.cjs output [plan.json] [seed] [observation modes] [create-options.json] [observation-stride]');
  if(modes.has('queues')&&!modes.has('internals'))throw Error('queues observation requires internals');
  fs.mkdirSync(output,{recursive:false});
  const plan=planFile?JSON.parse(fs.readFileSync(planFile,'utf8').replace(/^\uFEFF/,'')):{schemaVersion:1,stageId:'4',requireWin:false,timeoutMs:120000,steps:[]};
  const createOptions=createOptionsFile?JSON.parse(fs.readFileSync(createOptionsFile,'utf8').replace(/^\uFEFF/,'')):{};
  plan.timeoutMs=Math.max(plan.timeoutMs??0,modes.has('buffs')||modes.has('queues')||modes.has('world')?600000:120000);
  const session=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../../portable-kit/.local/ba-control/session.json'),'utf8'));
  const trace=fs.openSync(path.join(output,'frames.jsonl'),'wx');
  const write=(name,data)=>fs.writeFileSync(path.join(output,name),JSON.stringify(data,null,2),{flag:'wx'});
  write('trace-config.json',{observationStride,buffBudgetMs,observationModes:[...modes],timeoutMs:plan.timeoutMs,allNativeUpdatesExecuted:true});
  async function io(action,options={}){
    if(action==='step')options={...options,observeEveryFrame:true,observationStride,buffBudgetMs,observeBuffs:modes.has('buffs'),observeInternals:modes.has('internals'),includeSupport:modes.has('support'),includeQueues:modes.has('queues'),observeWorld:modes.has('world')};
    const response=await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},body:JSON.stringify({method:'simulation',args:[action,options]}),signal:AbortSignal.timeout(20000)});
    const reply=await response.json();if(!reply.ok)throw Error(JSON.stringify(reply.error));
    const result=reply.result;
    if(result.frameTrace){for(const state of result.frameTrace)fs.writeSync(trace,JSON.stringify(state)+'\n');delete result.frameTrace;}
    return result;
  }
  let initial;
  try{
    const control=path.resolve(__dirname,'../../portable-kit/tools/ba-control');
    const sourceFiles=['agent.js','collections.js','effects.js','initial-setting.js','runtime-data.js','native-input.js','simulation.js','input-audit.js'];
    const source=sourceFiles.map(name=>fs.readFileSync(path.join(control,name),'utf8')).join('\n');
    const sourceSha256=crypto.createHash('sha256').update(source).digest('hex');
    const infoReply=await(await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},body:JSON.stringify({method:'info',args:[]}),signal:AbortSignal.timeout(20000)})).json();
    if(!infoReply.ok||infoReply.result.sourceSha256!==sourceSha256)throw Error('REFERENCE_AGENT_SOURCE_MISMATCH: restart the control bridge after source changes');
    fs.writeFileSync(path.join(output,'agent-source.js'),source,{flag:'wx'});
    write('source-info.json',{...infoReply.result,sourceFiles,sourceSha256,recorderSha256:crypto.createHash('sha256').update(fs.readFileSync(__filename)).digest('hex')});
    const sourceSeed=createOptions.raidStage?.seed??876;
    const seed=seedText===undefined?sourceSeed:Number(seedText);
    if(!Number.isSafeInteger(seed)||seed<-2147483648||seed>2147483647)throw Error('Int32 seed required');
    initial=await io('create',{...createOptions,resetRaidDamage:createOptions.raidStage?.mode!=='multifloor',patches:[...(createOptions.patches??[]),...(seed!==sourceSeed?[{path:['RandomSeed'],expected:sourceSeed,value:seed}]:[])]});
    if(modes.has('buffs')){const buffs=await io('buffs',{id:initial.id,includeSupport:modes.has('support'),budgetMs:buffBudgetMs});if(buffs.coverage.gaps.length)throw Error('BUFF_OBSERVATION_INCOMPLETE '+JSON.stringify(buffs.coverage.gaps));initial.buffs={frame:buffs.frame,entities:buffs.entities};}
    if(modes.has('internals'))initial.internals=await io('internals',{id:initial.id,includeQueues:modes.has('queues')});
    if(modes.has('world'))initial.world=await io('world',{id:initial.id});
    write('initial.json',initial);fs.writeSync(trace,JSON.stringify(initial)+'\n');
    write('fixture.json',await io('exportInitial',{id:initial.id}));write('plan.json',plan);
    const result=await run(io,initial.id,plan,{onRecord:row=>fs.appendFileSync(path.join(output,'control.jsonl'),JSON.stringify(row)+'\n')});
    write('result.json',result);
    console.log(JSON.stringify({output,summary:result.final.summary,skillUses:result.final.skillUses}));
  }catch(error){write('failure.json',{message:error.message,detail:error.detail,completed:false});throw error;}
  finally{if(initial)await io('drop',{id:initial.id});fs.closeSync(trace);}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
