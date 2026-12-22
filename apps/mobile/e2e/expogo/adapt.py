"""Expo Go adapter for the iOS Maestro flows (owner's path, HANDOFF-2026-12-22 §5). The flows are written for the
ai.orwee.app simulator build; in Expo Go the app is a project inside host.exp.Exponent, opened from Metro's URL.
This rewrites a COPY of apps/mobile/e2e at run time (the flows themselves stay as written):

  - appId ai.orwee.app            -> host.exp.Exponent
  - every launchApp               -> the same launchApp, then runFlow _eg-ac.yaml (open the project from ${METRO_EXP})
  - openLink orwee://<path>       -> openLink ${METRO_EXP}/--/<path>   (Expo Go's deep link form)

    python3 adapt.py <copy of apps/mobile/e2e>
"""
import os
import pathlib
import re
import sys

AC = """# Expo Go: open the Orwee project from the Metro URL (adapt.py). env: METRO_EXP (masked, never written)
appId: host.exp.Exponent
---
# after a clearState: Expo Go's own developer-menu settings back (sheet seen, floating gear off; prefs.py), then started again
- runFlow:
    when:
      true: ${CLEAN == '1'}
    commands:
      - stopApp
      - runScript: prefs.js
      - launchApp
- openLink: ${METRO_EXP}
# iOS asks before the link opens Expo Go ("“Expo Go” ile Açılsın mı?" Vazgeç / Aç); on a slow runner it can come
# minutes late: answered while Expo Go's own home screen is still up (up to ~5 min)
- repeat:
    while:
      visible:
        text: "Open a new playground|Aç|Vazgeç|Open|Cancel"
    times: 45
    commands:
      - runFlow:
          when:
            visible:
              text: "Aç|Open"
          commands:
            - tapOn:
                text: "Aç|Open"
      - extendedWaitUntil:
          visible:
            id: never-there-expogo
          timeout: 5000
          optional: true
- extendedWaitUntil:
    visible:
      id: never-there-expogo
    timeout: 4000
    optional: true
- extendedWaitUntil:
    notVisible:
      text: ".*(Loading project|Downloading|İndiriliyor|Building JavaScript|Opening project|Loading from|New update available).*"
    timeout: 600000
    optional: true
# Expo Go's own one-time "This is the developer menu" sheet (after every clearState: waited up to 5 min, the bundle
# comes through the tunnel; otherwise 10 s): closed with Continue
- extendedWaitUntil:
    visible:
      text: ".*This is the developer menu.*"
    timeout: ${SHEET_MS}
    optional: true
- runFlow:
    when:
      visible:
        text: ".*This is the developer menu.*"
    commands:
      - tapOn:
          text: "Continue"
      - waitForAnimationToEnd:
          timeout: 3000
# after Continue Expo Go shows its developer menu itself (Reload / Go home). Its floating gear ("Tools button") sits on
# the top-right corner where the app and the iOS pickers have buttons (Vazgeç, Aç, the reader's close): switched off
# here, then the menu closed by tapping the dimmed app above it, then by swiping it down if it is still up
- runFlow:
    when:
      visible:
        text: "Go home"
    commands:
      - scrollUntilVisible:
          element:
            text: "Tools button"
          direction: DOWN
          timeout: 8000
          optional: true
      - tapOn:
          rightOf:
            text: "Tools button"
          optional: true
      - waitForAnimationToEnd:
          timeout: 2000
- runFlow:
    when:
      visible:
        text: "Go home"
    commands:
      - tapOn:
          point: "50%,12%"
      - waitForAnimationToEnd:
          timeout: 3000
- runFlow:
    when:
      visible:
        text: "Go home"
    commands:
      - swipe:
          start: "50%,50%"
          end: "50%,98%"
          duration: 400
      - waitForAnimationToEnd:
          timeout: 3000
"""

LAUNCH = re.compile(r'^(\s*)- launchApp\b')


def adapt(text: str, rel_ac: str) -> str:
    m0 = re.search(r'^appId:\s*(\S+)', text, re.M)
    file_app = m0.group(1) if m0 else 'ai.orwee.app'
    lines = text.split('\n')
    out = []
    i = 0
    while i < len(lines):
        m = LAUNCH.match(lines[i])
        out.append(lines[i])
        i += 1
        if not m:
            continue
        ind = len(m.group(1))
        block = [lines[i - 1]]
        # the launchApp's own argument block: following lines indented deeper than the "- "
        while i < len(lines) and lines[i].strip() and (len(lines[i]) - len(lines[i].lstrip())) > ind:
            out.append(lines[i])
            block.append(lines[i])
            i += 1
        mb = re.search(r'appId:\s*(\S+)', '\n'.join(block))
        if (mb.group(1) if mb else file_app) == 'ai.orwee.app':
            clean = bool(re.search(r'clearState:\s*true', '\n'.join(block)))
            ms = 300000 if clean else 10000
            out.append(' ' * ind + f'- runFlow: {{file: {rel_ac}, env: {{SHEET_MS: "{ms}", CLEAN: "{int(clean)}"}}}}')
    text = '\n'.join(out)
    text = text.replace('appId: ai.orwee.app', 'appId: host.exp.Exponent')
    # the Android subflows some iOS flows call: Expo Go is host.exp.exponent there, host.exp.Exponent on iOS
    text = text.replace('appId: host.exp.exponent', 'appId: host.exp.Exponent')
    return re.sub(r'(openLink:\s*|link:\s*)orwee://', r'\1${METRO_EXP}/--/', text)


def main():
    root = pathlib.Path(sys.argv[1]).resolve()
    ac = root / 'expogo' / '_eg-ac.yaml'
    ac.parent.mkdir(parents=True, exist_ok=True)
    ac.write_text(AC, encoding='utf-8')
    n = 0
    for p in root.rglob('*.yaml'):
        if p == ac:
            continue
        t = p.read_text(encoding='utf-8')
        if 'ai.orwee.app' not in t and 'orwee://' not in t and 'host.exp.exponent' not in t:
            continue
        rel = os.path.relpath(ac, p.parent).replace(os.sep, '/')
        p.write_text(adapt(t, rel), encoding='utf-8')
        n += 1
    print(f'expogo adapt: {n} flow files')


if __name__ == '__main__':
    main()
