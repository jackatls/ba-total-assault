'use strict';
// Read original runtime table getters, without entering any live battle.
const fs=require('node:fs'),path=require('node:path');
async function main(){
  const [output]=process.argv.slice(2);
  if(!output||fs.existsSync(output))throw Error('Usage: capture-raid-catalog.cjs new-output.json');
  const session=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../../portable-kit/.local/ba-control/session.json'),'utf8'));
  async function rows(options){
    const result=[];let count;
    for(let offset=0;;offset+=128){
      const response=await fetch(session.url+'/rpc',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session.token},
        body:JSON.stringify({method:'runtimedata',args:['rows',{...options,offset,limit:128}]}),signal:AbortSignal.timeout(20000)});
      const reply=await response.json();if(!reply.ok)throw Error(reply.error.message);
      const page=reply.result;
      if(count!==undefined&&count!==page.matched)throw Error('Native catalog changed during capture');
      count=page.matched;result.push(...page.rows);
      if(result.length===count)break;
      if(!page.rows.length||result.length>count)throw Error('Incomplete native catalog pagination');
    }
    if(!result.length)throw Error('Empty native catalog');
    return result.map(row=>({id:String(row.key),...row.values,...row.arrays}));
  }
  const stages=await rows({service:'MX.Data.RaidData',field:'stageDic',
    properties:['Id','RaidBossGroup','RaidBossGroupType','Difficulty','GroundId','BattleDuration','DefaultClearScore','HPPercentScore','MaximumScore','PerSecondMinusScore','MaximumAcquisitionScore','MinimumAcquisitionScore'],arrays:['BossCharacterId']});
  const ids=[...new Set(stages.map(stage=>String(stage.GroundId)))],grounds=[];
  for(let i=0;i<ids.length;i+=256)grounds.push(...await rows({service:'MX.Data.GroundData',field:'dic',keys:ids.slice(i,i+256),
    properties:['Id','GroundSceneName','FormationGroupId','StageTopography','LevelNPC','LevelMinion','LevelElite','LevelChampion','LevelBoss','ObstacleLevel'],
    arrays:['StageFileName','AllyPassiveSkillId','EnemyPassiveSkillId']}));
  if(grounds.length!==ids.length)throw Error('Missing raid ground rows');
  const result={format:'ba-native-raid-catalog-v1',createdAt:new Date().toISOString(),sourceGamePid:session.gamePid,
    scope:'RaidData.stageDic (total assault; does not include eliminate/world boss tables)',
    source:'original native runtime getters',stages,grounds,equivalenceVerified:false,dependencyClosureVerified:false};
  fs.writeFileSync(output,JSON.stringify(result,null,2),{flag:'wx'});
  console.log(JSON.stringify({output,stages:stages.length,grounds:grounds.length,bossTerrainGroups:new Set(stages.map(s=>s.RaidBossGroup)).size}));
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
