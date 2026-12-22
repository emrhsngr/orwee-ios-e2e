"""
1216 abonelik-aile — Android (Maestro, Expo Go) koşucusu. 1176/android/run_1176_android.py'nin sade eşi: Expo Go verisi
silinir, dil tr-TR, iki yeni mail.tm kutusu (hesap A ve B), kareler docs/qa/1216/abonelik-aile/kareler/<paket>/.

  python run_abonelik.py <serial> <metro-port> odeme|davet|ulke [shot-prefix]

odeme : 01-odeme.yaml (TR ödeme ekranı mantığı, bağlantılar, atlanamazlık, aile kodu; hesap sonunda silinir)
davet : 02-davet.yaml (iki hesapla davet kodu; iki hesap da silinir)
ulke  : kayit-odemeye.yaml (hesap ödeme ekranında) → her bölge için set-app-locales + 03b-fiyat-oku.yaml → tr-TR +
        03c-sil.yaml. Beklenen fiyatlar BURADA storeCatalog.json'dan bağımsız hesaplanır (domain/offer.ts'ten değil).

Beklenen deneme günleri cihazın kendi tarihinden: hatırlatma +2 gün, ödeme +3 gün (TRIAL_DAYS 3, domain/offer.ts).
"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = HERE.parents[2]
sys.path.insert(0, str(E2E))
from tempmail import Inbox  # noqa: E402

SERIAL, PORT, PAKET = sys.argv[1], sys.argv[2], sys.argv[3]
SHOT = sys.argv[4] if len(sys.argv) > 4 else PAKET[0]
ROOT = HERE.parents[5]
OUT = ROOT / 'docs/qa/1216/abonelik-aile/kareler' / PAKET
SHORT = Path(os.environ.get('MAESTRO_OUT', f'C:/m1216ab-{PAKET}'))
ADB = os.environ.get('ADB', str(Path.home() / 'Android/sdk/platform-tools/adb.exe'))
MAESTRO = os.environ.get('MAESTRO', str(Path.home() / '.maestro/cli/maestro/bin/maestro.bat'))
PKG = 'host.exp.exponent'
CATALOG = json.loads((E2E.parent / 'src/domain/storeCatalog.json').read_text(encoding='utf-8'))


def adb(*a: str, check: bool = True) -> str:
    return subprocess.run([ADB, '-s', SERIAL, *a], check=check, capture_output=True, text=True).stdout.strip()


# ---------------------------------------------------------------- beklenen değerler (bağımsız hesap)
AYLAR = ['Ocak', '.ubat', 'Mart', 'Nisan', 'May.s', 'Haziran', 'Temmuz', 'A.ustos', 'Eyl.l', 'Ekim', 'Kas.m', 'Aral.k']
RATES = {'USD': 1, 'EUR': 0.894, 'GBP': 0.748, 'JPY': 158.6, 'BRL': 5.554, 'INR': 93.96, 'CAD': 1.417}  # domain/offer.ts UNITS_PER_USD
HIGH = {'USD', 'EUR', 'GBP', 'JPY', 'CAD'}  # Dünya Bankası yüksek gelir (karar 1137)


def point(usd: float, cur: str) -> float:
    if cur == 'USD':
        return usd
    v = usd * RATES[cur]
    if cur == 'JPY':
        return max(100, round(v / 100) * 100)
    return max(0.99, round(v) - 0.01)


def prices(cur: str) -> dict:
    if cur == 'TRY':
        t = CATALOG['personal']['TRY']
        return {k: t[k] for k in ('monthly', 'yearly', 'family')}
    row = CATALOG['personal']['USD' if cur in HIGH else 'TRY_USD_ANCHOR']
    return {k: point(row[k], cur) for k in ('monthly', 'yearly', 'family')}


def num_re(v: float, cur: str) -> str:
    """the number as any locale may write it: grouping . , or a space, decimal . or ,; never part of a longer number"""
    whole = abs(v - round(v)) < 0.005
    ip, fp = (str(round(v)), '') if whole else f'{v:.2f}'.split('.')
    groups = []
    while len(ip) > 3:
        groups.insert(0, ip[-3:])
        ip = ip[:-3]
    groups.insert(0, ip)
    # maestro.bat goes through cmd.exe: no space, "<", "|", "^" or "%" in a value (they would be quoted or interpreted)
    body = '[.,\\p{Zs}]?'.join(groups) + (f'[.,]{fp}' if fp else '')
    return f'(?s)(.*\\D)?{body}(?![.,]?\\d).*'


def per_month(y: float, cur: str) -> float:
    # karar 1146/1153: yıllık / 12, en yakın kuruşa; yenin kuruşu yok → en yakın yen
    return round(y / 12) if cur == 'JPY' else round(y / 12 + 1e-9, 2)


LOCALES = [('en-US', 'USD'), ('de-DE', 'EUR'), ('en-GB', 'GBP'), ('pt-BR', 'BRL'), ('ja-JP', 'JPY'), ('en-IN', 'INR'), ('es-MX', 'USD')]

# ---------------------------------------------------------------- hazırlık
adb('reverse', f'tcp:{PORT}', f'tcp:{PORT}')
adb('shell', 'pm', 'clear', PKG)
adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR', check=False)
adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable', check=False)
today = dt.date.fromisoformat(adb('shell', 'date', '+%Y-%m-%d'))
rem, bill = today + dt.timedelta(days=2), today + dt.timedelta(days=3)
if rem.month != bill.month:
    print('UYARI: hatırlatma ve ödeme ayrı aylarda; AY ödeme ayı', flush=True)
a, b = Inbox.create(), Inbox.create()
print('hesap A', a.address, '| hesap B', b.address, flush=True)
shutil.rmtree(SHORT, ignore_errors=True)
SHORT.mkdir(parents=True)
OUT.mkdir(parents=True, exist_ok=True)
base_env = {'METRO': f'exp://127.0.0.1:{PORT}', 'EMAIL': a.address, 'MAILPW': a.password, 'EMAIL2': b.address,
            'MAILPW2': b.password, 'SHOT': SHOT, 'REMIND_D': str(rem.day), 'BILL_D': str(bill.day), 'AY': AYLAR[bill.month - 1]}
print('beklenen deneme: hatırlatma', rem, 'ödeme', bill, flush=True)


def maestro(flow: str, extra: dict | None = None, tag: str = '') -> int:
    env = {**base_env, **(extra or {})}
    out = SHORT / (tag or Path(flow).stem)
    cmd = [MAESTRO, '--device', SERIAL, 'test', '--test-output-dir', str(out), '--debug-output', str(out / 'dbg'),
           *[x for k, v in env.items() for x in ('-e', f'{k}={v}')], str(HERE / flow)]
    r = subprocess.run(cmd, env={**os.environ, 'MAESTRO_CLI_NO_ANALYTICS': '1'}, cwd=str(SHORT))
    for f in sorted(out.rglob('*.png')):
        shutil.copy2(f, OUT / f.name)
    print(f'== {flow} {tag}: çıkış {r.returncode}', flush=True)
    return r.returncode


codes = []
if PAKET == 'odeme':
    codes.append(maestro('01-odeme.yaml'))
elif PAKET == 'davet':
    codes.append(maestro('02-davet.yaml'))
elif PAKET == 'ulke':
    codes.append(maestro('kayit-odemeye.yaml', {'TAG': 'U'}, 'kayit'))
    rows = []
    for loc, cur in LOCALES:
        p = prices(cur)
        exp = {'R_YIL': num_re(p['yearly'], cur), 'R_YIL_AY': num_re(per_month(p['yearly'], cur), cur), 'R_AY': num_re(p['monthly'], cur),
               'R_AILE': num_re(p['family'], cur), 'R_AILE_AY': num_re(per_month(p['family'], cur), cur), 'LOC': loc}
        rows.append({'loc': loc, 'cur': cur, **p, 'yillikAyda': per_month(p['yearly'], cur), 'aileAyda': per_month(p['family'], cur)})
        adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', loc, check=False)
        codes.append(maestro('03b-fiyat-oku.yaml', exp, f'fiyat-{loc}'))
    (OUT / 'beklenen-ulke.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    adb('shell', 'cmd', 'locale', 'set-app-locales', PKG, '--locales', 'tr-TR', check=False)
    codes.append(maestro('03c-sil.yaml', {}, 'sil'))
elif PAKET == 'linkler':
    # R9-3 (a72eba026): her bağlantıya ortadan + 4 kenardan dokunuş (baglanti_dokunus.py), sonra hesap silinir
    codes.append(maestro('kayit-odemeye.yaml', {'TAG': 'L'}, 'kayit'))
    codes.append(maestro('odemeye-in.yaml', {}, 'odemeye-in'))
    codes.append(subprocess.run([sys.executable, str(HERE / 'baglanti_dokunus.py'), SERIAL, str(OUT)]).returncode)
    codes.append(maestro('03c-sil.yaml', {}, 'sil'))
else:
    sys.exit('paket: odeme | davet | ulke | linkler')

flags = sorted({f.name for f in [*OUT.glob(f'{SHOT}-X-*.png'), *OUT.glob('L-*-X.png')]})
print('SAPMA kareleri:', flags or 'yok', '| çıkışlar', codes, flush=True)
sys.exit(1 if any(codes) or flags else 0)
