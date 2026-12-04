'use strict';
// Read original runtime table getters, without entering any live battle.
const fs=require('node:fs'),path=require('node:path');
async function main(){
  const [output,mode='raid']=process.argv.slice(2);
  if(!output||fs.existsSync(output)||!['raid','eliminate','multifloor'].includes(mode))throw Error('Usage: capture-raid-catalog.cjs new-output.json [raid|eliminate|multifloor]');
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
  const selection=mode==='multifloor'?{service:'MX.Data.MultiFloorRaidData',field:'cache',repository:'MX.Data.Excel.MultiFloorRaidStageExcelRepository',
    properties:['Id','BossGroupId','Difficulty','GroundId','BattleDuration','EchelonExtensionType','AssistSlot'],arrays:['BossCharacterId','StatChangeId']}:
    {service:'MX.Data.RaidData',field:mode==='raid'?'stageDic':'eliminateStageDic',
    properties:['Id','RaidBossGroup','RaidBossGroupType','Difficulty','GroundId','BattleDuration','DefaultClearScore','HPPercentScore','MaximumScore','PerSecondMinusScore','MaximumAcquisitionScore','MinimumAcquisitionScore'],arrays:['BossCharacterId']};
  const stages=await rows(selection);
  const ids=[...new Set(stages.map(stage=>String(stage.GroundId)))],grounds=[];
  for(let i=0;i<ids.length;i+=256)grounds.push(...await rows({service:'MX.Data.GroundData',field:'dic',keys:ids.slice(i,i+256),
    properties:['Id','GroundSceneName','FormationGroupId','StageTopography','LevelNPC','LevelMinion','LevelElite','LevelChampion','LevelBoss','ObstacleLevel'],
    arrays:['StageFileName','AllyPassiveSkillId','EnemyPassiveSkillId']}));
  const found=new Set(grounds.map(row=>String(row.Id))),missingGroundIds=ids.filter(id=>!found.has(id));
  const result={format:'ba-native-raid-catalog-v1',createdAt:new Date().toISOString(),sourceGamePid:session.gamePid,
    mode,contentType:{raid:10,eliminate:18,multifloor:21}[mode],scope:selection,
    source:'original native runtime getters',stages,grounds,complete:missingGroundIds.length===0,missingGroundIds,equivalenceVerified:false,dependencyClosureVerified:false};
  fs.writeFileSync(output,JSON.stringify(result,null,2),{flag:'wx'});
  console.log(JSON.stringify({output,mode,stages:stages.length,grounds:grounds.length,complete:result.complete,missingGroundIds,bossTerrainGroups:new Set(stages.map(s=>s.RaidBossGroup??s.BossGroupId)).size}));
  if(missingGroundIds.length)process.exitCode=1;
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
