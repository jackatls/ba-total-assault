'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {runTimeline, targetFor}=require('./timeline.cjs');
test('live timeline still rejects an empty plan before touching the client',async()=>{
  await assert.rejects(runTimeline({schemaVersion:1,steps:[]},()=>{throw Error('unexpected client access');}),/INVALID_PLAN/);
});
function snapshot(frame=0) {
  return {active:true,battleId:'battle-A',initial:{RandomSeed:1},scene:{PauseUpdate:false,BattleState:{label:'InBattle'}},
    battle:{StageId:'25',CurrentFrame:frame,RemainGameTimeFrame:7200-frame,IsPlayerWin:false},
    cards:{manager:{IsAutoUse:false},hand:[{index:0,card:{CharacterId:'10014',SkillCardUniqueId:5,OwnerEntityId:1,owner:{Alive:true}}}],
      ui:[{id:10,cardId:5,Enable:true}]},entities:[{EntityId:1,Name:'Izuna',Alive:true,GroupTag:{label:'Group01'}}]};
}
function fixture(patch=()=>{}) {
  let time=0,frame=0,casts=0,releases=0;
  const rows=[];
  const io=async method=>{
    if(method==='release'){releases++;return {};}
    if(method!=='battle')throw Error('UNEXPECTED_INPUT '+method);
    const b=snapshot(frame);if(casts&&frame>=60){b.scene.BattleState.label='ShowResult';b.battle.IsPlayerWin=true;b.summary={EndType:{label:'Clear'},Winner:{label:'Group01'}};}patch(b);return b;
  };
  return {io,rows,get casts(){return casts},get releases(){return releases},options:{now:()=>time,sleep:async ms=>{time+=ms;frame+=2;},
    cast:async()=>{casts++;return {accepted:true,acceptedLogicFrame:frame+1};},onRecord:r=>rows.push(r)}};
}
const plan=()=>({schemaVersion:1,stageId:25,timeoutMs:10000,steps:[{atFrame:10,latestFrame:30,card:{characterId:10014},target:{self:true}}]});
test('executes a ready card and waits for a real result, without claiming settlement',async()=>{
  const f=fixture(),r=await runTimeline(plan(),f.io,f.options);
  assert.equal(r.complete,true);assert.equal(r.won,true);assert.equal(r.settlementVerified,false);assert.equal(f.casts,1);assert.equal(f.releases,1);
  assert.equal(f.rows.find(r=>r.kind==='cast').driftFrames,1);
});
test('a grey card waits within its window and is never forced',async()=>{
  const f=fixture(b=>{b.cards.ui[0].dimmed=b.battle.CurrentFrame<20;});
  await runTimeline(plan(),f.io,f.options);
  assert.equal(f.rows.find(r=>r.kind==='cast').result.acceptedLogicFrame,21);
});
test('raid timeout with IsPlayerWin=true is not a clear; living boss also rejects clear',async()=>{
  const f=fixture(b=>{if(b.summary)b.summary.EndType.label='TimeOver';});
  await assert.rejects(runTimeline(plan(),f.io,f.options),/BATTLE_NOT_WON/);
  const g=fixture(b=>{b.entities.push({type:'MX.Logic.BattleEntities.RaidBossCharacter',Alive:true,HitPoint:'8690372'});});
  await assert.rejects(runTimeline(plan(),g.io,g.options),/BATTLE_NOT_WON/);
});
test('a card that never becomes available fails explicitly and releases input',async()=>{
  const f=fixture(b=>{b.cards.ui[0].dimmed=true;});
  await assert.rejects(runTimeline(plan(),f.io,f.options),e=>e.message==='STEP_WINDOW_MISSED'&&e.detail.lastReason==='CARD_UNAVAILABLE');
  assert.equal(f.casts,0);assert.equal(f.releases,1);
});
test('actual acceptance outside the window is failure, even if a click was sent on time',async()=>{
  const f=fixture();f.options.cast=async()=>({accepted:true,acceptedLogicFrame:31});
  await assert.rejects(runTimeline(plan(),f.io,f.options),/CAST_ACCEPTED_LATE/);
});
test('switching battles with the same seed and stage is detected',async()=>{
  const f=fixture(b=>{if(b.battle.CurrentFrame>=8)b.battleId='battle-B';});
  await assert.rejects(runTimeline(plan(),f.io,f.options),/BATTLE_CHANGED/);assert.equal(f.casts,0);
});
test('unexpected pause and cancellation both release input',async()=>{
  const f=fixture(b=>{if(b.battle.CurrentFrame>=8)b.scene.PauseUpdate=true;});
  await assert.rejects(runTimeline(plan(),f.io,f.options),/UNEXPECTED_PAUSE/);assert.equal(f.releases,1);
  const g=fixture();const c=new AbortController();c.abort();g.options.signal=c.signal;
  await assert.rejects(runTimeline(plan(),g.io,g.options),/CANCELLED/);assert.equal(g.releases,1);
});
test('refuses to label an already-running battle as a complete run',async()=>{
  const f=fixture(b=>{b.battle.CurrentFrame=965;});
  await assert.rejects(runTimeline(plan(),f.io,f.options),/START_FRAME_MISSED/);assert.equal(f.casts,0);
});
test('rejects invalid plans before input and refuses ambiguous target selection',async()=>{
  let calls=0;await assert.rejects(runTimeline({...plan(),steps:[{atFrame:30,latestFrame:20}]},async()=>calls++),/INVALID_STEP/);assert.equal(calls,0);
  const b=snapshot();b.entities.push({EntityId:2,Alive:true,GroupTag:{label:'Group02'}},{EntityId:3,Alive:true,GroupTag:{label:'Group02'}});
  assert.throws(()=>targetFor({enemy:true},b,{}),/AMBIGUOUS_TARGET/);
});
test('boss targeting excludes summoned enemies and preserves ambiguity between two bosses',()=>{
 const b=snapshot();b.entities=[{EntityId:7,Alive:true,type:'MX.Logic.BattleEntities.RaidBossCharacter',GroupTag:{label:'Group02'}},
 {EntityId:8,Alive:true,type:'MX.Logic.BattleEntities.SummonedCharacter',GroupTag:{label:'Group02'}}];
 assert.deepEqual(targetFor({boss:true},b,{}),{entityId:7});
 b.entities.push({...b.entities[0],EntityId:9});assert.throws(()=>targetFor({boss:true},b,{}),/AMBIGUOUS_TARGET/);
});
