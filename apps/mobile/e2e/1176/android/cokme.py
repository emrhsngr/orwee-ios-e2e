"""
QA 1176 Y-G155 (lider 1213): every Android run checks that the app did not crash or freeze. Shared by the runners
(1176/android/run_1176_android.py, run_parcali.py, 1155/run_android.py, 1155-isletme/run_android.py):

    cokme.temizle(adb)                 before the flow: the device logs are emptied (adb logcat -b all -c)
    hits = cokme.tara(adb, out, shot)  after the flow: crash buffer + system/main scanned for an Expo Go crash
                                       ("FATAL EXCEPTION" in host.exp.exponent) or freeze ("ANR in host.exp.exponent");
                                       the whole log goes to <out>/cokme-gunluk.txt, the hits to <out>/<shot>-X-G155-*.txt,
                                       and the hits come back (the runner counts them as an "X-" deviation)

`adb` is the command prefix as a list, e.g. [ADB, '-s', SERIAL].
"""
import re
import subprocess
from pathlib import Path

PKG = 'host.exp.exponent'
ANR = re.compile(r'ANR in ' + re.escape(PKG))


def temizle(adb: list[str]) -> None:
    subprocess.run([*adb, 'logcat', '-b', 'all', '-c'], capture_output=True, check=False)


def _crashes(log: str) -> list[str]:
    """FATAL EXCEPTION blocks whose process is Expo Go (the next lines name the process)."""
    lines, hits = log.splitlines(), []
    for i, line in enumerate(lines):
        if 'FATAL EXCEPTION' in line and any(f'Process: {PKG}' in x for x in lines[i + 1:i + 4]):
            hits.append('\n'.join(lines[i:i + 12]))
    return hits


def tara(adb: list[str], out: Path, shot: str) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    log = subprocess.run([*adb, 'logcat', '-d', '-b', 'crash,system,main'], capture_output=True, text=True,
                         encoding='utf-8', errors='replace').stdout
    # kept small for the repo (the whole log was 50 MB): only the crash / freeze lines
    keep = [x for x in log.splitlines() if 'AndroidRuntime' in x or 'ANR in' in x or 'FATAL' in x or 'Process: ' in x]
    (out / 'cokme-gunluk.txt').write_text('\n'.join(keep) + '\n', encoding='utf-8')
    hits = _crashes(log) + [x for x in log.splitlines() if ANR.search(x)]
    if hits:
        kind = 'COKME' if any('FATAL EXCEPTION' in h for h in hits) else 'DONMA-ANR'
        (out / f'{shot}-X-G155-{kind}.txt').write_text('\n\n'.join(hits), encoding='utf-8')
    print(f'Y-G155 çökme/donma: {len(hits)}', flush=True)
    return hits
