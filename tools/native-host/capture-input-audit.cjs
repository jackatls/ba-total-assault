'use strict';
// Observe existing live UI activity. Does not resume, cast, resize or focus.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {buildReport}=require('./input-audit-report.cjs');
async function main(){
 const [directory,secondsText='60']=process.argv.slice(2),seconds=Number(secondsText);
 if(!directory||!Number.isInteger(seconds)||seconds<1||seconds>300)throw Error('Usage: capture-input-audit.cjs new-output-directory [seconds 1..300]');
 fs.mkdirSync(directory,{recursive:false});
 fs.writeFileSync(path.join(directory,'.gitignore'),'*\n',{flag:'wx'});
 const write=(name,value)=>fs.writeFileSync(path.join(directory,name),JSON.stringify(value,null,2),{flag:'wx'});
 const control=path.resolve(__dirname,'../../portable-kit/tools/ba-control');
 const session=JSON.parse(fs.readFileSync(path.join(control,'../../.local/ba-control/session.json'),'utf8'));
 const agentFiles=['agent.js','collections.js','effects.js','initial-setting.js','runtime-data.js','native-input.js','simulation.js','input-audit.js'];
 const sources=[__filename,path.join(__dirname,'input-audit-report.cjs'),...agentFiles.concat(['native.cjs','host.cjs']).map(name=>path.join(control,name))];
 write('source-manifest.json',sources.map(file=>({path:path.relative(path.resolve(__dirname,'../..'),file).replaceAll('\\','/'),sha256:crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex')})));
 async function io(method,args=[]){
  const response=await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},
   body:JSON.stringify({method,args}),signal:AbortSignal.timeout(15000)});
  const result=await response.json();if(!result.ok)throw Error(JSON.stringify(result.error));return result.result;
 }
 let started=false,cancelled=false,failure;
 const cancel=()=>{cancelled=true;};process.on('SIGINT',cancel);process.on('SIGTERM',cancel);
 try{
  const agentSource=agentFiles.map(name=>fs.readFileSync(path.join(control,name),'utf8')).join('\n');
  const expected=crypto.createHash('sha256').update(agentSource).digest('hex');
  const attached=await io('info');
  write('attached-source.json',{expected,actual:attached.sourceSha256,pid:attached.pid,verified:attached.sourceSha256===expected});
  if(attached.sourceSha256!==expected)throw Error('Attached agent differs from source manifest; restart control bridge');
  const cursor=(await io('events')).nextSequence;
  write('start.json',await io('inputaudit',['start',{seconds,maxUpdates:7800,maxUnityFrames:20000}]));started=true;
  console.log(JSON.stringify({recording:true,seconds,directory}));
  const until=Date.now()+seconds*1000;
  while(!cancelled&&Date.now()<until){
   await new Promise(resolve=>setTimeout(resolve,250));
   const status=await io('inputaudit',['status']);
   if(!status.active)break;
  }
  write('stop.json',await io('inputaudit',['stop']));started=false;
  const audit=await io('inputaudit',['result']);write('audit.json',audit);
  const events=await io('events',[cursor]);write('events.json',events);
  write('client-after.json',await io('state'));
  const report=buildReport(audit,events,cancelled);write('report.json',report);
  if(!report.observedEventCoveragePassed)throw Error('Audit incomplete; inspect saved evidence');
 }catch(error){failure=error;write('failure.json',{message:error.message});}
 finally{
  if(started){
   try{write('cleanup-stop.json',await io('inputaudit',['stop']));write('partial-audit.json',await io('inputaudit',['result']));}
   catch(error){write('cleanup-failure.json',{message:error.message});}
  }
  process.off('SIGINT',cancel);process.off('SIGTERM',cancel);
 }
 if(failure)throw failure;
 console.log(JSON.stringify({saved:true,directory}));
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
