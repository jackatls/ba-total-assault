'use strict';
// Capture only explicitly selected original assets through TableService.LoadBytes.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
async function main(){
  const [selectionFile,directory,...flags]=process.argv.slice(2);
  if(flags.some(flag=>!['--resume','--continue-on-error'].includes(flag)))throw Error('Unknown capture flag');
  const resume=flags.includes('--resume'),keepGoing=flags.includes('--continue-on-error');
  if(!directory)throw Error('Usage: capture-assets.cjs selections.json new-output-directory');
  const selections=JSON.parse(fs.readFileSync(selectionFile,'utf8').replace(/^\uFEFF/,''));
  if(!Array.isArray(selections)||!selections.length)throw Error('Asset selections required');
  for(const item of selections)if(!/^RawData\/(Ground|RootMotion|Table\/Battle)\/[A-Za-z0-9_/-]+$/.test(item.path)||item.path.includes('..')||!/^\.(bytes|json|bin)$/.test(item.extension))throw Error('Invalid native asset selection');
  const session=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../../portable-kit/.local/ba-control/session.json'),'utf8'));
  if(!resume||!fs.existsSync(directory))fs.mkdirSync(directory,{recursive:false});
  const journal=path.join(directory,'capture-manifest.jsonl'),previous=new Map();
  if(resume&&fs.existsSync(journal))for(const line of fs.readFileSync(journal,'utf8').trim().split('\n').filter(Boolean)){
    const entry=JSON.parse(line);previous.set(entry.path,entry);
  }
  const files=[],failures=[],seen=new Set();
  for(const selection of selections){
    const relative=selection.path+selection.extension;
    if(seen.has(relative.toLowerCase()))throw Error('Duplicate asset selection: '+relative);
    seen.add(relative.toLowerCase());
    const output=path.join(directory,'assets',relative),saved=previous.get(relative);
    if(saved){
      const data=fs.readFileSync(output);
      if(data.length!==saved.bytes||crypto.createHash('sha256').update(data).digest('hex')!==saved.sha256)throw Error('Resume checksum mismatch: '+relative);
      files.push(saved);continue;
    }
    if(fs.existsSync(output))throw Error('Unrecorded existing asset: '+relative);
    try{
    const response=await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},
      body:JSON.stringify({method:'runtimedata',args:['exportAsset',selection]}),signal:AbortSignal.timeout(20000)});
    const result=await response.json();if(!result.ok)throw Error(result.error.message);
    const asset=result.result;
    if(asset.path!==selection.path||asset.extension!==selection.extension||!Number.isSafeInteger(asset.length)||asset.length<0||asset.hex.length!==asset.length*2||!/^[0-9a-f]*$/i.test(asset.hex))throw Error('Invalid original asset result');
    // Native repository readers include RawData in the addressable path.
    const data=Buffer.from(asset.hex,'hex');
    fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,data,{flag:'wx'});
    const entry={path:relative,source:selection,bytes:data.length,sha256:crypto.createHash('sha256').update(data).digest('hex')};
    fs.appendFileSync(journal,JSON.stringify(entry)+'\n');files.push(entry);
    console.log(JSON.stringify({captured:relative,bytes:data.length}));
    }catch(error){
      failures.push({path:relative,error:error.message});
      console.error(JSON.stringify(failures.at(-1)));
      if(!keepGoing)break;
    }
  }
  fs.writeFileSync(path.join(directory,'manifest.json'),JSON.stringify({format:'ba-captured-native-assets-v1',sourceGamePid:session.gamePid,
    selectionSha256:crypto.createHash('sha256').update(fs.readFileSync(selectionFile)).digest('hex'),
    complete:!failures.length&&files.length===selections.length,requested:selections.length,files,failures,equivalenceVerified:false},null,2));
  if(failures.length)throw Error('Native asset capture incomplete: '+failures.length+' failed; see manifest.json');
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
