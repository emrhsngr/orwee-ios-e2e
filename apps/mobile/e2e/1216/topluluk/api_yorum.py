"""
QA 1216 topluluk — S07e again, alone: a feature-request comment by B under A's request; does it publish, how long, and
what is its status meanwhile. Three plain comments (TR, TR, EN). Accounts are kept until the lead has read the queue
rows (ids printed), then deleted with: python api_yorum.py --sil <tokenfile>
"""
import json
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_iki_hesap as h  # noqa: E402

TOK = h.ROOT / '.tmp' / 'qa1216-topluluk-yorum.json'

if '--sil' in sys.argv:
    # access tokens live ~15 min: a fresh one from the saved refresh token, else the account is signed in again from
    # its saved inbox (an account must never be left on the live server because its token ran out)
    d = json.loads(TOK.read_text())
    for refresh, (addr, pw) in zip(d['refresh'], d['boxes']):
        s, b = h.call('POST', '/v1/auth/refresh', body={'refreshToken': refresh})
        tok = b['accessToken'] if s == 200 else h.sign_in(h.Inbox.login(addr, pw))['accessToken']
        print('sil', addr, h.call('DELETE', '/v1/account', tok)[0])
    TOK.unlink()
    sys.exit()

a_box, b_box = h.Inbox.create(), h.Inbox.create()
A, B = h.sign_in(a_box), h.sign_in(b_box)
ta, tb = A['accessToken'], B['accessToken']
TOK.parent.mkdir(exist_ok=True)
TOK.write_text(json.dumps({'refresh': [A['refreshToken'], B['refreshToken']], 'boxes': [[a_box.address, a_box.password], [b_box.address, b_box.password]]}))
su = 'qa' + secrets.token_hex(4)
for t, n in ((ta, 'a'), (tb, 'b')):
    print(h.call('PUT', '/v1/community/me', t, {'displayName': f'QA Yorum {n}', 'username': su + n, 'avatarColor': 1})[0])
    print(h.call('POST', '/v1/community/me/guidelines', t, {'version': 1})[0])
s, b = h.call('POST', '/v1/feature-requests', ta, {'title': f'Haftalik ozet e-postasi {secrets.token_hex(2)}', 'body': 'Haftanin ozetini e-postayla almak isterim.'})
qid = b['id']
print('istek', qid, b)
_, dt = h.wait_until(lambda: h.call('GET', f'/v1/feature-requests/{qid}', tb)[0] == 200, 240, 3)
print('istek yayinda', f'{dt:.0f} sn')
cids = []
for txt in ('Katiliyorum, cok iyi olur.', 'Ben de isterim, pazar aksami gelsin.', 'Great idea, I would use it.'):
    s, b = h.call('POST', f'/v1/feature-requests/{qid}/comments', tb, {'text': txt})
    print('yorum', s, b, txt)
    cids.append(b.get('id'))
t0 = time.time()
while time.time() - t0 < 300:
    s, b = h.call('GET', f'/v1/feature-requests/{qid}', ta)
    pub = [c['id'] for c in b['request']['commentList']]
    s2, b2 = h.call('GET', f'/v1/feature-requests/{qid}', tb)
    own = {c['id']: c.get('status', 'published') for c in b2['request']['commentList']}
    print(f'{time.time() - t0:4.0f} sn  A gorur={pub} sayi={b["request"]["comments"]}  B kendi={own}', flush=True)
    if len(pub) == len(cids):
        break
    time.sleep(15)
print('yorum idleri', cids, 'istek', qid, '— hesaplar duruyor:', TOK)
