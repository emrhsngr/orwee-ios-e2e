"""QA 1176 Y-G152 (lead 1213): gün dönümü on the Android emulator, without waiting for midnight.

Needs an emulator image WITHOUT Play Store ("Google APIs" system image): only those let `adb root`, and the system clock
can then be set. Expo Go installs there like on any image. The app must be signed in, past sign-up, on Ana sayfa
(run after giris.yaml / a finished bireysel flow).

  python g152_gun_donumu.py <out-dir>

Steps: automatic time off -> clock to today 23:59:30 -> screenshot of Ana sayfa's day chip -> wait 60 s with the app
open -> screenshot again (state/logDay.ts followCalendarDay must have moved Bugün to the new day) -> automatic time
back on. Pass = the two chip texts differ and the second is "Bugün" for the new date (read by eye or by
check_ids.py); the clock is restored even when a step fails.
"""
import datetime as dt
import os
import subprocess
import sys
import time
from pathlib import Path

ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else 'g152')
OUT.mkdir(parents=True, exist_ok=True)


def adb(*a: str, check: bool = True) -> str:
    r = subprocess.run([ADB, *a], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if check and r.returncode != 0:
        raise SystemExit(f'adb {" ".join(a)}: {r.stderr.strip()}')
    return r.stdout.strip()


def shot(name: str) -> None:
    with open(OUT / f'{name}.png', 'wb') as fh:
        fh.write(subprocess.run([ADB, 'exec-out', 'screencap', '-p'], capture_output=True).stdout)
    # the day chip's text from the view tree (testID day-picker -> resource-id on Android)
    adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml', check=False)
    (OUT / f'{name}.xml').write_text(adb('shell', 'cat', '/sdcard/ui.xml', check=False), encoding='utf-8')


if 'root' not in adb('root', check=False) and adb('shell', 'id', '-u') != '0':
    raise SystemExit('adb root refused: use a "Google APIs" emulator image (no Play Store)')
time.sleep(2)
adb('shell', 'settings', 'put', 'global', 'auto_time', '0')
try:
    today = dt.date.today()
    adb('shell', 'date', today.strftime('%m%d') + '2359' + today.strftime('%Y') + '.30')
    adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.TIME_SET', check=False)
    time.sleep(3)
    shot('G152-once-2359')
    time.sleep(60)
    shot('G152-sonra-0000')
    print(f'G152: screenshots in {OUT} (compare the day-picker text in the two .xml files)')
finally:
    adb('shell', 'settings', 'put', 'global', 'auto_time', '1')
    adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.TIME_SET', check=False)
