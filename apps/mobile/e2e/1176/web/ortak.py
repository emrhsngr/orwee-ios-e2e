"""
QA 1176 — the shared pieces of the 1176 web runs (Playwright, 390×844, tr-TR, the LIVE API through the same relay as
e2e/1155/web_bireysel.py: the browser's Origin header dropped, COOP/COEP on the dev page for expo-sqlite).
One `Tur` = one browser context = one phone. Two `Tur` on the same browser = two devices (web_iki_cihaz.py).
Each check prints PASS / FAIL / NOTE with a screenshot; `Rapor.yaz()` writes summary.json; FAIL → exit 1.
Error injection (`Tur.taklit`) answers ONE endpoint with a fixed server reply (429 daily_limit, 503, ...) for the paths a
real run cannot reach on demand (the 20th paid scan of the day, a server outage). Every such check is marked "taklit".
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = HERE.parents[1]
sys.path.insert(0, str(E2E))
from tempmail import Inbox  # noqa: E402,F401  (re-exported for the scripts)

ROOT = HERE.parents[4]
CORS = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': 'GET, POST, PUT, PATCH, DELETE, OPTIONS'}
APIS = ('https://api.orwee.ai/**', 'https://business.orwee.ai/**')


class Rapor:
    def __init__(self, out: Path):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.results: list[list[str]] = []
        self.console: list[str] = []
        self.n = 0

    def check(self, code: str, item: str, ok, seen: str = '', shot: str = '') -> None:
        st = 'PASS' if ok is True else 'FAIL' if ok is False else 'NOTE'
        self.results.append([st, code, item, f'{seen} [{shot}]'])
        print(f'{st:4} {code:6} {item} — {str(seen)[:160]} [{shot}]', flush=True)

    def yaz(self) -> int:
        (self.out / 'summary.json').write_text(json.dumps({'results': self.results, 'console': self.console[:200]}, ensure_ascii=False, indent=1), encoding='utf-8')
        fails = [r for r in self.results if r[0] == 'FAIL']
        print(f'\n{len(self.results)} kontrol, {len(fails)} FAIL -> {self.out}', flush=True)
        return 1 if fails else 0


class Tur:
    """one phone: a browser context of 390×844 (iPhone 13), Turkish, its own storage"""

    def __init__(self, browser, base: str, rapor: Rapor, ad: str = 'a', lang: str = 'tr-TR', scheme: str = 'light'):
        self.base, self.r, self.ad = base, rapor, ad
        self.log: list[dict] = []
        self.fakes: dict[str, tuple[int, dict, dict]] = {}
        self.offline = False
        self.ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale=lang, is_mobile=True,
                                       has_touch=True, color_scheme=scheme)
        for pat in APIS:
            self.ctx.route(pat, self._relay)
        self.ctx.route(base + '/**', self._isolate)
        self.p = self.ctx.new_page()
        self.p.set_default_timeout(15000)
        self.p.on('console', lambda m: rapor.console.append(f'{ad}: {m.text[:200]}') if m.type == 'error' else None)
        self.p.on('pageerror', lambda e: rapor.console.append(f'{ad} pageerror: {str(e)[:200]}'))
        self.dialogs: list[str] = []
        self.answer = True  # how the next browser yes / no (lib/confirmAsync on web) is answered
        self.p.on('dialog', self._dialog)

    # --- network
    def _dialog(self, d):
        self.dialogs.append(d.message)
        d.accept() if self.answer else d.dismiss()

    def _relay(self, route):
        req = route.request
        if req.method == 'OPTIONS':
            return route.fulfill(status=204, headers=CORS)
        if self.offline:  # route.fetch runs outside the browser: context.set_offline alone does not stop the relayed API calls
            self.log.append({'m': req.method, 'u': req.url.split('?')[0], 's': 'ağsız'})
            return route.abort('internetdisconnected')
        for part, (status, body, headers) in self.fakes.items():
            if part in req.url:
                self.log.append({'m': req.method, 'u': req.url.split('?')[0], 's': f'taklit {status}'})
                return route.fulfill(status=status, headers={**CORS, 'content-type': 'application/json', **headers}, body=json.dumps(body))
        headers = {k: v for k, v in req.headers.items() if k.lower() not in ('origin', 'referer')}
        try:
            r = route.fetch(headers=headers, timeout=90000)
        except Exception as e:  # noqa: BLE001
            self.log.append({'m': req.method, 'u': req.url.split('?')[0], 's': 'fail', 'b': str(e)[:120]})
            return route.abort()
        body = r.body()
        self.log.append({'m': req.method, 'u': req.url.split('?')[0], 's': r.status})
        route.fulfill(status=r.status, headers={**r.headers, **CORS}, body=body)

    def _isolate(self, route):
        if route.request.resource_type != 'document':
            return route.continue_()
        resp = route.fetch()
        route.fulfill(response=resp, headers={**resp.headers, 'cross-origin-embedder-policy': 'credentialless', 'cross-origin-opener-policy': 'same-origin'})

    def taklit(self, url_part: str, status: int, body: dict, headers: dict | None = None) -> None:
        self.fakes[url_part] = (status, body, headers or {})

    def taklit_bitir(self, url_part: str | None = None) -> None:
        self.fakes.clear() if url_part is None else self.fakes.pop(url_part, None)

    def agsiz(self, off: bool) -> None:
        self.offline = off
        self.ctx.set_offline(off)

    def git(self, path: str, bekle: int = 2500) -> None:
        """in-app navigation (history.pushState): on web the sessions live in memory only (lib/account/session.ts,
        lib/biz/tokens.ts, test build), so a page reload / goto is a sign-out there, not the app reopened"""
        self.p.evaluate("(u) => { window.history.pushState({}, '', u); window.dispatchEvent(new PopStateEvent('popstate')); }", path)
        self.p.wait_for_timeout(bekle)

    def arkaya_at(self, ms: int = 1500) -> None:
        """the phone's home button and back: the page goes hidden, then visible (react-native-web AppState follows
        document.visibilityState; the app checks its session when it comes back to the front)"""
        js = """(v) => { Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => v});
            Object.defineProperty(document, 'hidden', {configurable: true, get: () => v === 'hidden'});
            document.dispatchEvent(new Event('visibilitychange')); }"""
        self.p.evaluate(js, 'hidden')
        self.p.wait_for_timeout(ms)
        self.p.evaluate(js, 'visible')
        self.p.wait_for_timeout(ms)

    # --- screen
    def sh(self, name: str) -> str:
        self.p.wait_for_timeout(500)
        self.r.n += 1
        f = self.r.out / f'{self.r.n:03d}-{self.ad}-{name}.png'
        self.p.screenshot(path=str(f))
        return f.name

    def ids(self, pre: str = '') -> list[str]:
        return self.p.evaluate("""(pre) => Array.from(document.querySelectorAll('[data-testid]')).filter((e) => { const r = e.getBoundingClientRect(); return r.height > 0 && r.width > 0 && r.bottom > 0 && r.top < innerHeight; }).map((e) => e.getAttribute('data-testid')).filter((t) => t.startsWith(pre))""", pre)

    def var(self, x: str) -> bool:
        return x in self.ids()

    def tid(self, x: str):
        return self.p.locator(f'[data-testid="{x}"] >> visible=true').first

    def tikla(self, x: str, bekle: int = 700) -> bool:
        if not self.var(x):
            try:
                self.tid(x).scroll_into_view_if_needed(timeout=3000)
            except Exception:  # noqa: BLE001
                return False
        try:
            self.tid(x).click(timeout=5000)
        except Exception:  # noqa: BLE001
            return False
        self.p.wait_for_timeout(bekle)
        return True

    def etkin(self, x: str) -> bool:
        el = self.tid(x)
        return el.get_attribute('aria-disabled') != 'true' and el.is_enabled()

    def vt(self) -> str:
        return self.p.evaluate("() => Array.from(document.querySelectorAll('div[dir=auto]')).filter(e=>{const r=e.getBoundingClientRect(); return r.width>0&&r.height>0&&r.top>=0&&r.bottom<=innerHeight}).map(e=>e.innerText).join(' | ')")

    def metin(self) -> str:
        return self.p.evaluate('() => document.body.innerText')

    def until(self, fn, ms: int = 20000) -> bool:
        end = time.time() + ms / 1000
        while time.time() < end:
            try:
                if fn():
                    return True
            except Exception:  # noqa: BLE001
                pass
            self.p.wait_for_timeout(300)
        return False

    def bildirim(self, ms: int = 10000) -> str:
        """the toast's text (it stays 2.5 s: read it while it is up, not after a fixed wait)"""
        got = ['']
        self.until(lambda: bool(got.__setitem__(0, self.tid('toast').inner_text() if self.var('toast') else '') or got[0]), ms)
        return got[0]

    def temizle(self) -> None:
        for _ in range(4):
            for x in ('nudge-close', 'sheet-close', 'streak-close'):
                if self.var(x):
                    self.tikla(x, 600)
                    break
            else:
                return

    # --- the shared walks
    def ac(self) -> None:
        self.p.goto(self.base + '/', wait_until='domcontentloaded', timeout=240000)

        def past_film():
            for skip in ('intro-video-skip', 'intro-skip'):
                if self.var(skip):
                    self.tikla(skip)
            return any(self.var(x) for x in ('onboarding-who', 'welcome-screen', 'today-screen', 'offer-screen', 'onboarding-start', 'account-screen', 'biz-login', 'biz-products'))
        self.until(past_film, 120000)

    def kod_iste(self, box, giris: str = 'account-email-input', gonder: str = 'account-email-send', kod: str = 'account-code-input') -> float:
        """types the address, asks for the code; a server limit ("Çok sık…") is waited out like a user (60 s)"""
        self.tid(giris).fill(box.address)
        for attempt in range(4):
            t0 = time.time()
            self.tikla(gonder)
            if self.until(lambda: self.var(kod), 25000):
                return t0
            self.r.check('MAIL', f'kod gönderilemedi ({attempt + 1}) → 60 sn sonra yeniden', None, self.vt()[:120], self.sh(f'kod-gonderilemedi-{attempt + 1}'))
            self.p.wait_for_timeout(60000)
        raise RuntimeError('kod gelmedi')

    def kod_yaz(self, box, t0: float, kod: str = 'account-code-input', onay: str = 'account-code-verify') -> None:
        code, _ = box.wait_code(after=t0)
        self.tid(kod).fill(code)
        self.p.wait_for_timeout(500)
        if self.var(onay):
            self.tikla(onay)

    def bireysel_giris(self, box) -> None:
        """Hesap ekranından e-posta koduyla giriş / kayıt, yedek onayı"""
        if not self.var('account-email-input'):
            self.tikla('account-email', 1000)
        t0 = self.kod_iste(box)
        self.kod_yaz(box, t0)
        self.until(lambda: any(self.var(x) for x in ('backup-yes', 'backup-merge', 'today-screen', 'offer-screen', 'onboarding-start')), 30000)
        if self.var('backup-yes'):
            self.tikla('backup-yes', 2000)

    def sorular(self, limit: int = 99) -> int:
        """the sign-up questions (the same picks as e2e/1155/web_bireysel.py); returns the steps walked"""
        prefs = {'ob-sex-female', 'ob-act-moderate', 'ob-goal-lose', 'ob-heard-friend', 'ob-diet-balanced', 'ob-restrict-none', 'ob-pace-steady'}
        direct = ['ob-burn-yes', 'ob-health-skip', 'ob-notify-no', 'ob-name-skip', 'ob-referral-skip', 'ob-glance-no']
        bad = ('-note', '-scroll', '-value', '-card', '-time', '-date', '-kcal', '-source', '-mascot', '-player', '-photo', '-preview', '-points',
               '-stage', '-sum', '-base', '-new', '-bars', '-coach', '-input', '-minus', '-plus', '-slider', '-wheel', '-first', '-last')
        steps = 0
        for _ in range(min(limit, 80)):
            self.p.wait_for_timeout(900)
            cur = self.ids('ob-')
            if 'ob-plan' in cur:
                break
            steps += 1
            d = [x for x in direct if x in cur]
            if d:
                self.tikla(d[0], 300)
                continue
            hit = [x for x in cur if x in prefs]
            opts = hit or [x for x in cur if x not in ('ob-back', 'ob-next') and x.count('-') >= 2 and not any(s in x for s in bad) and not x.startswith('ob-sensitive')]
            if opts:
                try:
                    self.tid(opts[0]).click(timeout=3000)
                except Exception:  # noqa: BLE001
                    pass
            if 'ob-next' in self.ids('ob-'):
                try:
                    self.tid('ob-next').click(timeout=3000)
                except Exception:  # noqa: BLE001
                    pass
        return steps

    def plan_onay(self) -> None:
        self.tid('legal-accept-box').scroll_into_view_if_needed()
        self.tikla('legal-accept-box', 1000)
        if self.var('agreement-jump-end'):
            self.tikla('agreement-jump-end', 800)
        self.tikla('legal-accept-approve', 700)

    def odemeye_kadar(self, box) -> None:
        """yeni kurulum → Bireysel → kayıt → sorular → plan → ödeme ekranı"""
        self.ac()
        self.tikla('who-personal')
        self.tikla('who-continue')
        self.until(lambda: self.var('account-email'))
        self.bireysel_giris(box)
        self.until(lambda: self.var('onboarding-start') or bool(self.ids('ob-')), 20000)
        self.sorular()
        self.until(lambda: self.var('ob-plan'), 20000)
        self.plan_onay()
        self.tikla('ob-first-scan')
        self.until(lambda: self.var('pretrial-next') or self.var('offer-screen'), 30000)
        for _ in range(2):
            if self.var('pretrial-next'):
                self.tikla('pretrial-next', 1200)
        self.until(lambda: self.var('offer-start'))

    def odeme_gec(self) -> None:
        """katalog modu (TEST_BYPASS=1 .env, mağaza yok): koşullar + cayma kutusu + Başlat"""
        if self.tikla('offer-terms-check', 1000):  # opens the reader (a visible row was never tapped before)
            if self.var('agreement-jump-end'):
                self.tikla('agreement-jump-end', 800)
            self.tikla('offer-terms-approve')
        self.tikla('offer-consents-waiver')
        self.tikla('offer-start', 3000)
        self.until(lambda: any(self.var(x) for x in ('capture-screen', 'today-screen', 'ai-consent', 'nudge-sheet', 'biz-products')), 30000)
        if self.var('ai-decline'):
            self.tikla('ai-decline')
        if self.var('capture-close'):
            self.tikla('capture-close', 1200)
        self.temizle()

    def ana_sayfa(self) -> None:
        self.temizle()
        for _ in range(6):
            if self.var('today-screen') and '/today' in self.p.url:
                return
            bk = [x for x in self.ids() if x in ('capture-close', 'search-close', 'header-back', 'header-close', 'dish-back', 'result-close')]
            self.tikla(bk[0], 1200) if bk else self.p.go_back()
            self.p.wait_for_timeout(800)
            self.temizle()
        if self.var('tab-today'):
            self.tikla('tab-today', 1000)

    def hesap_sil(self) -> bool:
        """Ayarlar > Hesap > Hesabı sil (web: tarayıcının evet/hayır'ı kabul)"""
        self.temizle()  # no history walk: a fresh sign-in has nothing behind it (going back leaves the app)
        self.git('/settings/account')
        if not self.until(lambda: self.var('account-delete'), 15000):
            return False
        self.answer = True
        self.tikla('account-delete', 3000)
        if self.var('legal-update'):  # the first-acceptance sheet after a sign-in with data back comes up over Hesap
            self.tikla('sheet-close', 1000)
            self.tikla('account-delete', 3000)
        return self.until(lambda: any(self.var(x) for x in ('welcome-screen', 'welcome-signin', 'onboarding-who', 'intro-video')), 30000)

    def kapat(self) -> None:
        self.ctx.close()
