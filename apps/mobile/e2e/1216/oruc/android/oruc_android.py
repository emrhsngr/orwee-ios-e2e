"""
QA 1216 — Oruç (aralıklı oruç) uçtan uca, Android Expo Go, değer doğrulamalı.

Bir insan gibi yürür ve her ekrandaki değeri ÖNCEDEN hesaplanmış beklenenle karşılaştırır. Saat emülatörün kendi
saatidir ve elle kurulur (adb root + `date`): böylece "kalan süre", gün dönümü, gece yarısını aşan oruç, bildirim anı
beklemeden ve kesin değerlerle sınanır. Beklenenin kaynağı apps/mobile/src/domain/fasting.ts + i18n/locales/tr.ts.

  python oruc_android.py <serial> <metro-url> [--skip-signup] [--from <adim>]

  - hesap: kayit.yaml (Maestro, 1176 parçaları) ile yeni hesap; e-posta mail.tm (qa<hex>@<alan>)
  - sonra her şey adb ile: dokunma (uiautomator dump → testID), tekerlek (yavaş kaydırma + içerik açıklamasından okuma),
    saat kurma, öldür-aç, arka plan, bildirim okuma (dumpsys notification)
  - çıktı: docs/qa/1216/oruc/kareler/NNN-<ad>.png + sonuc.json (senaryo, beklenen, görülen, GEÇTİ/GEÇMEDİ, kare)

Gerekenler: "Google APIs" emülatör imajı (adb root; saat kurmak için), JDK 17 + Maestro (yalnız kayıt ve silme), adb.
Saat sonunda otomatiğe döner (finally).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = HERE.parents[2]
ROOT = HERE.parents[5]
sys.path.insert(0, str(E2E))

SERIAL = sys.argv[1]
METRO = sys.argv[2]
ARGS = sys.argv[3:]
OUT = ROOT / 'docs/qa/1216/oruc/kareler'
OUT.mkdir(parents=True, exist_ok=True)
RESULT = ROOT / 'docs/qa/1216/oruc/sonuc.json'
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'
WD = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz']
MON = ['Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', 'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara']
H = dt.timedelta(hours=1)

results: list[dict] = []
n_shot = 0


# ---------------------------------------------------------------- adb
def adb(*a: str, binary: bool = False, timeout: int = 90):
    r = subprocess.run([ADB, '-s', SERIAL, *a], capture_output=True, timeout=timeout)
    return r.stdout if binary else r.stdout.decode('utf-8', 'replace').strip()


def sh(cmd: str) -> str:
    return adb('shell', cmd)


def shot(name: str) -> str:
    global n_shot
    n_shot += 1
    p = OUT / f'{n_shot:03d}-{name}.png'
    p.write_bytes(adb('exec-out', 'screencap', '-p', binary=True))
    return p.name


def dump() -> ET.Element:
    for _ in range(4):
        raw = adb('exec-out', 'uiautomator', 'dump', '/dev/tty')
        a, b = raw.find('<?xml'), raw.rfind('</hierarchy>')
        if a >= 0 and b > 0:
            return ET.fromstring(raw[a:b + len('</hierarchy>')])
        time.sleep(1)
    return ET.fromstring('<hierarchy/>')


def rid_of(n) -> str:
    r = n.get('resource-id') or ''
    return r.split('/')[-1]


def by_id(root, tid: str):
    for n in root.iter('node'):
        if rid_of(n) == tid:
            return n
    return None


def by_text(root, pattern: str):
    rx = re.compile(pattern)
    for n in root.iter('node'):
        if rx.fullmatch(n.get('text') or '') or rx.fullmatch(n.get('content-desc') or ''):
            return n
    return None


def texts(node) -> list[str]:
    if node is None:
        return []
    return [t for x in node.iter('node') for t in [x.get('text') or ''] if t.strip()]


def all_texts(root) -> list[str]:
    return texts(root)


def center(n) -> tuple[int, int]:
    x1, y1, x2, y2 = map(int, re.findall(r'\d+', n.get('bounds')))
    return (x1 + x2) // 2, (y1 + y2) // 2


def wait_id(tid: str, timeout: float = 30):
    end = time.time() + timeout
    while time.time() < end:
        root = dump()
        pat = re.compile(tid)
        for n in root.iter('node'):
            if pat.fullmatch(rid_of(n)):
                return root, n
        time.sleep(1)
    return None, None


def tap_id(tid: str, timeout: float = 20, settle: float = 1.2) -> bool:
    root, n = wait_id(tid, timeout)
    if n is None:
        print('  !! yok:', tid, flush=True)
        return False
    x, y = center(n)
    sh(f'input tap {x} {y}')
    time.sleep(settle)
    return True


def tap_text(pattern: str, timeout: float = 15) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        n = by_text(dump(), pattern)
        if n is not None:
            x, y = center(n)
            sh(f'input tap {x} {y}')
            time.sleep(1.2)
            return True
        time.sleep(1)
    return False


def scroll_to(tid: str, tries: int = 6) -> bool:
    for _ in range(tries):
        if by_id(dump(), tid) is not None:
            return True
        sh('input swipe 540 1700 540 900 600')
        time.sleep(1)
    return by_id(dump(), tid) is not None


def scroll_top():
    for _ in range(3):
        sh('input swipe 540 700 540 1900 300')
    time.sleep(1)


# ---------------------------------------------------------------- clock
def dev_now() -> dt.datetime:
    return dt.datetime.strptime(sh('date +%Y-%m-%dT%H:%M:%S'), '%Y-%m-%dT%H:%M:%S')


def set_clock(t: dt.datetime):
    sh('settings put global auto_time 0')
    sh(f"date {t.strftime('%m%d%H%M%Y.%S')}")
    sh('am broadcast -a android.intent.action.TIME_SET')
    time.sleep(1.5)
    print(f'  saat -> {dev_now():%Y-%m-%d %H:%M:%S}', flush=True)


def clock_auto():
    sh('settings put global auto_time 1')
    sh('am broadcast -a android.intent.action.TIME_SET')


# ---------------------------------------------------------------- expected formats (tr)
def hhmm(t: dt.datetime) -> str:
    return t.strftime('%H:%M')


def when(t: dt.datetime) -> str:
    return f'{WD[t.weekday()]} {hhmm(t)}'


def hm(td: dt.timedelta) -> str:
    m = max(0, int(td.total_seconds() // 60))
    return f'{m // 60} sa {m % 60} dk'


def hm_min(s: str) -> int | None:
    m = re.fullmatch(r'(\d+) sa (\d+) dk', s or '')
    return int(m[1]) * 60 + int(m[2]) if m else None


def hms_s(s: str) -> int | None:
    m = re.fullmatch(r'(\d+):(\d\d):(\d\d)', s or '')
    return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) if m else None


def fmt_hms(sec: float) -> str:
    sec = max(0, int(sec))
    return f'{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}'


# ---------------------------------------------------------------- results
def check(code: str, desc: str, expected, seen, ok, kare: str = '', note: str = ''):
    """ok None = a note (what the app does, no pass/fail of its own)"""
    res = 'NOT' if ok is None else 'GEÇTİ' if ok else 'GEÇMEDİ'
    results.append({'kod': code, 'senaryo': desc, 'beklenen': str(expected), 'gorulen': str(seen), 'sonuc': res, 'kare': kare, 'not': note})
    print(f"  [{res}] {code} {desc}: beklenen={expected!s} görülen={seen!s} {note}", flush=True)
    RESULT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding='utf-8')


def eq(code: str, desc: str, expected: str, seen: str | None, kare: str = ''):
    check(code, desc, expected, seen, seen is not None and seen.strip() == expected, kare)


def id_text(root, tid: str) -> str | None:
    n = by_id(root, tid)
    if n is None:
        return None
    return n.get('text') or ' | '.join(texts(n)) or n.get('content-desc')


# ---------------------------------------------------------------- app
def open_app(wait: str = 'today-screen|fasting-screen|fasting-setup', timeout: float = 240):
    sh(f'am start -a android.intent.action.VIEW -d {METRO} {PKG}')
    end = time.time() + timeout
    while time.time() < end:
        root = dump()
        if by_text(root, 'Continue') is not None:
            tap_text('Continue', 3)
        if by_text(root, 'Go home') is not None:
            sh('input keyevent KEYCODE_BACK')
        for n in root.iter('node'):
            if re.fullmatch(wait, rid_of(n)):
                time.sleep(1.5)
                return True
        time.sleep(2)
    return False


def kill_open(wait: str = 'today-screen|fasting-screen'):
    sh(f'am force-stop {PKG}')
    time.sleep(2)
    return open_app(wait)


def to_fasting():
    tap_id('tab-fasting')
    wait_id('fasting-screen|fasting-setup', 15)


def status(tag: str):
    """one look at the Oruç screen: texts by testID + the device time before and after the dump"""
    t0 = dev_now()
    root = dump()
    t1 = dev_now()
    k = shot(tag)
    st = by_id(root, 'fasting-status')
    return {
        'root': root, 'kare': k, 't0': t0, 't1': t1,
        'status': texts(st),
        'clock': id_text(root, 'fasting-clock'),
        'window': id_text(root, 'fasting-window-line'),
        'chip': (by_id(root, 'fasting-plan-chip').get('content-desc') or ' '.join(texts(by_id(root, 'fasting-plan-chip')))) if by_id(root, 'fasting-plan-chip') is not None else None,
        'start': (by_id(root, 'fasting-edit-start').get('content-desc') if by_id(root, 'fasting-edit-start') is not None else None),
        'goal': (by_id(root, 'fasting-edit-goal').get('content-desc') if by_id(root, 'fasting-edit-goal') is not None else None),
        'all': all_texts(root),
    }


def check_remaining(code: str, desc: str, s: dict, end: dt.datetime, slack: float = 0):
    """the clock shows end - now; now lies between the two device reads around the dump (±2 s for the 1 s tick);
    `slack`: how many seconds the tap that started the fast may have come after `end - goal`"""
    seen = hms_s(s['clock'] or '')
    hi = (end - s['t0']).total_seconds() + slack + 2
    lo = (end - s['t1']).total_seconds() - 2
    exp = f'{fmt_hms(lo + 2)}…{fmt_hms(hi - 2)}'
    check(code, desc, exp, s['clock'], seen is not None and lo <= seen <= hi, s['kare'])


def check_elapsed(code: str, desc: str, s: dict, start: dt.datetime):
    seen = hms_s(s['clock'] or '')
    lo = (s['t0'] - start).total_seconds() - 2
    hi = (s['t1'] - start).total_seconds() + 2
    check(code, desc, f'{fmt_hms(lo + 2)}…{fmt_hms(hi - 2)}', s['clock'], seen is not None and lo <= seen <= hi, s['kare'])


def has(code: str, desc: str, s: dict, expected: str):
    check(code, desc, expected, ' / '.join(t for t in s['all'] if t.strip())[:300], expected in s['all'], s['kare'])


# ---------------------------------------------------------------- wheels
DENS = 1.0


def wheel_value(tid: str) -> str | None:
    n = by_id(dump(), tid)
    return n.get('content-desc') if n is not None else None


def wheel_to(tid: str, values: list[str], target: str, label: str = '') -> str | None:
    """turns a Wheel (ui/Wheel.tsx, 48 dp rows) to `target`: slow drags, the value read back from its accessibility label"""
    row = 48 * DENS
    for _ in range(14):
        root = dump()
        n = by_id(root, tid)
        if n is None:
            return None
        desc = (n.get('content-desc') or '')
        cur = next((v for v in sorted(values, key=len, reverse=True) if desc.endswith(' ' + v) or desc == v), None)
        if cur is None:
            return desc
        d = values.index(target) - values.index(cur)
        if d == 0:
            return desc
        step = max(-3, min(3, d))
        x, y = center(n)
        # later values: the list moves up (finger up); a slow drag does not fling
        y0 = int(y + step * row / 2)
        y1 = int(y - step * row / 2)
        sh(f'input swipe {x} {y0} {x} {y1} 1400')
        time.sleep(1.3)
    return wheel_value(tid)


HOURS = [f'{h:02d}' for h in range(24)]
MINS = [f'{m:02d}' for m in range(60)]


# ---------------------------------------------------------------- notifications
def notif_titles() -> list[str]:
    raw = sh('dumpsys notification --noredact')
    out = []
    for block in raw.split('NotificationRecord(')[1:]:
        if PKG not in block[:400]:
            continue
        m = re.search(r'android\.title=String \((.*?)\)', block)
        b = re.search(r'android\.text=String \((.*?)\)', block)
        if m:
            out.append(f'{m[1]} | {b[1] if b else ""}')
    return out


def expo_alarms() -> int:
    raw = sh('dumpsys alarm')
    return len(re.findall(r'(?m)^\s+(?:RTC|ELAPSED)\S*\s.*' + re.escape(PKG), raw))


FAST_END = ['Hedefe ulaştınız', 'Oruç tamam', 'Süre doldu']
FAST_HALF = ['Yarıyı geçtiniz', 'Yolun yarısı', 'Yarı yoldasınız']


# ---------------------------------------------------------------- signup / delete (Maestro)
def maestro(flow: Path, extra: dict) -> int:
    short = Path(os.environ.get('MAESTRO_OUT', 'C:/m1216oruc'))
    short.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}
    cmd = [MAESTRO, '--device', SERIAL, 'test', '--test-output-dir', str(short), '-e', f'METRO={METRO}']
    for k, v in extra.items():
        cmd += ['-e', f'{k}={v}']
    r = subprocess.run(cmd + [str(flow)], env=env, cwd=str(short))
    for f in sorted(short.rglob('*.png')):
        (OUT / f'mae-{f.name}').write_bytes(f.read_bytes())
    return r.returncode


def signup() -> str:
    from tempmail import Inbox  # noqa: E402
    box = Inbox.create()
    print('hesap:', box.address, flush=True)
    (ROOT / 'docs/qa/1216/oruc/hesap.txt').write_text(box.address + '\n', encoding='utf-8')
    if METRO.startswith('exp://127.0.0.1'):
        port = METRO.rsplit(':', 1)[1]
        adb('reverse', f'tcp:{port}', f'tcp:{port}')
    sh(f'pm clear {PKG}')
    sh(f'cmd locale set-app-locales {PKG} --locales tr-TR')
    rc = maestro(HERE / 'kayit.yaml', {'EMAIL': box.address, 'MAILPW': box.password, 'SHOT': 'o'})
    print('kayit.yaml çıkış', rc, flush=True)
    return box.address


# ================================================================ scenarios
def main():
    global DENS
    DENS = int(re.findall(r'\d+', sh('wm density'))[-1]) / 160
    if 'root' not in adb('root') and sh('id -u') != '0':
        sys.exit('adb root yok: saat kurulamaz ("Google APIs" imajı gerekir)')
    time.sleep(2)
    sh('service call alarm 3 s16 Europe/Istanbul')
    if '--skip-signup' not in ARGS:
        clock_auto()
        time.sleep(3)
        signup()
    real = dev_now()
    D = dt.datetime(real.year, real.month, real.day)

    # ---- O01 first visit: plan from Kayıt (09:00-19:00, "denedim") = 14:10, eating window 09:00-19:00
    set_clock(D + 12 * H)
    open_app('today-screen|fasting-screen|fasting-setup')
    to_fasting()
    root, n = wait_id('fasting-intro', 10)
    k = shot('O01-tanitim')
    check('O01a', 'İlk ziyaret tanıtım ekranıyla açılır', 'fasting-intro', 'var' if n is not None else 'yok', n is not None, k)
    tap_id('fasting-next')
    k = shot('O01-asamalar')
    st = all_texts(dump())
    check('O01b', 'Aşamalar 0-4 / 4-12 / 12-16 / 16+ sa', '0-4 sa, 4-12 sa, 12-16 sa, 16+ sa', [x for x in st if ' sa' in x], all(x in st for x in ['0-4 sa', '4-12 sa', '12-16 sa', '16+ sa']), k)
    tap_id('fasting-next')
    root, _ = wait_id('fasting-plans', 8)
    k = shot('O01-plan-secimi')
    cards = [rid_of(x) for x in root.iter('node') if rid_of(x).startswith('fasting-plan-')]
    sel = [rid_of(x) for x in root.iter('node') if rid_of(x).startswith('fasting-plan-') and x.get('selected') == 'true']
    check('O01c', 'Kayıt 09:00-19:00 + "denedim" → ilk kart ve seçili = Özel 14 sa', 'ilk=fasting-plan-custom, seçili=custom, "14 sa oruç, 10 sa beslenme"',
          f'kartlar={cards} seçili={sel} metin={"14 sa oruç, 10 sa beslenme" in all_texts(root)}',
          bool(cards) and cards[0] == 'fasting-plan-custom' and '14 sa oruç, 10 sa beslenme' in all_texts(root) and (not sel or sel == ['fasting-plan-custom']), k)
    btn = id_text(root, 'fasting-next')
    check('O01d', 'Öğün saatleri Kayıt\'tan geldiği için saat adımı atlanır (son adım = Kaydet)', 'Kaydet', btn, btn is not None and 'Kaydet' in btn, k)
    tap_id('fasting-next')
    wait_id('fasting-screen', 10)
    s = status('O01-zamanlayici-1200')
    eq('O01e', 'Plan çipi', 'Plan 14:10', s['chip'], s['kare'])
    has('O01f', '12:00 → beslenme penceresinde', s, 'Beslenme zamanı')
    eq('O01g', 'Pencere satırı', '10 sa beslenme, bitiş 19:00', s['window'], s['kare'])
    has('O01h', 'Çubuk başı', s, '09:00')
    has('O01i', 'Geçmiş boş', s, 'Oruç geçmişiniz burada görünecek')

    # ---- O02 outside the window (20:00): the next window, tomorrow 09:00-19:00
    set_clock(D + 20 * H)
    time.sleep(2)
    s = status('O02-zamanlayici-2000')
    has('O02a', '20:00 → oruç zamanı', s, 'Oruç zamanı')
    eq('O02b', 'Sonraki pencere', 'Sonraki beslenme 09:00 - 19:00', s['window'], s['kare'])
    set_clock(D + 8 * H + 59 * 60 + 50)
    time.sleep(13)
    s = status('O02-zamanlayici-0900')
    has('O02c', '08:59:50 → 09:00:03, ekran kendiliğinden pencereye geçer', s, 'Beslenme zamanı')

    # ---- O03 plans: 16:8, 18:6, 20:4, OMAD; schedule step shows the window; chip + next window follow
    set_clock(D + 20 * H)
    for pid, label, fast in [('18:6', '18:6', 18), ('20:4', '20:4', 20), ('omad', 'OMAD', 23), ('16:8', '16:8', 16)]:
        tap_id('fasting-plan-chip')
        tap_id(f'fasting-plan-{pid}')
        k = shot(f'O03-plan-{pid.replace(":", "-")}')
        tap_id('fasting-next')
        root, _ = wait_id('fasting-schedule', 8)
        k = shot(f'O03-saat-{pid.replace(":", "-")}')
        end_ = f'{(9 + 24 - fast) % 24:02d}:00'
        stx = all_texts(root)
        check(f'O03-{pid}a', f'{label}: saat adımı "{fast} sa oruç, {24 - fast} sa beslenme", çubuk {end_} 09:00 {end_}',
              f'{fast} sa oruç, {24 - fast} sa beslenme; {end_}×2; 09:00', [x for x in stx if 'sa' in x or ':' in x][:8],
              f'{fast} sa oruç, {24 - fast} sa beslenme' in stx and stx.count(end_) >= 2 and '09:00' in stx, k)
        tap_id('fasting-next')
        wait_id('fasting-screen', 10)
        s = status(f'O03-sonuc-{pid.replace(":", "-")}')
        eq(f'O03-{pid}b', f'{label}: çip', f'Plan {label}', s['chip'], s['kare'])
        eq(f'O03-{pid}c', f'{label}: 20:00 sonraki pencere', f'Sonraki beslenme 09:00 - {end_}', s['window'], s['kare'])
    # cancel: pick 20:4, X → nothing changes
    tap_id('fasting-plan-chip')
    tap_id('fasting-plan-20:4')
    tap_id('fasting-close')
    wait_id('fasting-screen', 8)
    s = status('O03-vazgec')
    eq('O03d', 'Plan seçip X: kaydedilmez', 'Plan 16:8', s['chip'], s['kare'])
    # Android back on the first step leaves without saving
    tap_id('fasting-plan-chip')
    tap_id('fasting-plan-18:6')
    sh('input keyevent KEYCODE_BACK')
    time.sleep(1.5)
    s = status('O03-geri-tusu')
    eq('O03e', 'Plan seçip Android geri: kaydedilmez', 'Plan 16:8', s['chip'], s['kare'])
    # custom: wheel to 15 h → "15:9"
    tap_id('fasting-plan-chip')
    tap_id('fasting-plan-custom')
    got = wheel_to('fasting-custom-hours', [f'{h} sa' for h in range(12, 24)], '15 sa')
    k = shot('O03-ozel-15')
    tap_id('fasting-next')
    root, _ = wait_id('fasting-schedule', 8)
    k2 = shot('O03-ozel-saat')
    check('O03f', 'Özel tekerlek 15 sa → saat adımı "15 sa oruç, 9 sa beslenme"', '15 sa oruç, 9 sa beslenme', f'tekerlek={got}; {[x for x in all_texts(root) if "beslenme" in x]}', '15 sa oruç, 9 sa beslenme' in all_texts(root), k2)
    # eating window start moved 09:00 → 12:00 (window 12:00-21:00)
    got = wheel_to('time-hour', HOURS, '12')
    k3 = shot('O03-ozel-baslangic-12')
    root = dump()
    check('O03g', 'Beslenme başlangıcı 12:00 → çubuk 21:00 12:00 21:00', '21:00×2, 12:00', f'tekerlek={got}; {[x for x in all_texts(root) if re.fullmatch(r"\d\d:\d\d", x)]}', all_texts(root).count('21:00') >= 2 and '12:00' in all_texts(root), k3)
    tap_id('fasting-next')
    wait_id('fasting-screen', 10)
    s = status('O03-ozel-sonuc-2000')
    eq('O03h', 'Özel: çip', 'Plan 15:9', s['chip'], s['kare'])
    eq('O03i', 'Özel 12:00-21:00, saat 20:00 → pencere içinde', '9 sa beslenme, bitiş 21:00', s['window'], s['kare'])
    # back to 16:8, window from 09:00 again (the wheel back to 09)
    tap_id('fasting-plan-chip')
    tap_id('fasting-plan-16:8')
    tap_id('fasting-next')
    wait_id('fasting-schedule', 8)
    wheel_to('time-hour', HOURS, '09')
    tap_id('fasting-next')
    wait_id('fasting-screen', 10)
    s = status('O03-16-8-geri')
    eq('O03j', '16:8, 09:00\'a dönüş', 'Sonraki beslenme 09:00 - 17:00', s['window'], s['kare'])
    # kill / open: the plan stays
    kill_open()
    to_fasting()
    s = status('O03-oldur-ac')
    eq('O03k', 'Öldür-aç sonrası plan', 'Plan 16:8', s['chip'], s['kare'])

    # ---- O04 start now at 20:00:00 (16:8) → goal Sat 12:00
    set_clock(D + 20 * H)
    tap_id('fasting-start')
    root, _ = wait_id('fasting-start-now', 8)
    k = shot('O04-baslat-sayfasi')
    eq('O04a', 'Başlat sayfası "Şimdi, 20:00"', 'Şimdi, 20:00', id_text(root, 'fasting-start-now'), k)
    check('O04b', 'İlk başlatmada ipucu satırı', 'fasting-start-tip var', 'var' if by_id(root, 'fasting-start-tip') is not None else 'yok', by_id(root, 'fasting-start-tip') is not None, k)
    tb = dev_now()
    tap_id('fasting-start-now', settle=2)
    ta = dev_now()
    T1, SL = tb, (ta - tb).total_seconds()
    END1 = T1 + 16 * H
    s = status('O04-oruc-basladi')
    check_remaining('O04c', 'Kalan süre = başlangıç + 16 sa − şimdi', s, END1, SL)
    has('O04d', 'Hedef satırı', s, f'16 sa oruç, bitiş {when(END1)}')
    check('O04e', 'Başlangıç hücresi', when(T1), s['start'], s['start'] is not None and when(T1) in s['start'], s['kare'])
    check('O04f', 'Hedef bitiş hücresi', when(END1), s['goal'], s['goal'] is not None and when(END1) in s['goal'], s['kare'])
    has('O04g', 'Aşama', s, 'İlk saatler')
    has('O04h', 'Sonraki aşama (4 sa işareti)', s, 'Sonraki aşamaya 3 sa 59 dk')
    # end sheet: "Devam et" keeps the fast
    tap_id('fasting-end')
    root, _ = wait_id('fasting-end-cancel', 6)
    k = shot('O04-bitir-sorusu')
    tap_id('fasting-end-cancel')
    s = status('O04-devam-et')
    check('O04i', '"Orucu bitir" → "Devam et": oruç sürer', 'fasting-clock var', s['clock'], s['clock'] is not None, s['kare'])

    # ---- O05 kill / open and background: the timer runs on the wall clock
    kill_open()
    to_fasting()
    s = status('O05-oldur-ac')
    check_remaining('O05a', 'Öldür-aç: kalan süre sürüyor', s, END1, SL)
    sh('input keyevent KEYCODE_HOME')
    time.sleep(1)
    set_clock(D + 22 * H)
    sh(f'am start -a android.intent.action.VIEW -d {METRO} {PKG}')
    time.sleep(4)
    wait_id('fasting-screen', 20)
    s = status('O05-arka-plan-2200')
    check_remaining('O05b', 'Arka planda 2 sa: 22:00\'da kalan 14 sa', s, END1, SL)
    has('O05c', '22:00 sonraki aşama (02:00 ... 4 sa işareti 00:00)', s, 'Sonraki aşamaya 1 sa 59 dk')

    # ---- O06 midnight with the app open
    set_clock(D + 23 * H + 59 * 60 + 40)
    s = status('O06-gece-2359')
    has('O06a', '23:59:4x aşama', s, 'İlk saatler')
    time.sleep(25)
    s = status('O06-gece-0000')
    check_remaining('O06b', 'Gece yarısından sonra kalan süre', s, END1, SL)
    has('O06c', '00:00 sonrası aşama 4 sa geçti', s, 'Oruç sürüyor')
    check('O06d', 'Gece yarısından sonra başlangıç hücresi değişmez', when(T1), s['start'], s['start'] is not None and when(T1) in s['start'], s['kare'])
    has('O06e', 'Gece yarısından sonra hedef satırı', s, f'16 sa oruç, bitiş {when(END1)}')

    # ---- O07 start moved back: 20:00 → 18:00 the day before (wheel); a future start is refused
    set_clock(D + dt.timedelta(days=1, minutes=5))
    tap_id('fasting-edit-start')
    wait_id('time-hour', 8)
    k = shot('O07-baslangic-duzenle')
    got = wheel_to('time-hour', HOURS, '18')
    dayw = wheel_value('time-day')
    k = shot('O07-baslangic-18')
    check('O07a', 'Başlangıç tekerleği: Dün 18:00', 'Dün + 18', f'gün={dayw} saat={got}', bool(dayw and dayw.endswith('Dün') and got and got.endswith('18')), k)
    tap_id('fasting-save-start')
    T1 = D + 18 * H  # pickedAt: whole minutes (seconds 0)
    END1 = T1 + 16 * H
    s = status('O07-baslangic-kaydedildi')
    check_remaining('O07b', 'Geriye dönük başlangıç: kalan = 18:00+16 sa − şimdi', s, END1)
    has('O07c', 'Hedef satırı yeni başlangıçla', s, f'16 sa oruç, bitiş {when(END1)}')
    # future: day wheel → Bugün, hour 23 (now is 00:05)
    tap_id('fasting-edit-start')
    wait_id('time-day', 8)
    wheel_to('time-day', ['Bugün', 'Dün'], 'Bugün')
    wheel_to('time-hour', HOURS, '23')
    root = dump()
    k = shot('O07-gelecek-saat')
    prob = id_text(root, 'fasting-start-problem')
    save = by_id(root, 'fasting-save-start')
    eq('O07d', 'Gelecek başlangıç uyarısı', 'Başlangıç saati henüz gelmedi', prob, k)
    check('O07e', 'Gelecek başlangıçta Kaydet pasif', 'enabled=false', f"enabled={save.get('enabled') if save is not None else None}", save is not None and save.get('enabled') == 'false', k)
    tap_id('fasting-save-start', settle=1)
    tap_id('fasting-sheet-cancel', 5)
    s = status('O07-gelecek-kaydedilmedi')
    check_remaining('O07f', 'Gelecek saat kaydedilmedi (kalan değişmedi)', s, END1)

    # ---- O08 goal moved 16 → 18 h
    tap_id('fasting-edit-goal')
    wait_id('fasting-goal-hours', 8)
    got = wheel_to('fasting-goal-hours', [f'{h} sa' for h in range(1, 73)], '18 sa')
    root = dump()
    k = shot('O08-hedef-18')
    END1 = T1 + 18 * H
    check('O08a', 'Hedef sayfası bitiş önizlemesi', f'Hedef bitiş: {when(END1)}', [x for x in all_texts(root) if 'Hedef bitiş' in x], f'Hedef bitiş: {when(END1)}' in all_texts(root), k)
    tap_id('fasting-save-goal')
    s = status('O08-hedef-kaydedildi')
    check_remaining('O08b', 'Hedef 18 sa: kalan', s, END1)
    has('O08c', 'Hedef satırı 18 sa', s, f'18 sa oruç, bitiş {when(END1)}')
    eq('O08d', 'Plan değişmez', 'Plan 16:8', s['chip'], s['kare'])

    # ---- O09 a meal during the fast: Ana sayfa "Öğün ekle" asks; Hayır keeps the fast; Evet ends it and opens the camera
    tap_id('tab-today')
    wait_id('today-screen', 10)
    # the other way in: Ara (fab-search) → "elma" → the first food → Günlüğe ekle; does it ask like "Öğün ekle"?
    tap_id('fab-search')
    wait_id('food-search-input', 10)
    sh('input text elma')
    time.sleep(3)
    asked = None
    if tap_id('food-.*', 15):
        root, n = wait_id('save-to-log|message|alertTitle', 15)
        asked = n is not None and rid_of(n) in ('message', 'alertTitle')
        k = shot('O09-ara-elma')
        if n is not None and rid_of(n) == 'save-to-log':
            tap_id('save-to-log', settle=2)
            root, n = wait_id('message|alertTitle|today-screen', 10)
            asked = n is not None and rid_of(n) in ('message', 'alertTitle')
            k = shot('O09-ara-elma-kaydet')
            if asked:
                tap_text('(?i)hay[ıi]r|HAYIR')
    wait_id('today-screen', 10)
    to_fasting()
    s = status('O09-ara-sonrasi')
    check('O09g', 'Oruçta Ara ile yemek kaydı: "Öğün ekle" gibi sorar mı', 'Orucu bitirip öğün eklensin mi? (FAB ile aynı)',
          'soru geldi' if asked else 'soru yok; yemek günlüğe yazıldı, oruç sürüyor' if s['clock'] else 'soru yok', bool(asked), s['kare'])
    tap_id('tab-today')
    wait_id('today-screen', 10)
    tap_id('fab-add')
    root, n = wait_id('message|alertTitle', 6)
    k = shot('O09-ogun-sorusu')
    q = [x for x in all_texts(root or dump()) if 'Orucu' in x]
    check('O09a', 'Oruçta Öğün ekle → soru', 'Orucu bitirip öğün eklensin mi?', q, 'Orucu bitirip öğün eklensin mi?' in q, k)
    tap_text('(?i)hay[ıi]r|HAYIR')
    to_fasting()
    s = status('O09-hayir')
    check_remaining('O09b', 'Hayır: oruç sürer, kalan aynı', s, END1)
    tap_id('tab-today')
    wait_id('today-screen', 10)
    E1 = dev_now()
    tap_id('fab-add')
    tap_text('(?i)evet|EVET')
    root, n = wait_id('capture-screen|ai-consent-sheet|ai-decline', 15)
    k = shot('O09-evet-kamera')
    check('O09c', 'Evet: kamera açılır', 'capture-screen', rid_of(n) if n is not None else None, n is not None, k)
    tap_id('ai-decline', 3)
    tap_id('capture-close', 5)
    tap_id('nudge-close', 3)
    to_fasting()
    s = status('O09-oruc-bitti')
    has('O09d', 'Oruç bitti → bekleme ekranı', s, 'Orucu başlat')
    r0 = by_id(s['root'], 'fasting-record-0')
    rows = texts(r0)
    dur = E1 - T1
    exp_row = [f'{E1.day} {MON[E1.month - 1]}', f'{hhmm(T1)} - {E1.day} {MON[E1.month - 1]}', hm(dur)]
    check('O09e', 'Geçmiş satırı: gece yarısını aşan oruç (başlangıç günü, bitiş günü adıyla, süre)',
          f'başlık {T1.day} {MON[T1.month - 1]}, "{hhmm(T1)} - {E1.day} {MON[E1.month - 1]} {hhmm(E1)}"±1dk, {hm(dur)}±1dk, hedef etiketi YOK', rows,
          bool(rows) and any(f'{T1.day} {MON[T1.month - 1]}' in x for x in rows) and any(x.startswith(f'{hhmm(T1)} - {E1.day} {MON[E1.month - 1]}') for x in rows)
          and any(abs(hm_min(x) * 60 - dur.total_seconds()) <= 120 for x in rows if hm_min(x) is not None)
          and 'Hedefe ulaşıldı' not in rows, s['kare'])
    has('O09f', 'Son oruçtan beri sayacı', s, next((x for x in s['all'] if x.startswith('Son oruçtan beri')), 'Son oruçtan beri 00:0'))

    # ---- O10 fast 2 from a picked time (today 02:00), notifications: switch on with reminders off (Kayıt "Şimdilik hayır")
    set_clock(D + dt.timedelta(days=1, hours=3))
    tap_id('fasting-start')
    tap_id('fasting-start-other')
    wait_id('time-hour', 8)
    # a start before the last fast ended (fast 1 ended ~00:06 today): Dün 23:00 overlaps it
    wheel_to('time-day', ['Bugün', 'Dün'], 'Dün')
    wheel_to('time-hour', HOURS, '23')
    root = dump()
    k = shot('O10-ortusen-baslangic')
    btn = by_id(root, 'fasting-start-at')
    check('O10x', 'Önceki orucun bitişinden önceki başlangıç (Dün 23:00, önceki oruç 00:0x\'te bitti)', 'uyarı / engel (çakışan iki oruç)',
          f"uyarı={id_text(root, 'fasting-start-problem')} Başlat enabled={btn.get('enabled') if btn is not None else None}", None, k,
          'kodda kontrol yok (domain/fasting.ts startFast): çakışan kayıt oluşur; seçilmedi, 02:00\'a dönüldü')
    wheel_to('time-day', ['Bugün', 'Dün'], 'Bugün')
    got = wheel_to('time-hour', HOURS, '02')
    wheel_to('time-minute', MINS, '00')
    k = shot('O10-baska-zaman-0200')
    tap_id('fasting-start-at', settle=2)
    T2 = D + dt.timedelta(days=1, hours=2)
    END2 = T2 + 16 * H
    s = status('O10-oruc2')
    check_remaining('O10a', 'Başka zaman 02:00: kalan = 18:00 − 03:00', s, END2)
    check('O10b', 'Hedef geri alındı: yeni oruç planın 16 sa\'ini alır', f'16 sa oruç, bitiş {when(END2)}', [x for x in s['all'] if 'bitiş' in x], f'16 sa oruç, bitiş {when(END2)}' in s['all'], s['kare'])
    before = expo_alarms()
    tap_id('fasting-notify')
    tap_id('permission_allow_button', 6)
    tap_text('(?i)allow|izin ver', 3)
    root = dump()
    k = shot('O10-bildirim-acik')
    sw = by_id(root, 'fasting-notify')
    on = sw is not None and any(x.get('checked') == 'true' for x in sw.iter('node'))
    check('O10c', '"Bitişte bildir" açılır (izin verildi)', 'checked', on, on, k)
    after = expo_alarms()
    # the fast's half (10:00) and goal (18:00) notes: AlarmManager entries of Expo Go
    check('O10d', 'Bildirim planlandı (Expo Go alarm sayısı artar)', f'> {before}', after, after > before, k,
          'Kayıt\'ta hatırlatıcıya "Şimdilik hayır" dendi (notif.on=false)')
    sh('service call notification 1')
    set_clock(D + dt.timedelta(days=1, hours=10, seconds=20))
    time.sleep(8)
    titles = notif_titles()
    k = shot('O10-yarisi-1000')
    check('O10e', 'Yarı bildirimi 10:00 (02:00 + 8 sa)', ' / '.join(FAST_HALF), titles, any(any(h in t for h in FAST_HALF) for t in titles), k,
          'switch açık, izin var, ana bildirim anahtarı Kayıt\'tan kapalı')
    # Ayarlar → Bildirimler: the master switch on; then the goal note must come at 18:00
    tap_id('tab-today')
    scroll_top()
    tap_id('open-settings')
    scroll_to('settings-notifications')
    tap_id('settings-notifications')
    root, _ = wait_id('settings-notifications-screen', 8)
    k = shot('O10-ayarlar-bildirim')
    m = by_id(root, 'notif-master')
    master_was = m is not None and any(x.get('checked') == 'true' for x in m.iter('node'))
    check('O10f', 'Ayarlar ana bildirim anahtarı (Kayıt "Şimdilik hayır" sonrası)', 'bilgi', 'açık' if master_was else 'kapalı', None, k)
    if not master_was:
        tap_id('notif-master')
    k = shot('O10-ana-anahtar-acik')
    root = dump()
    fs = by_id(root, 'notif-fasting')
    fon = fs is not None and any(x.get('checked') == 'true' for x in fs.iter('node'))
    check('O10g', 'Ayarlar → Oruç anahtarı Oruç ekranıyla aynı', 'açık', 'açık' if fon else ('yok' if fs is None else 'kapalı'), fon, k)
    sh('input keyevent KEYCODE_BACK')
    time.sleep(1)
    sh('input keyevent KEYCODE_BACK')
    time.sleep(1)
    to_fasting()
    sh('service call notification 1')
    set_clock(END2 + dt.timedelta(seconds=20))
    time.sleep(8)
    titles = notif_titles()
    k = shot('O10-bitis-1800')
    check('O10h', 'Bitiş bildirimi 18:00', ' / '.join(FAST_END), titles, any(any(h in t for h in FAST_END) for t in titles), k)
    if any(any(h in t for h in FAST_END) for t in titles):
        # the note opens Oruç: from Ana sayfa, the shade, a tap on the note
        tap_id('tab-today')
        sh('cmd statusbar expand-notifications')
        time.sleep(2)
        tap_text('|'.join(f'{h}.*' for h in FAST_END), 8)
        root, n = wait_id('fasting-screen', 10)
        k = shot('O10-bildirime-dokun')
        check('O10k', 'Bildirime dokununca Oruç ekranı açılır', 'fasting-screen', 'açıldı' if n is not None else 'açılmadı', n is not None, k)
    sh('cmd statusbar collapse')
    to_fasting()
    s = status('O10-sure-doldu')
    has('O10i', 'Süre dolunca başlık', s, 'Plan süresi doldu')
    check_elapsed('O10j', 'Süre dolunca sayaç geçen süreyi sayar', s, T2)

    # ---- O11 end at 18:30 (16 h 30 min, goal reached); a <1 min fast leaves no row
    set_clock(END2 + 30 * 60 * dt.timedelta(seconds=1))
    tap_id('fasting-end')
    root, _ = wait_id('fasting-end-confirm', 6)
    k = shot('O11-bitir-sorusu')
    has_txt = '16 sa 30 dk oruç tuttunuz' in all_texts(root)
    check('O11a', 'Bitir sorusu süresi', '16 sa 30 dk oruç tuttunuz', [x for x in all_texts(root) if 'tuttunuz' in x], has_txt, k)
    tap_id('fasting-end-confirm', settle=0.3)
    k = shot('O11-bitti-toast')
    s = status('O11-bitti')
    rows0 = texts(by_id(s['root'], 'fasting-record-0'))
    check('O11b', 'Geçmiş 1. satır: 02:00 - 18:30, 16 sa 30 dk, Hedefe ulaşıldı', '02:00 - 18:30 · 16 sa 30 dk · Hedefe ulaşıldı', rows0,
          '02:00 - 18:30' in rows0 and '16 sa 30 dk' in rows0 and 'Hedefe ulaşıldı' in rows0, s['kare'])
    rows1 = texts(by_id(s['root'], 'fasting-record-1'))
    check('O11c', 'Geçmiş 2. satır = ilk oruç (erken bitti, etiket yok)', f'{hhmm(T1)} - … · Hedefe ulaşıldı YOK', rows1, bool(rows1) and any(x.startswith(hhmm(T1)) for x in rows1) and 'Hedefe ulaşıldı' not in rows1, s['kare'])
    tap_id('fasting-start')
    tap_id('fasting-start-now', settle=3)
    tap_id('fasting-end')
    tap_id('fasting-end-confirm', settle=2)
    s = status('O11-kisa-oruc')
    check('O11d', '1 dk\'dan kısa oruç geçmişe yazılmaz', 'fasting-record-2 yok', 'var' if by_id(s['root'], 'fasting-record-2') is not None else 'yok', by_id(s['root'], 'fasting-record-2') is None, s['kare'])

    # ---- O12 a finished fast corrected: end later than now refused; end before start refused; a real edit saved
    tap_id('fasting-record-0')
    wait_id('fasting-record-end', 8)
    tap_id('fasting-record-end')
    wheel_to('time-hour', HOURS, '22')
    root = dump()
    k = shot('O12-bitis-gelecek')
    eq('O12a', 'Kayıt bitişi gelecekte → uyarı', 'Bitiş saati henüz gelmedi', id_text(root, 'fasting-record-problem'), k)
    save = by_id(root, 'fasting-record-save')
    check('O12b', 'Uyarıda Kaydet pasif', 'enabled=false', save.get('enabled') if save is not None else None, save is not None and save.get('enabled') == 'false', k)
    wheel_to('time-hour', HOURS, '01')
    root = dump()
    k = shot('O12-bitis-baslangictan-once')
    eq('O12c', 'Bitiş başlangıçtan önce → uyarı', 'Bitiş, başlangıçtan sonra olmalı', id_text(root, 'fasting-record-problem'), k)
    wheel_to('time-hour', HOURS, '17')
    tap_id('fasting-record-save')
    s = status('O12-kayit-duzeltildi')
    rows0 = texts(by_id(s['root'], 'fasting-record-0'))
    check('O12d', 'Bitiş 17:30\'a çekildi → 15 sa 30 dk, hedef etiketi kalkar', '02:00 - 17:30 · 15 sa 30 dk · etiket yok', rows0,
          '02:00 - 17:30' in rows0 and '15 sa 30 dk' in rows0 and 'Hedefe ulaşıldı' not in rows0, s['kare'])
    # delete the first fast (row 1) with its confirmation
    tap_id('fasting-record-1')
    tap_id('fasting-record-delete')
    root, _ = wait_id('fasting-delete-confirm', 6)
    k = shot('O12-sil-onay')
    tap_id('fasting-delete-confirm', settle=0.3)
    shot('O12-silindi-toast')
    s = status('O12-silindi')
    check('O12e', 'Silinen oruç gider, diğeri kalır', 'record-0 var, record-1 yok', f"0={'var' if by_id(s['root'], 'fasting-record-0') is not None else 'yok'} 1={'var' if by_id(s['root'], 'fasting-record-1') is not None else 'yok'}",
          by_id(s['root'], 'fasting-record-0') is not None and by_id(s['root'], 'fasting-record-1') is None, s['kare'])
    kill_open()
    to_fasting()
    s = status('O12-oldur-ac')
    rows0 = texts(by_id(s['root'], 'fasting-record-0'))
    check('O12f', 'Öldür-aç: geçmiş ve düzeltme kalıcı', '02:00 - 17:30 · 15 sa 30 dk', rows0, '02:00 - 17:30' in rows0 and '15 sa 30 dk' in rows0, s['kare'])

    # ---- O13 an eating window past midnight: 16:8 from 20:00 → 20:00-04:00; at 01:00 it is eating time (yesterday's window)
    tap_id('fasting-plan-chip')
    tap_id('fasting-plan-16:8')
    tap_id('fasting-next')
    wait_id('fasting-schedule', 8)
    wheel_to('time-hour', HOURS, '20')
    root = dump()
    k = shot('O13-pencere-20-04')
    check('O13a', 'Saat adımı çubuğu 04:00 20:00 04:00', '04:00×2, 20:00', [x for x in all_texts(root) if re.fullmatch(r'\d\d:\d\d', x)], all_texts(root).count('04:00') >= 2 and '20:00' in all_texts(root), k)
    tap_id('fasting-next')
    wait_id('fasting-screen', 10)
    set_clock(D + dt.timedelta(days=2, hours=1))
    time.sleep(2)
    s = status('O13-0100')
    has('O13b', '01:00 → dünkü pencere sürüyor', s, 'Beslenme zamanı')
    eq('O13c', '01:00 pencere satırı', '8 sa beslenme, bitiş 04:00', s['window'], s['kare'])
    set_clock(D + dt.timedelta(days=2, hours=5))
    time.sleep(2)
    s = status('O13-0500')
    eq('O13d', '05:00 → sonraki pencere bu akşam', 'Sonraki beslenme 20:00 - 04:00', s['window'], s['kare'])

    # ---- O14 statistics: Ana sayfa "Sizin için" (domain/advice.ts "fasts": the last 7 days, count + average hours)
    tap_id('tab-today')
    wait_id('today-screen', 10)
    found = None
    for i in range(8):
        root = dump()
        found = next((x for x in all_texts(root) if re.search(r'oruç, ortalama|Oruç penceresi', x)), None)
        if found:
            break
        sh('input swipe 540 1700 540 1000 600')
        time.sleep(1)
    k = shot('O14-sizin-icin')
    check('O14a', 'Sizin için: oruç özeti (1 oruç, ortalama 15,5 sa)', '1 oruç, ortalama 15,5 sa', found, found is not None and '15,5' in found, k,
          'kart sıralaması yer verirse görünür; yoksa NOT')


def finish(delete: bool):
    clock_auto()
    time.sleep(3)
    if delete:
        rc = maestro(E2E / '1155/delete.yaml', {'SHOT': 'o-sil'})
        print('delete.yaml çıkış', rc, flush=True)


if __name__ == '__main__':
    ok = False
    try:
        main()
        ok = True
    except Exception as e:  # the clock goes back to automatic whatever happens
        import traceback
        traceback.print_exc()
        shot('HATA')
    finally:
        finish('--keep' not in ARGS)
        bad = [r for r in results if r['sonuc'] != 'GEÇTİ']
        print(f'\n{len(results)} kontrol, {len(bad)} GEÇMEDİ')
        for r in bad:
            print('  ', r['kod'], r['senaryo'], '| beklenen:', r['beklenen'], '| görülen:', r['gorulen'])
