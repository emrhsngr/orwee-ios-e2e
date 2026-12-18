"""QA 1176 (lead 1213): cut the network of the iOS simulator in the middle of a Maestro flow.

Maestro's setAirplaneMode works on Android only, and the simulator uses the Mac's own network. The simulator resolves
names through the Mac, so pointing the app's API hosts at nowhere in /etc/hosts is "no internet" for the app (and for
nothing else on the runner). This small server, started before the flows with sudo (the macOS runners of
ios-sim-e2e.yml have passwordless sudo), switches it; a flow calls it with Maestro's JavaScript http:

  - runScript: ag-kes.js      # api.orwee.ai / business.orwee.ai unreachable
  - runScript: ag-ac.js       # back

  sudo python3 ag_anahtari.py &        (port 8799 on 127.0.0.1 only; always restores /etc/hosts on exit)

Covers the iOS rows that said "simülatörde ağ kesilemez": K16, U83, G151, I46, I54, I66 (the same steps as the
Android flows, AGSIZ-BASLA / AGSIZ-BITTI markers).

Also (lead 1213, Y-G153): GET /push?kind=<notification kind> drops a notification on the booted simulator with
`xcrun simctl push` (data {"kind": …} like the app's own notes, lib/notifications.ts notificationRoute), so a flow can
tap it: - runScript: {file: bildirim.js, env: {KIND: weighIn}}
"""
import atexit
import http.server
import json
import os
import subprocess
import tempfile
import urllib.parse

HOSTS = '/etc/hosts'
NAMES = ('api.orwee.ai', 'business.orwee.ai')
MARK = '# orwee-qa-agsiz'
original = open(HOSTS, encoding='utf-8').read()


def flush() -> None:
    subprocess.run(['dscacheutil', '-flushcache'], check=False)
    subprocess.run(['killall', '-HUP', 'mDNSResponder'], check=False)


def write(cut: bool) -> None:
    lines = [l for l in open(HOSTS, encoding='utf-8').read().splitlines() if MARK not in l]
    if cut:
        lines += [f'0.0.0.0 {n} {MARK}' for n in NAMES] + [f'::0 {n} {MARK}' for n in NAMES]
    with open(HOSTS, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    flush()


def restore() -> None:
    with open(HOSTS, 'w', encoding='utf-8') as fh:
        fh.write(original)
    flush()


atexit.register(restore)


BUNDLE = os.environ.get('BUNDLE', 'ai.orwee.app')


def push(kind: str) -> int:
    payload = {'aps': {'alert': {'title': 'Orwee', 'body': 'QA bildirim'}, 'sound': 'default'},
               'body': {'kind': kind}, 'kind': kind}
    with tempfile.NamedTemporaryFile('w', suffix='.apns', delete=False, encoding='utf-8') as fh:
        json.dump(payload, fh)
    try:
        return subprocess.run(['xcrun', 'simctl', 'push', 'booted', BUNDLE, fh.name], check=False).returncode
    finally:
        os.unlink(fh.name)


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlparse(self.path)
        if url.path in ('/off', '/on'):
            write(url.path == '/off')
            self.send_response(200)
        elif url.path == '/push':
            kind = (urllib.parse.parse_qs(url.query).get('kind') or ['weighIn'])[0]
            self.send_response(200 if kind.isalnum() and push(kind) == 0 else 500)
        else:
            self.send_response(404)
        self.end_headers()

    def log_message(self, *args):
        pass


try:
    http.server.HTTPServer(('127.0.0.1', 8799), Handler).serve_forever()
finally:
    restore()
