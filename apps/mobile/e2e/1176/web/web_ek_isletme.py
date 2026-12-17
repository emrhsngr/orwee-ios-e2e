"""
QA 1176 ikinci dalga — WEB, işletme: kayıt ↔ giriş geçişi (I11), çeviri düzenleme (I29), iki paket: işletmeden
bireysele geçiş ve geri (I63), hesap sil. Kod = YOL-MATRISI.md satırı.

  PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_ek_isletme.py http://localhost:8095 docs/qa/1176/web-ek-isletme
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import ROOT, Inbox, Rapor, Tur  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8095'
R = Rapor(ROOT / (sys.argv[2] if len(sys.argv) > 2 else 'docs/qa/1176/web-ek-isletme'))


def adim(code: str, item: str):
    def wrap(fn):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            R.check(code, item, False, f'betik/ekran hatası: {str(e)[:160]}')
        return fn
    return wrap


def main() -> int:
    ki, kb = Inbox.create(), Inbox.create()
    print('inbox', ki.address, kb.address, flush=True)
    (ROOT / '.tmp').mkdir(exist_ok=True)
    for box in (ki, kb):
        (ROOT / '.tmp' / f'inbox-{box.address.split("@")[0]}.json').write_text(f'{{"address": "{box.address}", "password": "{box.password}"}}', encoding='utf-8')
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        t = Tur(b, BASE, R, 'ie')
        p = t.p
        t.ac()
        t.tikla('who-business')
        t.tikla('who-continue', 1500)
        t.tikla('type-bakery')
        t.tid('business-name').fill('QA Web Ek 1176')
        t.tikla('business-continue', 2000)
        t.until(lambda: t.var('biz-login'), 15000)

        @adim('I11', 'kayıt ↔ giriş geçişi')
        def _():
            a = t.tid('biz-login-title').inner_text() if t.var('biz-login-title') else ''
            t.tikla('biz-login-switch', 1200)
            c = t.tid('biz-login-title').inner_text() if t.var('biz-login-title') else ''
            R.check('I11', 'işletme girişinde kayıt ↔ giriş geçişi başlığı değiştirir', bool(a) and a != c, f'{a!r} → {c!r}', t.sh('gecis'))
            t.tikla('biz-login-switch', 1200)

        t.tikla('legal-accept-box', 1000)
        if t.var('agreement-jump-end'):
            t.tikla('agreement-jump-end', 800)
        t.tikla('legal-accept-approve')
        t.tikla('biz-email', 1500)
        t0 = t.kod_iste(ki, 'biz-email-input', 'biz-signup', 'biz-code-input')
        t.kod_yaz(ki, t0, 'biz-code-input', 'biz-code-verify')
        t.until(lambda: t.var('offer-screen') or t.var('biz-products'), 30000)
        if t.var('offer-screen'):
            t.odeme_gec()
        t.until(lambda: t.var('biz-products'), 30000)

        @adim('I29', 'çeviri düzenle')
        def _():
            t.tikla('biz-tab-add', 1200)
            t.tikla('biz-add-recipe', 1500)
            t.tid('biz-new-name').fill('Sutlac Ceviri 1176')
            t.tikla('biz-new-next')
            t.tid('biz-new-text').fill('Süt 1000 g\nToz şeker 150 g\nPirinç 80 g')
            t.tikla('biz-new-next')
            t.tikla('biz-new-state-direct')
            t.tikla('biz-new-submit', 1500)
            t.until(lambda: t.var('biz-product'), 90000)
            t.tikla('biz-translations', 1500)
            fields = [x for x in t.ids('biz-translation-')]
            if fields:
                t.tid(fields[0]).fill('Rice pudding QA')
            t.tikla('biz-translations-save', 3000)
            R.check('I29', 'çeviri düzenlenir ve kaydedilir', 'Rice pudding QA' in t.metin() or not t.var('biz-translations-sheet'), ' '.join(fields)[:120], t.sh('ceviri'))

        @adim('I63', 'iki paket: işletmeden bireysele geçiş ve geri')
        def _():
            p.goto(BASE + '/biz/account', wait_until='domcontentloaded')
            t.until(lambda: t.var('biz-account-use-type'), 15000)
            t.tikla('biz-account-use-type', 2000)
            t.tikla('who-personal', 800)
            t.tikla('who-continue', 2500)
            if t.var('account-email'):
                t.bireysel_giris(kb)
            t.until(lambda: bool(t.ids('ob-')) or t.var('today-screen') or t.var('offer-screen'), 30000)
            if t.ids('ob-') and not t.var('ob-plan'):
                t.sorular()
            if t.var('ob-plan'):
                t.plan_onay()
                t.tikla('ob-first-scan', 3000)
                for _i in range(2):
                    if t.var('pretrial-next'):
                        t.tikla('pretrial-next', 1200)
            if t.var('offer-start'):
                t.odeme_gec()
            t.ana_sayfa()
            R.check('I63', 'işletme sahibi bireysel paketi açar → Ana sayfa (iki paket aynı uygulamada)', t.var('today-screen'), p.url.replace(BASE, ''), t.sh('bireysel-acildi'))
            p.goto(BASE + '/settings', wait_until='domcontentloaded')
            t.until(lambda: t.var('settings-screen'), 15000)
            sw = [x for x in t.ids('workspace-') if 'switch' in x]
            if sw:
                t.tikla(sw[0], 3000)
            ok = t.until(lambda: t.var('biz-products') or t.var('offer-screen'), 20000)
            R.check('I63b', 'tek dokunuşla işletmeye geri geçiş (bireysel paket işletmeyi açmaz, işletme paketi duruyor)', ok and t.var('biz-products'), ' '.join(sw) or 'geçiş satırı yok', t.sh('isletmeye-geri'))

        @adim('I60', 'hesaplar silinir')
        def _():
            p.goto(BASE + '/biz/account', wait_until='domcontentloaded')
            if t.until(lambda: t.var('biz-delete-account'), 15000):
                t.tikla('biz-delete-account', 1500)
                t.tikla('agreement-jump-end', 800)
                t.tikla('biz-delete-approve', 4000)
            R.check('I60x', 'işletme test hesabı silinir', t.until(lambda: t.var('biz-login') or t.var('today-screen'), 30000), p.url.replace(BASE, ''), t.sh('isletme-silindi'))
            R.check('C69x', 'bireysel test hesabı silinir', t.hesap_sil(), p.url.replace(BASE, ''), t.sh('bireysel-silindi'))

        t.kapat()
        b.close()
    return R.yaz()


if __name__ == '__main__':
    sys.exit(main())
