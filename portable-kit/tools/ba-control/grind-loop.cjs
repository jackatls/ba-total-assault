'use strict';

const {TimerGate, validate} = require('./vision-timeline.cjs');
const {HpRestart} = require('./grind-policy.cjs');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const buttons = new Set(['skip_offer', 'skip_confirm', 'pause_menu', 'restart_confirm', 'result']);

function validateGrind(plan, config) {
  validate(plan);
  if (plan.stopAfterSteps || plan.verifyNative) throw Error('GRIND_REQUIRES_VISUAL_FULL_PLAN');
  if (!(plan.durationMs > 0) || !Number.isSafeInteger(config.maxAttempts) || config.maxAttempts < 1 ||
      !Number.isSafeInteger(config.minScore) || config.minScore < 0 ||
      !(config.screenConfidence >= .5 && config.screenConfidence <= 1) ||
      !(config.timeoutMs > 0) || !(config.transitionTimeoutMs > 0)) throw Error('INVALID_GRIND_SETTINGS');
  for (const [name, point] of Object.entries(config.buttons ?? {})) {
    if (!buttons.has(name) || !Number.isInteger(point?.x) || !Number.isInteger(point?.y) ||
        point.x < 0 || point.x >= plan.width || point.y < 0 || point.y >= plan.height) {
      throw Error('INVALID_GRIND_BUTTON ' + name);
    }
  }
}

async function runGrind(plan, config, io, read, options = {}) {
  validateGrind(plan, config);
  const {record = () => {}, signal, now = () => performance.now(), wait = sleep} = options;
  const health = new HpRestart(config.restart);
  const attempts = [];
  const start = now();
  let gate, attempt, next, priorTime, lastProgress, pending, bars, healthPoints, lastId = -1;
  let lastScreen, stable, acted, skipConfirm;
  let resultCandidate, escapeSent, acknowledged;

  function resetForBattle() {
    gate = new TimerGate(plan.timer);
    attempt = null;
    priorTime = null;
    next = 0;
    bars = new Map();
    healthPoints = new Map();
    pending = null;
    acknowledged = false;
    escapeSent = false;
    skipConfirm = false;
    health.reset();
  }

  const checkAbort = () => { if (signal?.aborted) throw Error('CANCELLED'); };
  const click = async name => {
    const point = config.buttons?.[name];
    if (!point) throw Error('UNCONFIGURED_VISUAL_BUTTON ' + name);
    checkAbort();
    await io('click', point);
    acted = name;
    record({kind: 'menu_click', screen: name, attempt: attempt?.number});
  };

  const classify = sample => {
    if (!Number.isSafeInteger(sample?.id) || sample.id <= lastId) return false;
    lastId = sample.id;
    const screen = sample.screenConfidence >= config.screenConfidence ? sample.screen : 'unknown';
    stable = screen === lastScreen ? stable + 1 : 1;
    if (screen !== lastScreen) acted = null;
    lastScreen = screen;
    if (screen !== 'result') resultCandidate = null;
    return true;
  };

  resetForBattle();
  lastProgress = start;
  while (now() - start < config.timeoutMs) {
    checkAbort();
    await io('guard');
    const priorFrame = priorTime === null ? 0 : Math.round((plan.durationMs - priorTime) * .03);
    const captureHp = config.collectEvidence || !health.rules.length || health.rules.some(
      rule => priorFrame >= rule.fromFrame - 15 && priorFrame <= rule.toFrame + 15);
    const sample = await read({readHp: !!captureHp});
    if (!classify(sample)) {
      if (now() - lastProgress > config.transitionTimeoutMs) throw Error('READER_STALE');
      await wait(20);
      continue;
    }
    record({kind: 'vision', attempt: attempt?.number, sample: sample.id, screen: lastScreen,
      remainingMs: sample.timer?.remainingMs, hp: sample.hp?.value, hpBars: sample.hpBars?.value,
      score: sample.result?.score});

    if (lastScreen !== 'battle') {
      health.reset();
      gate = new TimerGate(plan.timer);
      if (stable === 1) record({kind: 'skip_non_battle', screen: lastScreen, attempt: attempt?.number});
      if (stable >= 2 && !acted) {
        if (lastScreen === 'skip_offer' && !escapeSent && config.buttons?.skip_offer && !skipConfirm) {
          await click('skip_offer');
          skipConfirm = true;
          lastProgress = now();
        } else if (lastScreen === 'skip_confirm' && skipConfirm && !escapeSent) {
          await click('skip_confirm');
          lastProgress = now();
        } else if (lastScreen === 'pause_menu' && pending && escapeSent && !acknowledged) {
          await click('pause_menu');
          acknowledged = true;
          lastProgress = now();
        } else if (lastScreen === 'restart_confirm' && pending && acknowledged) {
          await click('restart_confirm');
          if (pending.type !== 'result_retry') {
            const completed = {...attempt, dispatched: next, restarted: true, reason: pending};
            attempts.push(completed);
            record({kind: 'attempt_end', ...completed});
          }
          resetForBattle();
          lastProgress = now();
        } else if (lastScreen === 'result' && attempt) {
          const result = sample.result;
          if (typeof result?.clear === 'boolean' && (result.clear === false ||
              (Number.isSafeInteger(result.score) && result.score >= 0)) &&
              (result.confidence ?? 0) >= config.screenConfidence) {
            const key = JSON.stringify([result.clear, result.score ?? null]);
            if (key === resultCandidate) {
              const accepted = !pending && next === plan.steps.length && result.clear && result.score >= config.minScore;
              const completed = {...attempt, clear: result.clear, score: result.score ?? null,
                dispatched: next, accepted, reason: pending ?? 'actual_result',
                bossBarTrace: [...bars.values()], bossTrace: [...healthPoints.values()]};
              attempts.push(completed);
              record({kind: 'attempt_end', ...completed});
              if (accepted || attempts.length >= config.maxAttempts) return {accepted, attempts};
              await click('result');
              pending = {type: 'result_retry'};
              acknowledged = true;
              lastProgress = now();
            }
            resultCandidate = key;
          } else resultCandidate = null;
        }
      }
      if (now() - lastProgress > config.transitionTimeoutMs) throw Error('SCREEN_TRANSITION_UNCONFIRMED ' + lastScreen);
      await wait(20);
      continue;
    }

    if (pending?.type === 'result_retry') resetForBattle();
    if (stable < 2 || sample.timer?.remainingMs > plan.durationMs || sample.timer?.remainingMs < 0) {
      if (now() - lastProgress > config.transitionTimeoutMs) throw Error('BATTLE_CLOCK_UNCONFIRMED');
      await wait(20);
      continue;
    }
    skipConfirm = false;
    const clock = gate.accept(sample.timer ?? {}, now());
    if (clock.accepted && (priorTime === null || clock.ms <= priorTime)) {
      if (!attempt) {
        if (clock.ms >= plan.durationMs - (config.startToleranceMs ?? 2000)) {
          attempt = {number: attempts.length + 1, startRemainingMs: clock.ms};
          resultCandidate = null;
          record({kind: 'attempt_start', ...attempt});
        } else {
          gate = new TimerGate(plan.timer);
          await wait(20);
          continue;
        }
      }
      if (clock.ms !== priorTime) lastProgress = now();
      priorTime = clock.ms;
      const logicFrame = sample.gameFrame ?? Math.round((plan.durationMs - clock.ms) * 30 / 1000);
      if (Number.isSafeInteger(logicFrame) && Number.isSafeInteger(sample.hpBars?.value) &&
          sample.hpBars.value >= 0 && sample.hpBars.sampleId === sample.id &&
          sample.hpBars.confidence >= (config.barTraceConfidence ?? .95)) {
        bars.set(logicFrame, {frame: logicFrame, bars: sample.hpBars.value});
      }
      if (Number.isSafeInteger(logicFrame) && Number.isSafeInteger(sample.hp?.value) &&
          sample.hp.value >= 0 && sample.hp.sampleId === sample.id &&
          sample.hp.confidence >= (config.hpTraceConfidence ?? .95)) {
        healthPoints.set(logicFrame, {frame: logicFrame, hp: sample.hp.value});
      }
      const restart = health.observe(sample, logicFrame, next);
      if (!pending && restart) {
        pending = {type: 'boss_hp', ...restart};
        record({kind: 'restart_requested', attempt: attempt.number, ...pending});
      }
      const step = plan.steps[next];
      if (!pending && step && clock.ms <= step.remainingMs) {
        if (step.remainingMs - clock.ms > (step.maxLateMs ?? 450)) {
          pending = {type: 'late_cast', step: next, remainingMs: clock.ms};
        } else {
          checkAbort();
          await io('key', {key: step.key});
          await wait(step.selectDelayMs ?? 100);
          checkAbort();
          await io('guard');
          const confirmed = await read({readHp: false});
          if (!classify(confirmed) || lastScreen !== 'battle' ||
              !(confirmed.timer?.confidence >= (plan.timer?.confidence ?? .9)) ||
              !(confirmed.timer.remainingMs <= clock.ms) ||
              step.remainingMs - confirmed.timer.remainingMs > (step.maxLateMs ?? 450)) {
            pending = {type: 'unconfirmed_target_screen', step: next};
          } else {
            await io('click', {x: Math.round(step.target.x), y: Math.round(step.target.y)});
            record({kind: 'input', attempt: attempt.number, step: next, remainingMs: confirmed.timer.remainingMs});
            next++;
          }
        }
      }
      if (pending && lastScreen === 'battle' && !escapeSent) {
        if (attempt.number >= config.maxAttempts) {
          attempts.push({...attempt, accepted: false, dispatched: next, reason: pending});
          return {accepted: false, attempts};
        }
        checkAbort();
        await io('key', {key: 27});
        escapeSent = true;
        lastProgress = now();
        record({kind: 'pause_requested', attempt: attempt.number, reason: pending});
      }
    } else {
      health.reset();
    }
    if (now() - lastProgress > config.transitionTimeoutMs) throw Error('BATTLE_CLOCK_UNCONFIRMED');
    await wait(20);
  }
  throw Error('GRIND_TIMEOUT');
}

module.exports = {runGrind, validateGrind};
