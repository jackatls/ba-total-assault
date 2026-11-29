// Black-box tests on isolated copies. Never writes the installed game or registry.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {spawnSync} = require('node:child_process');
const root = path.resolve(__dirname, '..');
const metadataInput = process.env.BA_TEST_METADATA;
const sourceInput = process.env.BA_TEST_SOURCE;
if (!metadataInput || !sourceInput) throw Error('Use test.ps1 with -OriginalMetadata and a prepared upstream source. Fixtures are not distributed.');
const original = fs.readFileSync(metadataInput);
const sha = value => crypto.createHash('sha256').update(value).digest('hex');
const originalHash = 'dabc629e989728a8083ec9eac551e07aa41406d55facd535c071a4dd860ce3b0';
assert.equal(sha(original), originalHash, 'Tests require the verified ORIGINAL metadata; no installed files are modified.');
const upstream = fs.readFileSync(path.join(sourceInput, 'Shittim-Server/Services/ClientMetadataPatchService.cs'));
const runs = path.join(root, '.local', 'test-fixtures');
fs.mkdirSync(runs, {recursive:true});
const run = fs.mkdtempSync(path.join(runs, 'portable-'));
const resources = ['Preload/TableBundles/ExcelDB.db', 'Preload/TableBundles/Excel.zip', 'GameData/TableBundles/HexaMap.zip', 'GameData/TableBundles/TableBoardMapData.zip'];
const read = file => JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
function put(file, value) {
  fs.mkdirSync(path.dirname(file), {recursive:true});
  fs.writeFileSync(file, value);
}
function fixture(name) {
  const dir = path.join(run, name + ' path with spaces');
  const work = path.join(dir, '.local');
  const game = path.join(dir, 'Game with spaces');
  const target = path.join(game, 'BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat');
  put(target, original);
  put(path.join(work, 'install.json'), '\uFEFF' + JSON.stringify({gameDirectory:game, apiPort:5000, gatewayPort:5100}));
  put(path.join(work, 'source/Shittim-Server/Services/ClientMetadataPatchService.cs'), upstream);
  for (const name of ['apply-gateway-key.cjs', 'configure-local.cjs']) {
    put(path.join(dir, 'tools', name), fs.readFileSync(path.join(root, 'tools', name)));
  }
  for (const [index, relative] of resources.entries()) {
    // Synthetic payloads test packaging only, never claim ExcelDB/game validity.
    put(path.join(game, 'BlueArchive_Data/StreamingAssets/PUB/Resource', relative), Buffer.alloc(1024, index + 1));
  }
  return {dir, work, game, target};
}
function invoke(f, script, args = [], errorPattern) {
  const helper = process.env.BA_TEST_HELPER;
  const exe = helper ? process.env.BA_TEST_DOTNET : process.execPath;
  const command = helper ? [helper, script === 'configure-local.cjs' ? 'configure' : 'gateway', f.dir, ...args] : [path.join(f.dir, 'tools', script), ...args];
  const result = spawnSync(exe, command, {encoding:'utf8', timeout:30000});
  assert.ifError(result.error);
  if (errorPattern) {
    assert.notEqual(result.status, 0, 'Invalid input must fail');
    assert.match(result.stderr, errorPattern);
  } else assert.equal(result.status, 0, result.stderr);
  return result;
}
function configure(f, error) { return invoke(f, 'configure-local.cjs', [], error); }
function patch(f, mode, error) { return invoke(f, 'apply-gateway-key.cjs', [mode], error); }
function applied(name) {
  const f = fixture(name); configure(f); patch(f, '--plan'); patch(f, '--apply');
  return f;
}
function mutate(file) {
  const fd = fs.openSync(file, 'r+');
  try {
    const value = Buffer.alloc(1); fs.readSync(fd, value, 0, 1, 0);
    value[0] ^= 1; fs.writeSync(fd, value, 0, 1, 0);
  } finally { fs.closeSync(fd); }
}
test('plan is read-only; apply/check/reapply/restore preserve a complete original backup', () => {
  const f = fixture('lifecycle'); configure(f); patch(f, '--plan');
  assert.equal(sha(fs.readFileSync(f.target)), originalHash);
  patch(f, '--apply'); patch(f, '--check');
  const state = read(path.join(f.work, 'private/gateway-key-state.json'));
  const modified = fs.readFileSync(f.target);
  assert.notEqual(sha(modified), originalHash);
  assert.equal(sha(fs.readFileSync(state.backup)), originalHash);
  // Assert no bytes outside the three intended intervals changed.
  let cursor = 0;
  for (const chunk of [...state.chunks].sort((a,b) => a.offset-b.offset)) {
    assert.ok(original.subarray(cursor, chunk.offset).equals(modified.subarray(cursor, chunk.offset)));
    cursor = chunk.offset + chunk.length;
  }
  assert.ok(original.subarray(cursor).equals(modified.subarray(cursor)));
  patch(f, '--apply'); assert.equal(sha(fs.readFileSync(f.target)), sha(modified));
  patch(f, '--restore'); patch(f, '--restore');
  assert.equal(sha(fs.readFileSync(f.target)), originalHash);
  patch(f, '--plan'); patch(f, '--apply'); patch(f, '--check'); patch(f, '--restore');
});
test('unknown client version fails before patching or making a false original backup', () => {
  const f = fixture('unknown'); configure(f); mutate(f.target);
  const before = sha(fs.readFileSync(f.target));
  patch(f, '--plan', /Unsupported client metadata/);
  assert.equal(sha(fs.readFileSync(f.target)), before);
  assert.equal(fs.existsSync(path.join(f.work, 'private/original-global-metadata.dat')), false);
});
test('stale replacement plan is rejected without modifying the client', () => {
  const f = fixture('stale'); configure(f); patch(f, '--plan');
  const planFile = path.join(f.work, 'gateway-key-plan.json');
  const plan = read(planFile); plan.patchedSha256 = 'stale'; put(planFile, JSON.stringify(plan));
  patch(f, '--apply', /Plan changed/);
  assert.equal(sha(fs.readFileSync(f.target)), originalHash);
});
test('corrupt backup cannot overwrite a working patched client', () => {
  const f = applied('backup'); const before = sha(fs.readFileSync(f.target));
  mutate(read(path.join(f.work, 'private/gateway-key-state.json')).backup);
  patch(f, '--restore', /Backup hash mismatch/);
  assert.equal(sha(fs.readFileSync(f.target)), before);
});
test('restore refuses to overwrite a client changed after setup', () => {
  const f = applied('changed'); mutate(f.target); const before = sha(fs.readFileSync(f.target));
  patch(f, '--restore', /Client changed after patch/);
  assert.equal(sha(fs.readFileSync(f.target)), before);
});
test('public-key drift is detected by both client check and configuration', () => {
  const f = applied('key-drift');
  const other = crypto.generateKeyPairSync('rsa', {modulusLength:4096, publicKeyEncoding:{type:'spki',format:'pem'}, privateKeyEncoding:{type:'pkcs8',format:'pem'}});
  put(path.join(f.work, 'server/Config/GatewayPublicKey.pem'), other.publicKey);
  patch(f, '--check', /do not match/);
  configure(f, /Gateway public key changed/);
});
test('reconfiguration preserves local keys, selected account and database while packaging all four resources', () => {
  const f = fixture('repeat-config'); configure(f);
  const keys = ['GatewayPublicKey.pem','GatewayPrivateKey.pem'].map(name => path.join(f.work, 'server/Config', name));
  const keyHashes = keys.map(file => sha(fs.readFileSync(file)));
  const configFile = path.join(f.work, 'server/Config/Config.json');
  const config = read(configFile); config.ServerConfiguration.SelectedAccountId = 73;
  put(configFile, JSON.stringify(config));
  const db = path.join(f.work, 'server/shittim.sqlite3'); put(db, 'existing account database sentinel');
  configure(f);
  assert.deepEqual(keys.map(file => sha(fs.readFileSync(file))), keyHashes);
  assert.equal(read(configFile).ServerConfiguration.SelectedAccountId, 73);
  assert.equal(fs.readFileSync(db, 'utf8'), 'existing account database sentinel');
  for (const relative of resources) {
    const input = path.join(f.game, 'BlueArchive_Data/StreamingAssets/PUB/Resource', relative);
    const output = path.join(f.work, 'server/Resources/Custom', path.basename(relative));
    assert.equal(sha(fs.readFileSync(output)), sha(fs.readFileSync(input)));
  }
});
test('incomplete resource set cannot produce a successful preparation marker', () => {
  const f = fixture('incomplete');
  put(path.join(f.game, 'BlueArchive_Data/StreamingAssets/PUB/Resource', resources[3]), Buffer.alloc(0));
  configure(f, /Missing or incomplete game resource/);
  assert.equal(fs.existsSync(path.join(f.work, 'prepared.json')), false);
});
