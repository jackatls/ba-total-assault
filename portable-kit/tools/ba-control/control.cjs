'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createHost} = require('./host.cjs');
const {connectNative} = require('./native.cjs');
const root = path.resolve(__dirname, '../..');
const work = path.join(root, '.local', 'ba-control');
const stateFile = path.join(work, 'session.json');
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
function configuredGame() {
  if (process.env.BA_GAME_DIRECTORY) return process.env.BA_GAME_DIRECTORY;
  for (const name of ['desktop-existing.json', 'install.json']) {
    const p = path.join(root, '.local', name);
    if (fs.existsSync(p)) return JSON.parse(fs.readFileSync(p, 'utf8').replace(/^\uFEFF/, '')).gameDirectory;
  }
  throw Error('GAME_DIRECTORY_REQUIRED set BA_GAME_DIRECTORY or use a configured launcher');
}
async function request(method, args = []) {
  if (method === 'stop' && !fs.existsSync(stateFile)) return {ok: true, result: {alreadyStopped: true}};
  const state = JSON.parse(fs.readFileSync(stateFile, 'utf8'));
  const response = await fetch(state.url + '/rpc', {method: 'POST',
    headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + state.token},
    body: JSON.stringify({method, args}), signal: AbortSignal.timeout(15000)});
  return response.json();
}
async function serve() {
  const host = await createHost({directory: work, connect: () => connectNative(work, configuredGame()), onClosed: () => {}});
  process.on('SIGINT', () => host.close());
  process.on('SIGTERM', () => host.close());
  console.log(JSON.stringify({ok: true, result: {daemonPid: host.daemonPid, gamePid: host.gamePid, transport: 'authenticated-loopback'}}));
}
async function start() {
  try { const existing = await request('info'); if (existing.ok) return {ok: true, result: {alreadyRunning: true, gamePid: existing.result.pid}}; } catch {}
  fs.mkdirSync(work, {recursive: true});
  const stdout = fs.openSync(path.join(work, 'daemon.stdout.log'), 'w');
  const stderr = fs.openSync(path.join(work, 'daemon.stderr.log'), 'w');
  const child = spawn(process.execPath, [__filename, 'daemon'], {windowsHide: true, detached: true, stdio: ['ignore', stdout, stderr]});
  fs.closeSync(stdout); fs.closeSync(stderr);
  child.unref();
  for (let i = 0; i < 100; i++) {
    await delay(100);
    try { const state = JSON.parse(fs.readFileSync(stateFile, 'utf8')); if (state.daemonPid === child.pid) return {ok: true, result: {daemonPid: child.pid, gamePid: state.gamePid}}; } catch {}
    if (child.exitCode !== null) throw Error('BRIDGE_START_FAILED see .local/ba-control/daemon.stdout.log');
  }
  throw Error('BRIDGE_START_TIMEOUT see .local/ba-control logs');
}
async function main() {
  const command = process.argv[2] || 'help';
  if (command === 'daemon') return serve();
  if (command === 'start') return start();
  if (command === 'help') return {ok: true, experimental: true, commands: ['start', 'stop', 'release', 'state', 'ui', 'battle', 'cast <file.json>', 'run <plan.json> [trace.jsonl]', 'sim create [options.json]', 'sim state|drop <id>', 'sim run|continue <id> <plan.json>', 'sim advance|fork <id> <frame> [patches.json]', 'sim input|inspect <id> <options.json>', 'sim snapshot <id> <file.json> [--effects]', 'sim diff <left.json> <right.json>', 'sim diagnose <id> <characterId>', 'sim buffs|objects|effects <id> [entityId] [options.json]', 'call <method> <JSON array>', 'request <file.json|->'], note: 'UI input is exclusive until release or stop; battlefield coverage remains incomplete.'};
  if(command==='data') {
    const action=process.argv[3];
    if(action==='inventory')return request('runtimedata',['inventory']);
    if(!['export-row','export-field','export-value','export-asset'].includes(action))throw Error('UNKNOWN_DATA_COMMAND');
    const options=JSON.parse(fs.readFileSync(process.argv[4],'utf8').replace(/^\uFEFF/,''));
    const result=await request('runtimedata',[{'export-row':'exportRow','export-field':'exportField','export-value':'exportValue','export-asset':'exportAsset'}[action],options]);
    if(!result.ok)return result;
    const output=path.resolve(process.argv[5]);
    const content=action==='export-asset'?Buffer.from(result.result.hex,'hex'):JSON.stringify(result.result);
    fs.writeFileSync(output,content,{flag:'wx'});
    return {ok:true,result:{path:output,nodes:result.result.nodes?.length,bytes:fs.statSync(output).size,standaloneVerified:false}};
  }
  if(command==='sim') {
    const action=process.argv[3],id=process.argv[4],arg=process.argv[5];
    const read=p=>JSON.parse(fs.readFileSync(p,'utf8').replace(/^\uFEFF/,''));
    const io=async(a,o={})=>{const r=await request('simulation',[a,o]);if(!r.ok)throw Error(r.error.message);return r.result;};
    const sim=require('./simulation.cjs');let result;
    if(action==='create')result=await io('create',id?read(id):{});
    else if(['state','drop'].includes(action))result=await io(action,{id});
    else if(['buffs','objects','effects'].includes(action))result=await io(action,{id,...(arg===undefined?{}:{entityId:Number(arg)}),...(process.argv[6]?{options:read(process.argv[6])}:{})});
    else if(action==='advance')result=await sim.advance(io,id,Number(arg));
    else if(['run','continue'].includes(action))result=await sim.run(io,id,read(arg),{resume:action==='continue'});
    else if(action==='fork')result=await sim.fork(io,id,Number(arg),process.argv[6]?read(process.argv[6]):[]);
    else if(['input','inspect'].includes(action))result=await io(action,{...read(arg),id});
    else if(action==='export-initial') {
      const setting=await io('exportInitial',{id});
      fs.writeFileSync(arg,JSON.stringify(setting,null,2),{flag:'wx'});
      result={path:path.resolve(arg),nodes:setting.nodes.length,coverage:setting.coverage,restoreVerified:false};
    }else if(action==='snapshot') {
      const snapshot=await io('state',{id});
      snapshot.buffs=await io('buffs',{id});
      snapshot.objects=await io('objects',{id});
      if(process.argv[6]==='--effects')snapshot.effects=await io('effects',{id});
      fs.writeFileSync(arg,JSON.stringify(snapshot,null,2),{flag:'wx'});
      result={path:path.resolve(arg),frame:snapshot.battle.CurrentFrame,kind:'observation',standaloneRestoreSupported:false};
    }else if(action==='diff')result=sim.differences(read(id),read(arg));
    else if(action==='diagnose')result=sim.diagnose(await io('state',{id}),arg);
    else throw Error('UNKNOWN_SIMULATION_COMMAND');
    return {ok:true,result};
  }
  if (command === 'run') {
    const plan=JSON.parse(fs.readFileSync(process.argv[3], 'utf8').replace(/^\uFEFF/, ''));
    fs.mkdirSync(work,{recursive:true});
    const tracePath=path.resolve(process.argv[4] || path.join(work,'timeline-'+Date.now()+'.jsonl'));
    const fd=fs.openSync(tracePath,'wx'), controller=new AbortController();
    const cancel=()=>controller.abort();
    process.on('SIGINT',cancel);process.on('SIGTERM',cancel);
    try {
      fs.writeSync(fd,JSON.stringify({kind:'plan',at:new Date().toISOString(),plan})+'\n');
      const result=await require('./timeline.cjs').runTimeline(plan,async(method,args=[])=>{
        const r=await request(method,args);if(!r.ok)throw Error(r.error.code+' '+(r.error.message||''));return r.result;
      },{signal:controller.signal,onRecord:row=>fs.writeSync(fd,JSON.stringify(row)+'\n')});
      return {ok:true,tracePath,result};
    } catch(e) {e.detail={...e.detail,tracePath};throw e;}
    finally {fs.closeSync(fd);process.off('SIGINT',cancel);process.off('SIGTERM',cancel);}
  }
  if (command === 'request') {
    const source = process.argv[3] === '-' ? fs.readFileSync(0, 'utf8') : fs.readFileSync(process.argv[3], 'utf8');
    const {method, args = []} = JSON.parse(source.replace(/^\uFEFF/, ''));
    return request(method, args);
  }
  if (command === 'cast') {
    const spec=JSON.parse(fs.readFileSync(process.argv[3], 'utf8').replace(/^\uFEFF/, ''));
    const result=await require('./cast.cjs').cast(spec,async(method,args=[])=>{
      const r=await request(method,args);if(!r.ok)throw Error(r.error.code+' '+r.error.message);return r.result;
    });
    return {ok:true,result};
  }
  if (command === 'call') return request(process.argv[3], JSON.parse(process.argv[4] || '[]'));
  if (['stop', 'release', 'state', 'ui', 'battle'].includes(command)) return request(command);
  throw Error('UNKNOWN_COMMAND');
}
module.exports = {request};
if(require.main === module) main().then(result => {
  if (result) { console.log(JSON.stringify(result)); if (result.ok === false) process.exitCode = 1; }
}).catch(e => {
  console.log(JSON.stringify({ok: false, error: {code: String(e.message).split(' ')[0], message: e.message,detail:e.detail}}));
  // Cleanup has already run in createHost/connectNative; do not leave a failed daemon alive.
  process.exit(1);
});
