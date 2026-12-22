"""
QA 1216 arama-manuel (Android, Expo Go): arama.yaml, sonra sil.yaml (hesap uygulamadan silinir), bu worktree'nin Metro'suna
karşı; e2e/1216/kilo-hedef-su-rapor/android/kos.py ile aynı düzen (Expo Go verisi silinir, tr-TR, yeni mail.tm kutusu).
Kareler + uiautomator dökümleri docs/qa/1216/arama-manuel/kareler/ altına.

  python kos.py <serial> <metro-port>
env: ADB, MAESTRO, MAESTRO_OUT
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = HERE.parents[2]
sys.path.insert(0, str(E2E))
ROOT = HERE.parents[5]
SERIAL, PORT = sys.argv[1], sys.argv[2]
OUT = ROOT / 'docs/qa/1216/arama-manuel/kareler'
SHORT = Path(os.environ.get('MAESTRO_OUT', 'C:/m1216a'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'
SHOT = 'a'


def adb(*a: str, check: bool = True) -> str:
    r = subprocess.run([ADB, '-s', SERIAL, *a], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if check and r.returncode != 0:
        raise SystemExit(f'adb {" ".join(a)}: {r.stderr.strip()}')
    return r.stdout.strip()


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
           '-e', f'SHOT={SHOT}', str(HERE / flow)]
    return subprocess.run(cmd, env=env, cwd=str(SHORT)).returncode


rc = maestro('arama.yaml')
# whatever happened above, the network comes back and the account goes
adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable', check=False)
rc_del = maestro('sil.yaml')
OUT.mkdir(parents=True, exist_ok=True)
shots = sorted(SHORT.rglob('*.png'))
for f in shots:
    shutil.copy2(f, OUT / f.name)
flags = [f.name for f in shots if f.name.startswith(f'{SHOT}-X-')]
print('screens ->', OUT, len(shots), 'exit', rc)
print('hesap', box.address, 'silme', 'TAMAM' if rc_del == 0 else 'BASARISIZ: lidere yaz')
print('sapmalar (X-):', len(flags))
for x in flags:
    print('  ', x)
sys.exit(rc or rc_del or (2 if flags else 0))
