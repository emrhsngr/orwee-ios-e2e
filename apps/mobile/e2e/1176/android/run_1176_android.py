"""
QA 1176 — runs one of the 1176 Android flows (Maestro, Expo Go) against the worktree's own Metro, the same way as
e2e/1155/run_android.py: Expo Go's data cleared (that also takes back every runtime permission, so the camera and
notification dialogs come up again), app language tr-TR, a new mail.tm inbox, the business fixtures pushed to Download
(1155-isletme/fixtures + the files fixtures_1176.py makes: PDF, broken PDF, >15 MB PDF, .doc), a short output folder
(Windows paths over 260 characters break Maestro), the screenshots copied to docs/qa/1176/android/<flow>/.
Prints the "X-" screenshots (a step that did not behave as the code says it should) at the end.

  python apps/mobile/e2e/1176/android/run_1176_android.py <serial> <metro-port> <flow.yaml> [shot-prefix]
Needs: Maestro CLI >= 1.38 (setAirplaneMode), JDK 17 (JAVA_HOME), adb. One emulator at a time (HANDOFF §0.6).
Lead 1213 flows: mock-senaryolar.yaml and g148-yasal.yaml (default) want a MOCK Metro (EXPO_PUBLIC_API_MOCK=1 npx expo
start …, the .env's EXPO_PUBLIC_TEST_BYPASS=1 kept), i63-gecis.yaml the live one; QA_ENV="KOD=mail" passes extra -e.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = HERE.parents[1]
sys.path.insert(0, str(E2E))
sys.path.insert(0, str(HERE.parent))
from tempmail import Inbox  # noqa: E402
import fixtures_1176  # noqa: E402
import cokme  # noqa: E402  Y-G155

SERIAL, PORT, FLOW = sys.argv[1], sys.argv[2], sys.argv[3]
SHOT = sys.argv[4] if len(sys.argv) > 4 else 'a'
ROOT = HERE.parents[4]
OUT = ROOT / 'docs/qa/1176/android' / Path(FLOW).stem
SHORT = Path(os.environ.get('MAESTRO_OUT', 'C:/m1176'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'


def adb(*a: str, check: bool = True) -> None:
    subprocess.run([ADB, '-s', SERIAL, *a], check=check, capture_output=True)


adb('reverse', f'tcp:{PORT}', f'tcp:{PORT}')
adb('shell', 'pm', 'clear', PKG)
adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR', check=False)
# airplane mode off at the start (a stopped run may have left it on)
adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable', check=False)
adb('logcat', '-b', 'crash', '-c', check=False)

fx = ROOT / '.tmp' / 'fixtures-1176'
fixtures_1176.main(fx)
FX = E2E / '1155-isletme' / 'fixtures'
for src in (FX / 'tahinli-corek.docx', FX / 'kisir.txt', FX / 'uc-recete.xlsx', FX / 'okunamayan-satir.txt', fx / 'recete.pdf', fx / 'bozuk.pdf', fx / 'buyuk.pdf', fx / 'eski.doc'):
    adb('push', str(src), '/sdcard/Download/')
adb('push', str(FX / 'menu.jpg'), '/sdcard/Pictures/')
# the plate photo last: the photo picker opens on the newest (pick-photo.yaml taps the first tile)
adb('push', str(E2E / 'fixtures' / 'plate.jpg'), '/sdcard/Pictures/')
# adb push keeps the file's own mtime (git checkout: menu.jpg and plate.jpg the same second): the picker's Recent then
# put menu.jpg first and the scan read a menu (GCP run 18 Ara). Touched so plate.jpg is the newest.
adb('shell', 'touch', '/sdcard/Pictures/plate.jpg', check=False)
adb('shell', 'content', 'call', '--method', 'scan_volume', '--uri', 'content://media', '--arg', 'external_primary', check=False)

import geciciposta  # noqa: E402

# the inbox: mail.tm by default (tempmail.Inbox, as in 1155). isletme-deneme.yaml (Y-I19) needs a mail domain whose
# business trial is still open (3 people / domain / 30 days): the first (provider, domain) not tried yet, unless
# QA_MAIL_PROVIDER / QA_MAIL_DOMAIN name one. Tried domains and their answer: .tmp/deneme-alanlari.json
TRIED = ROOT / '.tmp' / 'deneme-alanlari.json'
tried = json.loads(TRIED.read_text(encoding='utf-8')) if TRIED.exists() else {}
provider, domain = 'mailtm', ''
if Path(FLOW).stem == 'isletme-deneme' or os.environ.get('QA_MAIL_PROVIDER'):
    if os.environ.get('QA_MAIL_PROVIDER'):
        provider, domain = os.environ['QA_MAIL_PROVIDER'], os.environ.get('QA_MAIL_DOMAIN', '')
    else:
        # euploading.com (mail.tm): every 1155–1176 round used it, its trial is known closed
        free = [(p_, d_) for p_, d_ in geciciposta.adaylar() if tried.get(d_, 'kapali' if d_ == 'euploading.com' else '') != 'kapali']
        if not free:
            sys.exit('denenmemiş alan adı kalmadı: ' + json.dumps(tried))
        provider, domain = free[0]
    if not domain:
        domain = next(d_ for p_, d_ in geciciposta.adaylar() if p_ == provider)
    kutu = geciciposta.Kutu.ac(provider, domain)
    address, password = kutu.address, kutu.password
else:
    box = Inbox.create()
    address, password = box.address, box.password
    domain = address.split('@')[1]
print('inbox', provider, address, flush=True)
# oturum-iki-cihaz.yaml: a second account (Y-K22) and the app key the "second phone" (../ikinci-cihaz.js) sends as
# X-App-Key — read from the worktree's .env (EXPO_PUBLIC_APP_KEY), passed to Maestro, never printed
box2 = Inbox.create()
print('inbox2', box2.address, flush=True)
app_key = ''
envf = HERE.parents[2] / '.env'
if envf.exists():
    for line in envf.read_text(encoding='utf-8', errors='replace').splitlines():
        if line.startswith('EXPO_PUBLIC_APP_KEY='):
            app_key = line.split('=', 1)[1].strip().strip('"').strip("'")
print('app key:', 'var' if app_key else 'YOK (oturum-iki-cihaz bireysel ikinci cihaz giremez)', flush=True)
shutil.rmtree(SHORT, ignore_errors=True)
SHORT.mkdir(parents=True)
env = {**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}
cmd = [MAESTRO, '--device', SERIAL, 'test', '--test-output-dir', str(SHORT), '--debug-output', str(SHORT / 'dbg'),
       '-e', f'METRO=exp://127.0.0.1:{PORT}', '-e', f'EMAIL={address}', '-e', f'MAILPW={password}', '-e', f'SHOT={SHOT}',
       '-e', f'MAIL_PROVIDER={provider}', '-e', f'DOMAIN={domain}',
       '-e', f'EMAIL2={box2.address}', '-e', f'MAILPW2={box2.password}', '-e', f'APP_KEY={app_key}',
       # lead 1213: extra flow variables, QA_ENV="KOD=mail,X=y" (g148-yasal.yaml on the live Metro)
       *[a for kv in os.environ.get('QA_ENV', '').split(',') if '=' in kv for a in ('-e', kv.strip())],
       str(HERE / FLOW)]
cokme.temizle([ADB, '-s', SERIAL])  # Y-G155: the logs of this run only
r = subprocess.run(cmd, env=env, cwd=str(SHORT))
adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable', check=False)
OUT.mkdir(parents=True, exist_ok=True)
# Y-G155: an Expo Go crash / ANR during the run is a deviation (cokme.py)
crash_hits = cokme.tara([ADB, '-s', SERIAL], OUT, SHOT)
OUT.mkdir(parents=True, exist_ok=True)
shots = sorted(SHORT.rglob('*.png'))
for f in shots:
    shutil.copy2(f, OUT / f.name)
flags = [f.name for f in shots if f.name.startswith(f'{SHOT}-X-')] + ([f'{SHOT}-X-G155 (cokme-gunluk.txt)'] if crash_hits else [])
if Path(FLOW).stem == 'isletme-deneme':
    names = ' '.join(f.name for f in shots)
    tried[domain] = 'kapali' if 'X-I19-DENEME-YOK' in names else 'acik' if 'I19-tarif-1' in names else 'belirsiz'
    TRIED.parent.mkdir(exist_ok=True)
    TRIED.write_text(json.dumps(tried, ensure_ascii=False, indent=1), encoding='utf-8')
    print('Y-I19 alan adi', provider, domain, '->', tried[domain])
print('screens ->', OUT, len(shots), 'exit', r.returncode)
print('sapmalar (X-):', len(flags))
for x in flags:
    print('  ', x)
sys.exit(r.returncode or (2 if flags else 0))
