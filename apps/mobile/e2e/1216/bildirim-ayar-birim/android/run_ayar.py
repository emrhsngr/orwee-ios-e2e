"""
QA 1216 bildirim-ayar-birim — Android Expo Go koşucusu (1176 koşucusunun yolu: Expo Go verisi temiz, dil tr-TR, yeni
mail.tm kutusu, kısa çıktı klasörü). Sıra:
  1. ayar-birim.yaml   (kayıt, birimler, koyu mod, dil, bildirim, destek, yasal, G148)
  2. buyuk-yazi.yaml   (font_scale 2.0 ile; sonra 1.0'a döner, akış düşse de)
  3. 1155/delete.yaml  (hesap silinir)
Kareler docs/qa/1216/bildirim-ayar-birim/kareler/ altına. Sonda "X-" kareleri listelenir.

  python apps/mobile/e2e/1216/bildirim-ayar-birim/android/run_ayar.py <serial> <metro-port> [shot-prefix]
Gerekir: Maestro >= 1.38, JDK 17 (JAVA_HOME), adb. 8081 / 8095 sahibin; kendi Metro portunu ver.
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
OUT = ROOT / 'docs/qa/1216/bildirim-ayar-birim/kareler'
SHORT = Path(os.environ.get('MAESTRO_OUT', 'C:/m1216ayar'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'


def adb(*a: str, check: bool = True) -> str:
    return subprocess.run([ADB, '-s', SERIAL, *a], check=check, capture_output=True, text=True).stdout.strip()


adb('reverse', f'tcp:{PORT}', f'tcp:{PORT}')
adb('shell', 'pm', 'clear', PKG)
adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR', check=False)
adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable', check=False)
adb('shell', 'settings', 'put', 'system', 'font_scale', '1.0', check=False)
# the device's UTC offset in minutes ("+0300" -> 180): the reminder time is "now + 2 min" on the phone's clock
z = adb('shell', 'date', '+%z') or '+0000'
tzoff = (1 if z[0] == '+' else -1) * (int(z[1:3]) * 60 + int(z[3:5]))
print('device tz', z, tzoff, flush=True)

box = Inbox.create()
print('inbox', box.address, flush=True)
shutil.rmtree(SHORT, ignore_errors=True)
SHORT.mkdir(parents=True)
env = {**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}
common = ['-e', f'METRO=exp://127.0.0.1:{PORT}', '-e', f'EMAIL={box.address}', '-e', f'MAILPW={box.password}',
          '-e', f'SHOT={SHOT}', '-e', f'TZOFF={tzoff}', '-e', 'MAIL_PROVIDER=mailtm', '-e', f'DOMAIN={box.address.split("@")[1]}']


def maestro(flow: Path, sub: str) -> int:
    out = SHORT / sub
    out.mkdir(parents=True, exist_ok=True)
    cmd = [MAESTRO, '--device', SERIAL, 'test', '--test-output-dir', str(out), '--debug-output', str(out / 'dbg'), *common, str(flow)]
    return subprocess.run(cmd, env=env, cwd=str(out)).returncode


rc1 = maestro(HERE / 'ayar-birim.yaml', '1')
sdk = int(adb('shell', 'getprop', 'ro.build.version.sdk') or 0)
adb('shell', 'settings', 'put', 'system', 'font_scale', '2.0' if sdk >= 34 else '1.3')
try:
    rc2 = maestro(HERE / 'buyuk-yazi.yaml', '2')
finally:
    adb('shell', 'settings', 'put', 'system', 'font_scale', '1.0', check=False)
rc3 = maestro(E2E / '1155' / 'delete.yaml', '3')
OUT.mkdir(parents=True, exist_ok=True)
shots = sorted(SHORT.rglob('*.png'))
for f in shots:
    shutil.copy2(f, OUT / f.name)
flags = [f.name for f in shots if f.name.startswith(f'{SHOT}-X-')]
print('exit', rc1, rc2, rc3, '| kareler ->', OUT, len(shots))
print('hesap', box.address, 'silindi' if rc3 == 0 else 'SILINEMEDI (lidere yaz)')
print('sapmalar (X-):', len(flags))
for x in flags:
    print('  ', x)
sys.exit(rc1 or rc2 or rc3 or (2 if flags else 0))
