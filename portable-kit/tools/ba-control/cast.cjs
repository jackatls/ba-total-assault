'use strict';
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
function failure(code, detail) {const e=new Error(code);e.detail=detail;return e;}
function chooseCard(snapshot, selector) {
  if (!snapshot.active) throw failure('NO_ACTIVE_BATTLE');
  if (snapshot.scene.PauseUpdate) throw failure('BATTLE_PAUSED');
  if (snapshot.scene.BattleState.label !== 'InBattle') throw failure('BATTLE_TRANSITION');
  const matches=snapshot.cards.hand.filter(s => s.card &&
    (selector.characterId === undefined || s.card.CharacterId === String(selector.characterId)) &&
    (selector.ownerEntityId === undefined || s.card.OwnerEntityId === selector.ownerEntityId) &&
    (selector.slot === undefined || s.index === selector.slot));
  if (!matches.length) throw failure('CARD_NOT_IN_HAND');
  if (matches.length !== 1) throw failure('AMBIGUOUS_CARD');
  const hand=matches[0],card=hand.card;
  if (card.owner.Alive === false) throw failure('OWNER_DEAD');
  const uis=snapshot.cards.ui.filter(u=>u.cardId===card.SkillCardUniqueId);
  if (uis.length!==1) throw failure('CARD_UI_NOT_READY');
  const ui=uis[0];
  if (ui.pointError) throw failure('CARD_UI_NOT_READY', {card,ui});
  if (ui.pendingSnapshots || ui.isWaiting || ui['<isTweenPlaying>k__BackingField']) throw failure('CARD_ANIMATING');
  if (ui.dimmed || !ui.Enable || ui.Disable) throw failure('CARD_UNAVAILABLE', {card,ui});
  return {hand,card,ui};
}
async function cast(spec, io) {
  if (!spec.card || !spec.target) throw failure('CARD_AND_TARGET_REQUIRED');
  const cancelled=()=>{if(spec.signal?.aborted)throw failure('CANCELLED');};
  cancelled();
  const timeoutMs=Math.min(10000,Math.max(100,spec.timeoutMs??2500));
  const before=await io('battle'), selected=chooseCard(before,spec.card);
  if(before.cards.manager?.IsAutoUse)throw failure('AUTO_SKILLS_ENABLED');
  const cursor=(await io('events',[0])).nextSequence;
  const trace=[];
  const observe=async()=>{cancelled();const b=await io('battle');if(!b.active||(before.battleId&&b.battleId!==before.battleId)||b.initial.RandomSeed!==before.initial.RandomSeed||b.battle.StageId!==before.battle.StageId||b.battle.CurrentFrame<before.battle.CurrentFrame)throw failure('BATTLE_CHANGED');return b;};
  let primaryError;
  try {
    trace.push({kind:'select',result:await io('click',[{id:selected.ui.id}])});
    let b,ui;const deadline=Date.now()+timeoutMs;
    while(Date.now()<deadline){b=await observe();ui=b.cards.ui.find(x=>x.id===selected.ui.id);if(ui?.Selected&&b.scene.IsBulletTime)break;await sleep(10);}
    if(!ui?.Selected||!b.scene.IsBulletTime)throw failure('CARD_SELECTION_NOT_ACCEPTED');
    let point;
    if(spec.target.screen){point=spec.target.screen;if(![point.x,point.y].every(Number.isFinite))throw failure('INVALID_SCREEN_TARGET');}
    else {
      let world=spec.target.world;
      if(spec.target.entityId!==undefined){const entity=b.entities.find(x=>x.EntityId===spec.target.entityId);if(!entity||!entity.Alive)throw failure('TARGET_NOT_ALIVE');world=entity.PositionVisual;}
      if(!world||![world.x,world.y,world.z].every(Number.isFinite))throw failure('WORLD_TARGET_REQUIRED');
      point=await io('project',[world]);if(point.z<=0)throw failure('TARGET_BEHIND_CAMERA');
    }
    trace.push({kind:'target_move',result:await io('pointer',['move',point.x,point.y])});
    await sleep(30);
    trace.push({kind:'target_down',result:await io('pointer',['down',point.x,point.y])});
    await sleep(30);
    trace.push({kind:'target_up',result:await io('pointer',['up',point.x,point.y])});
    const end=Date.now()+timeoutMs;
    while(Date.now()<end){
      cancelled();
      const observed=await io('events',[cursor]);
      if(observed.gap)throw failure('EVENT_TRACE_GAP');
      const accepted=observed.events.find(e=>e.kind==='skill_used'&&(!before.battleId||e.battleId===before.battleId)&&e.logicFrame>=before.battle.CurrentFrame&&e.data.CharacterId===selected.card.CharacterId&&e.data.GroupId===selected.card.SkillGroupId);
      if(accepted)return {accepted:true,requestedLogicFrame:before.battle.CurrentFrame,acceptedLogicFrame:accepted.logicFrame,actualCost:accepted.data.Cost,event:accepted,trace,after:await observe()};
      await observe();await sleep(15);
    }
    throw failure('SKILL_NOT_ACCEPTED',{trace,after:await observe()});
  } catch(e) {primaryError=e;if(!e.detail)e.detail={trace};throw e;}
  finally {try{await io('release');}catch(e){if(primaryError)primaryError.cleanupError=e.message;else throw failure('INPUT_RELEASE_FAILED',{cause:e.message});}}
}
module.exports={cast,chooseCard};
