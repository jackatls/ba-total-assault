'use strict';
// A native PNG probe, not a video recorder or a visual-boundary label source.
const fs=require('node:fs'), path=require('node:path');
const {setTimeout:sleep}=require('node:timers/promises');
const controller=path.resolve(__dirname,'../portable-kit/tools/ba-control');
const {request}=require(path.join(controller,'control.cjs'));
async function main(){
 const filename=path.resolve(process.argv[2]||'');
 if(!process.argv[2]||path.extname(filename).toLowerCase()!=='.png'||fs.existsSync(filename))throw Error('NEW_PNG_FILENAME_REQUIRED');
 const info=await request('info'),state=await request('state'),graphics=await request('graphics');
 if(!info.ok||info.result.version!=='1.96.485453'||!state.ok||state.result.screen.fullScreen)throw Error('SUPPORTED_WINDOWED_BRIDGE_REQUIRED');
 if(!graphics.ok||graphics.result.device.DeviceWidth!==state.result.screen.width||graphics.result.device.DeviceHeight!==state.result.screen.height||graphics.result.device.NeedsTopBottomLetterBox)throw Error('NATIVE_GRAPHICS_CACHE_MISMATCH');
 const frida=require(process.env.BA_FRIDA_MODULE);
 const prefix=fs.readFileSync(path.join(controller,'agent.js'),'utf8').split('const core=')[0];
 const session=await frida.attach(info.result.pid);let script;
 try{
  script=await session.createScript(prefix+`
   a.stringNew=api('string_new','pointer',['pointer']);
   const resolveIcall=api('resolve_icall','pointer',['pointer']);
   const address=resolveIcall(Memory.allocUtf8String('UnityEngine.ScreenCapture::CaptureScreenshot'));
   if(address.isNull())throw Error('SCREENSHOT_ICALL_UNAVAILABLE');
   const capture=new NativeFunction(address,'void',['pointer','int','int']);
   rpc.exports.shot=filename=>new Promise((resolve,reject)=>{
    let once=false;const timeout=setTimeout(()=>{once=true;hook.detach();reject(Error('MAIN_THREAD_TIMEOUT'));},8000);
    const hook=Interceptor.attach(method(cls('UnityEngine.EventSystems','EventSystem'),'Update',0).readPointer(),{onLeave(){
     if(once)return;once=true;clearTimeout(timeout);
     try{capture(a.stringNew(Memory.allocUtf8String(filename)),1,1);resolve({requestedUnityFrame:num(call(cls('UnityEngine','Time'),'get_frameCount'))});}catch(e){reject(e)}finally{hook.detach();}
    }});
   });
  `);
  await script.load();const receipt=await script.exports.shot(filename);
  for(let i=0;i<80&&!fs.existsSync(filename);i++)await sleep(100);
  if(!fs.existsSync(filename))throw Error('NO_NATIVE_PNG_DELIVERED');
  // Wait for the writer to finish; decoding and visual review are still required.
  let last=-1;for(let i=0;i<40;i++){const size=fs.statSync(filename).size;if(size>0&&size===last)break;last=size;await sleep(100);}
  const result={...receipt,screen:state.result.screen,graphics:graphics.result,bytes:fs.statSync(filename).size,filename,scope:'Engine PNG probe; request frame is not a proven visual event boundary.'};
  fs.writeFileSync(filename+'.json',JSON.stringify(result,null,2),{flag:'wx'});console.log(JSON.stringify(result));
 }finally{if(script)await script.unload();await session.detach();}
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
