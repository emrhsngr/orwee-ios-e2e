"""
QA 1176 (sahip 1176) — WEB, bireysel yolun yan yolları (ana yol e2e/1155/web_bireysel.py). 390×844, tr-TR, canlı API,
sahibin .env'i (TEST_BYPASS=1 katalog modu), ödeme ekranı atlanmaz. Kontrol kodu = docs/qa/1176/YOL-MATRISI.md satırı.
"taklit" yazan kontroller tek bir uç noktayı sabit sunucu cevabıyla yanıtlar (günün 20. ücretli taraması, kesinti):
gerçek turda istenince oluşturulamayan durumlar. Bir ücretli tarama (ağ gelince kuyruktaki fotoğraf).

  PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_kenar_bireysel.py http://localhost:8095 docs/qa/1176/web-bireysel
"""
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import ROOT, Inbox, Rapor, Tur  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8095'
R = Rapor(ROOT / (sys.argv[2] if len(sys.argv) > 2 else 'docs/qa/1176/web-bireysel'))
PLATE = ROOT / 'apps/mobile/e2e/fixtures/plate.jpg'


def adim(code: str, item: str):
    """runs one block; an exception is a FAIL of that row, the run goes on"""
    def wrap(fn):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            R.check(code, item, False, f'betik/ekran hatası: {str(e)[:160]}')
        return fn
    return wrap


def main() -> int:
    box = Inbox.create()
    print('inbox', box.address, flush=True)
    (ROOT / '.tmp').mkdir(exist_ok=True)
    (ROOT / '.tmp' / f'inbox-{box.address.split("@")[0]}.json').write_text(f'{{"address": "{box.address}", "password": "{box.password}"}}', encoding='utf-8')
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        t = Tur(b, BASE, R, 'a')
        p = t.p
        t.ac()
        t.tikla('who-personal')
        t.tikla('who-continue')
        t.until(lambda: t.var('account-email'))
        t.tikla('account-email', 1000)

        # ---------------- e-posta ve kod
        @adim('K07', 'boş e-postada Kod gönder pasif')
        def _():
            R.check('K07', 'boş e-postada Kod gönder pasif', not t.etkin('account-email-send'), '', t.sh('bos-eposta'))

        @adim('K06', 'geçersiz e-posta: alan altında uyarı, kod istenmez')
        def _():
            t.tid('account-email-input').fill('qa1176@ornek')
            t.tikla('account-email-send', 1200)
            R.check('K06', 'geçersiz e-posta: alan altında uyarı, kod istenmez', 'Geçerli bir e-posta adresi yazın.' in t.metin() and not t.var('account-code-input'), '', t.sh('gecersiz-eposta'))

        @adim('K17', 'taklit: sunucu 429 + Retry-After 120 → "2 dk sonra"')
        def _():
            t.tid('account-email-input').fill(box.address)
            t.taklit('/v1/auth/email/start', 429, {'error': 'rate_limited'}, {'retry-after': '120', 'access-control-expose-headers': 'Retry-After'})
            t.tikla('account-email-send', 2500)
            txt = t.metin()
            R.check('K17', 'taklit: sunucu 429 + Retry-After 120 → "2 dk sonra" (sayı ve bekleme yazar)', '2 dk' in txt, re.sub(r'\s+', ' ', txt)[-160:], t.sh('kod-istegi-429'))
            t.taklit('/v1/auth/email/start', 503, {'error': 'unavailable'})
            t.tikla('account-email-send', 2500)
            R.check('K17b', 'taklit: sunucu 503 → "Şu an …" (hata değil, sonra dene)', t.var('account-email-error'), t.tid('account-email-error').inner_text() if t.var('account-email-error') else '', t.sh('kod-istegi-503'))
            t.taklit_bitir()

        @adim('K16', 'ağ yokken Kod gönder → "İnternet yok"')
        def _():
            t.agsiz(True)
            t.tikla('account-email-send', 2500)
            ok = 'İnternet yok' in t.metin()
            R.check('K16', 'ağ yokken Kod gönder → "İnternet yok. Bağlanınca tekrar deneyin."', ok, t.tid('account-email-error').inner_text() if t.var('account-email-error') else '(hata satırı yok)', t.sh('agsiz-kod'))
            t.agsiz(False)

        t0 = t.kod_iste(box)

        @adim('K09', 'yanlış kod → "Kod yanlış"')
        def _():
            t.tid('account-code-input').fill('000000')
            t.tikla('account-code-verify', 2500)
            R.check('K09', 'yanlış kod → "Kod yanlış. Tekrar deneyin."', 'Kod yanlış' in t.metin(), t.tid('account-code-error').inner_text() if t.var('account-code-error') else '', t.sh('yanlis-kod'))

        @adim('K12', 'Yeniden gönder 60 sn pasif, sayaç yazar')
        def _():
            lab = t.tid('account-code-resend').inner_text()
            R.check('K12', 'Yeniden gönder 60 sn dolmadan pasif, kalan süre yazar', not t.etkin('account-code-resend') and 'sn' in lab, lab, t.sh('yeniden-gonder-pasif'))

        @adim('K11', 'çok fazla yanlış deneme → "Çok fazla deneme. Yeni kod isteyin."')
        def _():
            seen = ''
            for _i in range(6):
                t.tid('account-code-input').fill('111111')
                t.tikla('account-code-verify', 2000)
                seen = t.tid('account-code-error').inner_text() if t.var('account-code-error') else ''
                if 'Çok fazla' in seen:
                    break
            R.check('K11', 'çok fazla yanlış deneme → "Çok fazla deneme. Yeni kod isteyin."', 'Çok fazla' in seen, seen, t.sh('cok-deneme'))

        @adim('K14', 'kod adımında tarayıcı geri → e-posta adımı')
        def _():
            p.go_back()
            p.wait_for_timeout(1500)
            where = 'e-posta adımı' if t.var('account-email-input') else 'hesap ekranı' if t.var('account-screen') else p.url.replace(BASE, '')
            R.check('K14', 'kod adımında geri → e-posta adımı (adres korunur)', t.var('account-email-input'), where, t.sh('kod-geri'))
            if not t.var('account-email-input') and t.var('account-email'):
                t.tikla('account-email', 1000)

        @adim('K12b', '60 sn sonra yeni kod → giriş')
        def _():
            p.wait_for_timeout(61000)
            if t.var('account-code-resend') and t.etkin('account-code-resend'):
                t1 = time.time()
                t.tikla('account-code-resend', 1500)
            else:
                t1 = t.kod_iste(box)
            t.kod_yaz(box, t1)
            ok = t.until(lambda: any(t.var(x) for x in ('backup-yes', 'onboarding-start')), 30000)
            lim = re.search(r'Çok sık denendi\. (\d+) dk', t.metin())
            if not ok and lim:  # K11's wrong codes lock the check for N minutes even with a NEW code: the user waits it out
                R.check('K11b', '"Çok fazla deneme. Yeni kod isteyin." sonrası yeni doğru kod da kabul edilmiyor', False,
                        f'yeni kodla: "Çok sık denendi. {lim.group(1)} dk sonra tekrar deneyin."', t.sh('yeni-kod-kilitli'))
                p.wait_for_timeout((int(lim.group(1)) * 60 + 30) * 1000)
                t.until(lambda: t.etkin('account-code-resend'), 70000)
                t1 = time.time()
                t.tikla('account-code-resend', 1500)
                t.kod_yaz(box, t1)
                ok = t.until(lambda: any(t.var(x) for x in ('backup-yes', 'onboarding-start')), 30000)
            R.check('K12b', '60 sn sonra yeni kod istenir ve girer (eski kod denemeleri engel olmaz)', ok, '', t.sh('yeni-kod-giris'))
            if t.var('backup-yes'):
                t.tikla('backup-yes', 2000)

        # ---------------- sorular: geri, yeniden yükle
        @adim('K27', 'sorular yarıda sayfa yeniden yüklenir → aynı sorudan devam')
        def _():
            t.until(lambda: bool(t.ids('ob-')), 20000)
            t.sorular(limit=6)
            before = [x for x in t.ids('ob-') if x not in ('ob-back', 'ob-next')][:3]
            sh0 = t.sh('soru-6')
            t.tikla('ob-back', 1000)
            back_ids = [x for x in t.ids('ob-') if x not in ('ob-back', 'ob-next')][:3]
            R.check('K26', 'ob-back önceki soruya döner (sorulardan çıkmaz)', bool(back_ids) and back_ids != before, f'{before} → {back_ids}', t.sh('soru-geri'))
            # a reload keeps the questions (seen in docs/qa/1176/web-bireysel-1, K27) but signs the web session out (memory
            # only, test build): the paywall then has no gift X and a second reload asks for sign-in; so no reload here
            R.check('K27', 'yarıda yeniden yükleme → aynı sorudan devam', None, "web: sorular korunuyor (web-bireysel-1/014) ama oturum bellekte, yeniden yükleme çıkış yapıyor; telefonda Android/iOS ölçer")

        t.sorular()
        t.until(lambda: t.var('ob-plan'), 20000)

        @adim('K38', 'koşullar onaysız "Hadi başlayalım" ilerlemez')
        def _():
            t.tikla('ob-first-scan', 2000)
            R.check('K38', 'koşullar onaysız "Hadi başlayalım" ilerlemez', t.var('ob-plan') and not t.var('offer-screen'), p.url.replace(BASE, ''), t.sh('onaysiz-baslat'))

        t.plan_onay()
        t.tikla('ob-first-scan')
        t.until(lambda: t.var('pretrial-next') or t.var('offer-screen'), 30000)
        for _i in range(2):
            if t.var('pretrial-next'):
                t.tikla('pretrial-next', 1200)
        t.until(lambda: t.var('offer-start'))

        # ---------------- ödeme ekranı
        @adim('O42', 'planlar: aylık deneme yok, yıllık deneme var, aile')
        def _():
            t.tikla('offer-monthly', 1200)
            m_trial = t.var('offer-no-pay') or t.var('offer-timeline')
            sh1 = t.sh('aylik')
            t.tikla('offer-yearly', 1200)
            y_trial = t.var('offer-no-pay') or t.var('offer-timeline')
            R.check('O42', 'aylık seçilince deneme satırları kalkar', not m_trial, '', sh1)
            R.check('O43', 'yıllığa dönünce deneme yeniden', y_trial, '', t.sh('yillik'))
            if t.tikla('offer-family', 1200):
                R.check('O44', 'aile planı seçilir, CTA aile', 'Aile' in t.tid('offer-start').inner_text() or t.var('offer-family-note'), t.tid('offer-start').inner_text(), t.sh('aile'))
                t.tikla('offer-yearly', 800)

        @adim('O52', 'kutular işaretsiz Başlat satın almaz')
        def _():
            t.tikla('offer-start', 2000)
            R.check('O52', 'abonelik koşulları + cayma kutusu işaretsiz: Başlat bir şey yapmaz', t.var('offer-screen') and not t.var('today-screen'), '', t.sh('kutusuz-baslat'))

        @adim('O47', 'çıkış hediyesi bir kez')
        def _():
            p.evaluate("() => document.querySelectorAll('*').forEach(e => { if (e.scrollTop) e.scrollTop = 0; })")  # O42-O52 left the paywall scrolled: the X is at its top
            t.until(lambda: t.var('offer-exit'), 8000)
            had = t.var('offer-exit')
            elig = [x for x in t.log if 'offer-eligibility' in x['u']]  # the X waits for the server's gift answer
            R.check('O47a', 'çıkış hediyesi X\'i görünür (sunucunun uygunluk cevabı)', had, json.dumps(elig[-3:], ensure_ascii=False)[:200])
            if had:
                t.tikla('offer-exit', 1200)
                t.tikla('exit-gift-open-btn', 1200)
                t.tikla('exit-gift-close', 1200)
            gone_now = not t.var('offer-exit')
            t.tikla('offer-settings', 1500)  # leave the paywall and come back inside the app (a reload signs out on web)
            t.p.go_back()
            t.until(lambda: t.var('offer-screen'), 20000)
            p.wait_for_timeout(3000)
            R.check('O57', 'ödeme ekranında yeniden yükle → yine ödeme ekranı', None, "web'de ölçülemez: oturum yalnız bellekte (test derlemesi, tasarım), yeniden yükleme = çıkış; telefonda Android/iOS akışı ölçer")
            R.check('O47', 'hediye görüldükten sonra X kalkar, yeniden açılışta da yok', had and gone_now and not t.var('offer-exit'), f'önce X {had}, kapatınca {not gone_now}, Ayarlar → geri sonrası {t.var("offer-exit")}', t.sh('hediye-bir-kez'))

        @adim('O59', 'abonesiz: Ayarlar → Hesap açılır, geri ödeme ekranı')
        def _():
            t.tikla('offer-settings', 2000)
            ok1 = t.var('settings-screen')
            t.tikla('settings-account', 2000)
            ok2 = t.var('account-settings')
            sh1 = t.sh('ayarlar-hesap')
            p.go_back()
            p.go_back()
            t.until(lambda: t.var('offer-screen'), 15000)
            R.check('O59', 'abonesiz kullanıcı ödeme ekranından Ayarlar > Hesap\'a ulaşır (çıkış / silme yolu)', ok1 and ok2, f'ayarlar {ok1}, hesap {ok2}', sh1)
            R.check('O59b', 'Ayarlar\'dan geri → ödeme ekranı (uygulamaya sızmaz)', t.var('offer-screen'), p.url.replace(BASE, ''), t.sh('ayarlardan-geri'))

        @adim('P60', 'aile kodu: geçersiz kod → "Kod bulunamadı."')
        def _():
            if t.tikla('offer-family-code', 2000):
                t.tid('family-code').fill('ZZZZ9999')
                t.tikla('family-join', 200)
                msg = t.bildirim()
                R.check('P60', 'aile koduyla katıl: geçersiz kod → "Kod bulunamadı."', 'Kod bulunamadı' in msg, msg, t.sh('aile-kodu-gecersiz'))
                p.go_back()
                t.until(lambda: t.var('offer-screen'), 15000)

        t.odeme_gec()
        t.ana_sayfa()

        # ---------------- tarama: taklit günlük sınır, kesinti; ağsız kuyruk → gerçek tarama
        def galeriden():
            if not t.var('capture-screen'):
                t.tikla('fab-add', 2000)
            if t.var('ai-locked-on'):
                t.tikla('ai-locked-on', 1500)
            if t.var('ai-consent-check'):
                t.tikla('ai-consent-check', 1000)
                if t.var('agreement-jump-end'):
                    t.tikla('agreement-jump-end', 800)
                for x in ('ai-consent-check-approve', 'ai-accept'):
                    if t.var(x):
                        t.tikla(x, 1000)
            if t.var('ai-accept'):
                t.tikla('ai-accept', 1000)
            if t.var('photo-tips-ok'):
                t.tikla('photo-tips-ok', 800)
            gal = 'capture-gallery' if t.var('capture-gallery') else 'capture-gallery-inline'
            with p.expect_file_chooser() as fc:
                t.tid(gal).click()
            fc.value.set_files(str(PLATE))

        @adim('U85', 'taklit: günlük sınır (429 daily_limit) → yazarak ekle, sayı yok')
        def _():
            t.taklit('/v1/vision/analyze', 429, {'error': 'daily_limit'})
            galeriden()
            t.until(lambda: t.var('result-daily-limit') or t.var('result-rate'), 40000)
            txt = t.vt()
            R.check('U85', 'taklit: günün sınırı sonrası → "yazarak ekle" yolu, ekranda sayı / "sınır" / "bitti" yok (KARARLAR §10)',
                    t.var('result-daily-limit') and not re.search(r'\b20\b|sınır|bitti', txt, re.I), txt[:160], t.sh('gunluk-sinir'))
            t.taklit('/v1/vision/analyze', 503, {'checked': False, 'reason': 'outage'})
            t.tikla('result-close', 1500)
            t.ana_sayfa()
            galeriden()
            t.until(lambda: any(t.var(x) for x in ('result-outage', 'result-queued', 'result-offline')), 60000)
            R.check('U84', 'taklit: sunucu kesintisi → tekrar dene / sonra analiz et / ara', t.var('result-outage') or t.var('result-queued'), ' '.join(x for x in t.ids('result-') if x != 'result-screen'), t.sh('kesinti'))
            t.taklit_bitir()
            t.tikla('result-close', 1500)
            t.ana_sayfa()

        @adim('U83', 'ağ yok: tarama → Sonra analiz et → ağ gelince işlenir')
        def _():
            t.agsiz(True)
            galeriden()
            t.until(lambda: t.var('result-offline'), 40000)
            sh1 = t.sh('agsiz-tarama')
            ok1 = t.var('queue-later')
            t.tikla('queue-later', 2500)
            ok2 = t.until(lambda: bool([x for x in t.ids('pending-') if x != 'pending-ready']), 15000)
            sh2 = t.sh('kuyrukta')
            t.agsiz(False)
            ok3 = t.until(lambda: t.var('pending-ready') or not [x for x in t.ids('pending-') if x.startswith('pending-open')], 120000)
            R.check('U83', 'ağ yokken tarama → "Sonra analiz et" → Ana sayfada bekleyen satır', ok1 and ok2, f'kuyruk düğmesi {ok1}, satır {ok2}', f'{sh1} / {sh2}')
            R.check('U83b', 'ağ gelince bekleyen fotoğraf işlenir (≤2 dk, 30 sn aralık)', ok3, '', t.sh('ag-gelince'))
            t.ana_sayfa()

        # ---------------- ara, elle ürün
        @adim('U93', 'ara: tek harf, uzun ad, enerjisiz kaydet')
        def _():
            t.tikla('fab-search', 1500)
            t.tid('food-search-input').fill('q')
            p.wait_for_timeout(1200)
            R.check('U93', 'aramada tek harf: sonuç yok mesajı çıkmaz (2 harf altı aranmaz)', not t.var('search-empty'), '', t.sh('tek-harf'))
            t.tid('food-search-input').fill('qzx yemegi 1176')
            t.until(lambda: t.var('empty-manual'), 10000)
            t.tikla('empty-manual', 2000)
            long_name = ('Çok uzun ad ' * 12)[:120]
            t.tid('product-name').fill(long_name + 'TAŞAN')
            t.tikla('product-save', 1500)
            R.check('U95', 'enerji yazılmadan Kaydet: kaydetmez VE nedenini söyler', t.var('product-save') and bool(re.search(r'enerji|kalori|kcal', t.vt(), re.I)), t.vt()[:160], t.sh('enerjisiz-kaydet'))
            shown = t.tid('product-name').input_value() if t.var('product-name') else ''
            R.check('U96', 'ürün adı 120 harfte durur, ekran taşmaz', len(shown) <= 120, f'{len(shown)} harf', t.sh('uzun-ad'))
            t.tid('product-energy_kcal').fill('250')
            t.tikla('product-save', 2500)
            t.ana_sayfa()

        @adim('U99', 'kayıt sil + geri al')
        def _():
            rows = [x for x in t.ids('entry-') if re.fullmatch(r'entry-[0-9a-f-]{6,}', x)]
            if not rows:
                R.check('U99', 'kayıt sil + geri al', None, 'günde kayıt yok')
                return
            n0 = len(rows)
            t.p.evaluate("(id) => document.querySelector(`[data-testid='${id}']`).scrollIntoView({block: 'center'})", rows[0])
            p.wait_for_timeout(600)
            bb = t.tid(rows[0]).bounding_box()  # centred first: below the fold the press landed on the tab bar (Kilo)  # a tap opens the entry; the delete menu is on a long press (today.tsx EntrySheet)
            p.mouse.move(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2)
            p.mouse.down()
            p.wait_for_timeout(700)
            p.mouse.up()
            p.wait_for_timeout(1000)
            t.tikla('entry-delete', 1200)
            n1 = len([x for x in t.ids('entry-') if re.fullmatch(r'entry-[0-9a-f-]{6,}', x)])
            t.tikla('toast-action', 1500)
            n2 = len([x for x in t.ids('entry-') if re.fullmatch(r'entry-[0-9a-f-]{6,}', x)])
            R.check('U99', 'kayıt sil → bildirimde Geri al → kayıt geri gelir', n1 == n0 - 1 and n2 == n0, f'{n0} → {n1} → {n2}', t.sh('sil-geri-al'))

        @adim('U100', 'su: elle 6000 ml kabul edilmez')
        def _():
            t.ana_sayfa()
            t.tikla('water-plus', 1200)
            t.tikla('water-other', 800)
            t.tid('water-amount-input').fill('6000')
            t.tikla('water-save', 1500)
            sh1 = t.sh('su-6000')
            R.check('U100', 'su elle 6000 ml: kaydetmez ya da 5000 ile sınırlar, nedenini söyler', t.var('water-sheet') or '5000' in t.vt() or '5.000' in t.vt(), t.vt()[:120], sh1)
            if t.var('water-cancel'):
                t.tikla('water-cancel', 800)

        @adim('U101', 'gün seçici ileri: gelecek gün')
        def _():
            t.tikla('day-picker', 1200)
            for _i in range(3):
                t.tikla('week-next', 600)
            R.check('U101', 'gün seçicide 3 hafta ileri gidilebiliyor (gelecekte sınır yok: bilinçli mi?)', None, t.vt()[:120], t.sh('gelecek-hafta'))
            t.tikla('back-today', 1000) or t.temizle()
            t.ana_sayfa()

        @adim('U103', 'tarif bulucu')
        def _():
            t.git('/recipe-finder')
            t.until(lambda: t.var('finder-screen'), 15000)
            if t.var('finder-search'):
                t.tid('finder-search').fill('domates')
                p.wait_for_timeout(1500)
            R.check('U103', 'tarif bulucu açılır, malzeme yazınca öneri', t.var('finder-screen'), t.vt()[:140], t.sh('tarif-bulucu'))
            t.ana_sayfa()

        @adim('E113', 'kilo 19 / 401 kg reddedilir')
        def _():
            t.tikla('tab-weight', 1500)
            res = []
            for v in ('19', '401'):
                t.tikla('weight-add', 1200)
                if not t.var('weight-input'):  # the sheet opens on the wheel; "Değer yaz" switches to typing
                    t.tikla('weight-type', 800)
                if t.var('weight-input'):
                    t.tid('weight-input').fill(v)
                t.tikla('weight-save', 1500)
                res.append(t.var('weight-save') and 'Kaydedildi' not in t.metin())
                if t.var('weight-save'):
                    p.keyboard.press('Escape')
                    p.wait_for_timeout(800)
            R.check('E113', 'kilo 19 ve 401 kg kaydedilmez, "Geçersiz değer"', all(res), str(res), t.sh('kilo-sinir'))
            t.ana_sayfa()

        @adim('G133', 'karanlık mod: ana ekranlar')
        def _():
            t.git('/settings')
            t.until(lambda: t.var('settings-theme'), 15000)
            t.tid('settings-theme').get_by_text('Koyu').click()
            p.wait_for_timeout(1200)
            shots = [t.sh('koyu-ayarlar')]
            for tab in ('tab-today', 'tab-recipes', 'tab-fasting', 'tab-weight', 'tab-community'):
                t.git('/today') if tab == 'tab-today' else t.tikla(tab, 1500)
                t.temizle()
                shots.append(t.sh('koyu-' + tab[4:]))
            bg = p.evaluate("() => getComputedStyle(document.body).backgroundColor")
            R.check('G133', 'karanlık mod: 5 sekme + Ayarlar (karelere bakılır: okunmayan yazı, beyaz kutu)', None, f'body {bg}', ' '.join(shots))
            t.git('/settings')
            t.until(lambda: t.var('settings-theme'), 15000)
            t.tid('settings-theme').get_by_text('Açık').click()

        @adim('G140', 'taşıma: kısa ve uyuşmayan parola')
        def _():
            t.git('/settings/transfer')
            t.until(lambda: t.var('transfer-pw'), 15000)
            t.tid('transfer-pw').fill('kisa')
            t.tid('transfer-pw2').fill('kisa')
            t.tikla('transfer-create', 1000)
            a = 'En az 8 karakter' in t.metin()
            t.tid('transfer-pw').fill('uzunparola1')
            t.tid('transfer-pw2').fill('uzunparola2')
            t.tikla('transfer-create', 1000)
            R.check('G140', 'taşıma dosyası: kısa parola ve uyuşmayan parola uyarılır', a and 'Parolalar aynı değil' in t.metin(), '', t.sh('tasima-parola'))

        @adim('G141', 'destek: boş metinle Önizle pasif')
        def _():
            t.git('/settings/support')
            if t.until(lambda: t.var('support-preview'), 10000):
                R.check('G141', 'destek: 3 harften kısa metinle Önizle pasif', not t.etkin('support-preview'), '', t.sh('destek-bos'))
            else:
                R.check('G141', 'destek sayfası', None, 'SUPPORT_EMAIL yok: Ayarlar\'a döner', t.sh('destek-yok'))

        @adim('P61', 'davet kodu: geçersiz')
        def _():
            t.git('/settings/referral')
            if t.until(lambda: t.var('referral-input'), 15000):
                t.tid('referral-input').fill('ZZZZ9999')
                t.tikla('referral-apply', 200)
                msg = t.bildirim()
                R.check('P61', 'davet kodu: geçersiz kod → "Kod bulunamadı." (ya da yeni hesapta geçerli başka bir ret)', bool(msg) and 'ters gitti' not in msg, msg, t.sh('davet-gecersiz'))
            else:
                R.check('P61', 'davet sayfası', None, t.vt()[:100], t.sh('davet-yok'))

        @adim('F123', 'topluluk: geçersiz grup kodu')
        def _():
            t.git('/community/join-code')
            if t.until(lambda: t.var('join-code-input'), 15000):
                t.tid('join-code-input').fill('ZZZZ9999')
                t.tikla('join-code-submit', 3000)
                R.check('F123', 'topluluk: geçersiz 8 haneli grup kodu → alan altında uyarı', not t.var('group-screen'), t.vt()[:120], t.sh('grup-kodu-gecersiz'))
            else:
                R.check('F123', 'topluluk kodla katıl', None, 'profil/kurallar önce isteniyor: ' + p.url.replace(BASE, ''), t.sh('grup-kodu-yol'))

        @adim('C73', 'Tüm verileri sil → baştan')
        def _():
            t.git('/settings')
            t.until(lambda: t.var('settings-wipe'), 15000)
            t.tikla('settings-wipe', 1500)
            if t.var('agreement-jump-end'):
                t.tikla('agreement-jump-end', 800)
            t.tikla('wipe-approve', 3000)
            ok = t.until(lambda: any(t.var(x) for x in ('welcome-screen', 'onboarding-who', 'intro-video', 'welcome-signin')), 30000)
            R.check('C73', 'Tüm verileri sil → telefon boş, karşılama', ok, p.url.replace(BASE, ''), t.sh('veriler-silindi'))

        @adim('C69', 'giriş + hesap sil')
        def _():
            t.ac()  # after the wipe the phone holds nothing: open the app afresh (film, then the first screen)
            if t.var('welcome-signin'):
                t.tikla('welcome-signin', 1500)
            elif t.var('who-signin'):
                t.tikla('who-signin', 1500)
            t.until(lambda: t.var('account-email'), 15000)
            t.bireysel_giris(box)
            if t.var('offer-screen'):
                t.odeme_gec()
            R.check('C66', 'verileri silinen telefonda aynı e-postayla giriş → hesap açılır', t.until(lambda: any(t.var(x) for x in ('today-screen', 'offer-screen', 'pretrial-next')), 30000), p.url.replace(BASE, ''), t.sh('giris'))  # catalog mode: the subscription is the store's, so a new phone meets the paywall again
            R.check('C69', 'hesabı sil → karşılama', t.hesap_sil(), p.url.replace(BASE, ''), t.sh('hesap-silindi'))

        R.check('G155', 'konsol hatası (geliştirici uyarıları hariç)', None if R.console else True, ' | '.join(R.console[:3])[:200])
        t.kapat()
        b.close()
    return R.yaz()


if __name__ == '__main__':
    sys.exit(main())
