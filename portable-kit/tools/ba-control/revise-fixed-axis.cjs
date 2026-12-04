'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),{validate}=require('./vision-timeline.cjs');
const {pendingCalibration}=require('./grind-policy.cjs');
function revise(plan,patch,parentHash){
 if(typeof patch.reason!=='string'||!patch.reason.trim()||!Array.isArray(patch.steps)||!patch.steps.length)throw Error('REVISION_REASON_AND_STEPS_REQUIRED');
 const next=structuredClone(plan),allowed=new Set(['id','remainingMs','key','target','selectDelayMs','maxLateMs']);
 const seen=new Set();for(const change of patch.steps){if(!Number.isInteger(change.id)||seen.has(change.id)||Object.keys(change).some(k=>!allowed.has(k)))throw Error('INVALID_REVISION_STEP');seen.add(change.id);const step=next.steps.find(x=>x.id===change.id);if(!step)throw Error('STEP_NOT_FOUND');Object.assign(step,change);}
 next.restart=pendingCalibration();
 next.revision={parentSha256:parentHash,reason:patch.reason,changes:patch.steps,verified:false};validate(next);return next;
}
if(require.main===module){const [input,patchFile,output]=process.argv.slice(2),raw=fs.readFileSync(input,'utf8'),result=revise(JSON.parse(raw),JSON.parse(fs.readFileSync(patchFile,'utf8')),crypto.createHash('sha256').update(raw).digest('hex'));fs.writeFileSync(output,JSON.stringify(result,null,2),{flag:'wx'});console.log(JSON.stringify({output,revision:result.revision}));}
module.exports={revise};
