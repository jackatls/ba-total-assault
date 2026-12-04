'use strict';

const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');
const {once} = require('node:events');
const {spawn} = require('node:child_process');
const {createHash, randomUUID} = require('node:crypto');
const {createInput} = require('./windows-input.cjs');
const {runGrind, validateGrind} = require('./grind-loop.cjs');
const {validateRules} = require('./grind-policy.cjs');

function startReader(command, timeout) {
  if (!Array.isArray(command) || !command.length || command.some(x => typeof x !== 'string' || !x))
    throw Error('INVALID_READER_COMMAND');
  const child = spawn(command[0], command.slice(1), {stdio: ['pipe', 'pipe', 'inherit'], windowsHide: true});
  const lines = readline.createInterface({input: child.stdout});
  let pending;
  const finish = (error, value) => {
    if (!pending) return;
    const {timer, resolve, reject} = pending;
    pending = null;
    clearTimeout(timer);
    if (error) reject(error); else resolve(value);
  };
  child.on('error', error => finish(error));
  child.on('exit', () => finish(Error('VISUAL_READER_EXITED')));
  child.stdin.on('error', error => finish(error));
  lines.on('line', text => {
    if (!pending) return;
    try {
      const sample = JSON.parse(text);
      if (sample.id !== pending.id) throw Error('READER_FRAME_ID_MISMATCH');
      finish(null, sample);
    } catch (error) { finish(error); }
  });
  return {
    read(frame) {
      if (pending || child.exitCode !== null || child.signalCode !== null) throw Error('VISUAL_READER_UNAVAILABLE');
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => finish(Error('VISUAL_READER_TIMEOUT')), timeout);
        pending = {id: frame.id, timer, resolve, reject};
        child.stdin.write(JSON.stringify(frame) + '\n');
      });
    },
    close() {
      finish(Error('VISUAL_READER_CLOSED'));
      lines.close();
      child.stdin.end();
      child.kill();
    },
  };
}

async function main() {
  const [planPath, configPath, pid, output] = process.argv.slice(2);
  if (!output || !/^\d+$/.test(pid)) throw Error('Usage: node vision-grind.cjs plan.json grind.json GAME_PID output-directory');
  if (process.platform !== 'win32') throw Error('WINDOWS_REQUIRED');
  const read = name => JSON.parse(fs.readFileSync(name, 'utf8').replace(/^\uFEFF/, ''));
  const plan = read(planPath);
  const config = read(configPath);
  config.restart ??= plan.restart;
  if (typeof config.restart === 'string') config.restart = read(path.resolve(path.dirname(configPath), config.restart));
  validateGrind(plan, config);
  validateRules(config.restart);
  fs.mkdirSync(output);
  const log = fs.openSync(path.join(output, 'grind.jsonl'), 'wx');
  const record = value => fs.writeSync(log, JSON.stringify({at: new Date().toISOString(), ...value}) + '\n');
  const abort = new AbortController();
  const cancel = () => abort.abort();
  process.on('SIGINT', cancel);
  process.on('SIGTERM', cancel);
  let io, reader;
  try {
    reader = startReader(config.readerCommand, config.readerTimeoutMs ?? 15000);
    io = createInput(Number(pid));
    await io.call('guard');
    const state = await io.call('status');
    if (state.geometry[2] !== plan.width || state.geometry[3] !== plan.height) throw Error('VIEWPORT_MISMATCH');
    let id = 0;
    const result = await runGrind(plan, config, (op, args) => io.call(op, args), async flags => {
      const image = await io.call('capture', {x: 0, y: 0, width: plan.width, height: plan.height});
      return reader.read({id: ++id, width: image.width, height: image.height, bgra: image.bgra, ...flags});
    }, {record, signal: abort.signal});
    const session = randomUUID();
    result.axisSha256 = createHash('sha256').update(fs.readFileSync(planPath)).digest('hex');
    result.summary = {objective: 'client-score'};
    result.trials = result.attempts.filter(a => !a.restarted && typeof a.clear === 'boolean').map(a => ({
      trialId: session + ':' + a.number, valid: a.dispatched === plan.steps.length && Number.isSafeInteger(a.score),
      fitness: a.score, bossBarTrace: a.bossBarTrace, bossTrace: a.bossTrace,
    }));
    fs.writeFileSync(path.join(output, 'result.json'), JSON.stringify(result, null, 2) + '\n', {flag: 'wx'});
    console.log(JSON.stringify(result));
    if (!result.accepted) process.exitCode = 2;
  } catch (error) {
    record({kind: 'error', message: error.message});
    throw error;
  } finally {
    reader?.close();
    if (io) await io.close().catch(() => {});
    fs.closeSync(log);
    process.off('SIGINT', cancel);
    process.off('SIGTERM', cancel);
  }
}

if (require.main === module)
  main().catch(error => { console.error(error.message); process.exitCode = 1; });
module.exports = {startReader};
