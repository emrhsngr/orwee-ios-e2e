"""
QA 1176 — throwaway inboxes on more than one free provider, for the business trial test (Y-I19, lider kararı 1176):
the server gives a trial to at most 3 people per mail domain in 30 days (+ one per device), so the shared mail.tm domain
has none left. Never a personal address. Providers:
  mailtm     api.mail.tm      (hydra API; the domains it lists)
  mailgw     api.mail.gw      (same API as mail.tm, other domains; was down on 17 Dec)
  guerrilla  api.guerrillamail.com  one inbox answers on all of its domains (guerrillamail.com itself is refused at
             sign-up: apps/business/app/data_ref/email_domains.json "disposable")
`adaylar()` lists (provider, domain) pairs; `Kutu.ac(provider, domain)` makes an inbox; `kutu.kod(after)` waits for the
6–8 digit code. The Maestro side reads the same inbox with ../getcode.js (env MAIL_PROVIDER, MAIL_API, EMAIL, MAILPW).
"""
import json
import re
import secrets
import time
import urllib.parse
import urllib.request

API = {'mailtm': 'https://api.mail.tm', 'mailgw': 'https://api.mail.gw', 'guerrilla': 'https://api.guerrillamail.com/ajax.php'}
GUERRILLA_DOMAINS = ['sharklasers.com', 'grr.la', 'guerrillamailblock.com', 'guerrillamail.net', 'guerrillamail.org',
                     'guerrillamail.biz', 'pokemail.net', 'spam4.me']
UA = {'User-Agent': 'qa-client', 'Content-Type': 'application/json'}


def _req(method: str, url: str, body: dict | None = None, token: str | None = None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None, headers=dict(UA))
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


def adaylar() -> list[tuple[str, str]]:
    """every (provider, domain) reachable now"""
    out = []
    for prov in ('mailtm', 'mailgw'):
        try:
            for d in _req('GET', API[prov] + '/domains')['hydra:member']:
                if d.get('isActive', True):
                    out.append((prov, d['domain']))
        except Exception:  # noqa: BLE001  (provider down: skipped)
            pass
    try:
        _req('GET', API['guerrilla'] + '?f=get_email_address')
        out += [('guerrilla', d) for d in GUERRILLA_DOMAINS]
    except Exception:  # noqa: BLE001
        pass
    return out


class Kutu:
    def __init__(self, provider: str, address: str, password: str):
        self.provider, self.address, self.password = provider, address, password  # guerrilla: password = sid_token

    @classmethod
    def ac(cls, provider: str, domain: str) -> 'Kutu':
        user = f'qa{secrets.token_hex(5)}'
        if provider == 'guerrilla':
            q = urllib.parse.urlencode({'f': 'set_email_user', 'email_user': user, 'lang': 'en'})
            sid = _req('GET', API['guerrilla'] + '?f=get_email_address')['sid_token']
            r = _req('GET', f"{API['guerrilla']}?{q}&sid_token={sid}")
            return cls(provider, f'{r.get("email_user", user)}@{domain}', r.get('sid_token', sid))
        pw = secrets.token_urlsafe(12)
        _req('POST', API[provider] + '/accounts', {'address': f'{user}@{domain}', 'password': pw})
        return cls(provider, f'{user}@{domain}', pw)

    def _texts(self) -> list[tuple[float, str]]:
        if self.provider == 'guerrilla':
            lst = _req('GET', f"{API['guerrilla']}?f=check_email&seq=0&sid_token={self.password}").get('list', [])
            out = []
            for m in lst:
                full = _req('GET', f"{API['guerrilla']}?f=fetch_email&email_id={m['mail_id']}&sid_token={self.password}")
                out.append((float(m.get('mail_timestamp', 0)), f"{m.get('mail_subject', '')} {re.sub('<[^>]+>', ' ', full.get('mail_body', ''))}"))
            return out
        tok = _req('POST', API[self.provider] + '/token', {'address': self.address, 'password': self.password})['token']
        out = []
        for m in _req('GET', API[self.provider] + '/messages', token=tok)['hydra:member']:
            full = _req('GET', API[self.provider] + f"/messages/{m['id']}", token=tok)
            at = time.mktime(time.strptime(m['createdAt'][:19], '%Y-%m-%dT%H:%M:%S')) - time.timezone
            out.append((at, f"{full.get('subject', '')} {full.get('text', '')}"))
        return out

    def kod(self, after: float, timeout_s: int = 150) -> str:
        end = time.time() + timeout_s
        while time.time() < end:
            for at, text in sorted(self._texts(), reverse=True):
                if at + 10 < after:
                    continue
                m = re.search(r'\b(\d{6,8})\b', text)
                if m:
                    return m.group(1)
            time.sleep(4)
        raise TimeoutError('kod gelmedi')


if __name__ == '__main__':
    for p, d in adaylar():
        print(p, d)
