'use strict';
const fs = require('node:fs');
const {validate} = require('./timeline.cjs');

function remaining(value) {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  const m = /^(\d+):([0-5]\d(?:\.\d+)?)$/.exec(String(value));
  if (!m) throw Error('INVALID_REMAINING_TIME ' + value);
  return Number(m[1]) * 60 + Number(m[2]);
}

// Input is a normalized events document or BA-Video-to-Text's events export.
// Target decisions belong in a reviewed mapping, not in OCR guesses.
function compile(source, config) {
  const duration = Number(config.durationSeconds), fps = Number(config.logicFps ?? 30);
  if (!(duration > 0) || fps !== 30) throw Error('INVALID_BATTLE_CLOCK');
  if (!/^[1-9]\d*$/.test(String(config.stageId))) throw Error('STAGE_ID_REQUIRED');
  if (!Array.isArray(source.events) || !source.events.length) throw Error('EVENTS_REQUIRED');
  const window = config.windowFrames ?? 60;
  if (!Number.isSafeInteger(window) || window < 0) throw Error('INVALID_WINDOW');
  const steps = source.events.map((e, index) => {
    const characterId = String(e.characterId ?? e.role_id ?? '');
    if (!/^[1-9]\d*$/.test(characterId)) throw Error('CHARACTER_ID_REQUIRED ' + index);
    const clock = e.remainingSeconds ?? e.battle_time_seconds ?? e.remaining ?? e.battle_time;
    const seconds = remaining(clock);
    if (seconds < 0 || seconds > duration) throw Error('TIME_OUTSIDE_BATTLE ' + index);
    const atFrame = Math.round((duration - seconds) * fps);
    const override = config.overrides?.[index] ?? {};
    const target = override.target ?? e.target ?? config.targets?.[characterId];
    if (!target || typeof target !== 'object') throw Error('TARGET_REQUIRED ' + index);
    const acceptedWindow = override.windowFrames ?? window;
    if (!Number.isSafeInteger(acceptedWindow) || acceptedWindow < 0) throw Error('INVALID_WINDOW ' + index);
    return {id:index, atFrame, latestFrame:Math.min(duration * fps, atFrame + acceptedWindow),
      card:{characterId}, target, timeoutMs:3000,
      evidence:{remainingSeconds:seconds, videoFrame:e.frame ?? null, role:e.role_name ?? null,
        auto:e.auto_state ?? null, cost:e.cost ?? null, targetReason:override.reason ?? null}};
  });
  const plan = {schemaVersion:1, source:{name:config.sourceName ?? null, verified:false,
    timing:'Remaining battle clock at 30 logic frames/s; event order preserved',
    limitations:['OCR requires review; simulator results do not verify UI replay or server settlement.']},
    stageId:String(config.stageId), maxStartFrame:config.maxStartFrame ?? 100,
    timeoutMs:config.timeoutMs ?? (duration + 120) * 2000,
    requireWin:config.requireWin!==false, pauseOnFailure:true, ...(config.start ? {start:config.start} : {}), steps};
  validate(plan); // Reject backwards OCR clocks instead of silently sorting a rotation.
  return plan;
}

module.exports = {compile, remaining};
if (require.main === module) {
  try {
    const read = p => JSON.parse(fs.readFileSync(p,'utf8').replace(/^\uFEFF/,''));
    const [input, config, output] = process.argv.slice(2);
    if (!output) throw Error('USAGE node compile-axis.cjs events.json mapping.json plan.json');
    const plan = compile(read(input), read(config));
    fs.writeFileSync(output, JSON.stringify(plan,null,2), {flag:'wx'});
    console.log(JSON.stringify({ok:true, output, steps:plan.steps.length}));
  } catch(e) { console.error(e.message); process.exitCode=1; }
}
