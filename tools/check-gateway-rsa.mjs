import fs from 'node:fs';
import assert from 'node:assert/strict';
import {gzipSync, crc32} from 'node:zlib';
import {publicEncrypt, randomBytes, verify, createDecipheriv} from 'node:crypto';

const root = 'E:/bawork';
const publicKey = fs.readFileSync(root + '/runtime/server/Config/GatewayPublicKey.pem', 'utf8');
const source = fs.readFileSync(root + '/Shittim-Server/Shittim-Server/Services/ClientMetadataPatchService.cs', 'utf8');
const literal = source.match(/private const string OfficialGatewayPublicKeyPem =([\s\S]*?);/)[1];
const originalKey = [...literal.matchAll(/"(?:[^"\\]|\\.)*"/g)].map(x => JSON.parse(x[0])).join('');
const checks = [];
async function request(key, protocol, aesKey, aesIv) {
  const clear = Buffer.from(JSON.stringify({Protocol: protocol,
    ClientGeneratedKey: aesKey.toString('base64'), ClientGeneratedIV: aesIv.toString('base64')}));
  const encrypted = publicEncrypt({key, oaepHash: 'sha1'}, clear);
  assert.equal(encrypted.length, 512);
  const header = Buffer.alloc(10);
  header.writeUInt32LE(crc32(clear), 0);
  header.writeInt32LE(protocol, 4);
  const length = Buffer.alloc(4);
  length.writeInt32LE(encrypted.length);
  const body = Buffer.concat([length, gzipSync(encrypted)]);
  for (let i = 0; i < body.length; i++) body[i] ^= 0xd9;
  const form = new FormData();
  form.set('mx', new Blob([header, body]), 'request.bin');
  const response = await fetch('http://127.0.0.1:5000/api/gateway', {
    method: 'POST', body: form, signal: AbortSignal.timeout(15000)
  });
  assert.equal(response.status, 200);
  const envelope = await response.json();
  return {protocol: envelope.protocol, packet: typeof envelope.packet === 'string' ? JSON.parse(envelope.packet) : envelope.packet};
}
async function check(name, run) {
  try { await run(); checks.push({name, passed: true}); }
  catch { checks.push({name, passed: false}); }
}
for (const [protocol, name] of [[50001, 'Queuing_GetCryptoKeys'], [50002, 'Queuing_GetAuthTicket']]) {
  await check('Matching local RSA key: ' + name, async () => {
    const key = randomBytes(16), iv = randomBytes(16);
    const result = await request(publicKey, protocol, key, iv);
    assert.equal(result.protocol, name);
    for (const suffix of ['Key', 'IV']) {
      const encrypted = Buffer.from(result.packet['Encrypted' + suffix], 'base64');
      assert.ok(verify('sha1', encrypted, publicKey, Buffer.from(result.packet['Signed' + suffix], 'base64')));
      const decipher = createDecipheriv('aes-128-cbc', key, iv);
      const plain = Buffer.concat([decipher.update(encrypted), decipher.final()]).toString('utf8');
      assert.equal(Buffer.from(plain, 'base64').length, 16);
    }
    const decipher = createDecipheriv('aes-128-cbc', key, iv);
    const encrypted = Buffer.from(result.packet.EncryptedSqlCipherKey, 'base64');
    const plain = Buffer.concat([decipher.update(encrypted), decipher.final()]).toString('utf8');
    const expected = fs.readFileSync(root + '/analysis/private/exceldb-key.txt', 'utf8').trim();
    assert.equal(Buffer.from(plain, 'base64').toString('hex').toLowerCase(), expected.toLowerCase());
  });
}
await check('Original client public key: reproduces application error 500', async () => {
  const result = await request(originalKey, 50002, randomBytes(16), randomBytes(16));
  assert.equal(result.protocol, 'Error');
  assert.equal(result.packet.ErrorCode, 500);
});
const report = {checkedAt: new Date().toISOString(),
  scope: 'Synthetic loopback RSA handshake and response signature/AES checks. No real client authentication or gameplay.',
  checks, clientFilesModified: false, clientLoginPassed: false, battleCompleted: false};
fs.writeFileSync(root + '/runtime/gateway-rsa-checks.json', JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
if (checks.some(x => !x.passed)) process.exitCode = 1;
