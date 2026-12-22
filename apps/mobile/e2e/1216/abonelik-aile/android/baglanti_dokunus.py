"""
1216 abonelik-aile L1–L6 (R9-3, a72eba026): ödeme ekranındaki HER bağlantıya insan parmağı gibi dokunur — ortasından ve
dört kenarından (öğe sınırının 3 px içi) — ve doğru sayfanın açıldığını ekranın kimlik ağacından kanıtlar.

Öğe sınırları `maestro hierarchy` (resource-id = testID), dokunuş `adb shell input tap`. Her dokunuştan sonra kare
(adb screencap) ve açılan ekran; sonra geri (Android geri tuşu) ve ödeme ekranı yeniden beklenir. Ödeme ekranında
çağrılır (odemeye-in.yaml sonrası). Sonuç: <OUT>/baglantilar.json + kareler L-<bağlantı>-<nokta>.png.

  python baglanti_dokunus.py <serial> <out-dir>
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SERIAL, OUT = sys.argv[1], Path(sys.argv[2])
# iOS (ios-testci, macOS): PLATFORM=ios, SERIAL = simülatör udid; dokunuş ve geri Maestro'nun tek adımlık akışlarıyla
IOS = os.environ.get('PLATFORM') == 'ios'
APP = 'ai.orwee.app' if IOS else 'host.exp.exponent'
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))

# bağlantı → açılması gereken ekranın testID'si (ya da özel durum)
LINKS = {
    'offer-terms': 'legal-terms',
    'offer-privacy': 'legal-privacy',
    'offer-family-code': 'family-screen',
    'offer-settings': 'settings-screen',
    # Expo Go'da mağaza yok: geri yükle ödeme ekranında kalır ("Satın alma, uygulamanın mağaza sürümünde çalışır.")
    'offer-restore': 'offer-screen',
    # Google Play'in / iOS Ayarlar'ın abonelikler sayfası: başka uygulama öne gelir (iOS'ta da 'PLAY' diye yazılır)
    'offer-cancel-how': 'PLAY',
}
SCREENS = ['legal-terms', 'legal-privacy', 'family-screen', 'settings-screen', 'offer-screen']


def adb(*a: str) -> str:
    return subprocess.run([ADB, '-s', SERIAL, *a], capture_output=True, text=True).stdout


def hierarchy() -> dict:
    r = subprocess.run([MAESTRO, '--device', SERIAL, 'hierarchy'], capture_output=True, text=True, encoding='utf-8',
                       env={**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'})
    s = r.stdout
    return json.loads(s[s.index('{'):])


def walk(n: dict):
    yield n
    for c in n.get('children', []) or []:
        yield from walk(c)


def ids(h: dict) -> dict:
    out = {}
    for n in walk(h):
        a = n.get('attributes', {})
        rid = a.get('resource-id')
        if rid and a.get('bounds'):
            out.setdefault(rid, a['bounds'])
    return out


def bounds(b: str):
    x1, y1, x2, y2 = map(int, re.findall(r'-?\d+', b))
    return x1, y1, x2, y2


def step(yaml_body: str) -> None:
    f = OUT / '_adim.yaml'
    f.write_text(f'appId: {APP}\n---\n{yaml_body}\n', encoding='utf-8')
    subprocess.run([MAESTRO, '--device', SERIAL, 'test', str(f)], capture_output=True, env={**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'})


def tap(x: int, y: int) -> None:
    if IOS:
        step(f'- tapOn:\n    point: "{x},{y}"')
    else:
        adb('shell', 'input', 'tap', str(x), str(y))


def back() -> None:
    if IOS:
        # iOS'ta geri tuşu yok: sol kenardan kaydırma; başka uygulamadaysa Orwee'yi öne getir
        step('- launchApp:\n    stopApp: false\n- swipe:\n    start: 1%, 50%\n    end: 85%, 50%\n    duration: 400')
    else:
        adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')


def foreground() -> str:
    if IOS:
        return APP if any(k.startswith(('offer-', 'legal-', 'family-', 'settings-')) for k in ids(hierarchy())) else 'DIS-UYGULAMA'
    s = adb('shell', 'dumpsys', 'activity', 'activities')
    m = re.search(r'mResumedActivity.*? ([\w.]+)/', s) or re.search(r'topResumedActivity.*? ([\w.]+)/', s)
    return m.group(1) if m else '?'


def screen_now() -> str:
    fg = foreground()
    if fg != APP:
        return 'PLAY' if ('vending' in fg or fg == 'DIS-UYGULAMA') else fg
    have = ids(hierarchy())
    # the deepest screen wins: a pushed screen sits over the paywall in the tree
    for s in SCREENS:
        if s in have:
            return s
    return 'bilinmeyen'


def back_to_offer() -> bool:
    for _ in range(4):
        have = ids(hierarchy())
        if 'offer-screen' in have and not any(s in have for s in SCREENS[:4]):
            return True
        back()
        time.sleep(2.5)
    return False


def shot(name: str) -> None:
    if IOS:
        subprocess.run(['xcrun', 'simctl', 'io', SERIAL, 'screenshot', str(OUT / name)], capture_output=True)
        return
    with open(OUT / name, 'wb') as f:
        f.write(subprocess.run([ADB, '-s', SERIAL, 'exec-out', 'screencap', '-p'], capture_output=True).stdout)


OUT.mkdir(parents=True, exist_ok=True)
rows = []
for link, want in LINKS.items():
    have = ids(hierarchy())
    if link not in have:
        rows.append({'link': link, 'nokta': '-', 'beklenen': want, 'acilan': 'BAĞLANTI EKRANDA YOK', 'gecti': False})
        continue
    x1, y1, x2, y2 = bounds(have[link])
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    points = {'orta': (cx, cy), 'ust': (cx, y1 + 3), 'alt': (cx, y2 - 3), 'sol': (x1 + 3, cy), 'sag': (x2 - 3, cy)}
    for name, (x, y) in points.items():
        if not back_to_offer():
            rows.append({'link': link, 'nokta': name, 'beklenen': want, 'acilan': 'ödeme ekranına dönülemedi', 'gecti': False})
            break
        tap(x, y)
        time.sleep(3)
        got = screen_now()
        ok = got == want
        tag = f'L-{link.removeprefix("offer-")}-{name}' + ('' if ok else '-X')
        shot(f'{tag}.png')
        rows.append({'link': link, 'sinir': [x1, y1, x2, y2], 'nokta': name, 'xy': [x, y], 'beklenen': want, 'acilan': got, 'gecti': ok})
        print(f'{link:18} {name:5} ({x},{y}) beklenen {want:15} açılan {got:15} {"GEÇTİ" if ok else "HATA"}', flush=True)
back_to_offer()
(OUT / 'baglantilar.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
bad = [r for r in rows if not r['gecti']]
print('HATA sayısı:', len(bad), flush=True)
sys.exit(1 if bad else 0)
