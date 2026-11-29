'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {compile} = require('./compile-axis.cjs');
const config = {stageId:'1122106', durationSeconds:240, targets:{10105:{entityName:'heater'},20027:{boss:true}}};
test('remaining clock, OCR role IDs and explicit per-cast targets produce ordered clicks',()=>{
  const p=compile({events:[{role_id:10105,battle_time:'03:56.233'},
    {role_id:20027,battle_time_seconds:186.3}]},{...config,overrides:{1:{target:{entityName:'ice'},reason:'shield expires'}}});
  assert.equal(p.steps[0].atFrame,113);
  assert.equal(p.steps[1].atFrame,1611);
  assert.deepEqual(p.steps[1].target,{entityName:'ice'});
  assert.equal(p.source.verified,false);
});
test('rejects missing targets, unknown roles and backwards OCR instead of guessing',()=>{
  assert.throws(()=>compile({events:[{role_id:999,remaining:230}]},config),/TARGET_REQUIRED/);
  assert.throws(()=>compile({events:[{remaining:230}]},config),/CHARACTER_ID_REQUIRED/);
  assert.throws(()=>compile({events:[{role_id:10105,remaining:220},{role_id:10105,remaining:230}]},config),/INVALID_STEP/);
});
test('rejects invalid clocks and does not allow windows past battle timeout',()=>{
  assert.throws(()=>compile({events:[{role_id:10105,remaining:'3:99'}]},config),/INVALID_REMAINING_TIME/);
  assert.throws(()=>compile({events:[{role_id:10105,remaining:241}]},config),/TIME_OUTSIDE_BATTLE/);
  assert.equal(compile({events:[{role_id:10105,remaining:1}]},config).steps[0].latestFrame,7200);
});
