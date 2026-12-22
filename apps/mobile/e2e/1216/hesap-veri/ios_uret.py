"""
QA 1216 hesap-veri: the iOS copies of the Android flows (as e2e/1176/ios was made from e2e/1176/android). The iOS app
is the simulator build (ai.orwee.app, deep links orwee://), opened with launchApp; the sign-in is 1176/ios/giris.yaml;
the shared steps (gun, yemek, su, kilo, oku, karsilastir, gunler, sorular) are used from android/ as they are.
  python apps/mobile/e2e/1216/hesap-veri/ios_uret.py
ios/tasima.yaml is written by hand (no adb on iOS: the files go through "Dosyalar'a Kaydet").
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
A, I = HERE / 'android', HERE / 'ios'
SHARED = ('gun', 'yemek', 'su', 'kilo', 'oku', 'karsilastir', 'gunler')
HEAD = '# iOS kopyası: android/{name} akışından ios_uret.py ile üretildi (elle düzeltme yok; android/ düzeltilir, yeniden üretilir).\n'


def conv(name: str) -> str:
    t = (A / name).read_text(encoding='utf-8')
    t = t.replace('appId: host.exp.exponent', 'appId: ai.orwee.app')
    t = t.replace('file: ../../../1176/android/giris.yaml', 'file: ../../../1176/ios/giris.yaml')
    t = t.replace('file: ../../../1176/android/ac.yaml', 'file: ac.yaml')
    t = t.replace('${METRO}/--/', 'orwee://')
    for s in SHARED:
        t = re.sub(rf'file: {s}\.yaml', f'file: ../android/{s}.yaml', t)
    t = re.sub(r'\$\{D([012])\}', r'${output.d\1}', t)
    if name == 'kayit.yaml':
        t = re.sub(r'- runFlow:\n    file: ac\.yaml\n    env:\n      WAIT: intro-video\|onboarding-who\n      SHOT: \$\{SHOT\}-00-acilis\n',
                   '- launchApp:\n    clearState: true\n    clearKeychain: true\n- extendedWaitUntil:\n    visible:\n'
                   '      id: intro-video|onboarding-who\n    timeout: 180000\n- takeScreenshot: ${SHOT}-00-acilis\n', t)
        assert 'clearState' in t
    if name in ('veri-dongu.yaml', 'diller.yaml'):
        t = t.replace('\n---\n', '\n---\n- runFlow:\n    file: ../android/gunler.yaml\n', 1)
    if name == 'diller.yaml':
        # diller runs on its own on iOS: a signed-in account first (kayit), then the loop
        t = t.replace('- runFlow:\n    file: ac.yaml\n    env:\n      WAIT: today-screen\n      SHOT: ${SHOT}-HV11-acilis\n',
                      '- runFlow:\n    file: kayit.yaml\n    env:\n      SHOT: ${SHOT}-HV11-kayit\n', 1)
    return HEAD.format(name=name) + t


AC = '''# QA 1216 hesap-veri (iOS): the app opened again without clearing it (the iOS counterpart of 1176/android/ac.yaml).
# env: WAIT (regex of testIDs), SHOT
appId: ai.orwee.app
---
- launchApp:
    stopApp: false
- extendedWaitUntil:
    visible:
      id: ${WAIT}
    timeout: 120000
    optional: true
- waitForAnimationToEnd:
    timeout: 3000
- takeScreenshot: ${SHOT}
'''

I.mkdir(exist_ok=True)
(I / 'ac.yaml').write_text(AC, encoding='utf-8')
for n in ('kayit.yaml', 'cikis.yaml', 'giris-tekrar.yaml', 'veri-dongu.yaml', 'diller.yaml'):
    (I / n).write_text(conv(n), encoding='utf-8')
    print('ios/' + n)
