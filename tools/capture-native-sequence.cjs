'use strict';
// Experimental PNG sequence: keep request times distinct from presentation times.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {setTimeout:sleep}=require('node:timers/promises');
const controller=path.resolve(__dirname,'../portable-kit/tools/ba-control');
const {request}=require(path.join(controller,'control.cjs'));
async function main(){
 const output=path.resolve(process.argv[2]||''),seconds=Number(process.argv[3]);
 if(!process.argv[2]||!Number.isFinite(seconds)||seconds<1||seconds>30)throw Error('NEW_DIRECTORY_AND_1_TO_30_SECONDS_REQUIRED');
 const info=await request('info'),state=await request('state'),battle=await request('battle'),graphics=await request('graphics');
 const context=process.argv[4]?JSON.parse(fs.readFileSync(process.argv[4],'utf8').replace(/^\uFEFF/,'')):null;
 if(context&&(!['train','development','test'].includes(context.split)||String(context.stageId)!==String(battle.result?.initial?.StageId)||!context.sceneGroup))throw Error('CAPTURE_CONTEXT_DOES_NOT_MATCH_NATIVE_SCENE');
 if(!info.ok||info.result.version!=='1.96.485453'||!state.ok||state.result.screen.fullScreen)throw Error('SUPPORTED_WINDOWED_BRIDGE_REQUIRED');
 if(!graphics.ok||graphics.result.device.DeviceWidth!==640||graphics.result.device.DeviceHeight!==360||graphics.result.device.NeedsTopBottomLetterBox)throw Error('NATIVE_GRAPHICS_CACHE_MISMATCH');
 fs.mkdirSync(output);fs.writeFileSync(path.join(output,'initial.json'),JSON.stringify({info:info.result,state:state.result,battle:battle.result,graphics:graphics.result},null,2));
 const prefix=fs.readFileSync(path.join(controller,'agent.js'),'utf8').split('const core=')[0];
 const session=await require(process.env.BA_FRIDA_MODULE).attach(info.result.pid);let script;
 try{
  script=await session.createScript(prefix+`
   const core={resources:cls('UnityEngine','Resources'),time:cls('UnityEngine','Time'),screen:cls('UnityEngine','Screen')};
   function findAll(c){return list(call(core.resources,'FindObjectsOfTypeAll',null,[a.typeObject(a.classType(c))]));}
   a.stringNew=api('string_new','pointer',['pointer']);
   const resolveIcall=api('resolve_icall','pointer',['pointer']);
   const address=resolveIcall(Memory.allocUtf8String('UnityEngine.ScreenCapture::CaptureScreenshot'));
   if(address.isNull())throw Error('SCREENSHOT_ICALL_UNAVAILABLE');
   const capture=new NativeFunction(address,'void',['pointer','int','int']);
   const kernel=Process.getModuleByName('kernel32.dll');
   const qpc=new NativeFunction(kernel.getExportByName('QueryPerformanceCounter'),'int',['pointer']);
   const frequency=new NativeFunction(kernel.getExportByName('QueryPerformanceFrequency'),'int',['pointer']);
   const timerValue=Memory.alloc(8),frequencyValue=Memory.alloc(8);if(!frequency(frequencyValue))throw Error('NO_QPC');
   const hz=frequencyValue.readS64().toNumber();
   function ticks(){if(!qpc(timerValue))throw Error('QPC_FAILED');return timerValue.readS64().toNumber();}
   rpc.exports.record=(directory,seconds)=>new Promise((resolve,reject)=>{
    const rows=[];let start=null,lastFrame=null,finished=false;
    const timer=setTimeout(()=>{if(!finished){finished=true;hook.detach();reject(Error('CAPTURE_TIMEOUT'));}},(seconds+8)*1000);
    const hook=Interceptor.attach(method(cls('UnityEngine.EventSystems','EventSystem'),'Update',0).readPointer(),{onLeave(){
     if(finished)return;
     try{
      const frame=num(call(core.time,'get_frameCount'));if(frame===lastFrame)return;lastFrame=frame;
      const before=ticks();if(start===null)start=before;
      if((before-start)/hz>=seconds){finished=true;clearTimeout(timer);hook.detach();resolve({rows,qpcFrequency:hz});return;}
      const width=num(call(core.screen,'get_width')),height=num(call(core.screen,'get_height'));
      if(width!==640||height!==360||bool(call(core.screen,'get_fullScreen')))throw Error('CAPTURE_GEOMETRY_CHANGED');
      const resize=staticValue(cls('Win32Native','ResizeWindow'),'s_instance').readPointer();
      const gm=invoke(ref(resize,'onSizeChanged'),'get_Target');
      if(num(invoke(gm,'get_DeviceWidth'))!==width||num(invoke(gm,'get_DeviceHeight'))!==height||bool(invoke(gm,'get_NeedsTopBottomLetterBox')))throw Error('NATIVE_GRAPHICS_CACHE_CHANGED');
      const root=battleRoot();
      const state=root?{logicFrame:num(invoke(root.battle,'get_CurrentFrame')),remainingFrames:num(invoke(root.battle,'get_RemainGameTimeFrame')),paused:bool(invoke(root.scene,'get_PauseUpdate'))}:null;
      const name=String(rows.length).padStart(6,'0')+'.png';
      capture(a.stringNew(Memory.allocUtf8String(directory+'/'+name)),1,1);
      rows.push({ordinal:rows.length,file:name,requestedUnityFrame:frame,qpcBefore:before,qpcAfter:ticks(),stateAtRequest:state});
      if(rows.length===1)send({type:'sequence-ready'});
     }catch(e){finished=true;clearTimeout(timer);hook.detach();reject(e);}
    }});
   });
  `);
  script.message.connect(message=>{if(message.type==='send'&&message.payload?.type==='sequence-ready')fs.writeFileSync(path.join(output,'ready.json'),JSON.stringify({ready:true}),{flag:'wx'});});
  await script.load();const result=await script.exports.record(output,seconds);
  fs.writeFileSync(path.join(output,'requests.json'),JSON.stringify(result,null,2),{flag:'wx'});
  for(const row of result.rows){
   const file=path.join(output,row.file);let bytes;
   for(let i=0;i<50;i++){if(fs.existsSync(file)){bytes=fs.readFileSync(file);if(bytes.length>20&&bytes.subarray(-8,-4).toString()==='IEND')break;}await sleep(100);}
   if(!bytes||bytes.subarray(-8,-4).toString()!=='IEND')throw Error('INCOMPLETE_PNG '+row.ordinal);
   if(bytes.readUInt32BE(16)!==640||bytes.readUInt32BE(20)!==360)throw Error('PNG_GEOMETRY_DIFFERS');
   row.sha256=crypto.createHash('sha256').update(bytes).digest('hex');row.bytes=bytes.length;
  }
  const receipt={schema:'ba-native-png-sequence-probe-v1',source:'private-server-native-render',split:context?.split??'development',context,reviewStatus:'unreviewed',
   ...result,requestedSeconds:seconds,width:640,height:360,
   clockScope:'QPC at screenshot request, NOT compositor/presentation timestamps; visual frame and event alignment remains to be reviewed.',
   skippedUnityFrames:result.rows.slice(1).reduce((sum,r,i)=>sum+r.requestedUnityFrame-result.rows[i].requestedUnityFrame-1,0)};
  fs.writeFileSync(path.join(output,'sequence.json'),JSON.stringify(receipt,null,2),{flag:'wx'});
  console.log(JSON.stringify({frames:result.rows.length,seconds,skippedUnityFrames:receipt.skippedUnityFrames,bytes:result.rows.reduce((sum,r)=>sum+r.bytes,0),scope:receipt.clockScope}));
 }finally{if(script)await script.unload();await session.detach();}
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
