'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {advance,fork,differences,diagnose,run}=require('./simulation.cjs');
function state(frame=0){return {id:'a',battle:{CurrentFrame:frame},logicState:{value:2},inputs:[],skillUses:[],
  cards:{manager:{CostPerFrame:.02,IsRegenBan:false},costFields:{O564e3e72161a96b7bbc42e1d3f8d920ec89f8651b990a195c955ab9ea625ee62:1},
    hand:[{card:{CharacterId:'1',SkillCardUniqueId:7,owner:{Alive:true},State:{value:7},BaseCostLength:1,costOptions:[{base:3}]}}],deck:[]},entities:[]};}
test('advance follows logical frames and refuses time reversal or stalled engine',async()=>{
  let s=state(),calls=0;
  const io=async(a,o)=>{if(a==='step'){calls++;s.battle.CurrentFrame+=Math.min(10,o.frames);}return structuredClone(s);};
  assert.equal((await advance(io,'a',25)).battle.CurrentFrame,25);assert.equal(calls,3);
  await assert.rejects(advance(io,'a',20),/USE_FORK_TO_REWIND/);
  await assert.rejects(advance(async()=>state(),'a',1),/NO_SIMULATION_PROGRESS/);
});
test('advance distinguishes battle ending early and cancellation from reaching target',async()=>{
  await assert.rejects(advance(async()=>({...state(),logicState:{value:3}}),'a',1),/SIMULATION_ENDED_BEFORE_FRAME/);
  await assert.rejects(advance(async()=>state(),'a',1,{signal:{aborted:true}}),/CANCELLED/);
  await assert.rejects(advance(async()=>state(),'a',-1),/INVALID_LOGIC_FRAME/);
});
function replayFixture(diverge=false){
  const parent=state(600),child=state(),calls=[];child.id='b';
  parent.inputs=[{atFrame:300,characterId:'1',resolvedWorld:{x:1,y:2,z:3},resolvedEntityId:7},{atFrame:500,characterId:'2',resolvedWorld:{x:9,y:0,z:0},resolvedEntityId:null}];
  parent.skillUses=[{frame:'301',characterId:'1',cost:3}];
  return {parent,child,calls,io:async(a,o)=>{calls.push({a,o});if(a==='state')return structuredClone(o.id==='a'?parent:child);
    if(a==='create')return structuredClone(child);if(a==='drop')return {};
    if(a==='step'){child.battle.CurrentFrame+=o.frames;if(child.battle.CurrentFrame>300&&child.inputs.length&&!diverge)child.skillUses=structuredClone(parent.skillUses);return structuredClone(child);}
    if(a==='input'){child.inputs.push(o);return {submitted:true};}throw Error('UNEXPECTED');}};
}
test('fork replays only prefix inputs at their exact frames and original resolved targets',async()=>{
  const f=replayFixture(),r=await fork(f.io,'a',400);
  assert.equal(r.id,'b');assert.equal(r.replay.skillAcceptanceMatches,true);assert.equal(r.replay.fullStateEqualityVerified,false);
  assert.equal(f.child.inputs.length,1);assert.deepEqual(f.child.inputs[0].target,{entityId:7,world:{x:1,y:2,z:3}});
  assert.equal(f.parent.battle.CurrentFrame,600);assert.ok(!f.calls.some(c=>c.a==='drop'));
});
test('fork preserves raw input fields instead of recomputing a target',async()=>{
  const f=replayFixture();
  const nativeInput={InputPosition:{x:0,y:0,z:0},GuidePosition:{x:1.5,y:0,z:3},GuideDirection:{x:.125,y:0,z:0},
    AutoTargeting:false,IsAutoUse:false,IsIgnoreCoolTime:false,IsEmpty:false,SelectTargets:null};
  f.parent.inputs[0].nativeInput=nativeInput;
  await fork(f.io,'a',400);
  assert.deepEqual(f.child.inputs[0].nativeInput,nativeInput);
  assert.equal(Object.hasOwn(f.child.inputs[0],'target'),false);
});
test('replay divergence destroys only the failed child, preserving parent',async()=>{
  const f=replayFixture(true);await assert.rejects(fork(f.io,'a',400),/REPLAY_SKILL_DIVERGENCE/);
  assert.deepEqual(f.calls.at(-1),{a:'drop',o:{id:'b'}});
});
test('changed initial settings are explicit and may legitimately alter acceptance',async()=>{
  const f=replayFixture(true),patches=[{path:['RandomSeed'],expected:551,value:552}];
  const r=await fork(f.io,'a',400,patches);assert.equal(r.replay.skillAcceptanceMatches,false);
  assert.deepEqual(f.calls.find(c=>c.a==='create').o.patches,patches);
});
test('same-frame fork is before input at that frame, future fork fails',async()=>{
  const f=replayFixture();f.parent.skillUses=[];
  const r=await fork(f.io,'a',300);assert.equal(r.replay.replayedInputs,0);
  await assert.rejects(fork(f.io,'a',601),/FORK_FRAME_NOT_OBSERVED/);
});
test('observed diff ignores process card counters but preserves semantic state differences',()=>{
  const a=state(),b=structuredClone(a);b.id='b';b.cards.hand[0].card.SkillCardUniqueId=999;
  assert.equal(differences(a,b).sameObservedState,true);
  b.cards.hand[0].card.CharacterId='2';b.battle.CurrentFrame=4;
  const d=differences(a,b,1);assert.equal(d.count,2);assert.equal(d.truncated,true);assert.equal(d.completeWorldEqualityVerified,false);
});
test('diagnostics show cost, card-state and owner blockers without declaring full legality',()=>{
  const s=state(),r=diagnose(s,'1');assert.deepEqual(r.blockers,['INSUFFICIENT_COST']);assert.equal(r.canCastVerified,false);
  s.cards.hand[0].card.owner.Alive=false;s.cards.hand[0].card.State.value=9;
  assert.deepEqual(diagnose(s,'1').blockers,['OWNER_DEAD','CARD_STATE_NOT_READY','INSUFFICIENT_COST']);
  assert.deepEqual(diagnose(s,'7').blockers,['CARD_NOT_IN_HAND']);
});
function runFixture(accept=true){
  const s=state();s.battle.StageId='4';s.battle.CurrentGameTimeFrame=0;s.computeMs=0;
  s.cards.costFields.O564e3e72161a96b7bbc42e1d3f8d920ec89f8651b990a195c955ab9ea625ee62=4;
  s.summary={EndType:{label:'None'},Winner:{value:0}};let submitted=false;
  return {s,io:async(a,o)=>{
    if(a==='input'){submitted=true;return {submitted:true,accepted:false};}
    if(a==='step'){
      const old=s.battle.CurrentFrame;s.battle.CurrentFrame=Math.min(60,old+o.frames);s.advancedUpdates=s.battle.CurrentFrame-old;
      s.battle.CurrentGameTimeFrame=s.battle.CurrentFrame;
      if(submitted&&accept&&!s.skillUses.length)s.skillUses.push({frame:String(old+1),characterId:'1',cost:3});
      if(s.battle.CurrentFrame===60){s.logicState.value=3;s.summary={EndType:{label:'Clear'},Winner:{value:1}};}
    }return structuredClone(s);
  }};
}
const simPlan=()=>({schemaVersion:1,stageId:4,steps:[{atFrame:10,latestFrame:20,card:{characterId:'1'},target:{boss:true}}]});
test('simulation run requires game-recorded skill spending and clear summary',async()=>{
  const f=runFixture(),r=await run(f.io,'a',simPlan());
  assert.equal(r.won,true);assert.equal(r.acceptedSteps,1);assert.equal(r.casts[0].actual.frame,'11');
  assert.equal(r.uiEquivalentVerified,false);assert.equal(r.settlementVerified,false);
});
test('raw replay refuses to delay a recorded input until cost becomes available',async()=>{
  const f=runFixture(),plan=simPlan();delete plan.steps[0].target;
  plan.steps[0].nativeInput={InputPosition:{x:0,y:0,z:0},GuidePosition:{x:0,y:0,z:0},GuideDirection:{x:0,y:0,z:0},
    AutoTargeting:false,IsAutoUse:false,IsIgnoreCoolTime:false,IsEmpty:false,SelectTargets:null};
  f.s.cards.costFields.O564e3e72161a96b7bbc42e1d3f8d920ec89f8651b990a195c955ab9ea625ee62=0;
  let inputs=0;await assert.rejects(run(async(a,o)=>{if(a==='input')inputs++;return f.io(a,o);},'a',plan),/NATIVE_INPUT_NOT_READY_AT_RECORDED_FRAME/);
  assert.equal(inputs,0);assert.equal(f.s.battle.CurrentFrame,10);
});
test('isolated no-EX baseline runs to the original end without submitting input',async()=>{
  const f=runFixture(),r=await run(f.io,'a',{...simPlan(),steps:[]});
  assert.equal(r.won,true);assert.equal(r.acceptedSteps,0);
  assert.deepEqual(r.final.skillUses,[]);assert.equal(r.final.battle.CurrentFrame,60);
});
test('input submission alone cannot count as an accepted simulated skill',async()=>{
  const f=runFixture(false);await assert.rejects(run(f.io,'a',simPlan()),/SKILL_ACCEPTANCE_TIMEOUT/);
});
test('simulation refuses to silently start a full plan midway through a battle',async()=>{
  const f=runFixture();f.s.battle.CurrentFrame=8;
  await assert.rejects(run(f.io,'a',simPlan()),/SIMULATION_START_AT_ZERO_REQUIRED/);
});
test('explicit continuation runs a future tail but refuses already-past steps',async()=>{
  const f=runFixture();f.s.battle.CurrentFrame=8;
  const r=await run(f.io,'a',simPlan(),{resume:true});
  assert.equal(r.startFrame,8);assert.equal(r.acceptedSteps,1);
  const g=runFixture();g.s.battle.CurrentFrame=11;
  await assert.rejects(run(g.io,'a',simPlan(),{resume:true}),/CONTINUE_PLAN_HAS_PAST_STEPS/);
});
test('snapshot differences include buffs and world objects when captured',()=>{
  const a=state(),b=structuredClone(a);a.objects={shield:200};b.objects={shield:0};
  a.buffs={duration:60};b.buffs={duration:59};
  const d=differences(a,b);assert.equal(d.count,2);assert.equal(d.sameObservedState,false);
});
