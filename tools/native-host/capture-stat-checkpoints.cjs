'use strict';
// Read original current stats from an isolated battle in the paused client.
const fs=require('node:fs'),path=require('node:path');
async function main(){
  const output=process.argv[2];if(!output)throw Error('Output directory required');
  fs.mkdirSync(output,{recursive:false});
  const session=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../../portable-kit/.local/ba-control/session.json'),'utf8'));
  async function io(action,options={}){
    const response=await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},body:JSON.stringify({method:'simulation',args:[action,options]}),signal:AbortSignal.timeout(20000)});
    const result=await response.json();if(!result.ok)throw Error(JSON.stringify(result.error));return result.result;
  }
  let state;
  try{
    state=await io('create',{resetRaidDamage:true});
    for(let frame=0;frame<=600;frame+=300){
      while(state.battle.CurrentFrame<frame){
        const before=state.battle.CurrentFrame;
        state=await io('step',{id:state.id,frames:frame-before,budgetMs:50});
        if(state.battle.CurrentFrame<=before)throw Error('Native battle stopped before checkpoint');
      }
      state.stats=(await io('stats',{id:state.id})).entities;
      fs.writeFileSync(path.join(output,frame+'.json'),JSON.stringify(state),{flag:'wx'});
    }
  }finally{if(state)await io('drop',{id:state.id});}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
