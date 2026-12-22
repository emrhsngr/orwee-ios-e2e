"""
QA 1216 kilo-hedef-su-rapor (Android, Expo Go): runs kullanim.yaml (+ hedefler.yaml) against a Metro of this worktree,
the way e2e/1176/android/run_1176_android.py does (Expo Go data cleared, tr-TR, a new mail.tm inbox), screenshots to
docs/qa/1216/kilo-hedef-su-rapor/kareler/. With --gun-donumu it instead runs K06 on an app that is already signed in and
has water logged today: clock to 23:59:30, wait past midnight, Ana sayfa's water must be 0 on the new day and the
old day keeps its amount (needs a "Google APIs" image: adb root). The clock is put back in every case.

  python kos.py <serial> <metro-port> [--gun-donumu]
env: Y0 / Y1 (one-row wheel drag in screen %, default 52% / 47.5%), ADB, MAESTRO
"""
import datetime as dt
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = HERE.parents[2]
sys.path.insert(0, str(E2E))
ROOT = HERE.parents[5]
SERIAL, PORT = sys.argv[1], sys.argv[2]
DAY_TURN = '--gun-donumu' in sys.argv
OUT = ROOT / 'docs/qa/1216/kilo-hedef-su-rapor/kareler'
SHORT = Path(os.environ.get('MAESTRO_OUT', 'C:/m1216k'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'
SHOT = 'a'


def adb(*a: str, check: bool = True) -> str:
    r = subprocess.run([ADB, '-s', SERIAL, *a], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if check and r.returncode != 0:
        raise SystemExit(f'adb {" ".join(a)}: {r.stderr.strip()}')
    return r.stdout.strip()


def screen(name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f'{SHOT}-{name}.png', 'wb') as fh:
        fh.write(subprocess.run([ADB, '-s', SERIAL, 'exec-out', 'screencap', '-p'], capture_output=True).stdout)
    adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml', check=False)
    (OUT / f'{SHOT}-{name}.xml').write_text(adb('shell', 'cat', '/sdcard/ui.xml', check=False), encoding='utf-8')


def day_turn() -> None:
    """K06: water resets on the new day; yesterday keeps its amount"""
    adb('root', check=False)
    time.sleep(2)
    if adb('shell', 'id', '-u', check=False) != '0':
        raise SystemExit('adb root refused: K06 needs a "Google APIs" image')
    adb('shell', 'settings', 'put', 'global', 'auto_time', '0')
    try:
        today = dt.date.today()
        adb('shell', 'date', today.strftime('%m%d') + '2359' + today.strftime('%Y') + '.30')
        adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.TIME_SET', check=False)
        time.sleep(3)
        screen('K06-once-2359')
        time.sleep(60)
        screen('K06-sonra-0000')
        # reopened after midnight as well (the day is read at start)
        adb('shell', 'am', 'force-stop', PKG)
        adb('shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', f'exp://127.0.0.1:{PORT}', PKG)
        time.sleep(20)
        screen('K06-oldur-ac-yeni-gun')
    finally:
        adb('shell', 'settings', 'put', 'global', 'auto_time', '1', check=False)
        adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.TIME_SET', check=False)
    print('K06 kareler ->', OUT)


if DAY_TURN:
    day_turn()
    sys.exit(0)

from tempmail import Inbox  # noqa: E402

adb('reverse', f'tcp:{PORT}', f'tcp:{PORT}')
adb('shell', 'pm', 'clear', PKG)
adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR', check=False)
adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable', check=False)
box = Inbox.create()
print('inbox', box.address, flush=True)
shutil.rmtree(SHORT, ignore_errors=True)
SHORT.mkdir(parents=True)
env = {**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}
def maestro(flow: str) -> int:
    cmd = [MAESTRO, '--device', SERIAL, 'test', '--test-output-dir', str(SHORT / Path(flow).stem), '--debug-output', str(SHORT / 'dbg'),
           '-e', f'METRO=exp://127.0.0.1:{PORT}', '-e', f'EMAIL={box.address}', '-e', f'MAILPW={box.password}',
           '-e', f'SHOT={SHOT}', '-e', f'Y0={os.environ.get("Y0", "52%")}', '-e', f'Y1={os.environ.get("Y1", "47.5%")}',
           str(HERE / flow)]
    return subprocess.run(cmd, env=env, cwd=str(SHORT)).returncode


rc = maestro('kullanim.yaml')
# K06 before the account goes: the water logged today must not be on the new day
try:
    day_turn()
except SystemExit as e:
    print('K06 atlandi:', e)
rc_del = maestro('sil.yaml')
r = subprocess.CompletedProcess([], rc or rc_del)
OUT.mkdir(parents=True, exist_ok=True)
shots = sorted(SHORT.rglob('*.png'))
for f in shots:
    shutil.copy2(f, OUT / f.name)
flags = [f.name for f in shots if f.name.startswith(f'{SHOT}-X-')]
print('screens ->', OUT, len(shots), 'exit', r.returncode)
print('hesap', box.address, 'silme', 'TAMAM' if rc_del == 0 else 'BASARISIZ: lidere yaz')
print('sapmalar (X-):', len(flags))
for x in flags:
    print('  ', x)
sys.exit(r.returncode or (2 if flags else 0))
