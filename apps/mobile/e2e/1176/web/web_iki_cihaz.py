"""
QA 1176 (sahip 1176) — WEB, "tek cihaz oturumu" (KARARLAR §10 759/761, §11 764): iki tarayıcı bağlamı = iki telefon.
Bireysel: A kayıt olur → B aynı e-postayla girer → A yeniden açınca kilitlenir ("oturum sona erdi", veri silinmez) →
A yeniden girer, verisi duruyor → B kilitlenir → kilitli B'de başka hesapla giriş: yabancı veri sorusu (K22, önce Vazgeç)
→ Tüm cihazlardan çık (C68). İşletme: A kayıt + abone → B aynı e-postayla girer → yeni cihaz kodu
(önce yanlış kod) → B girer → A yeniden açınca giriş ekranı + "başka cihazda açıldı". Gerçek mail.tm kodları.

  PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_iki_cihaz.py http://localhost:8095 docs/qa/1176/web-iki-cihaz
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import ROOT, Inbox, Rapor, Tur  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8095'
R = Rapor(ROOT / (sys.argv[2] if len(sys.argv) > 2 else 'docs/qa/1176/web-iki-cihaz'))


def adim(code: str, item: str):
    def wrap(fn):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            R.check(code, item, False, f'betik/ekran hatası: {str(e)[:160]}')
        return fn
    return wrap


def main() -> int:
    kb, ki, kc = Inbox.create(), Inbox.create(), Inbox.create()
    print('inbox', kb.address, ki.address, kc.address, flush=True)
    (ROOT / '.tmp').mkdir(exist_ok=True)
    for box in (kb, ki, kc):
        (ROOT / '.tmp' / f'inbox-{box.address.split("@")[0]}.json').write_text(f'{{"address": "{box.address}", "password": "{box.password}"}}', encoding='utf-8')
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)

        # ---------------- bireysel
        a = Tur(b, BASE, R, 'A')
        a.odemeye_kadar(kb)
        a.odeme_gec()
        a.ana_sayfa()
        a.sh('a-ana-sayfa')
        a.tikla('fab-search', 1500)
        if not a.until(lambda: a.var('food-search-input'), 10000):
            a.sh('X-a-arama-yok')
        a.tid('food-search-input').fill('qzxqzxqzx 1176')
        a.until(lambda: a.var('empty-manual'), 10000)
        a.tikla('empty-manual', 1500)
        if not a.until(lambda: a.var('product-new'), 10000):
            a.sh('X-a-elle-urun-yok')
        a.tid('product-energy_kcal').scroll_into_view_if_needed()
        a.tid('product-energy_kcal').fill('111')
        a.tikla('product-save', 2500)
        a.ana_sayfa()
        R.check('C71a', 'A: kayıt + deneme + bir kayıt', a.var('today-screen'), a.p.url.replace(BASE, ''), a.sh('a-hazir'))

        c = Tur(b, BASE, R, 'B')

        @adim('C71', 'B aynı hesapla girer, A kilitlenir')
        def _():
            c.ac()
            c.tikla('who-signin', 1500) or c.tikla('welcome-signin', 1500)
            c.until(lambda: c.var('account-email'), 15000)
            c.bireysel_giris(kb)
            c.until(lambda: any(c.var(x) for x in ('today-screen', 'offer-screen', 'pretrial-next')), 40000)
            for _i in range(2):  # the trial intro screens come before the paywall
                if c.var('pretrial-next'):
                    c.tikla('pretrial-next', 1200)
            c.until(lambda: c.var('offer-screen') or c.var('today-screen'), 15000)
            if c.var('offer-screen'):
                c.odeme_gec()
            R.check('C71b', 'B (ikinci telefon) aynı e-postayla girer', c.var('today-screen') or c.var('offer-screen'), c.p.url.replace(BASE, ''), c.sh('b-girdi'))
            a.arkaya_at()  # A goes to the background and comes back (a reload would sign it out on web: memory session)
            locked = a.until(lambda: a.var('account-screen'), 60000)
            note = a.tid('account-sub').inner_text() if a.var('account-sub') else ''
            R.check('C71', 'A yeniden açınca giriş ekranına kilitlenir, "oturum sona erdi" yazar, geri/geç yolu yok', locked and bool(note) and not a.var('account-back'), note[:120], a.sh('a-kilitli'))

        @adim('C72', 'A yeniden girer, verisi duruyor; B kilitlenir')
        def _():
            if not a.var('account-screen'):  # C71: A was never locked out, so there is nothing to sign back into
                R.check('C72', 'A yeniden girer, verisi duruyor; B kilitlenir', None, 'C71\'e bağlı: A kilitlenmedi (bireysel sunucu yeni girişte eski cihazı çıkarmıyor)')
                return
            a.bireysel_giris(kb)
            a.until(lambda: any(a.var(x) for x in ('today-screen', 'offer-screen', 'backup-merge')), 40000)
            if a.var('offer-screen'):
                a.odeme_gec()
            a.ana_sayfa()
            kept = 'qzxqzxqzx 1176' in a.metin().lower() or '111' in a.vt()
            R.check('C72', 'A aynı hesapla yeniden girer → kendi kaydı duruyor (kilit veri silmez)', kept, a.vt()[:140], a.sh('a-geri'))
            c.arkaya_at()
            R.check('C72b', 'B yeniden açınca kilitlenir (aynı anda tek cihaz)', c.until(lambda: c.var('account-screen'), 60000), c.p.url.replace(BASE, ''), c.sh('b-kilitli'))

        @adim('K22', 'kilitli B başka hesapla girer: başka hesabın verisi sorulur')
        def _():
            # B is locked with kb's data on it (C72b); a different account signs in on it
            c.tikla('account-email', 1000)
            c.answer = False
            asked = len(c.dialogs)
            t1 = c.kod_iste(kc)
            c.kod_yaz(kc, t1)
            c.p.wait_for_timeout(4000)
            q = ' | '.join(c.dialogs[asked:])
            R.check('K22', 'telefonda başka hesabın verisi varken giriş → "bu telefondaki veriler silinsin mi?" sorulur; Vazgeç → kilitli kalır', bool(q) and c.var('account-screen'), q[:160], c.sh('b-yabanci-veri-vazgec'))
            c.answer = True
            t2 = c.kod_iste(kc) if c.var('account-email-input') or c.tikla('account-email', 1000) else t1
            c.kod_yaz(kc, t2)
            ok = c.until(lambda: any(c.var(x) for x in ('backup-yes', 'backup-merge', 'backup-replace', 'onboarding-start', 'today-screen', 'onboarding-who')), 40000)
            R.check('K22b', 'onaylayınca eski hesabın verisi silinir, yeni hesap kendi yoluna girer', ok, ' '.join(x for x in c.ids('backup-')) or c.p.url.replace(BASE, ''), c.sh('b-yabanci-veri-onay'))

        @adim('C68', 'tüm cihazlardan çık')
        def _():
            c.p.goto(BASE + '/settings/account', wait_until='domcontentloaded')
            if not c.until(lambda: c.var('account-signout-all'), 15000):
                R.check('C68', 'tüm cihazlardan çık', None, 'satır yok (hesap kurulmadı): ' + c.p.url.replace(BASE, ''), c.sh('b-tum-cihaz-yok'))
                return
            c.answer = True
            c.tikla('account-signout-all', 4000)
            ok = c.until(lambda: any(c.var(x) for x in ('welcome-screen', 'welcome-signin', 'onboarding-who', 'intro-video')), 30000)
            R.check('C68', 'Tüm cihazlardan çık → karşılama (kc hesabı sunucuda kalır, lider temizler)', ok, c.p.url.replace(BASE, ''), c.sh('b-tum-cihazlardan-cikti'))

        @adim('C69', 'bireysel hesap silinir')
        def _():
            R.check('C69x', 'bireysel test hesabı silinir', a.hesap_sil(), a.p.url.replace(BASE, ''), a.sh('a-silindi'))
        a.kapat()
        c.kapat()

        # ---------------- işletme
        a = Tur(b, BASE, R, 'IA')
        a.ac()
        a.tikla('who-business')
        a.tikla('who-continue', 1500)
        a.tikla('type-bakery')
        a.tid('business-name').fill('QA Iki Cihaz 1176')
        a.tikla('business-continue', 2000)
        a.until(lambda: a.var('biz-login'), 15000)
        a.tikla('legal-accept-box', 1000)
        if a.var('agreement-jump-end'):
            a.tikla('agreement-jump-end', 800)
        a.tikla('legal-accept-approve')
        a.tikla('biz-email', 1500)
        t0 = a.kod_iste(ki, 'biz-email-input', 'biz-signup', 'biz-code-input')
        a.kod_yaz(ki, t0, 'biz-code-input', 'biz-code-verify')
        a.until(lambda: a.var('offer-screen') or a.var('biz-products'), 30000)
        if a.var('offer-screen'):
            a.odeme_gec()
        R.check('I61a', 'IA: işletme kaydı + abonelik', a.until(lambda: a.var('biz-products'), 30000), a.p.url.replace(BASE, ''), a.sh('ia-hazir'))

        c = Tur(b, BASE, R, 'IB')

        @adim('I61', 'IB aynı e-postayla girer: yeni cihaz kodu; IA çıkar')
        def _():
            c.ac()
            # Y-I64 Kimin için? > İşletme > Giriş yap
            c.tikla('who-business')
            c.tikla('who-signin', 2000)
            c.until(lambda: c.var('biz-login'), 15000)
            if c.var('legal-accept-box'):
                c.tikla('legal-accept-box', 1000)
                if c.var('agreement-jump-end'):
                    c.tikla('agreement-jump-end', 800)
                c.tikla('legal-accept-approve')
            c.tikla('biz-email', 1500)
            t1 = c.kod_iste(ki, 'biz-email-input', 'biz-send-code', 'biz-code-input')
            c.kod_yaz(ki, t1, 'biz-code-input', 'biz-code-verify')
            asked = c.until(lambda: c.var('biz-device'), 30000)
            R.check('I61b', 'ikinci cihazda giriş → "yeni cihaz" e-posta kodu istenir', asked, c.p.url.replace(BASE, ''), c.sh('ib-cihaz-kodu'))
            if not asked:  # e-mail code sign-in needs no device code (docs/qa/1155-isletme: /biz/device only after Google / Apple)
                R.check('I61c', 'IB e-posta koduyla doğrudan girer (cihaz kodu yalnız Google / Apple girişinde)', c.until(lambda: c.var('biz-products') or c.var('offer-screen'), 30000), c.p.url.replace(BASE, ''), c.sh('ib-girdi'))
            if asked:
                t2 = time.time() - 20
                c.tid('biz-device-input').fill('000000')
                c.tikla('biz-device-verify', 2500)
                err = c.tid('biz-device-error').inner_text() if c.var('biz-device-error') else ''
                R.check('I62', 'yanlış cihaz kodu → kodun yanlış olduğu yazar', bool(err), err, c.sh('ib-yanlis-cihaz-kodu'))
                code, _m = ki.wait_code(after=t2)
                c.tid('biz-device-input').fill(code)
                c.tikla('biz-device-verify', 3000)
                R.check('I61c', 'doğru cihaz koduyla IB girer', c.until(lambda: c.var('biz-products') or c.var('offer-screen'), 30000), c.p.url.replace(BASE, ''), c.sh('ib-girdi'))
            a.arkaya_at()  # IA to the background and back, then uses the app (a reload would sign it out on web)
            a.tikla('biz-tab-outputs', 2000)
            a.tikla('biz-tab-products', 2000)
            out = a.until(lambda: a.var('biz-login'), 60000)
            msg = a.tid('biz-login-error').inner_text() if a.var('biz-login-error') else ''
            R.check('I61', 'IA yeniden açınca giriş ekranı + "hesap başka cihazda açıldı"', out and bool(msg), msg[:120], a.sh('ia-cikarildi'))

        @adim('I60', 'işletme hesabı silinir')
        def _():
            c.git('/biz/account')
            c.until(lambda: c.var('biz-account'), 15000)
            c.p.wait_for_timeout(1000)
            if c.tikla('biz-delete-account', 100) or c.var('agreement-jump-end'):
                c.p.wait_for_timeout(1500)
                if c.var('agreement-jump-end'):
                    c.tikla('agreement-jump-end', 800)
                c.tikla('biz-delete-approve', 4000)
            R.check('I60x', 'işletme test hesabı silinir', c.until(lambda: c.var('biz-login'), 30000), c.p.url.replace(BASE, ''), c.sh('ib-silindi'))
        a.kapat()
        c.kapat()
        b.close()
    return R.yaz()


if __name__ == '__main__':
    sys.exit(main())
