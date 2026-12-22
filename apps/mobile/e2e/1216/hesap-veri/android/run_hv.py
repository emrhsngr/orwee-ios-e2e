"""
QA 1216 hesap-veri — runs the account / data flows on the emulator assigned in docs/qa/1216/HAVUZ.md, in a person's
order on ONE phone and ONE test account:

  python run_hv.py <serial> <metro-port> hepsi            # veri-dongu → diller → tasima-a → server → tasima-b → server
  python run_hv.py <serial> <metro-port> <flow.yaml>       # one flow; KEEP=1 keeps the phone and the account

Like e2e/1176/android/run_1176_android.py: Expo Go's data cleared at the start of a chain (not with KEEP=1), app
language tr-TR, a real mail.tm inbox (qa<hex>@euploading.com), a short Maestro output folder, the screenshots copied
to docs/qa/1216/hesap-veri/kareler/<flow>/, the "X-" screenshots listed at the end, Expo Go crashes (cokme.py).
Between the flows, what only a computer can check:
  - the readings of veri-dongu (oku.yaml's "OKUMA once …" log line) → EXP_* for tasima-b
  - the export and transfer files the app wrote (Expo Go cache, adb root) → decrypted / summarised (sunucu.py)
  - the server copy (sunucu.py oku: signs in as another device, so it runs only where the phone may lose its session)
  - at the end the account the last step made is deleted on the server (sunucu.py sil)
The app key: ORWEE_APP_KEY, or EXPO_PUBLIC_APP_KEY from ORWEE_ENV / apps/mobile/.env; never printed.
Needs: Maestro 2.14, JDK 17 (JAVA_HOME), adb.
"""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = HERE.parents[2]
ROOT = HERE.parents[5]
sys.path.insert(0, str(E2E))
sys.path.insert(0, str(E2E / '1176' / 'android'))
from tempmail import Inbox  # noqa: E402
import cokme  # noqa: E402

SERIAL, PORT, WHAT = sys.argv[1], sys.argv[2], sys.argv[3]
# HV_OUT: where the screenshots / server reads go (on a GCP pool VM: outside the repo the cron pulls into)
OUTROOT = Path(os.environ['HV_OUT']) if os.environ.get('HV_OUT') else ROOT / 'docs/qa/1216/hesap-veri'
TMP = Path(os.environ['HV_TMP']) if os.environ.get('HV_TMP') else ROOT / '.tmp'
STATE = TMP / 'hv1216.json'
SHORT = Path(os.environ.get('MAESTRO_OUT', 'C:/m1216hv'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'
SUNUCU = [sys.executable, str(HERE.parent / 'sunucu.py')]


def adb(*a: str, check: bool = False) -> str:
    return subprocess.run([ADB, '-s', SERIAL, *a], check=check, capture_output=True, text=True, encoding='utf-8', errors='replace').stdout


def app_key() -> str:
    if os.environ.get('ORWEE_APP_KEY'):
        return os.environ['ORWEE_APP_KEY']
    for envf in (os.environ.get('ORWEE_ENV'), str(E2E.parent / '.env')):
        if envf and Path(envf).exists():
            for line in Path(envf).read_text(encoding='utf-8', errors='replace').splitlines():
                if line.startswith('EXPO_PUBLIC_APP_KEY='):
                    return line.split('=', 1)[1].strip().strip('"').strip("'")
    return ''


def load_state() -> dict:
    return json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}


def save_state(st: dict) -> None:
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')


def dates() -> dict:
    out = {}
    for i in range(3):
        out[f'D{i}'] = adb('shell', 'date', '-d', f'@$(( $(date +%s) - {i} * 86400 ))', '+%Y-%m-%d').strip()
    return out


def run_flow(flow: str, st: dict, extra: dict | None = None) -> tuple[int, list[str], str]:
    """one Maestro run; returns (exit code, X- shots, the debug log text)"""
    shot = Path(flow).stem
    shutil.rmtree(SHORT, ignore_errors=True)
    SHORT.mkdir(parents=True)
    env = {'METRO': os.environ.get('HV_METRO', f'exp://127.0.0.1:{PORT}'), 'EMAIL': st['email'], 'MAILPW': st['mailpw'], 'MAIL_PROVIDER': 'mailtm',
           'APP_KEY': app_key(), 'TPW': st['tpw'], 'SHOT': shot, **dates(), **(extra or {})}
    cmd = [MAESTRO, '--device', SERIAL, 'test', '--test-output-dir', str(SHORT), '--debug-output', str(SHORT / 'dbg')]
    for k, v in env.items():
        cmd += ['-e', f'{k}={v}']
    cmd.append(str(HERE / flow))
    cokme.temizle([ADB, '-s', SERIAL])
    r = subprocess.run(cmd, env={**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}, cwd=str(SHORT))
    out = OUTROOT / 'kareler' / shot
    out.mkdir(parents=True, exist_ok=True)
    crash = cokme.tara([ADB, '-s', SERIAL], out, shot)
    shots = sorted(SHORT.rglob('*.png'))
    for f in shots:
        shutil.copy2(f, out / f.name)
    log = '\n'.join(p.read_text(encoding='utf-8', errors='replace') for p in SHORT.rglob('*.log'))
    lines = [ln for ln in log.splitlines() if 'OKUMA ' in ln or 'KARSILASTIR ' in ln]
    (out / 'okumalar.txt').write_text('\n'.join(lines), encoding='utf-8')
    flags = [f.name for f in shots if '-X-' in f.name] + (['X-G155 cokme (cokme-gunluk.txt)'] if crash else [])
    print(f'{flow}: exit {r.returncode}, {len(shots)} kare -> {out}', flush=True)
    for ln in lines:
        print('  ', ln.split('OKUMA ')[-1] if 'OKUMA ' in ln else ln.split('KARSILASTIR ')[-1])
    for x in flags:
        print('   SAPMA', x)
    return r.returncode, flags, log


def readings(log: str, prefix: str) -> dict:
    m = re.findall(r'OKUMA ' + prefix + r' kcal=([^ ]*) su=([^ ]*) kilo=([^ ]*) oruc=(.*)$', log, re.M)
    if not m:
        return {}
    kcal, su, kilo, oruc = m[-1]
    k, s = kcal.split('|'), su.split('|')
    return {'EXP_kcal0': k[0], 'EXP_kcal1': k[1], 'EXP_kcal2': k[2], 'EXP_su0': s[0], 'EXP_su1': s[1], 'EXP_su2': s[2],
            'EXP_kilo': kilo, 'EXP_oruc': oruc.strip()}


def pull_files(tag: str) -> list[Path]:
    """the files the app handed to the share sheet (Expo Go cache) → .tmp/hv1216/<tag>/"""
    adb('root')
    subprocess.run([ADB, '-s', SERIAL, 'wait-for-device'])
    found = adb('shell', 'find', f'/data/data/{PKG}', '-name', '*veriler*.json', '-o', '-name', '*tasima*.json').split()
    dst = TMP / 'hv1216' / tag
    dst.mkdir(parents=True, exist_ok=True)
    got = []
    for f in found:
        local = dst / Path(f).name
        adb('pull', f, str(local))
        if local.exists():
            got.append(local)
    print('dosyalar:', [p.name for p in got], flush=True)
    return got


def sunucu(*args: str, out: Path | None = None) -> None:
    env = {**os.environ}
    key = app_key()
    if key:
        env['ORWEE_APP_KEY'] = key
    r = subprocess.run([*SUNUCU, *args, *([str(out)] if out else [])], env=env, capture_output=True, text=True, encoding='utf-8')
    print(r.stdout[-3000:], r.stderr[-1500:], flush=True)


def main() -> None:
    keep = os.environ.get('KEEP') == '1' or WHAT not in ('hepsi', 'veri-dongu.yaml')
    st = load_state()
    if not keep or not st:
        box = Inbox.create()
        st = {'email': box.address, 'mailpw': box.password, 'tpw': 'Tasima' + secrets.token_hex(3)}
        save_state(st)
        adb('reverse', f'tcp:{PORT}', f'tcp:{PORT}')
        adb('shell', 'pm', 'clear', PKG)
        adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR')
        adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable')
    adb('reverse', f'tcp:{PORT}', f'tcp:{PORT}')
    print('hesap', st['email'], '| uygulama anahtarı', 'var' if app_key() else 'YOK', flush=True)
    flags: list[str] = []
    if WHAT != 'hepsi':
        code, f, log = run_flow(WHAT, st, {**st.get('exp', {}), 'TFILE': st.get('tfile', '.*tasima.*')})
        if WHAT == 'veri-dongu.yaml':
            st['exp'] = readings(log, 'once')
            save_state(st)
        sys.exit(code or (2 if f else 0))
    code, f, log = run_flow('veri-dongu.yaml', st)
    flags += f
    st['exp'] = readings(log, 'once')
    save_state(st)
    print('beklenen (once):', st['exp'], flush=True)
    for flow in ('diller.yaml', 'tasima-a.yaml'):
        _, f, _ = run_flow(flow, st)
        flags += f
    files = pull_files('tasima-a')
    (OUTROOT / 'sunucu').mkdir(parents=True, exist_ok=True)
    for p in files:
        if 'tasima' in p.name:
            sunucu('tasima', str(p), st['tpw'], out=OUTROOT / 'sunucu' / 'tasima-dosyasi.json')
            adb('push', str(p), '/sdcard/Download/')
            adb('shell', 'content', 'call', '--method', 'scan_volume', '--uri', 'content://media', '--arg', 'external_primary')
            st['tfile'] = re.escape(p.name)
        else:
            (OUTROOT / 'sunucu').mkdir(parents=True, exist_ok=True)
            r = subprocess.run([*SUNUCU, 'ozet', str(p)], capture_output=True, text=True, encoding='utf-8')
            (OUTROOT / 'sunucu' / 'disa-aktar-ozet.json').write_text(r.stdout, encoding='utf-8')
            keys = sorted(json.loads(p.read_text(encoding='utf-8')).keys())
            (OUTROOT / 'sunucu' / 'disa-aktar-anahtarlar.json').write_text(json.dumps(keys, ensure_ascii=False), encoding='utf-8')
    save_state(st)
    # the server copy now (the phone's session ends here; tasima-b signs in again first)
    (OUTROOT / 'sunucu').mkdir(parents=True, exist_ok=True)
    sunucu('oku', st['email'], st['mailpw'], out=OUTROOT / 'sunucu' / 'hesap-dolu.json')
    _, f, _ = run_flow('tasima-b.yaml', st, {**st['exp'], 'TFILE': st.get('tfile', '.*tasima.*')})
    flags += f
    # HV10 proof on the server: the same e-mail is a new, empty account
    sunucu('oku', st['email'], st['mailpw'], out=OUTROOT / 'sunucu' / 'hesap-silindikten-sonra.json')
    sunucu('sil', st['email'], st['mailpw'])
    print('SAPMALAR:', len(flags))
    for x in flags:
        print('  ', x)
    sys.exit(2 if flags else 0)


if __name__ == '__main__':
    main()
