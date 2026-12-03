// Experimental recorder. Replaces the normal control bridge until stopped.
// It observes one fresh live battle, without starting or advancing it itself.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {createHost}=require('../../portable-kit/tools/ba-control/host.cjs');
const {ASSEMBLY_SHA256}=require('../../portable-kit/tools/ba-control/native.cjs');
(async()=>{
 const flags=process.argv.slice(3);
 if(process.argv.length<3||new Set(flags).size!==flags.length||flags.some(f=>!['--trace-directions','--extended-state'].includes(f)))throw Error('Usage: capture-live-reference.cjs new-output-directory [--trace-directions] [--extended-state]');
 const game=process.env.BA_GAME_DIRECTORY;
 if(!game||!process.env.BA_FRIDA_MODULE)throw Error('BA_GAME_DIRECTORY and BA_FRIDA_MODULE required');
 const assemblyHash=crypto.createHash('sha256');
 for await(const chunk of fs.createReadStream(path.join(game,'GameAssembly.dll')))assemblyHash.update(chunk);
 if(assemblyHash.digest('hex')!==ASSEMBLY_SHA256)throw Error('UNSUPPORTED_CLIENT_ASSEMBLY');
 const status=await fetch('http://127.0.0.1:5000/api/admin/status',{signal:AbortSignal.timeout(3000)}).then(r=>r.json());
 if(status.gameVersion!=='1.96.480345')throw Error('SUPPORTED_LOCAL_PRIVATE_SERVER_REQUIRED');
 const root=path.resolve(process.argv[2]);fs.mkdirSync(root,{recursive:false});fs.writeFileSync(path.join(root,'.gitignore'),'*\n');
 const control=path.resolve(__dirname,'../../portable-kit/tools/ba-control');
 const files=['agent.js','collections.js','effects.js','initial-setting.js','runtime-data.js','native-input.js','simulation.js','input-audit.js'].map(n=>path.join(control,n));
 const base=files.map(f=>fs.readFileSync(f,'utf8')).join('\n'),extra=path.join(__dirname,'live-reference.js');
 const bundle=base+'\n'+fs.readFileSync(extra,'utf8');
 const source='globalThis.baAgentSourceSha256='+JSON.stringify(crypto.createHash('sha256').update(bundle).digest('hex'))+';\n'+bundle;
 fs.writeFileSync(path.join(root,'sources.json'),JSON.stringify([...files,extra,__filename].map(file=>({path:file,sha256:crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex')})),null,2));
 const bridge=await createHost({directory:path.resolve(control,'../../.local/ba-control'),connect:async()=>{
  const device=await require(process.env.BA_FRIDA_MODULE).getLocalDevice();
  const games=(await device.enumerateProcesses({scope:'full'})).filter(p=>p.name.toLowerCase()==='bluearchive.exe');if(games.length!==1)throw Error('One client required');
  if(!games[0].parameters?.path||path.resolve(games[0].parameters.path).toLowerCase()!==path.resolve(game,'BlueArchive.exe').toLowerCase())throw Error('GAME_PROCESS_PATH_MISMATCH');
  const session=await device.attach(games[0].pid),script=await session.createScript(source);
  script.message.connect(m=>{
   if(m.type==='send'&&m.payload?.type==='live-reference'){
    const {kind,data}=m.payload;
    if(kind==='frame')fs.appendFileSync(path.join(root,'frames.jsonl'),JSON.stringify(data.state)+'\n');
    fs.appendFileSync(path.join(root,kind==='frame'?'clocks.jsonl':'events.jsonl'),JSON.stringify(kind==='frame'?{...m.payload,data:{...data,state:undefined}}:m.payload)+'\n');
    if(kind==='fixture-before-initialize'||kind==='initial-runtime-context'||kind==='complete'||kind==='failure')fs.writeFileSync(path.join(root,kind+'.json'),JSON.stringify(data,null,2),{flag:'wx'});
   }else fs.appendFileSync(path.join(root,'bridge-events.jsonl'),JSON.stringify(m)+'\n');
  });
  try{await script.load();fs.writeFileSync(path.join(root,'armed.json'),JSON.stringify(await script.exports.armLiveReference({traceDirections:flags.includes('--trace-directions'),extendedState:flags.includes('--extended-state')}),null,2));}
  catch(e){await script.unload().catch(()=>{});await session.detach().catch(()=>{});throw e;}
  return {call:(method,args)=>script.exports[method](...args),close:async()=>{await script.exports.shutdown().catch(()=>{});await script.unload().catch(()=>{});await session.detach().catch(()=>{});},onDetached:cb=>session.detached.connect(cb)};
 }});
 console.log(JSON.stringify({gamePid:bridge.gamePid,output:root}));
})().catch(e=>{console.error(e);process.exitCode=1});
