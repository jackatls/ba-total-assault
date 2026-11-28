// Apply the upstream ClientMetadataPatchService's three-chunk gateway public-key
// replacement, with an additional full-file backup and hash-checked rollback.
const fs = require('node:fs');
const crypto = require('node:crypto');
const path = require('node:path');
const root = 'E:/bawork';
const target = 'E:/Dolagame/Steam/steamapps/common/BlueArchive/BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat';
const statePath = root + '/runtime/gateway-key-state.json';
const sha = data => crypto.createHash('sha256').update(data).digest('hex');
const normalize = pem => pem.replace(/\r\n?/g, '\n').replace(/\n+$/, '');
const source = fs.readFileSync(root + '/Shittim-Server/Shittim-Server/Services/ClientMetadataPatchService.cs', 'utf8');
const literal = source.match(/private const string OfficialGatewayPublicKeyPem =([\s\S]*?);/)[1];
const official = normalize([...literal.matchAll(/"(?:[^"\\]|\\.)*"/g)].map(x => JSON.parse(x[0])).join(''));
const local = normalize(fs.readFileSync(root + '/runtime/server/Config/GatewayPublicKey.pem', 'utf8'));
for (const key of [official, local]) {
  if (Buffer.byteLength(key, 'ascii') !== 799) throw new Error('Unexpected public key layout');
  if (crypto.createPublicKey(key).asymmetricKeyDetails.modulusLength !== 4096) throw new Error('Expected RSA-4096');
}
const mode = process.argv[2] || '--plan';
if (mode === '--restore') {
  const state = JSON.parse(fs.readFileSync(statePath, 'utf8'));
  if (state.target !== target) throw new Error('Unexpected restore target');
  const current = fs.readFileSync(target), original = fs.readFileSync(state.backup);
  if (sha(original) !== state.originalSha256) throw new Error('Backup hash mismatch');
  if (sha(current) === state.originalSha256) { console.log('Original metadata already restored'); process.exit(0); }
  if (sha(current) !== state.patchedSha256) throw new Error('Client changed since patch; refusing restore');
  fs.writeFileSync(target, original);
  if (sha(fs.readFileSync(target)) !== state.originalSha256) throw new Error('Restore verification failed');
  console.log(JSON.stringify({restored:true,sha256:state.originalSha256}));
  process.exit(0);
}
if (!['--plan', '--apply'].includes(mode)) throw new Error('Use --plan, --apply or --restore');
const original = fs.readFileSync(target);
const patched = Buffer.from(original);
let start = 0;
const chunks = [272, 272, 255].map(length => {
  const from = Buffer.from(official, 'ascii').subarray(start, start + length);
  const to = Buffer.from(local, 'ascii').subarray(start, start + length);
  start += length;
  const offset = original.indexOf(from);
  if (offset < 0 || original.indexOf(from, offset + 1) !== -1) throw new Error('Official key chunk missing or ambiguous; no changes made');
  to.copy(patched, offset);
  return {offset, length};
});
const originalSha256 = sha(original), patchedSha256 = sha(patched);
const backup = root + '/analysis/private/gateway-key-backup-' + originalSha256 + '.dat';
const plan = {target, backup, originalSha256, patchedSha256, bytes:original.length, chunks,
  scope:'Three gateway public-key chunks only; normal Steam startup; no GameAssembly or SDK binary changes'};
if (mode === '--plan') {
  fs.writeFileSync(root + '/runtime/gateway-key-plan.json', JSON.stringify(plan, null, 2));
  console.log(JSON.stringify(plan, null, 2));
  process.exit(0);
}
const reviewed = JSON.parse(fs.readFileSync(root + '/runtime/gateway-key-plan.json', 'utf8'));
if (JSON.stringify(reviewed) !== JSON.stringify(plan)) throw new Error('Plan changed; review the new plan before applying');
fs.mkdirSync(path.dirname(backup), {recursive:true});
if (fs.existsSync(backup)) {
  if (sha(fs.readFileSync(backup)) !== originalSha256) throw new Error('Existing backup hash mismatch');
} else fs.writeFileSync(backup, original, {flag:'wx'});
fs.writeFileSync(statePath, JSON.stringify({...plan, appliedAt:new Date().toISOString()}, null, 2));
try {
  const fd = fs.openSync(target, 'r+');
  try { for (const c of chunks) fs.writeSync(fd, patched, c.offset, c.length, c.offset); fs.fsyncSync(fd); }
  finally { fs.closeSync(fd); }
  if (sha(fs.readFileSync(target)) !== patchedSha256) throw new Error('Patched file verification failed');
} catch (error) {
  fs.writeFileSync(target, original);
  throw error;
}
console.log(JSON.stringify({applied:true,...plan}, null, 2));
