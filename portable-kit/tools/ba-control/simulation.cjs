'use strict';
const {isDeepStrictEqual}=require('node:util');
function fail(code,detail){const e=Error(code);e.detail=detail;return e;}
function frame(value){if(!Number.isSafeInteger(value)||value<0||value>20000)throw fail('INVALID_LOGIC_FRAME');return value;}
async function advance(io,id,target,options={}) {
  frame(target);const now=options.now??Date.now,deadline=now()+(options.timeoutMs??30000);
  let s=await io('state',{id});
  if(s.battle.CurrentFrame>target)throw fail('USE_FORK_TO_REWIND');
  while(s.battle.CurrentFrame<target) {
    if(options.signal?.aborted)throw fail('CANCELLED');
    if(now()>=deadline)throw fail('SIMULATION_TIMEOUT');
    if(s.logicState.value===3)throw fail('SIMULATION_ENDED_BEFORE_FRAME',{actual:s.battle.CurrentFrame,target});
    const previous=s.battle.CurrentFrame;
    s=await io('step',{id,frames:target-previous,budgetMs:20});
    if(s.battle.CurrentFrame<=previous)throw fail('NO_SIMULATION_PROGRESS');
    if(s.battle.CurrentFrame>target)throw fail('SIMULATION_FRAME_OVERSHOOT');
  }
  return s;
}
async function fork(io,id,target,patches=[],options={}) {
  frame(target);
  const parent=await io('state',{id});
  if(target>parent.battle.CurrentFrame)throw fail('FORK_FRAME_NOT_OBSERVED');
  const inputs=parent.inputs.filter(x=>x.atFrame<target);
  let child;
  try {
    child=await io('create',{from:id,patches});
    for(const input of inputs) {
      await advance(io,child.id,input.atFrame,options);
      const resolved={world:input.resolvedWorld};
      if(input.resolvedEntityId!==null)resolved.entityId=input.resolvedEntityId;
      await io('input',{id:child.id,atFrame:input.atFrame,characterId:input.characterId,
        ...(input.nativeInput?{nativeInput:input.nativeInput}:{target:resolved})});
    }
    const result=await advance(io,child.id,target,options);
    const expected=parent.skillUses.filter(x=>Number(x.frame)<=target);
    const acceptanceMatches=isDeepStrictEqual(expected,result.skillUses);
    if(!patches.length&&!acceptanceMatches)throw fail('REPLAY_SKILL_DIVERGENCE',{expected,actual:result.skillUses});
    return {...result,replay:{from:id,targetFrame:target,mode:'original-resolved-inputs',replayedInputs:inputs.length,
      skillAcceptanceMatches:acceptanceMatches,fullStateEqualityVerified:false}};
  } catch(e) {
    if(child)try{await io('drop',{id:child.id});}catch(cleanup){e.cleanupError=cleanup.message;}
    throw e;
  }
}
function comparable(s) {
  const cards=structuredClone(s.cards);
  for(const c of [...(cards?.deck??[]),...(cards?.hand??[]).map(h=>h.card)])if(c)delete c.SkillCardUniqueId;
  return {initial:s.initial,raid:s.raid,battle:s.battle,logicState:s.logicState,entities:s.entities,cards,skillUses:s.skillUses,summary:s.summary,
    buffs:s.buffs,objects:s.objects,effects:s.effects};
}
function differences(left,right,limit=200) {
  const changes=[];let count=0;
  function visit(a,b,path) {
    if(isDeepStrictEqual(a,b))return;
    if(a!==null&&b!==null&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)) {
      for(const key of new Set([...Object.keys(a),...Object.keys(b)]))visit(a[key],b[key],[...path,key]);
    } else {count++;if(changes.length<limit)changes.push({path,before:a??null,after:b??null,beforeMissing:a===undefined,afterMissing:b===undefined});}
  }
  visit(comparable(left),comparable(right),[]);
  return {sameObservedState:count===0,completeWorldEqualityVerified:false,
    leftFrame:left.battle?.CurrentFrame,rightFrame:right.battle?.CurrentFrame,count,truncated:count>limit,changes};
}
function diagnose(s,characterId) {
  const hand=s.cards.hand.filter(h=>h.card?.CharacterId===String(characterId)),blockers=[],unknown=['UI grey/animation locks are not represented in isolated logic'];
  if(s.logicState.value!==2)blockers.push('BATTLE_NOT_RUNNING');
  if(hand.length!==1)blockers.push(hand.length?'AMBIGUOUS_CARD':'CARD_NOT_IN_HAND');
  const card=hand[0]?.card,currentCost=s.cards.costFields.O564e3e72161a96b7bbc42e1d3f8d920ec89f8651b990a195c955ab9ea625ee62;
  if(card) {
    if(card.owner?.Alive===false)blockers.push('OWNER_DEAD');
    if(![1,7].includes(card.State?.value))blockers.push('CARD_STATE_NOT_READY');
    if(card.BaseCostLength!==1)blockers.push('MULTI_INPUT_SKILL_NOT_SUPPORTED');
    if(Number.isFinite(currentCost)&&Number.isFinite(card.costOptions?.[0]?.base)) {
      if(currentCost<card.costOptions[0].base)blockers.push('INSUFFICIENT_COST');
    }else unknown.push('cost or required cost unavailable');
  }
  return {frame:s.battle.CurrentFrame,characterId:String(characterId),blockers,unknown,
    canCastVerified:false,currentCost,costPerFrame:s.cards.manager.CostPerFrame,regenBanned:s.cards.manager.IsRegenBan,
    card,hand:s.cards.hand,deck:s.cards.deck};
}
async function run(io,id,plan,options={}) {
  require('./timeline.cjs').validate(plan,{allowEmpty:true,allowNativeInput:true});
  const now=options.now??Date.now,began=now(),deadline=began+(plan.timeoutMs??30000),casts=[];
  let s=await io('state',{id});
  if(options.resume!==true&&s.battle.CurrentFrame!==0)throw fail('SIMULATION_START_AT_ZERO_REQUIRED');
  if(options.resume===true&&plan.steps.some(x=>x.atFrame<s.battle.CurrentFrame))throw fail('CONTINUE_PLAN_HAS_PAST_STEPS');
  const startFrame=s.battle.CurrentFrame,computeBefore=s.computeMs;
  if(plan.stageId!==undefined&&String(plan.stageId)!==s.battle.StageId)throw fail('WRONG_STAGE');
  if(s.cards.manager.IsAutoUse)throw fail('AUTO_SKILLS_ENABLED');
  function check(){if(options.signal?.aborted)throw fail('CANCELLED');if(now()>=deadline)throw fail('SIMULATION_TIMEOUT');}
  async function go(target){check();s=await advance(io,id,target,{...options,timeoutMs:Math.max(1,deadline-now())});}
  for(const [index,step] of plan.steps.entries()) {
    if(step.card.characterId===undefined)throw fail('SIMULATION_CHARACTER_SELECTOR_REQUIRED');
    await go(Math.max(step.atFrame,s.battle.CurrentFrame));
    if(step.nativeInput&&s.battle.CurrentFrame!==step.atFrame)throw fail('NATIVE_INPUT_FRAME_MISSED');
    while(diagnose(s,step.card.characterId).blockers.length) {
      if(step.nativeInput)throw fail('NATIVE_INPUT_NOT_READY_AT_RECORDED_FRAME');
      check();
      if(s.battle.CurrentFrame>=step.latestFrame)throw fail('STEP_WINDOW_MISSED',{step:index,diagnostics:diagnose(s,step.card.characterId)});
      s=await io('step',{id,frames:step.latestFrame-s.battle.CurrentFrame,budgetMs:20,stopWhenCardReady:step.card.characterId});
      if(!s.advancedUpdates&&!s.cardReady)throw fail('NO_SIMULATION_PROGRESS');
    }
    if(s.battle.CurrentFrame>=step.latestFrame)throw fail('NO_ACCEPTANCE_FRAME_LEFT',{step:index});
    const before=s.skillUses.length,inputFrame=s.battle.CurrentFrame;
    await io('input',{id,atFrame:inputFrame,characterId:step.card.characterId,
      ...(step.nativeInput?{nativeInput:step.nativeInput}:{target:step.target})});
    while(s.skillUses.length===before) {
      check();
      if(s.battle.CurrentFrame>=step.latestFrame)throw fail('SKILL_ACCEPTANCE_TIMEOUT',{step:index,diagnostics:diagnose(s,step.card.characterId)});
      await go(s.battle.CurrentFrame+1);
    }
    const actual=s.skillUses.at(-1);
    if(s.skillUses.length!==before+1||actual.characterId!==String(step.card.characterId))throw fail('UNEXPECTED_SKILL_ACCEPTANCE');
    if(Number(actual.frame)>step.latestFrame)throw fail('CAST_ACCEPTED_LATE');
    const row={step:index,plannedFrame:step.atFrame,inputFrame,actual};casts.push(row);options.onRecord?.({kind:'cast',...row});
  }
  while(s.logicState.value!==3){check();s=await io('step',{id,frames:300,budgetMs:20});if(!s.advancedUpdates)throw fail('NO_SIMULATION_PROGRESS');}
  const won=s.summary.EndType?.label==='Clear'&&s.summary.Winner?.value===1;
  if(plan.requireWin!==false&&!won)throw fail('SIMULATION_NOT_WON',{summary:s.summary});
  const wallMs=now()-began;
  return {complete:true,mode:'isolated-original-logic',uiEquivalentVerified:false,settlementVerified:false,
    won,acceptedSteps:casts.length,casts,startFrame,wallMs,computeMs:s.computeMs-computeBefore,
    wallSpeed:wallMs>0?((s.battle.CurrentFrame-startFrame)/30)/(wallMs/1000):null,final:s};
}
module.exports={advance,fork,differences,diagnose,run};
