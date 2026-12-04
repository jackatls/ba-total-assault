'use strict';
// Sequential reference runs share one client. A terminal no-EX run is not a clear
// or complete mechanism coverage, and does not yet verify the independent host.
const fs=require('node:fs'),path=require('node:path'),{spawn}=require('node:child_process');
async function main(){
  const [planFile,output,mode='raid',formationFile,dependencySelections]=process.argv.slice(2);
  if(!planFile||!output||!['raid','eliminate','multifloor'].includes(mode))throw Error('Usage: capture-raid-suite.cjs validation-plan.json new-directory [mode] [formation.json] [dependency-selections.json]');
  const plan=JSON.parse(fs.readFileSync(planFile,'utf8').replace(/^\uFEFF/,''));
  if(plan.format!=='ba-native-validation-plan-v1'||plan.mode!==mode)throw Error('Validation plan/mode mismatch');
  const formation=formationFile?JSON.parse(fs.readFileSync(formationFile,'utf8').replace(/^\uFEFF/,'')):undefined;
  if(mode!=='raid'&&!formation)throw Error('Explicit owned-account formation required for added modes');
  fs.mkdirSync(output,{recursive:false});fs.copyFileSync(planFile,path.join(output,'validation-plan.json'));
  for(const entry of plan.entries.filter(row=>row.highestDifficulty)){
    const row={...entry,seed:371,observationStride:30,control:'no manual EX',equivalenceVerified:false,allMechanismsCovered:false};
    const record=()=>{fs.appendFileSync(path.join(output,'results.jsonl'),JSON.stringify(row)+'\n');console.log(JSON.stringify(row));};
    if(entry.status!=='pending'){record();continue;}
    const prefix=path.join(output,entry.stageId),createFile=prefix+'-create.json',axisFile=prefix+'-plan.json';
    fs.writeFileSync(createFile,JSON.stringify({raidStage:{mode,stageId:entry.stageId,echelonNumber:1,seed:row.seed,bossIndex:0,...(formation?{formation}:{})}},null,2));
    fs.writeFileSync(axisFile,JSON.stringify({schemaVersion:1,stageId:entry.stageId,requireWin:false,timeoutMs:600000,steps:[]},null,2));
    const start=performance.now();
    const log=fs.openSync(prefix+'.stdout.log','wx'),err=fs.openSync(prefix+'.stderr.log','wx');
    try{
      row.exitCode=await new Promise((resolve,reject)=>{
        const child=spawn(process.execPath,[path.join(__dirname,'capture-frame-reference.cjs'),prefix,axisFile,String(row.seed),'buffs,internals,support,queues',createFile,String(row.observationStride),'1000'],{stdio:['ignore',log,err],windowsHide:true});
        child.on('error',reject);child.on('exit',resolve);
      });
    }finally{fs.closeSync(log);fs.closeSync(err);}
    row.wallMs=performance.now()-start;
    row.status=row.exitCode===0?'native_reference_completed':'native_reference_failed';
    if(fs.existsSync(path.join(prefix,'failure.json')))row.failure=JSON.parse(fs.readFileSync(path.join(prefix,'failure.json'),'utf8'));
    if(fs.existsSync(path.join(prefix,'result.json'))){const result=JSON.parse(fs.readFileSync(path.join(prefix,'result.json'),'utf8'));row.summary=result.final.summary;row.frame=result.final.battle.CurrentFrame;}
    // LRU effects may be evicted by the next boss. Capture while this scene's
    // original data is still resident; dependency capture is a separate result.
    if(row.exitCode===0&&dependencySelections){
      const dependencyDirectory=prefix+'-dependencies';
      const captureLog=fs.openSync(prefix+'.dependencies.stdout.log','wx'),captureErr=fs.openSync(prefix+'.dependencies.stderr.log','wx');
      try{row.dependencyExitCode=await new Promise((resolve,reject)=>{
        const child=spawn(process.execPath,[path.join(__dirname,'capture-dependencies.cjs'),dependencySelections,dependencyDirectory],{stdio:['ignore',captureLog,captureErr],windowsHide:true});
        child.on('error',reject);child.on('exit',resolve);
      });}finally{fs.closeSync(captureLog);fs.closeSync(captureErr);}
      row.dependencyDirectory=dependencyDirectory;
    }
    record();
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
