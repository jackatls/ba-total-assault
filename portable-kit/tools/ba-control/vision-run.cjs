'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {createInput}=require('./windows-input.cjs'),{createTimer}=require('./timer-vision.cjs'),{run,validate}=require('./vision-timeline.cjs');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function main(){
 const [planFile,model,gamePid,output]=process.argv.slice(2);if(!output)throw Error('Usage: node vision-run.cjs plan.json timer_v10.onnx GAME_PID output-directory');
 const plan=JSON.parse(fs.readFileSync(planFile,'utf8'));validate(plan);fs.mkdirSync(output,{recursive:true});
 const trace=fs.openSync(path.join(output,'inputs.jsonl'),'wx'),abort=new AbortController();let io,timer,primaryError,result,verifier;
 const record=r=>fs.writeSync(trace,JSON.stringify({at:new Date().toISOString(),...r})+'\n');
 const cancel=()=>abort.abort();process.on('SIGINT',cancel);process.on('SIGTERM',cancel);
 try{
  record({kind:'plan',sha256:crypto.createHash('sha256').update(JSON.stringify(plan)).digest('hex'),plan});
  io=createInput(Number(gamePid));timer=await createTimer(model);
  if(plan.verifyNative)verifier=require('./live-verifier.cjs').startVerifier(output);
  console.log(JSON.stringify({phase:'countdown',seconds:5,stopKey:'F9'}));await delay(5000);if(abort.signal.aborted)throw Error('CANCELLED');
  await io.call('focus');const status=await io.call('status');if(status.geometry[2]!==plan.width||status.geometry[3]!==plan.height)throw Error('VIEWPORT_MISMATCH');
  if(plan.start){for(const a of plan.start){if(abort.signal.aborted)throw Error('CANCELLED');if(a.waitMs)await delay(a.waitMs);else await io.call(a.op,a);}}
  const roi=plan.timer.roi;
  result=await run(plan,(op,args)=>io.call(op,args),async()=>{const began=performance.now(),r=await io.call('capture',roi),data=Buffer.from(r.bgra,'base64');for(let i=0;i<data.length;i+=4){const b=data[i];data[i]=data[i+2];data[i+2]=b;}return {...await timer.read({width:r.width,height:r.height,data},{x:0,y:0,width:r.width,height:r.height}),totalMs:performance.now()-began};},{record,signal:abort.signal,verifier,onStart:()=>console.log(JSON.stringify({phase:'executing',steps:plan.steps.length}))});
  record({kind:'complete',result});console.log(JSON.stringify(result));
 }catch(e){primaryError=e;record({kind:'error',message:e.message});throw e;}
 finally{
  if(io){if(primaryError||plan.stopAfterSteps){try{if(verifier)await require('./live-verifier.cjs').pauseAndVerify(io,record);else{await io.call('key',{key:27});record({kind:'pause_key_sent',visuallyVerified:false});}}catch(e){record({kind:'pause_unavailable',message:e.message});}}await io.close().catch(()=>{});}
  if(verifier)await verifier.close();
  if(timer)await timer.close();fs.closeSync(trace);process.off('SIGINT',cancel);process.off('SIGTERM',cancel);
 }
}
if(require.main===module)main().catch(e=>{console.error(e.message);process.exitCode=1;});
