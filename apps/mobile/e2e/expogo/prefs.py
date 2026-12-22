"""Expo Go's own developer-menu settings on the booted simulator (run.sh starts it; a flow calls it through prefs.js
after every clearState, Expo Go stopped): the first-run "This is the developer menu" sheet marked as seen and the
floating gear ("Tools button") off — it sits on the top-right corner where the app and the iOS pickers have buttons.
Keys: expo/expo apps/expo-go/ios/Exponent/DevMenu/DevMenuPreferences.swift (UserDefaults.standard).
    python3 prefs.py <udid>      (127.0.0.1:8798 only)
"""
import http.server
import subprocess
import sys

UDID = sys.argv[1]
KEYS = (('EXDevMenuIsOnboardingFinished', 'YES'), ('EXDevMenuShowFloatingActionButton', 'NO'))


def write() -> bool:
    ok = True
    for k, v in KEYS:
        r = subprocess.run(['xcrun', 'simctl', 'spawn', UDID, 'defaults', 'write', 'host.exp.Exponent', k, '-bool', v],
                           check=False, capture_output=True)
        ok = ok and r.returncode == 0
    return ok


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        ok = write() if self.path.startswith('/prefs') else False
        self.send_response(200 if ok else 500)
        self.end_headers()
        self.wfile.write(b'ok' if ok else b'fail')

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    write()
    http.server.HTTPServer(('127.0.0.1', 8798), H).serve_forever()
