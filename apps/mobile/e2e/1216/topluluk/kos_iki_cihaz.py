"""
QA 1216 topluluk — two phones, one conversation. Runs android/topluluk.yaml step by step on phone A and phone B (Maestro,
Expo Go, live API), in the order a real pair of people would: both sign up (in parallel), A makes a profile, B tries
A's username then makes their own, both join the room, A writes (text, then photo), B reads (the time from A's send to
B's screen is measured here), B reports, A deletes the photo message, B checks it is gone, A writes a swear word (held),
B blocks A, B kill-reopens, B offline, A opens a private group (the invite code is read off A's screen), B joins with
the code and writes, A sees it, B leaves, A opens a feature request, B votes and comments, A sees the counts, A deletes
the account, B checks A's message is gone, B deletes the account.

  python apps/mobile/e2e/1216/topluluk/kos_iki_cihaz.py <serialA> <serialB> <metroA exp://…> <metroB exp://…>
Screens -> docs/qa/1216/topluluk/kareler/, timings -> docs/qa/1216/topluluk/iki-cihaz-sure.json
Needs: Maestro CLI, JDK 17 (JAVA_HOME), adb (ADB env or ~/Android/sdk/platform-tools/adb.exe).
"""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = HERE.parents[1]
ROOT = HERE.parents[4]
sys.path.insert(0, str(E2E))
from tempmail import Inbox  # noqa: E402

SA, SB, MA, MB = sys.argv[1:5]
FLOW = HERE / 'android' / 'topluluk.yaml'
OUT = ROOT / 'docs/qa/1216/topluluk/kareler'
TIMES = ROOT / 'docs/qa/1216/topluluk/iki-cihaz-sure.json'
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'
tag = secrets.token_hex(2)
V = {
    'METIN': f'Bugun 2 litre su ictim ve yulaf yedim {tag}',
    'FOTO_METIN': f'Ogle tabagim {tag}',
    'KUFUR': 'siktir git',
    'ISTEK': f'Su hatirlatici sesi secilebilsin {tag}',
    'YORUM': f'Katiliyorum cok iyi olur {tag}',
}
times: dict = {'tag': tag}
log: list[str] = []


def adb(serial: str, *a: str, check: bool = False) -> str:
    return subprocess.run([ADB, '-s', serial, *a], check=check, capture_output=True, text=True, encoding='utf-8', errors='replace').stdout


def prep(serial: str, metro: str) -> None:
    m = re.search(r':(\d+)$', metro)
    if m and '127.0.0.1' in metro:
        adb(serial, 'reverse', f'tcp:{m.group(1)}', f'tcp:{m.group(1)}')
    adb(serial, 'shell', 'pm', 'clear', PKG)
    adb(serial, 'shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR')
    adb(serial, 'shell', 'cmd', 'connectivity', 'airplane-mode', 'disable')
    adb(serial, 'push', str(E2E / 'fixtures' / 'plate.jpg'), '/sdcard/Pictures/')
    adb(serial, 'shell', 'touch', '/sdcard/Pictures/plate.jpg')
    adb(serial, 'shell', 'content', 'call', '--method', 'scan_volume', '--uri', 'content://media', '--arg', 'external_primary')


def step(who: str, adim: str, **extra) -> int:
    serial, metro, box, shot = (SA, MA, boxA, 'A') if who == 'A' else (SB, MB, boxB, 'B')
    out = Path(os.environ.get('MAESTRO_OUT', 'C:/m1216')) / f'{who}-{adim}'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    env = {'ADIM': adim, 'METRO': metro, 'SHOT': shot, 'EMAIL': box.address, 'MAILPW': box.password, 'KOD': 'mail', 'ALINMIS': '', 'KOD8': '', **V, **extra}
    cmd = [MAESTRO, '--device', serial, 'test', '--test-output-dir', str(out)]
    for k, v in env.items():
        cmd += ['-e', f'{k}={v}']
    cmd.append(str(FLOW))
    t0 = time.time()
    r = subprocess.run(cmd, env={**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}, cwd=str(out), capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.time() - t0
    OUT.mkdir(parents=True, exist_ok=True)
    for f in out.rglob('*.png'):
        shutil.copy2(f, OUT / f.name)
    line = f'{who} {adim}: exit {r.returncode} ({dt:.0f} sn)'
    if r.returncode:
        line += ' | ' + ' '.join((r.stdout or '').strip().splitlines()[-4:])
    print(line, flush=True)
    log.append(line)
    return r.returncode


def invite_code(serial: str) -> str:
    adb(serial, 'shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
    xml = adb(serial, 'shell', 'cat', '/sdcard/ui.xml')
    m = re.search(r'resource-id="invite-code"[^>]*?text="([A-Za-z0-9]{8})"', xml) or re.search(r'text="([A-Z0-9]{8})"[^>]*resource-id="invite-code"', xml)
    if not m:
        m = re.search(r'text="([A-Z0-9]{8})"', xml)
    return m.group(1) if m else ''


boxA, boxB = Inbox.create(), Inbox.create()
print('A', boxA.address, '\nB', boxB.address, flush=True)
times.update({'A': boxA.address, 'B': boxB.address})
prep(SA, MA)
prep(SB, MB)
ua, ub = 'qa' + secrets.token_hex(4) + 'a', 'qa' + secrets.token_hex(4) + 'b'
try:
    th = [threading.Thread(target=step, args=(w, 'kayit')) for w in ('A', 'B')]
    [t.start() for t in th]
    [t.join() for t in th]
    step('A', 'profil', AD='QA Ayse 1216', KADI=ua)
    step('B', 'profil', AD='QA Baris 1216', KADI=ub, ALINMIS=ua)
    t_send = time.time()
    step('A', 'yaz')
    times['A_yaz_bitti_sn'] = round(time.time() - t_send)
    t_read = time.time()
    step('B', 'oku')
    # B's step opens the app (~20-40 s) then waits for the text; the open time is in B-oku's first screenshot
    times['B_oku_adimi_sn'] = round(time.time() - t_read)
    times['A_gonder_B_gordu_ust_sinir_sn'] = round(time.time() - t_send)
    step('A', 'sil')
    step('B', 'silindi-mi')
    step('A', 'kufur')
    step('B', 'engelle')
    step('B', 'oldur-ac')
    step('B', 'agsiz')
    step('A', 'grup-kur')
    code = invite_code(SA)
    times['davet_kodu'] = code
    print('davet kodu', code or 'OKUNAMADI', flush=True)
    step('B', 'kodla-katil', KOD8=code)
    step('A', 'grup-gir')
    step('B', 'ayril')
    step('A', 'istek-ac')
    step('B', 'istek-oyla')
    step('A', 'istek-bak')
finally:
    # accounts never stay on the live server: A first (B then checks A's content is gone), then B
    step('A', 'hesap-sil')
    step('B', 'hesap-sil')
    times['adimlar'] = log
    TIMES.parent.mkdir(parents=True, exist_ok=True)
    TIMES.write_text(json.dumps(times, ensure_ascii=False, indent=1), encoding='utf-8')
    xs = sorted(f.name for f in OUT.glob('*-X-*.png'))
    print('sapmalar (X-):', len(xs))
    for x in xs:
        print('  ', x)
