'use strict';
// Native C callbacks measure inclusive durations; only our own worker is attached.
// Frida CModule/Interceptor API: https://frida.re/docs/javascript-api/
const fs=require('node:fs'),path=require('node:path'),readline=require('node:readline');
const {spawn}=require('node:child_process');
const {createHash}=require('node:crypto');
const frida=require(process.env.BA_FRIDA_MODULE||'frida');
async function main(){
  const [python,runtime,fixture,dataDirectory,axis,profilePlan,output]=process.argv.slice(2);
  if(!output)throw Error('Usage: profile-native.cjs python runtime fixture data-dir axis.json profile-plan.json output');
  const methods=JSON.parse(fs.readFileSync(profilePlan,'utf8').replace(/^\uFEFF/,''));
  if(!Array.isArray(methods)||methods.length>64||methods.some(m=>!/^0x[0-9a-f]+$/i.test(m.rva)||typeof m.name!=='string'||m.resolveIndirect))throw Error('Profile plan must contain resolved native function entry points');
  fs.mkdirSync(output,{recursive:false});
  fs.copyFileSync(profilePlan,path.join(output,'profile-plan.json'));
  const walk=directory=>fs.readdirSync(directory,{withFileTypes:true}).flatMap(entry=>{
    const file=path.join(directory,entry.name);return entry.isDirectory()?walk(file):entry.isFile()?[file]:[];
  });
  const files=[fixture,axis,profilePlan,...walk(runtime),...fs.readdirSync(dataDirectory).filter(name=>name.endsWith('.json')).map(name=>path.join(dataDirectory,name)),...fs.readdirSync(__dirname).filter(name=>/\.(py|c|cjs)$/.test(name)).map(name=>path.join(__dirname,name))];
  const manifest=[...new Set(files.map(file=>path.resolve(file)))].map(file=>({path:file,bytes:fs.statSync(file).size,sha256:createHash('sha256').update(fs.readFileSync(file)).digest('hex')}));
  fs.writeFileSync(path.join(output,'manifest.json'),JSON.stringify(manifest,null,2),{flag:'wx'});
  const log=fs.createWriteStream(path.join(output,'profile-process.jsonl'),{flags:'wx'});
  const write=row=>log.write(JSON.stringify(row)+'\n');
  const child=spawn(python,[path.join(__dirname,'run-battle.py'),'--worker','--profile-wait','--game',runtime,'--fixture',fixture,'--data-dir',dataDirectory,'--plan',axis,'--engine','native-direct','--output',output],{windowsHide:true,stdio:['pipe','pipe','pipe']});
  let workerPid,session,script;
  const stop=()=>{if(workerPid&&workerPid!==child.pid){try{process.kill(workerPid);}catch{}}child.kill();};
  const timeout=setTimeout(stop,60000);
  const exited=new Promise(resolve=>{
    child.on('error',error=>resolve({code:null,signal:null,error:error.message}));
    child.on('exit',(code,signal)=>resolve({code,signal}));
  });
  child.stderr.on('data',data=>write({stderr:data.toString()}));
  try{
    for await(const line of readline.createInterface({input:child.stdout})){
      const row=JSON.parse(line);write(row);
      if(row.check==='profile_ready'){
        workerPid=row.pid;
        session=await(await frida.getLocalDevice()).attach(workerPid);
        script=await session.createScript(`
          const methods=${JSON.stringify(methods)},mod=Process.getModuleByName('GameAssembly.dll');
          const storage=Memory.alloc(methods.length*24),kernel=Process.getModuleByName('kernel32.dll');
          const frequency=Memory.alloc(8);
          new NativeFunction(kernel.getExportByName('QueryPerformanceFrequency'),'bool',['pointer'])(frequency);
          const hz=Number(frequency.readS64().toString());
          const cm=new CModule(\`
            #include <gum/guminterceptor.h>
            typedef struct { guint64 count; guint64 ticks; guint64 maximum; } Counts;
            typedef struct { gint64 start; } Invocation;
            extern int query_counter(gint64 *result);
            void on_enter(GumInvocationContext *ic) {
              Invocation *inv=gum_invocation_context_get_listener_invocation_data(ic,sizeof(Invocation));
              query_counter(&inv->start);
            }
            void on_leave(GumInvocationContext *ic) {
              gint64 end; query_counter(&end);
              Invocation *inv=gum_invocation_context_get_listener_invocation_data(ic,sizeof(Invocation));
              Counts *counts=gum_invocation_context_get_listener_function_data(ic);
              guint64 elapsed=end-inv->start;
              counts->count++; counts->ticks+=elapsed;
              if(elapsed>counts->maximum) counts->maximum=elapsed;
            }
          \`,{query_counter:kernel.getExportByName('QueryPerformanceCounter')});
          const listeners=methods.map((method,index)=>Interceptor.attach(mod.base.add(method.rva),{onEnter:cm.on_enter,onLeave:cm.on_leave},storage.add(index*24)));
          rpc.exports.snapshot=()=>({diagnostic:true,scope:'inclusive instrumented native call durations; nested costs overlap; not benchmark timings',frequency:hz,
            methods:methods.map((method,index)=>{const p=storage.add(index*24),count=Number(p.readU64().toString()),ticks=Number(p.add(8).readU64().toString()),maximum=Number(p.add(16).readU64().toString());return {...method,calls:count,inclusiveMs:ticks/hz*1000,maximumMs:maximum/hz*1000};})});
        `);
        let agentError;
        script.message.connect(message=>{if(message.type==='error')agentError=message.description;write({agent:message});});
        await script.load();if(agentError)throw Error(agentError);child.stdin.write('continue\n');
      }else if(row.check==='profile_finished'){
        const report=await script.exports.snapshot();
        fs.writeFileSync(path.join(output,'profile.json'),JSON.stringify(report,null,2),{flag:'wx'});
        await session.detach();session=null;child.stdin.write('finish\n');
      }
    }
    const status=await exited;write({exit:status});
    fs.writeFileSync(path.join(output,'process.json'),JSON.stringify({exit_hex:status.code===null?null:'0x'+(status.code>>>0).toString(16),timeout:status.signal!==null}),{flag:'wx'});
    if(status.code!==0)throw Error('Native profile worker failed');
    console.log(JSON.stringify({output,diagnostic:true}));
  }finally{clearTimeout(timeout);if(session)await session.detach().catch(()=>{});stop();await new Promise(resolve=>log.end(resolve));}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
