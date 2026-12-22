"""
QA 1216 isletme-urun (Android, Expo Go, canlı işletme sunucusu): urun.yaml'ı bu worktree'nin Metro'suna karşı koşar
(e2e/1176/android/run_1176_android.py ile aynı hazırlık: Expo Go verisi silinir, tr-TR, yeni mail.tm kutusu), kareleri
docs/qa/1216/isletme-urun/kareler/'e kopyalar ve "X-" (beklenmeyen) karelerini sayar. Akışın sonunda hesap uygulamadan
silinir; silinemezse e-posta adresi lidere yazılır (çıktının ilk satırı).

  python kos.py <serial> <metro-port> [shot-prefix]
env: ADB, MAESTRO, MAESTRO_OUT (kısa çıktı klasörü, varsayılan C:/m1216iu)
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = HERE.parents[2]
sys.path.insert(0, str(E2E))
from tempmail import Inbox  # noqa: E402

SERIAL, PORT = sys.argv[1], sys.argv[2]
SHOT = sys.argv[3] if len(sys.argv) > 3 else 'a'
ROOT = HERE.parents[5]
OUT = ROOT / 'docs/qa/1216/isletme-urun/kareler'
SHORT = Path(os.environ.get('MAESTRO_OUT', 'C:/m1216iu'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'


def adb(*a: str, check: bool = True) -> None:
    subprocess.run([ADB, '-s', SERIAL, *a], check=check, capture_output=True)


adb('reverse', f'tcp:{PORT}', f'tcp:{PORT}')
adb('shell', 'pm', 'clear', PKG)
adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR', check=False)
adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable', check=False)
box = Inbox.create()
print('hesap e-postasi', box.address, flush=True)
shutil.rmtree(SHORT, ignore_errors=True)
SHORT.mkdir(parents=True)
env = {**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}
cmd = [MAESTRO, '--device', SERIAL, 'test', '--test-output-dir', str(SHORT), '--debug-output', str(SHORT / 'dbg'),
       '-e', f'METRO=exp://127.0.0.1:{PORT}', '-e', f'EMAIL={box.address}', '-e', f'MAILPW={box.password}',
       '-e', f'SHOT={SHOT}', '-e', 'MAIL_PROVIDER=mailtm', '-e', 'NAME=QA Urun Pastanesi', str(HERE / 'urun.yaml')]
r = subprocess.run(cmd, env=env, cwd=str(SHORT))
OUT.mkdir(parents=True, exist_ok=True)
shots = sorted(SHORT.rglob('*.png'))
for f in shots:
    shutil.copy2(f, OUT / f.name)
flags = [f.name for f in shots if f'-X-' in f.name]
deleted = any(f.name.endswith('Z-hesap-silindi.png') for f in shots)
print('kareler ->', OUT, len(shots), 'exit', r.returncode)
print('hesap silindi' if deleted else f'HESAP SILINMEDI: {box.address} (lidere yaz)')
print('sapmalar (X-):', len(flags))
for x in flags:
    print('  ', x)
sys.exit(r.returncode or (2 if flags else 0))
