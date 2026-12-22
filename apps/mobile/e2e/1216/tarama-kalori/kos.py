"""
QA 1216 tarama-kalori — step driver for the Android scan / calorie checks (Expo Go + Maestro on the emulator gcp-android
assigned in docs/qa/1216/HAVUZ.md). Each step is its own Maestro call so the screen can be read (the view hierarchy)
between steps and compared with the value computed beforehand (referans.ts = the app's own data, packages/core).

  python kos.py init  <serial> <metro-port>      # Expo Go cleared, tr-TR, a new qa<12 hex>@<mail.tm> inbox → .durum.json
  python kos.py foto  <file>                      # the photo of the next scan pushed to Pictures as the newest picture
  python kos.py akis  <flow> [KEY=VAL ...]        # android/<flow>.yaml with METRO / EMAIL / MAILPW / SHOT + the given env
  python kos.py oku   <tag>                       # the screen's texts (id · text · a11y) → dump/<tag>.txt, printed
  python kos.py db    <tag>                       # (root emulators) the log_entries rows of the app's SQLite → dump/<tag>-db.json

Screenshots land in docs/qa/1216/tarama-kalori/kareler/ (step-named). Paid scans are counted by the caller (RAPOR.md).
Env: ADB, MAESTRO, JAVA_HOME as in e2e/1176/android/run_1176_android.py.
"""
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
OUT = ROOT / 'docs/qa/1216/tarama-kalori'
KARE, DUMP = OUT / 'kareler', OUT / 'dump'
STATE = HERE / '.durum.json'
SHORT = Path(os.environ.get('MAESTRO_OUT', 'C:/m1216t'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'
MAILTM = 'https://api.mail.tm'


def state() -> dict:
    return json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}


def adb(*a: str, check: bool = False) -> str:
    st = state()
    r = subprocess.run([ADB, '-s', st['serial'], *a], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if check and r.returncode:
        sys.exit(f'adb {a}: {r.stderr}')
    return r.stdout


def mailtm(method: str, path: str, body: dict | None = None, token: str | None = None):
    req = urllib.request.Request(MAILTM + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header('Content-Type', 'application/json')
    req.add_header('User-Agent', 'qa-client')
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


def init(serial: str, port: str) -> None:
    domain = mailtm('GET', '/domains')['hydra:member'][0]['domain']
    address, password = f'qa{secrets.token_hex(6)}@{domain}', secrets.token_urlsafe(12)
    mailtm('POST', '/accounts', {'address': address, 'password': password})
    STATE.write_text(json.dumps({'serial': serial, 'port': port, 'email': address, 'pw': password, 'adim': 0}), encoding='utf-8')
    adb('reverse', f'tcp:{port}', f'tcp:{port}')
    adb('shell', 'pm', 'clear', PKG)
    adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR')
    adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable')
    print('inbox', address)


def foto(path: str) -> None:
    src = Path(path)
    name = 'q1216-' + src.name
    adb('push', str(src), f'/sdcard/Pictures/{name}', check=True)
    # adb push keeps the file's mtime: touched so this picture is the newest (the picker opens on Recent)
    adb('shell', 'touch', f'/sdcard/Pictures/{name}')
    adb('shell', 'content', 'call', '--method', 'scan_volume', '--uri', 'content://media', '--arg', 'external_primary')
    time.sleep(2)
    print('foto', name)


def akis(flow: str, kv: list[str]) -> int:
    st = state()
    st['adim'] += 1
    STATE.write_text(json.dumps(st), encoding='utf-8')
    shot = f"{st['adim']:02d}-{Path(flow).stem}"
    extra = dict(x.split('=', 1) for x in kv)
    shot = extra.pop('SHOT', shot)
    shutil.rmtree(SHORT, ignore_errors=True)
    SHORT.mkdir(parents=True)
    env = {**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}
    cmd = [MAESTRO, '--device', st['serial'], 'test', '--test-output-dir', str(SHORT), '--debug-output', str(SHORT / 'dbg'),
           '-e', f"METRO=exp://127.0.0.1:{st['port']}", '-e', f"EMAIL={st['email']}", '-e', f"MAILPW={st['pw']}",
           '-e', f'SHOT={shot}']
    extra.setdefault('MODE', '')
    for k, v in extra.items():
        cmd += ['-e', f'{k}={v}']
    cmd.append(str(HERE / 'android' / f'{flow}.yaml'))
    t0 = time.time()
    r = subprocess.run(cmd, env=env, cwd=str(SHORT), capture_output=True, text=True, encoding='utf-8', errors='replace')
    KARE.mkdir(parents=True, exist_ok=True)
    for f in sorted(SHORT.rglob('*.png')):
        shutil.copy2(f, KARE / f.name)
        print('kare', f.name)
    tail = '\n'.join((r.stdout or '').splitlines()[-25:])
    print(tail)
    print(f'akis {flow} -> {r.returncode} ({time.time() - t0:.0f} sn)')
    return r.returncode


def _walk(node: dict, out: list, depth: int = 0) -> None:
    a = node.get('attributes', {})
    rid = a.get('resource-id', '') or ''
    txt = (a.get('text', '') or '').replace('\n', ' ')
    acc = (a.get('accessibilityText', '') or a.get('content-desc', '') or '').replace('\n', ' ')
    if rid or txt or acc:
        out.append(f"{'  ' * min(depth, 12)}[{rid}] {txt}{'  ⟨' + acc + '⟩' if acc and acc != txt else ''}")
    for c in node.get('children', []) or []:
        _walk(c, out, depth + 1)


def oku(tag: str) -> None:
    st = state()
    r = subprocess.run([MAESTRO, '--device', st['serial'], 'hierarchy'], capture_output=True, text=True, encoding='utf-8', errors='replace',
                       env={**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'})
    raw = r.stdout[r.stdout.find('{'):]
    try:
        tree = json.loads(raw)
    except json.JSONDecodeError:
        sys.exit('hierarchy okunamadı: ' + r.stdout[:400] + r.stderr[:400])
    lines: list[str] = []
    _walk(tree, lines)
    DUMP.mkdir(parents=True, exist_ok=True)
    (DUMP / f'{tag}.txt').write_text('\n'.join(lines), encoding='utf-8')
    print('\n'.join(lines))


def db(tag: str) -> None:
    adb('root')
    time.sleep(2)
    files = adb('shell', 'find', f'/data/data/{PKG}', '-name', '*.db').split()
    rows = {}
    for f in files:
        q = adb('shell', 'sqlite3', '-json', f, "'SELECT id, day, meal, name, grams, totals, created_at FROM log_entries ORDER BY created_at'")
        if q.strip().startswith('['):
            rows[f] = json.loads(q)
    DUMP.mkdir(parents=True, exist_ok=True)
    (DUMP / f'{tag}-db.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(rows, ensure_ascii=False, indent=1)[:4000])


if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'init':
        init(sys.argv[2], sys.argv[3])
    elif c == 'foto':
        foto(sys.argv[2])
    elif c == 'akis':
        sys.exit(akis(sys.argv[2], sys.argv[3:]))
    elif c == 'oku':
        oku(sys.argv[2])
    elif c == 'db':
        db(sys.argv[2])
    else:
        sys.exit(__doc__)
