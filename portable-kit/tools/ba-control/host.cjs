'use strict';
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');

// Bind before attaching. A failed agent must release both its attachment and port.
async function createHost({directory, connect, port = 47834, onClosed = () => {}}) {
  fs.mkdirSync(directory, {recursive: true});
  const sessionFile = path.join(directory, 'session.json');
  const token = crypto.randomBytes(32).toString('hex');
  let bridge, ready = false, closing;
  const allowed = new Set(['info', 'state', 'display', 'syncdisplay', 'graphics', 'renderstate', 'inputstate', 'ui', 'texts', 'schema', 'runtimedata',
    'background', 'click', 'pointer', 'battle', 'inspect', 'release', 'events', 'project', 'roster', 'settext', 'simulation', 'inputaudit', 'closewebnotice', 'cardlayout']);
  const server = http.createServer(async (req, res) => {
    res.setHeader('Content-Type', 'application/json');
    if (req.method !== 'POST' || req.url !== '/rpc' || req.headers.authorization !== 'Bearer ' + token) {
      res.writeHead(403);
      return res.end(JSON.stringify({ok: false, error: {code: 'UNAUTHORIZED'}}));
    }
    try {
      let body = '';
      for await (const chunk of req) {
        body += chunk;
        if (Buffer.byteLength(body) > 1024 * 1024) throw Error('REQUEST_TOO_LARGE');
      }
      const {method, args = []} = JSON.parse(body);
      if (!Array.isArray(args)) throw Error('ARGS_MUST_BE_ARRAY');
      if (method === 'stop') {
        res.end(JSON.stringify({ok: true, result: {stopping: true}}));
        setImmediate(close);
        return;
      }
      if (!ready || closing) throw Error('BRIDGE_NOT_READY');
      if (!allowed.has(method)) throw Error('UNKNOWN_COMMAND');
      const result = await bridge.call(method, args);
      res.end(JSON.stringify({ok: true, result}));
    } catch (e) {
      fs.appendFileSync(path.join(directory, 'rpc-errors.jsonl'), JSON.stringify({at: new Date().toISOString(), stack: e.stack}) + '\n');
      res.writeHead(400);
      res.end(JSON.stringify({ok: false, error: {code: String(e.message).split(' ')[0], message: e.message}}));
    }
  });
  server.requestTimeout = 20000;
  server.headersTimeout = 10000;
  async function close() {
    if (closing) return closing;
    ready = false;
    closing = (async () => {
      // The native adapter owns cleanup even when loading was only partly successful.
      try { if (bridge) await bridge.close(); } finally {
        if (server.listening) {
          server.closeAllConnections();
          await new Promise(resolve => server.close(resolve));
        }
        try {
          if (JSON.parse(fs.readFileSync(sessionFile, 'utf8')).token === token) fs.unlinkSync(sessionFile);
        } catch (e) { if (e.code !== 'ENOENT') fs.appendFileSync(path.join(directory, 'cleanup-errors.log'), String(e) + '\n'); }
        onClosed();
      }
    })();
    return closing;
  }
  try {
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.listen(port, '127.0.0.1', resolve);
    });
    bridge = await connect();
    const info = await bridge.call('info', []);
    if (bridge.onDetached) bridge.onDetached(close);
    const state = {url: 'http://127.0.0.1:' + server.address().port, token,
      daemonPid: process.pid, gamePid: info.pid, schemaVersion: 1};
    fs.writeFileSync(sessionFile + '.tmp', JSON.stringify(state), {mode: 0o600});
    fs.renameSync(sessionFile + '.tmp', sessionFile);
    ready = true;
    return {close, gamePid: info.pid, daemonPid: process.pid, url: state.url};
  } catch (e) {
    await close();
    if (e.code === 'EADDRINUSE') throw Error('CONTROL_PORT_BUSY another bridge or application owns 127.0.0.1:' + port);
    throw e;
  }
}
module.exports = {createHost};
