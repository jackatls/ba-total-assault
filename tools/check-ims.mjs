import fs from 'node:fs';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';

const base = 'http://127.0.0.1:5000';
const checks = [];
async function request(route, method = 'GET', headers = {}, body) {
  const response = await fetch(base + route, {
    method, headers: {...headers, ...(body ? {'content-type': 'application/json'} : {})},
    body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(10000)
  });
  assert.equal(response.status, 200, route + ' HTTP status');
  return response.json();
}
async function check(name, action) {
  try { await action(); checks.push({name, passed: true}); }
  catch { checks.push({name, passed: false}); }
}
// Synthetic local identity only. Reports deliberately omit credentials and response bodies.
const user = 'fixture-steam-user';
const login = await request('/ias/live/public/v2/login/link', 'POST', {}, {
  gid: '2079', link_platform_type: 'STEAM', link_platform_user_id: user,
  link_platform_token: 'fixture-' + randomUUID()
});
const guid = login.links[0].guid;
const cases = [
  ['GET', '/ims/public/v1/link/account/platform/primary', 'web-header'],
  ['POST', '/ims/public/v1/v1/link/account/platform/primary', 'web-body'],
  ['GET', '/ims/public', 'ticket'],
  ['GET', '/ims/public/v1/link/account/platform/primary', 'ticket'],
  ['POST', '/ias/live/public/v1/link/account/platform/primary', 'web-query'],
  ['GET', '/ias/live/public/v1/link/verify/account', 'ticket'],
  ['POST', '/ias/live/public/v1/link/verify/account', 'web-body']
];
for (const [method, route, credential] of cases) {
  await check(`${method} ${route} (${credential})`, async () => {
    const headers = credential === 'ticket' ? {'x-ias-ticket': login.ticket}
      : credential === 'web-header' ? {'x-ias-web-token': login.web_token} : {};
    const path = route + (credential === 'web-query' ? '?web_token=' + encodeURIComponent(login.web_token) : '');
    const result = await request(path, method, headers, credential === 'web-body' ? {web_token: login.web_token} : undefined);
    assert.equal(result.primary_platform_user_id, user);
    assert.equal(result.primary_platform_type, 'STEAM');
    assert.equal(result.primary_platform_guid, guid);
    if (route.includes('/verify/')) { assert.equal(result.is_valid, true); return; }
    assert.equal(result.local_session_user_id, user);
    assert.equal(result.guid, guid);
    assert.equal(result.web_token, login.web_token);
    assert.equal(result.ticket, login.ticket);
  });
}
await check('Issue ticket and game token retains primary GUID', async () => {
  const ticket = await request('/ias/live/public/v3/issue/ticket/by-web-token', 'POST', {}, {web_token: login.web_token});
  assert.equal(ticket.ticket, login.ticket);
  const result = await request('/ias/live/public/v1/issue/game-token/by-ticket', 'POST', {'x-ias-ticket': ticket.ticket});
  assert.equal(result.guid, guid);
  assert.equal(result.error_code, 0);
  assert.equal(typeof result.game_token, 'string');
  assert.ok(result.game_token.length > 0);
});
const report = {checkedAt: new Date().toISOString(), scope: 'Synthetic local IAS/IMS HTTP identity continuity; no Steam authentication or client gameplay tested', checks};
fs.writeFileSync('E:/bawork/runtime/ims-checks.json', JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
if (checks.some(x => !x.passed)) process.exitCode = 1;
