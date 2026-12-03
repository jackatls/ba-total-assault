'use strict';
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'../..'),output=path.resolve(process.argv[2]);
fs.mkdirSync(output,{recursive:false});
const session=JSON.parse(fs.readFileSync(path.join(root,'portable-kit/.local/ba-control/session.json'),'utf8'));
const {run,differences}=require('../../portable-kit/tools/ba-control/simulation.cjs');
const write=(name,value)=>fs.writeFileSync(path.join(output,name),JSON.stringify(value,null,2),{flag:'wx'});
async function io(action,options={}){const r=await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},body:JSON.stringify({method:'simulation',args:[action,options]}),signal:AbortSignal.timeout(20000)});const v=await r.json();if(!v.ok)throw Error(JSON.stringify(v.error));return v.result;}
const plan={schemaVersion:1,stageId:'4',requireWin:false,timeoutMs:30000,steps:[
  {atFrame:300,latestFrame:360,card:{characterId:'16004'},target:{self:true}},
  {atFrame:700,latestFrame:760,card:{characterId:'16007'},target:{self:true}},
  {atFrame:1100,latestFrame:1160,card:{characterId:'16008'},target:{boss:true}}
]};
(async()=>{
  write('plan.json',plan);let first,second;
  try{
    first=await io('create',{resetRaidDamage:true});write('initial.json',first);
    const a=await run(io,first.id,plan,{onRecord:row=>fs.appendFileSync(path.join(output,'run-a.jsonl'),JSON.stringify(row)+'\n')});write('run-a.json',a);
    second=await io('create',{from:first.id});
    const b=await run(io,second.id,plan,{onRecord:row=>fs.appendFileSync(path.join(output,'run-b.jsonl'),JSON.stringify(row)+'\n')});write('run-b.json',b);
    write('diff.json',differences(a.final,b.final));
    console.log(JSON.stringify({runs:[a,b].map(x=>({acceptedSteps:x.acceptedSteps,casts:x.casts,wallMs:x.wallMs,computeMs:x.computeMs,summary:x.final.summary})),sameObservedState:differences(a.final,b.final).sameObservedState}));
  }finally{if(second)await io('drop',{id:second.id});if(first)await io('drop',{id:first.id});}
})().catch(error=>{write('failure.json',{message:error.message,detail:error.detail});console.error(error);process.exitCode=1});
