"""QA 1176 Y-G134 (lead 1213): the largest system font on Android, in Expo Go, from the run itself.

Expo Go reads the system font scale like any app; adb sets it without root:
  adb shell settings put system font_scale 2.0     (Android 14+: "largest"; 1.3 on older images)

  python g134_yazi_boyutu.py <flow.yaml> [maestro test args ...]

Runs the given flow (e.g. bireysel-ek2.yaml, isletme-ek.yaml: every screenshot of it is then at the largest font) with
the scale up, puts it back to 1.0 afterwards even when the flow fails. Pass = no cut or overflowing text in the
screenshots (checked by eye, same as the other look rows).
"""
import os
import subprocess
import sys
from pathlib import Path

ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
SCALE = os.environ.get('FONT_SCALE', '2.0')
if len(sys.argv) < 2:
    raise SystemExit(__doc__)
sdk = int(subprocess.run([ADB, 'shell', 'getprop', 'ro.build.version.sdk'], capture_output=True, text=True).stdout.strip() or 0)
scale = SCALE if sdk >= 34 else '1.3'
subprocess.run([ADB, 'shell', 'settings', 'put', 'system', 'font_scale', scale], check=True)
try:
    rc = subprocess.run(['maestro', 'test', *sys.argv[1:]]).returncode
finally:
    subprocess.run([ADB, 'shell', 'settings', 'put', 'system', 'font_scale', '1.0'])
print(f'G134: font_scale {scale} (sdk {sdk}), flow exit {rc}')
sys.exit(rc)
