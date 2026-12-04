'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {runGrind} = require('./grind-loop.cjs');
const {HpRestart} = require('./grind-policy.cjs');

function screen(screen, remainingMs, extra = {}) {
  return {screen, screenConfidence: .99,
    timer: remainingMs === undefined ? undefined : {remainingMs, confidence: .99}, ...extra};
}

function run(samples, overrides = {}) {
  let now = 0, index = 0;
  const calls = [], recorded = [];
  const plan = {schemaVersion: 1, inputBackend: 'Windows.SendInput', width: 1280, height: 720,
    durationMs: 10000, steps: [{remainingMs: 9700, key: 49, target: {x: 1, y: 2}}]};
  const config = {maxAttempts: 3, minScore: 800, screenConfidence: .9, timeoutMs: 6000, transitionTimeoutMs: 1000,
    restart: {schemaVersion: 1, rules: [{id: 'hp-high', metric: 'hp-bars', fromFrame: 5, toFrame: 10, maxReading: 90,
      confirmSamples: 2, margin: 2}]},
    buttons: {skip_offer: {x: 10, y: 20}, skip_confirm: {x: 20, y: 20}, pause_menu: {x: 30, y: 20},
      restart_confirm: {x: 40, y: 20}, result: {x: 50, y: 20}}, ...overrides};
  const result = runGrind(plan, config, async (op, value) => {
    if (op !== 'guard') calls.push([op, value]);
  }, async () => {
    const id = ++index;
    const sample = samples[index - 1] ?? screen('unknown');
    return {...sample, id, hpBars: sample.hpBars && {...sample.hpBars, sampleId: id}};
  }, {record: value => recorded.push(value), now: () => now, wait: async ms => { now += ms; }});
  return {result, recorded, calls};
}

test('restart checkpoints reject stale OCR, unsettled frames and values inside the error margin', () => {
  const gate = new HpRestart({schemaVersion: 1, rules: [
    {id: 'damage', metric: 'hp-bars', fromFrame: 45, toFrame: 50, maxReading: 90, margin: 2, confirmSamples: 2},
  ]});
  const at = (id, hp, sampleId = id, visible = 'battle') =>
    gate.observe({id, screen: visible, hpBars: {value: hp, confidence: .99, sampleId}}, 45, 0);
  assert.equal(at(1, 100, 1, 'transition'), null);
  assert.equal(at(2, 92), null);
  assert.equal(at(3, 100), null);
  assert.equal(at(4, 102, 3), null);
  assert.equal(at(5, 100), null);
  assert.equal(at(6, 100).rule, 'damage');
});

test('dual reading requires both gauges from each frame to exceed separate thresholds', () => {
  const gate = new HpRestart({schemaVersion: 1, rules: [{
    id: 'dual', metric: 'both', fromFrame: 40, toFrame: 60, maxReading: 10, maxHp: 1000000,
    margin: 1, hpMargin: 1000, confirmSamples: 2,
  }]});
  const at = (id, hp, hpSample = id) => gate.observe({
    id, screen: 'battle',
    hpBars: {value: 15, confidence: .99, sampleId: id},
    hp: hp === null ? null : {value: hp, confidence: .99, sampleId: hpSample},
  }, 50, 0);
  assert.equal(at(1, 950000), null);
  assert.equal(at(2, 1100000), null);
  assert.equal(at(3, null), null);
  assert.equal(at(4, 1200000, 2), null);
  assert.equal(at(5, 1100000), null);
  assert.deepEqual(at(6, 1110000).evidence.map(x => [x.id, x.reading, x.hp]),
    [[5, 15, 1100000], [6, 15, 1110000]]);
});

test('grind waits through non-battle, verifies restart and keeps only the second high score', async () => {
  const hp = {hpBars: {value: 120, confidence: .99}};
  const clear = screen('result', undefined, {result: {clear: true, score: 900, confidence: .99}});
  const prompt = name => [screen(name), screen(name)];
  const samples = [screen('loading'), ...prompt('skip_offer'), ...prompt('skip_confirm'),
    screen('battle', 10000), screen('battle', 10000), screen('battle', 9990),
    screen('battle', 9830, hp), screen('battle', 9820, hp),
    ...prompt('pause_menu'), ...prompt('restart_confirm'), screen('loading'),
    screen('battle', 10000), screen('battle', 9990), screen('battle', 9980),
    screen('battle', 9840), screen('battle', 9700), screen('battle', 9690),
    clear, clear, clear];
  const {result, recorded, calls} = run(samples);
  assert.deepEqual((await result).attempts.map(x => [x.number, !!x.restarted, x.score]),
    [[1, true, undefined], [2, false, 900]]);
  assert.deepEqual(calls, [
    ['click', {x: 10, y: 20}], ['click', {x: 20, y: 20}], ['key', {key: 27}],
    ['click', {x: 30, y: 20}], ['click', {x: 40, y: 20}], ['key', {key: 49}], ['click', {x: 1, y: 2}],
  ]);
  assert.equal(recorded.filter(x => x.kind === 'restart_requested').length, 1);
});

test('a stale or unrecognized restart modal never receives a click', async () => {
  const {result, calls} = run(Array.from({length: 70}, () => screen('restart_confirm')));
  await assert.rejects(result, /SCREEN_TRANSITION_UNCONFIRMED/);
  assert.deepEqual(calls, []);
});
