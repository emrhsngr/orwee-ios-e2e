"""
1216 isletme-cikti-oneri: runs one Android flow of this folder on the emulator assigned in docs/qa/1216/HAVUZ.md, with
the account canli_api.py opened (its e-mail + inbox password from .tmp/state.json; never printed). Screenshots go to
docs/qa/1216/isletme-cikti-oneri/kareler/<flow>/, the "X-" ones are listed at the end.

  python kos.py <adb-serial> <metro-url exp://…> <flow.yaml> [--temiz]
--temiz clears Expo Go's data first (a new phone; 01-giris.yaml). Needs Maestro 2.14, JDK 17 (JAVA_HOME), adb.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
SERIAL, METRO, FLOW = sys.argv[1], sys.argv[2], sys.argv[3]
OUT = ROOT / 'docs/qa/1216/isletme-cikti-oneri/kareler' / Path(FLOW).stem
SHORT = Path(os.environ.get('MAESTRO_OUT', 'C:/m1216ico'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
st = json.loads((ROOT / 'docs/qa/1216/isletme-cikti-oneri/.tmp/state.json').read_text(encoding='utf-8'))
app_key = next((ln.split('=', 1)[1].strip() for ln in (ROOT / 'apps/mobile/.env').read_text(encoding='utf-8').splitlines()
                if ln.startswith('EXPO_PUBLIC_APP_KEY=')), '')


def adb(*a: str) -> None:
    subprocess.run([ADB, '-s', SERIAL, *a], capture_output=True)


if '--temiz' in sys.argv:
    adb('shell', 'pm', 'clear', 'host.exp.exponent')
adb('shell', 'cmd', 'locale', 'set-app-locales', 'host.exp.exponent', '--locales', 'tr-TR')
if METRO.startswith('exp://127.0.0.1:'):
    port = METRO.rsplit(':', 1)[1]
    adb('reverse', f'tcp:{port}', f'tcp:{port}')
shutil.rmtree(SHORT, ignore_errors=True)
SHORT.mkdir(parents=True)
env = {'METRO': METRO, 'EMAIL': st['email'], 'MAILPW': st['mailpw'], 'MAIL_PROVIDER': 'mailtm', 'APP_KEY': app_key,
       'SHOT': 'k'}
cmd = [MAESTRO, '--device', SERIAL, 'test', str(HERE / FLOW), '--test-output-dir', str(SHORT)]
for k, v in env.items():
    cmd += ['-e', f'{k}={v}']
r = subprocess.run(cmd, cwd=SHORT)
OUT.mkdir(parents=True, exist_ok=True)
shots = sorted(SHORT.rglob('*.png'))
for p in shots:
    shutil.copy2(p, OUT / p.name)
print('çıkış', r.returncode, '| kare', len(shots), '->', OUT)
print('X- kareler:', [p.name for p in shots if '-X-' in p.name] or 'yok')
