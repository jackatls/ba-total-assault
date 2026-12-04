'use strict';
// Capture selected original table rows, with checksums and local provenance.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
async function main(){
  const [configFile,directory]=process.argv.slice(2);
  if(!directory)throw Error('Usage: capture-dependencies.cjs selections.json output-directory');
  const config=JSON.parse(fs.readFileSync(configFile,'utf8').replace(/^\uFEFF/,''));
  const session=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../../portable-kit/.local/ba-control/session.json'),'utf8'));
  fs.mkdirSync(directory,{recursive:true});
  const manifest={createdAt:new Date().toISOString(),sourceGamePid:session.gamePid,clientVersion:'1.96.480345',minimalityVerified:false,files:[]};
  for(const selection of config){
    if(!/^[a-z0-9_-]+\.json$/.test(selection.name)||!['exportRow','exportField','exportValue','exportScalars','exportRepositoryField','exportRepositoryLRU','exportExcelCache','exportSkillLogic'].includes(selection.action))throw Error('Invalid selection');
    const output=path.join(directory,selection.name);
    if(fs.existsSync(output))throw Error('Output exists: '+selection.name);
    const response=await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},
      body:JSON.stringify({method:'runtimedata',args:[selection.action,selection.options]}),signal:AbortSignal.timeout(15000)});
    const result=await response.json();if(!result.ok)throw Error(selection.name+': '+result.error.message);
    const data=JSON.stringify(result.result);
    fs.writeFileSync(output,data,{flag:'wx'});
    manifest.files.push({...selection,bytes:Buffer.byteLength(data),sha256:crypto.createHash('sha256').update(data).digest('hex')});
    fs.appendFileSync(path.join(directory,'capture-manifest.jsonl'),JSON.stringify({createdAt:manifest.createdAt,sourceGamePid:manifest.sourceGamePid,...manifest.files.at(-1)})+'\n');
    console.log(JSON.stringify({captured:selection.name,bytes:Buffer.byteLength(data)}));
  }
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
