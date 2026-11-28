"""Route only the game's service endpoints to the local test server.

No binary patches, response stubs, Steam changes, or security-service overrides.
Only method, hostname, path (without query), and HTTP status are logged.
"""
import re
import json
from urllib.parse import urlsplit
from mitmproxy import ctx, http

session_shape = {}

def tls_clienthello(data):
    host = data.client_hello.sni
    if host and host not in HOSTS:
        print('[TLS-HOST] ' + host, flush=True)

def diagnostic_events(value, depth=0):
    if depth > 6:
        return []
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            if re.search(r'(event|error|reason|message|result|code)', key, re.I) and isinstance(item, (str, int, bool)):
                text = str(item)
                if len(text) < 240 and not re.search(r'(token|ticket|session|cookie|authorization)', text, re.I):
                    text = re.sub(r'[A-Za-z0-9+/_=-]{28,}', '[redacted]', text)
                    found.append([key, text])
            found.extend(diagnostic_events(item, depth+1))
    elif isinstance(value, list):
        for item in value[:30]:
            found.extend(diagnostic_events(item, depth+1))
    return found[:35]

HOSTS = {
    'platform.gamescale.nexon.com', 'public.api.nexon.com',
    'sandbox.api.nexon.com', 'signin.nexon.com', 'pre-signin.nexon.com',
    'test-signin.nexon.com', 'dev-signin.nexon.com', 'config.na.nexon.com',
    'gtable.inface.nexon.com', 'test-gtable.inface.nexon.com',
    'dev-gtable.inface.nexon.com', 'd2vaidpni345rp.cloudfront.net',
    *('nxm-' + region + '-bagl.nexon.com' for region in ('eu', 'ios', 'kr', 'tw', 'th', 'or')),
}

def load(loader):
    # Tunnel every other TLS destination without decrypting it.
    ctx.options.allow_hosts = [r'^' + re.escape(host) + r'(?::[0-9]+)?$' for host in HOSTS]

def request(flow: http.HTTPFlow):
    host = flow.request.pretty_host.lower()
    if host not in HOSTS:
        return
    path = urlsplit(flow.request.url).path
    if host == 'd2vaidpni345rp.cloudfront.net' and not (
        '/server_config/' in path or (path.endswith('.json') and '_Live' in path)
    ):
        return
    flow.metadata['local_route'] = f'{flow.request.method} {host}{path}'
    print('[LOCAL] ' + flow.metadata['local_route'], flush=True)
    if '/stream-processor-proxy/' in path:
        try:
            payload = json.loads(flow.request.get_text(strict=False))
            print('[SDK-EVENT] ' + json.dumps(diagnostic_events(payload)), flush=True)
        except (ValueError, TypeError):
            events = []
            for line in flow.request.get_text(strict=False).splitlines()[:30]:
                try:
                    events.extend(diagnostic_events(json.loads(line)))
                except (ValueError, TypeError):
                    pass
            print('[SDK-EVENT-LINES] ' + json.dumps(events[:60]), flush=True)
    if path.endswith(('signInWithTicket.nx', '/issue/game-token/by-ticket')):
        try:
            body = json.loads(flow.request.get_text(strict=False))
            fields = sorted(body.keys()) if isinstance(body, dict) else [type(body).__name__]
        except (ValueError, TypeError):
            fields = ['non-json']
        print('[SHAPE] ' + path + ' ' + json.dumps({'fields':fields, 'contentType':flow.request.headers.get('content-type',''), 'bodyLength':len(flow.request.content or b'')}, ensure_ascii=True), flush=True)
    port = 5100 if flow.request.port == 5100 else 5000
    flow.request.scheme = 'http'
    flow.request.host = '127.0.0.1'
    flow.request.port = port

def response(flow: http.HTTPFlow):
    if 'local_route' in flow.metadata:
        print(f"[RESULT] {flow.metadata['local_route']} {flow.response.status_code}", flush=True)
        path = urlsplit(flow.request.url).path
        try:
            body = json.loads(flow.response.get_text(strict=False))
            if path.endswith('/login/link'):
                session_shape['login_guid'] = body['links'][0]['guid']
            elif path.endswith('signInWithTicket.nx'):
                session_shape['toy_guid'] = body['result']['guid']
                print('[IDENTITY] toyMatchesLogin=' + str(session_shape.get('login_guid') == session_shape['toy_guid']), flush=True)
            elif path.endswith('/issue/game-token/by-ticket'):
                print('[IDENTITY] gameTokenMatchesToy=' + str(body.get('guid') == session_shape.get('toy_guid')), flush=True)
        except (ValueError, TypeError, KeyError, IndexError):
            pass

def error(flow: http.HTTPFlow):
    if 'local_route' in flow.metadata:
        print('[ERROR] ' + flow.metadata['local_route'], flush=True)
