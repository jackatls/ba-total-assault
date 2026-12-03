'use strict';
const {cast, chooseCard} = require('./cast.cjs');
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const retryable = new Set(['CARD_NOT_IN_HAND', 'CARD_UI_NOT_READY', 'CARD_ANIMATING', 'CARD_UNAVAILABLE', 'TARGET_NOT_READY']);
function fail(code, detail) { const e = Error(code); e.detail = detail; return e; }
function validate(plan, {allowEmpty = false, allowNativeInput = false} = {}) {
  if (plan.schemaVersion !== 1 || !Array.isArray(plan.steps) || (!allowEmpty && !plan.steps.length)) throw fail('INVALID_PLAN');
  let previous = -1;
  for (const step of plan.steps) {
    if (!Number.isSafeInteger(step.atFrame) || step.atFrame < previous ||
        !Number.isSafeInteger(step.latestFrame) || step.latestFrame < step.atFrame ||
        !step.card || (!step.target&&!Object.hasOwn(step,'nativeInput'))) throw fail('INVALID_STEP', step);
    if(Object.hasOwn(step,'nativeInput')){
      if(!allowNativeInput)throw fail('RAW_NATIVE_INPUT_NOT_A_UI_PLAN');
      if(Object.hasOwn(step,'target'))throw fail('NATIVE_INPUT_AND_TARGET_EXCLUSIVE');
      require('./native-input.js').validateNativeInput(step.nativeInput);
    }
    previous = step.atFrame;
  }
  if (plan.start && (typeof plan.start.uiSuffix !== 'string' || !plan.start.uiSuffix.startsWith('/'))) throw fail('INVALID_START_UI');
  if (plan.timeoutMs !== undefined && (!Number.isFinite(plan.timeoutMs) || plan.timeoutMs <= 0)) throw fail('INVALID_TIMEOUT');
}
function targetFor(spec, snapshot, selected) {
  if (spec.self === true) return {entityId: selected.card.OwnerEntityId};
  if (spec.entityName !== undefined || spec.enemy === true || spec.boss === true) {
    const candidates = snapshot.entities.filter(e => e.Alive &&
      (spec.entityName === undefined || e.Name === spec.entityName) &&
      (spec.enemy !== true || e.GroupTag?.label === 'Group02') &&
      (spec.boss !== true || (e.GroupTag?.label === 'Group02' && e.type?.endsWith('.RaidBossCharacter'))));
    if (!candidates.length) throw fail('TARGET_NOT_READY');
    if (candidates.length !== 1) throw fail('AMBIGUOUS_TARGET', candidates.map(e => ({name:e.Name,id:e.EntityId})));
    return {entityId:candidates[0].EntityId};
  }
  return spec;
}
async function runTimeline(plan, io, options = {}) {
  validate(plan);
  const now = options.now || Date.now, sleep = options.sleep || wait;
  const executeCast = options.cast || cast;
  const records = [], began = now(), deadline = began + (plan.timeoutMs ?? 600000);
  let initial, last, nextStep = 0, lastReason, lastTraceFrame = -1;
  function record(kind, data) { const row = {kind, elapsedMs:now()-began, ...data}; records.push(row); options.onRecord?.(row); }
  function check() {
    if (options.signal?.aborted) throw fail('CANCELLED');
    if (now() >= deadline) throw fail('TIMELINE_TIMEOUT', {nextStep,lastReason});
  }
  async function clickReady(id) {
    const until=Math.min(deadline,now()+10000);
    while(true){
      check();
      try{return await io('click',[{id}]);}
      catch(e){if(!e.message.startsWith('UI_INPUT_BLOCKED')||now()>=until)throw e;await sleep(50);}
    }
  }
  async function read() {
    check();
    const b = await io('battle');
    if (initial && (!b.active || (initial.battleId && b.battleId !== initial.battleId) ||
        b.initial.RandomSeed !== initial.initial.RandomSeed || b.battle.StageId !== initial.battle.StageId ||
        b.battle.CurrentFrame < last.battle.CurrentFrame)) throw fail('BATTLE_CHANGED');
    if (b.active) {
      last = b;
      if (b.battle.CurrentFrame >= lastTraceFrame + 30) {
        lastTraceFrame = b.battle.CurrentFrame;
        record('state', {frame:b.battle.CurrentFrame, remainingFrames:b.battle.RemainGameTimeFrame,
          scene:b.scene.BattleState.label, entities:b.entities,
          hand:b.cards?.hand, cost:b.cards?.costFields});
      }
    }
    return b;
  }
  let primaryError;
  try {
    if (plan.start) {
      const ui = await io('ui');
      const matches = ui.controls.filter(c => c.enabled && c.path.endsWith(plan.start.uiSuffix));
      if (matches.length !== 1) throw fail('START_UI_NOT_UNIQUE', {count:matches.length});
      const old = await io('battle');
      record('start_input', {result:await clickReady(matches[0].id)});
      await io('release');
      if (plan.start.confirmUiSuffix) {
        const confirmDeadline=Math.min(deadline,now()+10000);
        let confirmed=false;
        while(now()<confirmDeadline){
          check();const controls=(await io('ui')).controls;
          const buttons=controls.filter(c=>c.enabled&&c.path.endsWith(plan.start.confirmUiSuffix));
          if(buttons.length>1)throw fail('START_CONFIRM_NOT_UNIQUE');
          if(buttons.length===1){record('start_confirm',{result:await clickReady(buttons[0].id)});await io('release');confirmed=true;break;}
          await sleep(50);
        }
        if(!confirmed)throw fail('START_CONFIRM_TIMEOUT');
      }
      const startDeadline=Math.min(deadline,now()+90000);
      while (true) {
        if(now()>=startDeadline)throw fail('START_TIMEOUT');
        const b = await read();
        const fresh = !old.active || (b.battleId && b.battleId !== old.battleId) ||
          b.battle?.CurrentFrame < old.battle.CurrentFrame;
        if (fresh && b.active && b.scene.BattleState.label === 'InBattle') break;
        await sleep(50);
      }
    }
    const b = await read();
    if (!b.active || b.scene.BattleState.label !== 'InBattle') throw fail('BATTLE_NOT_RUNNING');
    if (b.scene.PauseUpdate) throw fail('BATTLE_PAUSED');
    if (b.battle.CurrentFrame > (plan.maxStartFrame ?? 30)) throw fail('START_FRAME_MISSED', {actual:b.battle.CurrentFrame});
    if (plan.stageId !== undefined && b.battle.StageId !== String(plan.stageId)) throw fail('WRONG_STAGE');
    if (b.cards.manager.IsAutoUse) throw fail('AUTO_SKILLS_ENABLED');
    initial = b;
    lastTraceFrame = -1;
    record('initial', {snapshot:b});
    while (nextStep < plan.steps.length) {
      const step = plan.steps[nextStep], b = await read(), frame = b.battle.CurrentFrame;
      if (b.scene.PauseUpdate) throw fail('UNEXPECTED_PAUSE');
      if (b.scene.BattleState.label === 'ShowResult') throw fail('BATTLE_ENDED_BEFORE_PLAN', {nextStep});
      if (frame > step.latestFrame) throw fail('STEP_WINDOW_MISSED', {nextStep,frame,lastReason});
      if (frame < step.atFrame || b.scene.BattleState.label !== 'InBattle') { await sleep(20); continue; }
      let selected, target;
      try { selected = chooseCard(b, step.card); target = targetFor(step.target, b, selected); }
      catch(e) {
        if (!retryable.has(e.message)) throw e;
        lastReason = e.message;
        await sleep(20); continue;
      }
      const result = await executeCast({...step, target, signal:options.signal}, io);
      const acceptedFrame = result.acceptedLogicFrame;
      record('cast', {step:nextStep, plannedFrame:step.atFrame, latestFrame:step.latestFrame,
        driftFrames:acceptedFrame-step.atFrame, result});
      if (!result.accepted) throw fail('CAST_NOT_ACCEPTED');
      if (acceptedFrame > step.latestFrame) throw fail('CAST_ACCEPTED_LATE', {nextStep,acceptedFrame});
      nextStep++; lastReason = undefined;
    }
    while (true) {
      const b = await read();
      if (b.scene.PauseUpdate) throw fail('UNEXPECTED_PAUSE');
      if (b.scene.BattleState.label === 'ShowResult') {
        // Raid timeout can report IsPlayerWin=true while the boss is still alive.
        const won = b.summary?.EndType?.label === 'Clear' && b.summary?.Winner?.label === 'Group01' &&
          !b.entities.some(e=>e.type?.endsWith('.RaidBossCharacter')&&e.Alive&&BigInt(e.HitPoint)>0n);
        if (plan.requireWin !== false && !won) throw fail('BATTLE_NOT_WON', {snapshot:b});
        const result = {complete:true, won, acceptedSteps:nextStep, finalFrame:b.battle.CurrentFrame,
          battleId:b.battleId, settlementVerified:false, initial, final:b};
        record('complete', {result});
        return result;
      }
      await sleep(100);
    }
  } catch (e) {
    primaryError = e;
    record('error', {code:e.message, detail:e.detail, acceptedSteps:nextStep});
    if(plan.pauseOnFailure){
      try{
        const b=await io('battle');
        if(b.active&&!b.scene.PauseUpdate&&b.scene.BattleState.label==='InBattle'){
          const buttons=(await io('ui')).controls.filter(c=>c.enabled&&c.path.endsWith('/UIBattle/Top/Right/TopWidget/BtnPause/Btn'));
          if(buttons.length!==1)throw fail('PAUSE_BUTTON_NOT_UNIQUE');
          await io('click',[{id:buttons[0].id}]);
          let confirmed=false;const pauseUntil=now()+2000;
          do{confirmed=(await io('battle')).scene.PauseUpdate===true;if(confirmed)break;await sleep(50);}while(now()<pauseUntil);
          record('failure_pause',{confirmed});
        }
      }catch(pauseError){record('failure_pause_error',{code:pauseError.message});}
    }
    throw e;
  } finally {
    try { await io('release'); }
    catch (e) { if (primaryError) primaryError.cleanupError = e.message; else throw fail('INPUT_RELEASE_FAILED', {cause:e.message}); }
  }
}
module.exports = {runTimeline, validate, targetFor};
