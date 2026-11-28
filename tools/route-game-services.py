"""Route only the game's service endpoints to the local test server.

No binary patches, response stubs, Steam changes, or security-service overrides.
Only method, hostname, path (without query), and HTTP status are logged.
"""
import re
from urllib.parse import urlsplit
from mitmproxy import ctx, http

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
    port = 5100 if flow.request.port == 5100 else 5000
    flow.request.scheme = 'http'
    flow.request.host = '127.0.0.1'
    flow.request.port = port

def response(flow: http.HTTPFlow):
    if 'local_route' in flow.metadata:
        print(f"[RESULT] {flow.metadata['local_route']} {flow.response.status_code}", flush=True)

def error(flow: http.HTTPFlow):
    if 'local_route' in flow.metadata:
        print('[ERROR] ' + flow.metadata['local_route'], flush=True)
