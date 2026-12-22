'use strict';
// Trace only our isolated native host; never attaches to the game process.
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const readline = require('node:readline');
const crypto = require('node:crypto');
const frida = require(process.env.BA_FRIDA_MODULE || 'frida');

async function main() {
  const [python, runtime, fixture, output, dataDirectory, battleOutput, plan] = process.argv.slice(2);
  if (!output) throw Error('Usage: trace-dependencies.cjs python runtime fixture output.jsonl');
  const log = fs.createWriteStream(output, {flags:'wx'});
  const write = row => log.write(JSON.stringify(row)+'\n');
  if(battleOutput) fs.mkdirSync(battleOutput,{recursive:false});
  const command=battleOutput?[path.join(__dirname,'run-battle.py'),'--worker','--trace','--game',runtime,'--fixture',fixture,'--data-dir',dataDirectory,'--output',battleOutput]:[path.join(__dirname,'probe-dependencies.py'),runtime,fixture,'--trace',...(dataDirectory?['--data-dir',dataDirectory]:[])];
  if (plan && battleOutput) command.push('--plan', plan);
  const child = spawn(python, command,
    {windowsHide:true, stdio:['pipe','pipe','pipe']});
  let workerPid;
  function stopChild(){if(workerPid&&workerPid!==child.pid){try{process.kill(workerPid);}catch{}}child.kill();}
  const timeout = setTimeout(stopChild, 30000);
  let session, script;
  const exit = new Promise(resolve=>child.on('exit',(code,signal)=>resolve({code,signal})));
  child.stderr.on('data',data=>write({stderr:data.toString()}));
  try {
    for await (const line of readline.createInterface({input:child.stdout})) {
      const row=JSON.parse(line);write(row);
      if(row.check !== 'trace_ready') continue;
      workerPid=row.pid;
      session=await (await frida.getLocalDevice()).attach(row.pid);
      script=await session.createScript(`
        const mod=Process.getModuleByName('GameAssembly.dll');
        Process.setExceptionHandler(details=>{send({event:'native_exception',type:details.type,address:details.address.sub(mod.base).toString(),backtrace:Thread.backtrace(details.context,Backtracer.ACCURATE).map(p=>({rva:p.sub(mod.base).toString(),module:Process.findModuleByAddress(p)?.name}))});return false;});
        Interceptor.attach(mod.getExportByName('il2cpp_resolve_icall'),{onEnter(args){send({event:'resolve_icall',name:args[0].readUtf8String()});}});
        const returnType=new NativeFunction(mod.getExportByName('il2cpp_method_get_return_type'),'pointer',['pointer']);
        const typeName=new NativeFunction(mod.getExportByName('il2cpp_type_get_name'),'pointer',['pointer']);
        const free=new NativeFunction(mod.getExportByName('il2cpp_free'),'void',['pointer']);
        const arrayLength=new NativeFunction(mod.getExportByName('il2cpp_array_length'),'uint64',['pointer']);
        Interceptor.attach(mod.base.add(0x3a105a0),{onEnter(args){
          const p=typeName(returnType(args[0]));this.service=p.readUtf8String();free(p);
        },onLeave(result){send({event:'data_get',service:this.service,present:!result.isNull()});}});
        const methods=${JSON.stringify([
          ['Battle.ctor',0x13f1f70],['Coroutine.Initialize',0x15ecbb0],
          ['PseudoRandom.ctor',0x11d4d20],['GroundData.Get',0x1b1e2e0],
          ['Battle.InitGrounds',0x13fc5c0],['GroundStage.Start',0x152cb10]
        ])};
        for(const [name,rva] of methods) Interceptor.attach(mod.base.add(rva),{
          onEnter(){send({event:'enter',name});},onLeave(){send({event:'leave',name});}
        });
        // Dynamic skill references are not necessarily listed on the character's
        // initial skill sheet (for example, a passive can grant another skill).
        for(const [name,rva,hasLevel] of [['GetData',0x1bd2880,true],['GetMaxSkillLevel',0x1bd2d30,false],
          ['HasSkillData',0x1bd2e50,true],['TryGetSkillData',0x1bd2f80,true]]){
          Interceptor.attach(mod.base.add(rva),{onEnter(args){
            // GetData returns a FlatBuffer value struct via the Windows x64
            // hidden return buffer; the other methods return scalar values.
            const index=name==='GetData'?2:1,p=args[index];
            send({event:'skill_lookup',method:name,group:p.isNull()?null:p.add(20).readUtf16String(p.add(16).readS32()),
              ...(hasLevel?{level:args[index+1].toInt32()}:{})});
          }});
        }
        // Read the group and level actually requested by the release host.
        Interceptor.attach(mod.base.add(0x1a355b0),{onEnter(args){
          const p=args[1];
          send({event:'effect_lookup',group:p.isNull()?null:p.add(20).readUtf16String(p.add(16).readS32()),
                level:args[2].toInt32()});
        }});
        Interceptor.attach(mod.base.add(0x24299c0),{onEnter(args){
          const string=p=>p.isNull()?null:p.add(20).readUtf16String(p.add(16).readS32());
          this.asset={path:string(args[0]),extension:string(args[1]),flag:args[2].toInt32()};
          send({event:'table_load',...this.asset});
        },onLeave(result){
          const length=result.isNull()?null:arrayLength(result).toNumber();
          const bounded=length!==null&&length<=64*1024*1024;
          send({event:'table_load_result',...this.asset,present:!result.isNull(),bytes:length===null?null:String(length),hashCaptured:bounded},bounded?result.add(32).readByteArray(length):null);
        }});
        Interceptor.attach(mod.base.add(0x9e09030),{onEnter(args){
          const p=args[0];if(!p.isNull())send({event:'file_exists',path:p.add(20).readUtf16String(p.add(16).readS32())});
        }});
        Interceptor.attach(mod.base.add(0x130b3e0),{onEnter(args){
          const p=args[1];send({event:'obstacle_init',name:p.isNull()?null:p.add(20).readUtf16String(p.add(16).readS32())});
        }});
        Interceptor.attach(mod.base.add(0x461ff0),{onEnter(){
          send({event:'null_reference',backtrace:Thread.backtrace(this.context,Backtracer.ACCURATE)
            .map(p=>({rva:p.sub(mod.base).toString(),module:Process.findModuleByAddress(p)?.name}))});
        }});
        Interceptor.attach(mod.base.add(0x462000),{onEnter(){
          send({event:'array_bounds',backtrace:Thread.backtrace(this.context,Backtracer.ACCURATE)
            .filter(p=>Process.findModuleByAddress(p)?.name==='GameAssembly.dll').map(p=>p.sub(mod.base).toString())});
        }});
        Interceptor.attach(mod.base.add(0x9dddbc0),{onEnter(){
          send({event:'key_not_found',backtrace:Thread.backtrace(this.context,Backtracer.ACCURATE)
            .filter(p=>Process.findModuleByAddress(p)?.name==='GameAssembly.dll').map(p=>p.sub(mod.base).toString())});
        }});
      `);
      script.message.connect((message,data)=>{
        if(message.payload?.event==='table_load_result'&&message.payload.hashCaptured){
          if(data&&data.byteLength===Number(message.payload.bytes))message.payload.sha256=crypto.createHash('sha256').update(Buffer.from(data)).digest('hex');
          else if(message.payload.bytes==='0')message.payload.sha256=crypto.createHash('sha256').update(Buffer.alloc(0)).digest('hex');
        }
        write({trace:message});
      });
      await script.load();
      child.stdin.write('continue\n');
    }
    write({exit:await exit});
  } finally {
    clearTimeout(timeout);
    if(session) await session.detach().catch(()=>{});
    stopChild();
    await new Promise(resolve=>log.end(resolve));
  }
  const report=battleOutput&&fs.existsSync(path.join(battleOutput,'report.json'))?JSON.parse(fs.readFileSync(path.join(battleOutput,'report.json'),'utf8')):null;
  console.log(JSON.stringify({log:path.resolve(output),battleExecuted:report?.battle_executed??null,completed:report?.completed??false,equivalenceVerified:false}));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
