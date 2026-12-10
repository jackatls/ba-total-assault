// Same three-chunk replacement as upstream; full backup and hash-checked restore.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const root = path.resolve(__dirname, '..');
const work = path.join(root, '.local');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
const sha = data => crypto.createHash('sha256').update(data).digest('hex');
const normalize = pem => pem.replace(/\r\n?/g, '\n').trimEnd();
const install = read(path.join(work, 'install.json'));
const target = path.join(install.gameDirectory, 'BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat');
const statePath = path.join(work, 'private/gateway-key-state.json');
const planPath = path.join(work, 'gateway-key-plan.json');
const {identifyMetadata} = require('./client-build.cjs');
const mode = process.argv[2] || '--plan';
const current = fs.readFileSync(target);
const state = fs.existsSync(statePath) ? read(statePath) : null;
const {originalSha256: expected, version: clientVersion} = identifyMetadata(sha(current), target, state);
if (mode === '--restore') {
  if (!state) { console.log('No patch state; nothing to restore.'); process.exit(0); }
  if (path.resolve(state.target) !== path.resolve(target)) throw Error('Restore target changed.');
  const original = fs.readFileSync(state.backup);
  if (sha(original) !== expected || state.originalSha256 !== expected) throw Error('Backup hash mismatch.');
  if (sha(current) !== expected) {
    if (sha(current) !== state.patchedSha256) throw Error('Client changed after patch; refusing to overwrite it.');
    fs.writeFileSync(target, original);
  }
  if (sha(fs.readFileSync(target)) !== expected) throw Error('Restore verification failed.');
  console.log('Original metadata restored and verified.');
  process.exit(0);
}
if (!['--plan', '--apply', '--check'].includes(mode)) throw Error('Use --plan, --apply, --check or --restore.');
const local = normalize(fs.readFileSync(path.join(work, 'server/Config/GatewayPublicKey.pem'), 'utf8'));
const publicKeySha256 = sha(local);
if (state && sha(current) === state.patchedSha256 && path.resolve(state.target) === path.resolve(target)) {
  if (state.publicKeySha256 !== publicKeySha256) throw Error('Patched client and server public key do not match.');
  console.log('Client metadata matches this server public key.');
  process.exit(0);
}
if (mode === '--check') throw Error('Client public-key adaptation is missing or has changed.');
if (sha(current) !== expected) throw Error('Client metadata does not match its registered Steam version.');
const source = fs.readFileSync(path.join(work, 'source/Shittim-Server/Services/ClientMetadataPatchService.cs'), 'utf8');
const literal = source.match(/private const string OfficialGatewayPublicKeyPem =([\s\S]*?);/);
if (!literal) throw Error('Pinned upstream key definition missing.');
const official = normalize([...literal[1].matchAll(/"(?:[^"\\]|\\.)*"/g)].map(x => JSON.parse(x[0])).join(''));
for (const key of [official, local]) {
  if (Buffer.byteLength(key, 'ascii') !== 799 || crypto.createPublicKey(key).asymmetricKeyDetails.modulusLength !== 4096) throw Error('Unexpected RSA-4096 public-key layout.');
}
const patched = Buffer.from(current);
let start = 0;
const chunks = [272, 272, 255].map(length => {
  const from = Buffer.from(official, 'ascii').subarray(start, start + length);
  const to = Buffer.from(local, 'ascii').subarray(start, start + length);
  start += length;
  const offset = current.indexOf(from);
  if (offset < 0 || current.indexOf(from, offset + 1) !== -1) throw Error('Key chunk missing or ambiguous.');
  to.copy(patched, offset);
  return {offset, length};
});
const backup = path.join(work, clientVersion === '1.96.480345' ? 'private/original-global-metadata.dat' :
  'private/original-global-metadata-'+clientVersion+'.dat');
const plan = {target, backup, clientVersion, originalSha256:expected, patchedSha256:sha(patched), publicKeySha256, chunks};
if (mode === '--plan') {
  fs.writeFileSync(planPath, JSON.stringify(plan, null, 2));
  console.log(JSON.stringify(plan, null, 2));
  process.exit(0);
}
if (JSON.stringify(read(planPath)) !== JSON.stringify(plan)) throw Error('Plan changed; run --plan again.');
fs.mkdirSync(path.dirname(backup), {recursive:true});
if (fs.existsSync(backup)) {
  if (sha(fs.readFileSync(backup)) !== expected) throw Error('Existing backup hash mismatch.');
} else fs.writeFileSync(backup, current, {flag:'wx'});
if (state && state.originalSha256 !== expected) {
  const previousState = path.join(work, 'private/gateway-key-state-'+state.originalSha256+'.json');
  if (!fs.existsSync(previousState)) fs.writeFileSync(previousState, JSON.stringify(state, null, 2), {flag:'wx'});
}
fs.writeFileSync(statePath, JSON.stringify(plan, null, 2));
try {
  const fd = fs.openSync(target, 'r+');
  try {
    for (const c of chunks) fs.writeSync(fd, patched, c.offset, c.length, c.offset);
    fs.fsyncSync(fd);
  } finally { fs.closeSync(fd); }
  if (sha(fs.readFileSync(target)) !== plan.patchedSha256) throw Error('Patch verification failed.');
} catch (error) { fs.writeFileSync(target, current); throw error; }
console.log('Three public-key chunks applied; full original backup retained.');
