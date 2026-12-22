"""
1216 isletme-cikti-oneri: the app's own requests to the LIVE business server (apps/mobile/src/api/biz.ts paths, same
headers: Accept-Language = app language, X-Orwee-Region = device region), step by step, with the returned files opened
and their CONTENT compared with the product's values. No mock, no shortcut except the tester key's test membership
(the same thing the app's "Dev: skip" asks for; BRIF 1216 accepts it). Secrets are read from apps/mobile/.env and
never printed.

  PYTHONIOENCODING=utf-8 python canli_api.py <adim> [args]      state: docs/qa/1216/isletme-cikti-oneri/.tmp/state.json
  adimlar: kayit | uyelik | urun <ad> <tarif-dosyasi> [porsiyon_g] | cikti <slug> <lang> <region> | qr | oneri |
           iki_cihaz | sil
Every step appends its evidence to docs/qa/1216/isletme-cikti-oneri/kanit/<adim>.json (+ the downloaded files).
"""
import io
import json
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(HERE.parents[1] / '1176'))
from geciciposta import Kutu  # noqa: E402

API = 'https://business.orwee.ai'
OUT = ROOT / 'docs/qa/1216/isletme-cikti-oneri'
KANIT = OUT / 'kanit'
TMP = OUT / '.tmp'
KANIT.mkdir(parents=True, exist_ok=True)
TMP.mkdir(parents=True, exist_ok=True)
STATE = TMP / 'state.json'
UA = 'okhttp/4.12.0 qa-1216'


def env_key(name: str) -> str:
    for line in (ROOT / 'apps/mobile/.env').read_text(encoding='utf-8').splitlines():
        if line.startswith(name + '='):
            return line.split('=', 1)[1].strip()
    raise SystemExit(f'{name} yok')


def load() -> dict:
    return json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}


def save(st: dict) -> None:
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')


def call(method: str, path: str, body=None, token: str | None = None, lang: str = 'tr', region: str = 'TR',
         raw: bool = False, timeout: int = 90):
    url = path if path.startswith('http') else API + path
    h = {'Accept': 'application/json', 'Accept-Language': lang, 'X-Orwee-Region': region, 'User-Agent': UA}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h['Content-Type'] = 'application/json'
    if token:
        h['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(url, method=method, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            return r.status, (b if raw else (json.loads(b) if b else None)), dict(r.headers)
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b), dict(e.headers)
        except Exception:  # noqa: BLE001
            return e.code, b[:400].decode('utf-8', 'replace'), dict(e.headers)


def kanit(name: str, obj) -> None:
    p = KANIT / f'{name}.json'
    prev = json.loads(p.read_text(encoding='utf-8')) if p.exists() else []
    prev.append({'at': time.strftime('%Y-%m-%d %H:%M:%S'), **obj})
    p.write_text(json.dumps(prev, ensure_ascii=False, indent=1), encoding='utf-8')


def tok(st: dict, dev: str = 'A') -> str:
    """the device's access token; refreshed like the app does (api/biz.ts) when it is about to expire"""
    import base64
    t = st['tokens'][dev]
    payload = t['access_token'].split('.')[1]
    exp = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))['exp']
    if exp - time.time() < 90:
        s, new, _ = call('POST', '/api/v1/auth/refresh', {'refresh_token': t['refresh_token']})
        if s == 200:
            st['tokens'][dev] = new
            save(st)
        else:
            print(f'[{dev}] refresh {s}')   # a replaced / deleted session: the caller sees the 401 itself
    return st['tokens'][dev]['access_token']


def giris(dev: str = 'A') -> None:
    """sign in again on this device with an e-mail code (same device id)"""
    st = load()
    kutu = Kutu('mailtm', st['email'], st['mailpw'])
    after = time.time()
    call('POST', '/api/v1/auth/email-code/request', {'email': st['email']})
    code = kutu.kod(after)
    s, t, _ = call('POST', '/api/v1/auth/email-code/verify', {'email': st['email'], 'code': code, 'device_id': st['devices'][dev]})
    print('giris', dev, s)
    if s == 200:
        st['tokens'][dev] = t
        save(st)


# ------------------------------------------------------------------ steps

def kayit(name: str = 'Ayse Hanim Pastanesi QA') -> None:
    st = load()
    kutu = Kutu.ac('mailtm', 'euploading.com')
    email = f'qa{secrets.token_hex(6)}@euploading.com'
    # Kutu.ac makes its own random user: recreate with the BRIF format (qa + 12 hex)
    from geciciposta import _req, API as MAPI
    pw = secrets.token_urlsafe(12)
    _req('POST', MAPI['mailtm'] + '/accounts', {'address': email, 'password': pw})
    kutu = Kutu('mailtm', email, pw)
    after = time.time()
    s, r, _ = call('POST', '/api/v1/auth/register', {'name': name, 'email': email, 'consent': True})
    print('register', s, {k: v for k, v in (r or {}).items() if k != 'flow'} if isinstance(r, dict) else r)
    if s != 200:
        raise SystemExit(1)
    code = kutu.kod(after)
    dev = 'qa1216-' + secrets.token_hex(8)
    s, t, _ = call('POST', '/api/v1/auth/register/verify', {'flow': r['flow'], 'code': code, 'device_id': dev})
    print('verify', s, sorted(t) if isinstance(t, dict) else t)
    st.update(email=email, mailpw=pw, name=name, tokens={'A': t}, devices={'A': dev})
    save(st)
    s, me, _ = call('GET', '/api/v1/me', token=tok(st))
    kanit('kayit', {'email': email, 'me_status': s, 'me': me})
    print('slug', me.get('slug'), 'membership', json.dumps(me.get('membership'), ensure_ascii=False))


def uyelik() -> None:
    st = load()
    s, me, _ = call('POST', '/api/v1/store/catalog', {'plan': 'monthly', 'app_key': env_key('EXPO_PUBLIC_APP_KEY')}, token=tok(st))
    m = me.get('membership') if isinstance(me, dict) else me
    print('catalog', s, json.dumps(m, ensure_ascii=False))
    kanit('uyelik', {'status': s, 'membership': m, 'now_local': time.strftime('%Y-%m-%dT%H:%M:%S%z')})


def urun(name: str, recipe_file: str, portion: str | None = None) -> None:
    st = load()
    recipe = Path(recipe_file).read_text(encoding='utf-8-sig').strip()
    s, p, _ = call('POST', '/api/v1/products', {'name': name, 'recipe': recipe, 'state': 'dogrudan_tuketilir',
                                                 'on_conflict': 'copy'}, token=tok(st), timeout=180)
    print('create', s, p.get('slug') if isinstance(p, dict) else p)
    if s != 201:
        raise SystemExit(1)
    slug = p['slug']
    st.setdefault('paid', 0)
    st['paid'] += 1        # conservative: a recipe calculation may call a model (counted as paid)
    if portion:
        s, p, _ = call('POST', f'/api/v1/products/{slug}/portion', {'portion_g': float(portion)}, token=tok(st))
        print('portion', s, p.get('portion_g') if isinstance(p, dict) else p)
    s, p, _ = call('POST', f'/api/v1/products/{slug}/save', token=tok(st))
    print('save', s, p.get('status') if isinstance(p, dict) else p)
    s, p, _ = call('POST', f'/api/v1/products/{slug}/confirm', token=tok(st))
    print('confirm', s, p.get('status') if isinstance(p, dict) else p, p.get('blockers') if isinstance(p, dict) else '')
    st.setdefault('products', {})[slug] = name
    save(st)
    kanit('urun', {'slug': slug, 'name': name, 'recipe': recipe, 'portion': portion, 'detail': p})
    print(json.dumps({k: p.get(k) for k in ('nutrition', 'nutrition_table', 'allergens', 'portion_g')}, ensure_ascii=False, indent=1)[:4000])


# ---- document readers

def pdf_text(b: bytes) -> str:
    from pypdf import PdfReader
    return '\n'.join((pg.extract_text() or '') for pg in PdfReader(io.BytesIO(b)).pages)


def pdf_qrs(b: bytes) -> list[str]:
    """every QR in the PDF's embedded images (the menu QR the document carries)"""
    import cv2
    import numpy as np
    from pypdf import PdfReader
    found = []
    for pg in PdfReader(io.BytesIO(b)).pages:
        for im in pg.images:
            arr = cv2.imdecode(np.frombuffer(im.data, np.uint8), cv2.IMREAD_GRAYSCALE)
            if arr is None:
                continue
            arr = cv2.copyMakeBorder(arr, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)
            for scale in (1, 2, 4):
                img = cv2.resize(arr, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
                v, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
                if v:
                    found.append(v)
                    break
    return found


def docx_text(b: bytes) -> str:
    import docx
    d = docx.Document(io.BytesIO(b))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.append(' | '.join(c.text for c in row.cells))
    return '\n'.join(parts)


def xlsx_text(b: bytes) -> str:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True)
    out = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            if any(c is not None for c in row):
                out.append(' | '.join('' if c is None else str(c) for c in row))
    return '\n'.join(out)


def norm(s: str) -> str:
    return re.sub(r'\s+', ' ', s.replace('Â ', ' ').replace('â€¯', ' ')).strip()


def cikti(slug: str, lang: str = 'tr', region: str = 'TR') -> None:
    """the product as the app shows it (same lang/region) vs. each downloaded document"""
    st = load()
    s, p, _ = call('GET', f'/api/v1/products/{slug}', token=tok(st), lang=lang, region=region)
    table = p['nutrition_table']
    s, outs, _ = call('GET', '/api/v1/outputs', token=tok(st), lang=lang, region=region)
    ev = next(e for e in outs['items'] if e['product_slug'] == slug)
    d = KANIT / 'dosyalar' / f'{slug}-{lang}-{region}'
    d.mkdir(parents=True, exist_ok=True)
    cells = []
    for row in table['rows']:
        cells += [c for c in (row if isinstance(row, list) else row.get('cells', [])) if isinstance(c, str)]
    expect = [norm(c) for c in cells if c and re.search(r'\d', c)]
    res = {'slug': slug, 'lang': lang, 'region': region, 'format': table.get('format'), 'title': table.get('title'),
           'header': table.get('header'), 'rows': table.get('rows'), 'allergen_line': table.get('allergen_line'),
           'flags_lines': p.get('flags_lines'), 'files': {}}
    for fmt, url in ev['files'].items():
        s2, b, h = call('GET', url, raw=True, timeout=120)
        ext = {'pdf': 'pdf', 'card': 'pdf', 'png': 'png', 'docx': 'docx', 'xlsx': 'xlsx', 'json': 'json',
               'cardpng': 'png'}.get(fmt, fmt)
        if s2 != 200:
            res['files'][fmt] = {'status': s2, 'body': b if isinstance(b, str) else str(b)[:300]}
            continue
        (d / f'{fmt}.{ext}').write_bytes(b)
        txt = ''
        try:
            if ext == 'pdf':
                txt = pdf_text(b)
            elif ext == 'docx':
                txt = docx_text(b)
            elif ext == 'xlsx':
                txt = xlsx_text(b)
            elif ext == 'json':
                txt = b.decode('utf-8')
        except Exception as e:  # noqa: BLE001
            txt = f'<okunamadi {e}>'
        (d / f'{fmt}.txt').write_text(txt, encoding='utf-8')
        n = norm(txt)
        missing = [c for c in expect if c not in n]
        info = {'status': s2, 'bytes': len(b), 'disposition': h.get('Content-Disposition') or h.get('content-disposition'),
                'cells_expected': len(expect), 'cells_missing': missing}
        if ext == 'pdf':
            info['qr'] = pdf_qrs(b)
        res['files'][fmt] = info
        print(fmt, s2, len(b), 'eksik:', missing[:8], info.get('qr', ''))
    kanit(f'cikti-{slug}-{lang}-{region}', res)
    st = load()
    st['file_url'] = ev['files']['pdf']     # checked again after the account is deleted (sil)
    save(st)


def qr() -> None:
    import cv2
    import numpy as np
    st = load()
    s, m, _ = call('GET', '/api/v1/menu', token=tok(st))
    s2, png, _ = call('GET', m['qr_png'], raw=True)
    arr = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    v, _, _ = cv2.QRCodeDetector().detectAndDecode(arr)
    (KANIT / 'qr-menu.png').write_bytes(png)
    pages = {}
    for lang in ('tr', 'en', 'ar'):
        s3, html, _ = call('GET', m['url'], raw=True, lang=lang)
        html = html.decode('utf-8', 'replace') if isinstance(html, bytes) else html
        (KANIT / f'qr-menu-{lang}.html').write_text(html, encoding='utf-8')
        pages[lang] = {'status': s3, 'len': len(html)}
    res = {'menu': m, 'qr_decoded': v, 'qr_matches_url': v == m['url'], 'pages': pages}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    st['menu_url'] = m['url']
    save(st)
    kanit('qr', res)


TR_CHARS = re.compile(r'[Ã§ÄŸÄ±ÅŸÃ¶Ã¼Ã‡ÄÄ°ÅÃ–Ãœ]')


def oneri() -> None:
    st = load()
    res = []
    for sector in ('restaurant', 'cafe', 'bakery', 'producer'):
        for lang, country in (('tr', 'TR'), ('en', 'US'), ('ar', 'SA'), ('de', 'DE')):
            s, a, _ = call('GET', f'/api/v1/advice?sector={sector}&lang={lang}&country={country}', token=tok(st),
                           lang=lang, region=country, timeout=120)
            if s != 200:
                res.append({'sector': sector, 'lang': lang, 'status': s, 'body': a})
                print(sector, lang, s, a)
                continue
            cards = a['trends']['cards']
            titles = [c.get('title') or c.get('name') for c in cards]
            tr_leak = [t for t in titles if lang != 'tr' and t and TR_CHARS.search(t)]
            res.append({'sector': sector, 'lang': lang, 'status': s, 'engine_sector': a.get('engine_sector'),
                        'checked': a['trends'].get('checked'), 'reason': a['trends'].get('reason'),
                        'n_trends': len(cards), 'n_data': len(a.get('data_cards') or []),
                        'n_product': len(a.get('product_cards') or []), 'titles': titles, 'tr_leak': tr_leak,
                        'sample': cards[:2], 'product_cards': (a.get('product_cards') or [])[:1],
                        'data_cards': (a.get('data_cards') or [])[:3]})
            print(sector, lang, s, a.get('engine_sector'), a['trends'].get('checked'), len(cards), '| TR sÄ±zÄ±ntÄ±:', tr_leak[:3])
    kanit('oneri', {'items': res})


def iki_cihaz() -> None:
    """second phone signs in with an e-mail code: the first phone's session must end (owner 1191/1192)"""
    st = load()
    kutu = Kutu('mailtm', st['email'], st['mailpw'])
    s0, me0, _ = call('GET', '/api/v1/me', token=tok(st, 'A'))
    after = time.time()
    s, r, _ = call('POST', '/api/v1/auth/email-code/request', {'email': st['email']})
    code = kutu.kod(after)
    dev = 'qa1216-' + secrets.token_hex(8)
    s, t, _ = call('POST', '/api/v1/auth/email-code/verify', {'email': st['email'], 'code': code, 'device_id': dev})
    print('B verify', s, sorted(t) if isinstance(t, dict) else t)
    st['tokens']['B'], st['devices']['B'] = t, dev
    save(st)
    sA, meA, _ = call('GET', '/api/v1/me', token=tok(st, 'A'))
    sAr, rA, _ = call('POST', '/api/v1/auth/refresh', {'refresh_token': st['tokens']['A']['refresh_token']})
    sB, meB, _ = call('GET', '/api/v1/me', token=tok(st, 'B'))
    res = {'A_before': s0, 'B_login': s, 'A_after_me': [sA, meA if sA != 200 else 'OK'], 'A_refresh': [sAr, rA if sAr != 200 else 'NEW TOKENS'],
           'B_me': sB}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    kanit('iki_cihaz', res)


def sil(dev: str = 'B', mode: str = 'api') -> None:
    """mode api: delete through the API with this device's session; mode yokla: the app already deleted the account
    (Hesap > Hesabı sil), only check the server. File link and menu URL were saved before (cikti / qr)."""
    st = load()
    file_url = st.get('file_url')
    menu_url = st.get('menu_url')
    s, r = (None, 'uygulamadan silindi')
    if mode == 'api':
        s, r, _ = call('POST', '/api/v1/me/delete', token=tok(st, dev))
    print('delete', s, r)
    after = {'me': call('GET', '/api/v1/me', token=tok(st, dev))[:2],
             'refresh': call('POST', '/api/v1/auth/refresh', {'refresh_token': st['tokens'][dev]['refresh_token']})[:2]}
    if file_url:
        after['file'] = call('GET', file_url, raw=True)[0]
    if menu_url:
        sm, html, _ = call('GET', menu_url, raw=True)
        after['menu_page'] = sm
        after['menu_qr_png'] = call('GET', menu_url + '/qr.png', raw=True)[0]
    # sign in again with the same address: must not open the deleted account
    kutu = Kutu('mailtm', st['email'], st['mailpw'])
    t0 = time.time()
    after['code_request'] = call('POST', '/api/v1/auth/email-code/request', {'email': st['email']})[:2]
    try:
        code = kutu.kod(t0, timeout_s=60)
        after['relogin'] = call('POST', '/api/v1/auth/email-code/verify', {'email': st['email'], 'code': code, 'device_id': 'x'})[:2]
    except TimeoutError:
        after['relogin'] = 'kod e-postasÄ± gelmedi (hesap yok sayÄ±ldÄ±)'
    print(json.dumps(after, ensure_ascii=False, indent=1, default=str))
    st['deleted'] = True
    save(st)
    kanit('sil', {'delete': [s, r], 'after': after})


if __name__ == '__main__':
    step, *args = sys.argv[1:]
    {'kayit': kayit, 'uyelik': uyelik, 'urun': urun, 'cikti': cikti, 'qr': qr, 'oneri': oneri,
     'iki_cihaz': iki_cihaz, 'sil': sil, 'giris': giris}[step](*args)
