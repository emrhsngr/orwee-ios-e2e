"""
QA 1176 (lider 1185+): ağsız adımları olan bir akışı PARÇALARA bölerek koşar. Maestro'nun setAirplaneMode'u Expo Go +
emülatörde Maestro'nun cihaz bağlantısını koparıyordu; ağ artık Maestro'nun DIŞINDA, koşucu tarafından kesilir:
`adb shell svc wifi disable` + `svc data disable` (Metro `adb reverse` ile gelmeye devam eder), parça bitince try/finally ile
geri açılır. Akışta ağsız bölüm üst düzey iki yorum satırı arasındadır:

    # AGSIZ-BASLA
    ...ağsız adımlar (yalnız bekleme ve ekran kontrolü)...
    # AGSIZ-BITIR

Aynı yolla YARIN bölümü (lider 1213, Y-U75 "günde bir" gibi gün değişimine bağlı satırlar): cihaz saati 24 saat ileri
alınır (`settings put global auto_time 0` + `cmd alarm set-time`, kök gerekmez), parça bitince otomatik saate dönülür:

    # YARIN-BASLA
    ...ertesi gün adımları...
    # YARIN-BITIR

İlk ağsız parçadan önce API'nin cihazdan GERÇEKTEN ulaşılamadığı doğrulanır (ping + https; ulaşılabiliyorsa koşu durur).
Hazırlık run_1176_android.py ile aynıdır (Expo Go verisi silinir, tr-TR, mail.tm kutuları, dosyalar). Parçalar arasında
uygulama verisi korunur (Maestro yeni koşuda uygulamayı yeniden başlatmaz; her parça kaldığı ekrandan devam eder).
Maestro'nun `output` değişkenleri parçalar arasında taşınmaz.

  python apps/mobile/e2e/1176/android/run_parcali.py <serial> <metro-port> <flow.yaml> [shot-prefix]
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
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
SHORT = Path(os.environ.get('MAESTRO_OUT', 'C:/m1176p'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'
API_HOST = os.environ.get('API_HOST', 'api.orwee.ai')


def adb(*a: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run([ADB, '-s', SERIAL, *a], check=check, capture_output=True, text=True, errors='replace')


def net(on: bool) -> None:
    v = 'enable' if on else 'disable'
    adb('shell', 'svc', 'wifi', v)
    adb('shell', 'svc', 'data', v)
    time.sleep(4)


def wait_adb() -> None:
    time.sleep(8)
    for _ in range(15):
        if 'ok' in adb('shell', 'echo', 'ok').stdout:
            break
        subprocess.run([ADB, 'start-server'], capture_output=True)
        time.sleep(2)
    print('cihaz saati:', adb('shell', 'date').stdout.strip(), flush=True)


def api_reachable() -> bool:
    # a TCP connect to the API's https port from the device (toybox nc); the server answers no ICMP, so ping cannot decide
    r = adb('shell', f'nc -z -w 3 {API_HOST} 443; echo rc=$?')
    return 'rc=0' in r.stdout


# --- split the flow at the markers ---
src = (HERE / FLOW).read_text(encoding='utf-8').replace('\r\n', '\n')
head_end = src.index('\n---\n') + 5
head, body = src[:head_end], src[head_end:]
# DEVAM="<text of a line>": continue on the device as it is (no pm clear, no new inboxes; EMAIL / MAILPW from the
# environment), the flow taken from that line on (a run that stopped half-way, without a new sign-up code)
DEVAM = os.environ.get('DEVAM', '')
if DEVAM:
    body = body[body.index(DEVAM):] if DEVAM != '1' else body
# PARCA="U87,F122": only the '# --- ' sections whose title names one of these rows (with DEVAM=1 on a phone already
# signed in at Bugün: one area of a long flow re-run in minutes; gcp-android 18 Ara)
PARCA = [c for c in os.environ.get('PARCA', '').split(',') if c]
if PARCA:
    secs = re.split(r'(?m)^(?=# --- )', body)
    body = ''.join(x for x in secs if x.startswith('# --- ') and any(re.search(rf'Y-{c}\b', x.split('\n', 1)[0]) for c in PARCA))
    if DEVAM == '1' and Path(FLOW).stem.startswith('bireysel'):
        body = '- runFlow: bugune-don.yaml\n' + body
    elif DEVAM == '1' and Path(FLOW).stem.startswith('isletme'):
        body = '- runFlow: sekmeye-don.yaml\n' + body
# '# ADB <shell command>' (top level, gcp-android 18 Ara): the runner runs it on the device between two parts, e.g. the
# clock (cmd alarm set-time, auto_time 0) or the font scale; both are put back when the run ends
# '# YARIN-BASLA' / '# YARIN-BITIR' (Y-U75 once a day): the device clock 24 h ahead for the part between, then automatic
# (the time is worked out here: the device shell's arithmetic is 32-bit and overflows on milliseconds)
body = body.replace('# YARIN-BASLA', f'# ADB settings put global auto_time 0; cmd alarm set-time {int(time.time() * 1000) + 86400000}')
body = body.replace('# YARIN-BITIR', '# ADB settings put global auto_time 1')
raw, cur, offline, pend = [], [], False, []
for line in body.split('\n'):
    if line.strip() in ('# AGSIZ-BASLA', '# AGSIZ-BITIR') or line.startswith('# ADB '):
        raw.append((offline, '\n'.join(cur), pend)); cur, pend = [], []
        if line.startswith('# ADB '):
            pend = [line[6:].strip()]
        else:
            offline = line.strip() == '# AGSIZ-BASLA'
        continue
    cur.append(line)
raw.append((offline, '\n'.join(cur), pend))
parts, carry = [], []
for o, b, c in raw:
    carry += c
    if re.search(r'^- ', b, re.M):
        parts.append((o, b, carry)); carry = []
print('parçalar:', ' '.join(('AGSIZ' if o else 'agli') + ('+adb' if c else '') for o, _, c in parts), flush=True)

# --- preparation (as run_1176_android.py) ---
adb('reverse', f'tcp:{PORT}', f'tcp:{PORT}', check=True)
if not DEVAM:
    adb('shell', 'pm', 'clear', PKG)
adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR')
adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable')
net(True)
fx = ROOT / '.tmp' / 'fixtures-1176'
fixtures_1176.main(fx)
FX = E2E / '1155-isletme' / 'fixtures'
for s in (FX / 'tahinli-corek.docx', FX / 'kisir.txt', FX / 'uc-recete.xlsx', FX / 'okunamayan-satir.txt', fx / 'recete.pdf', fx / 'bozuk.pdf', fx / 'buyuk.pdf', fx / 'eski.doc'):
    adb('push', str(s), '/sdcard/Download/')
adb('push', str(FX / 'menu.jpg'), '/sdcard/Pictures/')
# every run scans a picture no earlier scan has seen (same plate, brightness moved a little with ffmpeg when it is
# there; otherwise random bytes after the JPEG end): the same picture came back at once as the earlier result, so a
# scan in flight (U87) or offline (U83) could not be seen (GCP run 18 Ara)
plate = ROOT / '.tmp' / 'plate.jpg'
plate.parent.mkdir(exist_ok=True)
if shutil.which('ffmpeg'):
    shift = (int.from_bytes(os.urandom(2), 'big') % 80 - 40) / 1000
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(E2E / 'fixtures' / 'plate.jpg'), '-vf', f'eq=brightness={shift:.3f}', str(plate)], check=False)
if not plate.exists() or not shutil.which('ffmpeg'):
    plate.write_bytes((E2E / 'fixtures' / 'plate.jpg').read_bytes() + os.urandom(16))
adb('push', str(plate), '/sdcard/Pictures/')
# adb push keeps the file's own mtime (git checkout: menu.jpg and plate.jpg the same second): the picker's Recent then
# put menu.jpg first and the scan read a menu (GCP run 18 Ara). Touched so plate.jpg is the newest.
adb('shell', 'touch', '/sdcard/Pictures/plate.jpg')
adb('shell', 'content', 'call', '--method', 'scan_volume', '--uri', 'content://media', '--arg', 'external_primary')
class _Box:
    def __init__(self, a: str, pw: str):
        self.address, self.password = a, pw


# the inboxes of the last fresh run on this phone (.tmp, not in git): DEVAM without EMAIL reuses them
KUTU = ROOT / '.tmp' / f'kutu-{SERIAL}.json'
if DEVAM:
    k = json.loads(KUTU.read_text(encoding='utf-8')) if 'EMAIL' not in os.environ and KUTU.exists() else {}
    box = _Box(os.environ.get('EMAIL', k.get('EMAIL', '')), os.environ.get('MAILPW', k.get('MAILPW', '')))
    box2 = _Box(os.environ.get('EMAIL2', k.get('EMAIL2', 'x@x')), os.environ.get('MAILPW2', k.get('MAILPW2', '')))
else:
    box, box2 = Inbox.create(), Inbox.create()
    KUTU.parent.mkdir(exist_ok=True)
    KUTU.write_text(json.dumps({'EMAIL': box.address, 'MAILPW': box.password, 'EMAIL2': box2.address, 'MAILPW2': box2.password}), encoding='utf-8')
print('inbox', box.address, '\ninbox2', box2.address, flush=True)
app_key = ''
envf = HERE.parents[2] / '.env'
if envf.exists():
    for ln in envf.read_text(encoding='utf-8', errors='replace').splitlines():
        if ln.startswith('EXPO_PUBLIC_APP_KEY='):
            app_key = ln.split('=', 1)[1].strip().strip('"').strip("'")
shutil.rmtree(SHORT, ignore_errors=True)
SHORT.mkdir(parents=True)
env = {**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}
common = ['-e', f'METRO=exp://127.0.0.1:{PORT}', '-e', f'EMAIL={box.address}', '-e', f'MAILPW={box.password}', '-e', f'SHOT={SHOT}',
          '-e', 'MAIL_PROVIDER=mailtm', '-e', f'DOMAIN={box.address.split("@")[1]}',
          '-e', f'EMAIL2={box2.address}', '-e', f'MAILPW2={box2.password}', '-e', f'APP_KEY={app_key}']

cokme.temizle([ADB, '-s', SERIAL])  # Y-G155: the logs of this run only
rc, verified = 0, False
for i, (offline, part, cmds) in enumerate(parts, 1):
    pf = HERE / f'_parca-{SERIAL}-{i}-{Path(FLOW).name}'
    pf.write_text(head + part + '\n', encoding='utf-8', newline='\n')
    for c in cmds:
        print('adb shell:', c, '->', adb('shell', c).stdout.strip()[:200], flush=True)
    if any('set-time' in c or 'auto_time' in c for c in cmds):
        wait_adb()
    try:
        if offline:
            net(False)
            if not verified:
                if api_reachable():
                    print('DUR: ağ kesildi ama', API_HOST, 'cihazdan hâlâ ulaşılabilir — yöntem geçersiz', flush=True)
                    rc = 3
                    break
                verified = True
                print('doğrulandı: ağ kesik,', API_HOST, 'ulaşılamıyor (Metro adb reverse ile açık)', flush=True)
        print(f'--- parça {i} ({"AĞSIZ" if offline else "ağlı"})', flush=True)
        r = subprocess.run([MAESTRO, '--device', SERIAL, 'test', '--test-output-dir', str(SHORT / f'p{i}'),
                            '--debug-output', str(SHORT / f'p{i}' / 'dbg'), *common, str(pf)], env=env, cwd=str(SHORT))
        rc = rc or r.returncode
    finally:
        if offline:
            net(True)
        pf.unlink(missing_ok=True)
    if r.returncode:
        print(f'parça {i} düştü, sonraki parçalar koşulmadı', flush=True)
        break
net(True)
# clock and font scale back to normal ('# ADB' parts may have moved them)
adb('shell', 'settings put global auto_time 1; settings put system font_scale 1.0')
OUT.mkdir(parents=True, exist_ok=True)
shots = sorted(SHORT.rglob('*.png'))
for f in shots:
    shutil.copy2(f, OUT / f.name)
crash_hits = cokme.tara([ADB, '-s', SERIAL], OUT, SHOT)  # Y-G155
flags = [f.name for f in shots if f.name.startswith(f'{SHOT}-X-')] + ([f'{SHOT}-X-G155 (cokme-gunluk.txt)'] if crash_hits else [])
print('screens ->', OUT, len(shots), 'exit', rc)
print('sapmalar (X-):', len(flags))
for x in flags:
    print('  ', x)
sys.exit(rc or (2 if flags else 0))
