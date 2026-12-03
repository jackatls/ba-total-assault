'use strict';
// Capture only explicitly selected original assets through TableService.LoadBytes.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
async function main(){
  const [selectionFile,directory]=process.argv.slice(2);
  if(!directory)throw Error('Usage: capture-assets.cjs selections.json new-output-directory');
  const selections=JSON.parse(fs.readFileSync(selectionFile,'utf8').replace(/^\uFEFF/,''));
  if(!Array.isArray(selections)||!selections.length)throw Error('Asset selections required');
  for(const item of selections)if(!/^RawData\/(Ground|RootMotion|Table\/Battle)\/[A-Za-z0-9_/-]+$/.test(item.path)||item.path.includes('..')||!/^\.(bytes|json|bin)$/.test(item.extension))throw Error('Invalid native asset selection');
  const session=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../../portable-kit/.local/ba-control/session.json'),'utf8'));
  fs.mkdirSync(directory,{recursive:false});
  const files=[];
  for(const selection of selections){
    const response=await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},
      body:JSON.stringify({method:'runtimedata',args:['exportAsset',selection]}),signal:AbortSignal.timeout(20000)});
    const result=await response.json();if(!result.ok)throw Error(result.error.message);
    const asset=result.result;
    if(asset.path!==selection.path||asset.extension!==selection.extension||!Number.isSafeInteger(asset.length)||asset.length<0||asset.hex.length!==asset.length*2||!/^[0-9a-f]*$/i.test(asset.hex))throw Error('Invalid original asset result');
    // Native repository readers include RawData in the addressable path.
    const data=Buffer.from(asset.hex,'hex'),relative=selection.path+selection.extension;
    const output=path.join(directory,'assets',relative);fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,data,{flag:'wx'});
    files.push({path:relative,source:selection,bytes:data.length,sha256:crypto.createHash('sha256').update(data).digest('hex')});
    console.log(JSON.stringify({captured:relative,bytes:data.length}));
  }
  fs.writeFileSync(path.join(directory,'manifest.json'),JSON.stringify({format:'ba-captured-native-assets-v1',sourceGamePid:session.gamePid,files},null,2),{flag:'wx'});
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
