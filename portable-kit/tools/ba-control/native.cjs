'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const ASSEMBLY_SHA256 = 'acbf539cc78af4652dbc08af0ec7db081c4aa50635fb0c3ab9f6cc3016b4ded9';
const EXPERIMENTAL_ASSEMBLY_SHA256 = '395e5205bedf8e69dd857697180b899f9b247463c7d34bf0e1bbaa2c7bdc7708';
function loadFrida() {
  const paths = [process.env.BA_FRIDA_MODULE, path.join(__dirname, 'node_modules/frida'),
    path.resolve(__dirname, '../../../tools/instrumentation/node_modules/frida')];
  for (const p of paths) {
    if (!p) continue;
    try { return require(p); } catch (e) { if (e.code !== 'MODULE_NOT_FOUND') throw e; }
  }
  throw Error('FRIDA_RUNTIME_MISSING');
}
async function connectNative(directory, gameDirectory) {
  if (!gameDirectory) throw Error('GAME_DIRECTORY_REQUIRED');
  const assembly = path.join(gameDirectory, 'GameAssembly.dll');
  const hash = crypto.createHash('sha256');
  for await (const chunk of fs.createReadStream(assembly)) hash.update(chunk);
  const actualHash = hash.digest('hex');
  let version = '1.96.480345';
  if (actualHash !== ASSEMBLY_SHA256) {
    if (actualHash !== EXPERIMENTAL_ASSEMBLY_SHA256 || process.env.BA_ALLOW_EXPERIMENTAL_CLIENT !== '1.96.485453') {
      throw Error('UNSUPPORTED_CLIENT_ASSEMBLY');
    }
    version = '1.96.485453';
  }
  const status = await fetch('http://127.0.0.1:5000/api/admin/status', {signal: AbortSignal.timeout(3000)}).then(r => r.json());
  if (status.gameVersion !== version) throw Error('SUPPORTED_LOCAL_PRIVATE_SERVER_REQUIRED');
  let session, script, loaded = false, closing;
  const close = () => closing ||= (async () => {
    if (loaded) { try { await script.exports.shutdown(); } catch {} }
    if (script) { try { await script.unload(); } catch {} }
    if (session) { try { await session.detach(); } catch {} }
  })();
  try {
    const device = await loadFrida().getLocalDevice();
    const processes = (await device.enumerateProcesses({scope: 'full'})).filter(p => p.name.toLowerCase() === 'bluearchive.exe');
    if (processes.length !== 1) throw Error('ONE_RUNNING_GAME_REQUIRED');
    const game = processes[0];
    const actualPath = game.parameters?.path;
    if (!actualPath || path.resolve(actualPath).toLowerCase() !== path.resolve(gameDirectory, 'BlueArchive.exe').toLowerCase()) throw Error('GAME_PROCESS_PATH_MISMATCH');
    session = await device.attach(game.pid);
    const source = ['agent.js','collections.js','effects.js','initial-setting.js','runtime-data.js','native-input.js','simulation.js','input-audit.js'].map(name=>fs.readFileSync(path.join(__dirname,name),'utf8')).join('\n');
    const sourceSha256 = crypto.createHash('sha256').update(source).digest('hex');
    script = await session.createScript('globalThis.baClientVersion='+JSON.stringify(version)+';globalThis.baAgentSourceSha256='+JSON.stringify(sourceSha256)+';\n'+source);
    script.message.connect(m => {
      const name=m.type==='send'&&m.payload?.type==='battle-event'?'battle-events.jsonl':'agent-errors.jsonl';
      fs.appendFileSync(path.join(directory, name), JSON.stringify(m) + '\n');
    });
    await script.load();
    loaded = true;
    return {call: (method, args) => {
        if(version==='1.96.485453'&&method==='simulation')throw Error('NEW_CLIENT_CAPTURE_ONLY_SIMULATION_NOT_VALIDATED');
        return script.exports[method](...args);
      }, close,
      onDetached: callback => session.detached.connect(callback)};
  } catch (e) {
    await close();
    throw e;
  }
}
module.exports = {connectNative, ASSEMBLY_SHA256};
