"""
QA 1216 hesap-veri — the account's server copy read the way the app reads it, so a phone screen can be compared with
what the server really holds (BRIF 1216: "uygulamanın verdiği cevabın DOĞRU olduğunu kanıtla").

The script signs in as ANOTHER DEVICE (e-mail code on api.orwee.ai, the app's own endpoints and X-App-Key), so by
KARARLAR §10 [1191, 1192] the phone's session ends: call it only where that is wanted (the phone already signed out,
or the two-device scenario).

  python sunucu.py oku  <email> <mailtm-password> [out.json]   # GET /v1/account + /v1/sync, gunzipped, summarised
  python sunucu.py sil  <email> <mailtm-password>              # DELETE /v1/account (test account cleanup)
  python sunucu.py tasima <file.orwee> <password> [out.json]   # decrypts a "Telefon değiştir" file (scrypt + XChaCha20)
  python sunucu.py ozet <file.json>                            # summary of a payload / "Verilerimi dışa aktar" file

App key: env ORWEE_APP_KEY, else EXPO_PUBLIC_APP_KEY from env ORWEE_ENV (a .env path); never printed.
"""
import base64
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from tempmail import Inbox  # noqa: E402

API = os.environ.get('ORWEE_API', 'https://api.orwee.ai')


def app_key() -> str:
    k = os.environ.get('ORWEE_APP_KEY', '')
    if k:
        return k
    envf = os.environ.get('ORWEE_ENV')
    if envf and Path(envf).exists():
        for line in Path(envf).read_text(encoding='utf-8', errors='replace').splitlines():
            if line.startswith('EXPO_PUBLIC_APP_KEY='):
                return line.split('=', 1)[1].strip().strip('"').strip("'")
    sys.exit('uygulama anahtarı yok: ORWEE_APP_KEY ya da ORWEE_ENV')


def call(method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, bytes]:
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header('Content-Type', 'application/json')
    req.add_header('Accept', 'application/json')
    req.add_header('User-Agent', 'qa-client')
    req.add_header('X-App-Key', app_key())
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def sign_in(email: str, mailpw: str) -> str:
    box = Inbox.login(email, mailpw)
    t0 = time.time()
    st, raw = call('POST', '/v1/auth/email/start', {'email': email, 'lang': 'tr'})
    if st not in (200, 204):
        sys.exit(f'email/start {st} {raw[:200]!r}')
    code, _ = box.wait_code(after=t0)
    st, raw = call('POST', '/v1/auth/email/verify', {'email': email, 'code': code})
    if st != 200:
        sys.exit(f'email/verify {st} {raw[:200]!r}')
    return json.loads(raw)['accessToken']


def summary(p: dict) -> dict:
    """what a person checks on the screens: per day kcal / P / C / F and entry names, water ml, weights, fasts, goals"""
    t = p.get('tables', p)  # a TransferPayload has .tables, the export file has the tables at the top
    days: dict = defaultdict(lambda: {'kcal': 0.0, 'protein': 0.0, 'carb': 0.0, 'fat': 0.0, 'n': 0, 'items': []})
    for r in t.get('log_entries') or []:
        d = days[r['day']]
        for k in ('kcal', 'protein', 'carb', 'fat'):
            d[k] += float(r.get(k) or 0)
        d['n'] += 1
        d['items'].append(f"{r.get('meal')}:{r.get('name')}:{round(float(r.get('kcal') or 0))}kcal:{r.get('grams')}g")
    for d in days.values():
        for k in ('kcal', 'protein', 'carb', 'fat'):
            d[k] = round(d[k], 1)
    water: dict = defaultdict(float)
    for r in t.get('water_log') or []:
        water[r.get('day')] += float(r.get('ml') or 0)
    kv = p.get('kv', {})
    prefs = kv.get('prefs') or {}
    fasting = prefs.get('fasting') if isinstance(prefs, dict) else None
    return {
        'rows': {k: len(v) for k, v in t.items() if isinstance(v, list)},
        'days': dict(sorted(days.items())),
        'water_ml': dict(sorted(water.items())),
        'weights': {r['day']: r['kg'] for r in sorted(t.get('weights') or [], key=lambda r: r['day'])},
        'user_foods': [r.get('id') for r in t.get('user_foods') or []],
        'recipes': [r.get('name') for r in t.get('recipes') or []],
        'kv_keys': sorted(kv.keys()),
        'goals': kv.get('goals'),
        'fasting': {'history': (fasting or {}).get('history'), 'startedAt': (fasting or {}).get('startedAt'), 'plan': (fasting or {}).get('plan')} if fasting else None,
        'prefs_keys': sorted(prefs.keys()) if isinstance(prefs, dict) else None,
    }


def write(out: dict, path: str | None) -> None:
    text = json.dumps(out, ensure_ascii=False, indent=1, default=str)
    if path:
        Path(path).write_text(text, encoding='utf-8')
    print(text)


def main() -> None:
    cmd = sys.argv[1]
    if cmd == 'oku':
        token = sign_in(sys.argv[2], sys.argv[3])
        st_a, acc = call('GET', '/v1/account', token=token)
        st_s, raw = call('GET', '/v1/sync', token=token)
        sync = json.loads(raw) if st_s == 200 else {'status': st_s}
        payload = json.loads(gzip.decompress(base64.b64decode(sync['data']))) if sync.get('data') else None
        acc_j = json.loads(acc) if st_a == 200 else {'status': st_a}
        acc_j.pop('email', None)  # the address stays out of the report files
        write({'account': acc_j, 'sync_rev': sync.get('rev'), 'sync_updatedAt': sync.get('updatedAt'),
               'payload': summary(payload) if payload else None}, sys.argv[4] if len(sys.argv) > 4 else None)
    elif cmd == 'sil':
        token = sign_in(sys.argv[2], sys.argv[3])
        st, _ = call('DELETE', '/v1/account', token=token)
        print('DELETE /v1/account', st)
    elif cmd == 'tasima':
        from Crypto.Cipher import ChaCha20_Poly1305
        import hashlib
        import unicodedata
        env = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
        k = env['kdf']
        key = hashlib.scrypt(unicodedata.normalize('NFKC', sys.argv[3]).encode(), salt=base64.b64decode(k['salt']),
                             n=k['N'], r=k['r'], p=k['p'], dklen=32, maxmem=2 ** 27)
        data = base64.b64decode(env['data'])
        c = ChaCha20_Poly1305.new(key=key, nonce=base64.b64decode(env['nonce']))
        plain = c.decrypt_and_verify(data[:-16], data[-16:])
        p = json.loads(plain)
        write({'format': env['format'], 'version': env['version'], 'kdf': {x: k[x] for x in ('name', 'N', 'r', 'p')},
               'app': p.get('app'), 'schemaVersion': p.get('schemaVersion'), 'payload': summary(p)}, sys.argv[4] if len(sys.argv) > 4 else None)
    elif cmd == 'ozet':
        write(summary(json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))), None)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
