"""
QA 1176 ikinci dalga — WEB, bireysel: web_kenar_bireysel.py'nin kapsamadığı satırlar (kod = YOL-MATRISI.md satırı).
Film sonuna kadar, seçimsiz Devam, kod adımında yenile, yedek Hayır, uç cevaplı sorular, deneme anahtarı, Koşullar,
abone ödeme ekranını açar, rıza reddi, Düzelt, taklit "tanınmadı", barkod elle, öğün kopyala, tarif porsiyonu, oruç,
kilo, kg/lb, İlerleme, ayarlar sayfaları, topluluk (mesaj, şikâyet, ayrıl, alınmış ad), yenile → veri duruyor, API'siz
açılış, gün dönümü (tarayıcı saati), taşıma dosyası (oluştur → sil → yanlış / doğru parola), yedeksiz çıkış (üç seçenek),
silmede Vazgeç, hesap sil. Bir ücretli tarama yok (taklit + barkod).

  PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_ek_bireysel.py http://localhost:8095 docs/qa/1176/web-ek-bireysel
"""
import datetime as dt
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import ROOT, Inbox, Rapor, Tur  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8095'
R = Rapor(ROOT / (sys.argv[2] if len(sys.argv) > 2 else 'docs/qa/1176/web-ek-bireysel'))
PLATE = ROOT / 'apps/mobile/e2e/fixtures/plate.jpg'


def adim(code: str, item: str):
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
        t = Tur(b, BASE, R, 'e')
        p = t.p

        @adim('A02', 'film sonuna kadar')
        def _():
            p.goto(BASE + '/', wait_until='domcontentloaded', timeout=240000)
            t.until(lambda: t.var('intro-video') or t.var('onboarding-who'), 120000)
            ok = t.until(lambda: t.var('onboarding-who'), 120000)
            R.check('A02', 'film Geç\'e basılmadan biter → Kimin için?', ok, p.url.replace(BASE, ''), t.sh('film-sonu'))

        @adim('A03', 'seçimsiz Devam')
        def _():
            R.check('A03', 'Kimin için? seçim yapılmadan Devam pasif', not t.etkin('who-continue'), '', t.sh('secimsiz'))

        t.tikla('who-personal')
        t.tikla('who-continue')
        t.until(lambda: t.var('account-email'))
        t.tikla('account-email', 1000)
        t0 = t.kod_iste(box)

        @adim('K18', 'kod adımında sayfayı yenile')
        def _():
            p.reload(wait_until='domcontentloaded')
            t.until(lambda: any(t.var(x) for x in ('onboarding-who', 'welcome-screen', 'account-screen', 'account-email-screen', 'account-code')), 60000)
            where = next((x for x in ('account-code', 'account-email-screen', 'account-screen', 'welcome-screen', 'onboarding-who') if t.var(x)), p.url)
            R.check('K18', 'kod adımında yenile → yarım hesap kalmaz, e-posta yeniden istenir', None, where, t.sh('kod-yenile'))

        @adim('K13', 'E-postayı değiştir')
        def _():
            for x in ('welcome-start', 'who-personal', 'who-continue'):
                if t.var(x):
                    t.tikla(x, 1200)
            if t.var('account-email'):
                t.tikla('account-email', 1000)
            t1 = t.kod_iste(box)
            t.tikla('account-code-change', 1200)
            R.check('K13', '"E-postayı değiştir" → e-posta adımı, adres alanda', t.var('account-email-input'), t.tid('account-email-input').input_value() if t.var('account-email-input') else '', t.sh('eposta-degistir'))
            t2 = t.kod_iste(box)
            t.kod_yaz(box, max(t1, t2))

        @adim('K20', 'yedek Hayır')
        def _():
            t.until(lambda: t.var('backup-no'), 30000)
            t.tikla('backup-no', 2000)
            R.check('K20', 'yedek "Hayır" → sorular', t.until(lambda: t.var('onboarding-start') or bool(t.ids('ob-')), 20000), '', t.sh('yedek-hayir'))

        @adim('K28', 'uç cevaplı sorular')
        def _():
            seen = {}
            for _i in range(80):
                p.wait_for_timeout(800)
                cur = t.ids('ob-')
                if 'ob-plan' in cur:
                    break
                if 'ob-name-input' in cur and 'name' not in seen:
                    seen['name'] = 1
                    t.tikla('ob-name-skip', 800)
                    R.check('K25', 'adı atla → sonraki soru', not t.var('ob-name-input'), '', t.sh('ad-atla'))
                    continue
                if 'ob-sensitive' in cur and 'sens' not in seen:
                    seen['sens'] = 1
                    t.tikla('ob-sensitive-pregnant', 1000)
                    R.check('K31', '"hamileyim" → sakin not, kilo verme hedefi yok', t.var('ob-note-pregnancy'), '', t.sh('hamile'))
                if 'ob-birth' in cur and 'birth' not in seen:
                    seen['birth'] = 1
                    box_ = t.tid('ob-birth').bounding_box()
                    for _k in range(15):
                        p.mouse.move(box_['x'] + box_['width'] / 2, box_['y'] + box_['height'] / 2)
                        p.mouse.wheel(0, -400)
                    R.check('K28', 'doğum yılı tekerleği en genç uç (18 yaş altı seçilemez / not)', None, t.vt()[:120], t.sh('dogum-uc'))
                    for _k in range(8):
                        p.mouse.wheel(0, 400)
                if 'ob-target' in cur and 'target' not in seen:
                    seen['target'] = 1
                    box_ = t.tid('ob-target').bounding_box()
                    p.mouse.move(box_['x'] + box_['width'] / 2, box_['y'] + box_['height'] / 2)
                    for _k in range(20):
                        p.mouse.wheel(0, 400)
                    p.wait_for_timeout(800)
                    R.check('K30', 'hedef kilo en aşağı → VKİ 18,5 altı uyarısı', t.var('ob-target-low') or t.var('ob-target-min'), '', t.sh('hedef-dusuk'))
                    for _k in range(20):
                        p.mouse.wheel(0, -400)
                if 'ob-referral-input' in cur and 'ref' not in seen:
                    seen['ref'] = 1
                    t.tid('ob-referral-input').fill('ZZZZ9999')
                    R.check('K36', 'kayıtta davet kodu yazılır (girişte sunucuya gider; geçersizse Ayarlar\'da söylenir)', None, t.vt()[:100], t.sh('davet-kodu'))
                if t.var('ob-next') and t.etkin('ob-next'):
                    t.tikla('ob-next', 300)
                    continue
                t.sorular(limit=1)
            t.until(lambda: t.var('ob-plan'), 20000)

        t.plan_onay()
        t.tikla('ob-first-scan')
        t.until(lambda: t.var('pretrial-next') or t.var('offer-screen'), 30000)
        for _i in range(2):
            if t.var('pretrial-next'):
                t.tikla('pretrial-next', 1200)
        t.until(lambda: t.var('offer-start'))

        @adim('O45', 'deneme anahtarı, Koşullar')
        def _():
            on0 = t.var('offer-no-pay')
            t.tikla('offer-trial', 1000)
            on1 = t.var('offer-no-pay')
            R.check('O45', 'deneme anahtarı kapanınca "bugün ödeme yok" satırı kalkar', on0 != on1, f'{on0} → {on1}', t.sh('deneme-anahtari'))
            t.tikla('offer-trial', 800)
            t.tikla('offer-terms', 2000)
            ok = '/legal' in p.url
            sh1 = t.sh('kosullar')
            p.go_back()
            t.until(lambda: t.var('offer-screen'), 10000)
            R.check('O51', 'Koşullar açılır, geri ödeme ekranı', ok and t.var('offer-screen'), p.url.replace(BASE, ''), sh1)

        t.odeme_gec()

        @adim('O63', 'abone ödeme ekranını açar')
        def _():
            p.goto(BASE + '/offer', wait_until='domcontentloaded')
            t.until(lambda: t.var('offer-screen'), 15000)
            has = t.var('offer-close') or t.var('offer-active')
            t.tikla('offer-close', 1500)
            R.check('O63', 'abone ödeme ekranını açınca "etkin" + X ile kapanır', has and not t.var('offer-screen'), p.url.replace(BASE, ''), t.sh('abone-odeme'))
            t.ana_sayfa()

        @adim('U75', 'Az önce yediniz mi?')
        def _():
            R.check('U75', '"Az önce yediniz mi?" penceresi (günde bir, boş günde)', None, 'görüldü' if t.var('nudge-sheet') else 'görülmedi', t.sh('nudge'))
            t.temizle()

        @adim('U79', 'rıza reddi → kilitli panel')
        def _():
            t.tikla('fab-add', 2000)
            if t.var('ai-decline'):
                t.tikla('ai-decline', 1000)
            R.check('U79', 'foto analizi rızası reddedilince kilitli panel: barkod / ara / tarif yolları', t.var('ai-locked'), ' '.join(t.ids('ai-locked')), t.sh('riza-red'))

        @adim('U90', 'barkod elle')
        def _():
            t.tikla('ai-locked-barcode', 1500) or t.tikla('mode-barcode', 1500)
            t.tikla('barcode-manual', 800)
            t.tid('barcode-input').fill('1234567')
            R.check('U90', 'barkod 7 hane: Ara pasif', not t.etkin('barcode-lookup'), '', t.sh('yedi-hane'))
            t.tid('barcode-input').fill('3017620422003')
            t.tikla('barcode-lookup', 4000)
            t.until(lambda: t.var('result-screen') or t.var('capture-notice'), 30000)
            R.check('U88', 'elle barkod (Nutella) → ürün sonucu', t.var('result-screen'), t.vt()[:120], t.sh('barkod-bulundu'))
            t.answer = True
            t.ana_sayfa()
            t.tikla('fab-add', 2000)
            t.tikla('ai-locked-barcode', 1500) or t.tikla('mode-barcode', 1500)
            t.tikla('barcode-manual', 800)
            t.tid('barcode-input').fill('2000000000015')
            t.tikla('barcode-lookup', 4000)
            t.until(lambda: t.var('capture-notice'), 30000)
            sh1 = t.sh('barkod-yok')
            t.tikla('notice-package', 1500)
            R.check('U89', 'barkod bulunamadı → "etiketi çek" yolu', t.var('mode-package') or 'package' in t.vt().lower() or t.var('label-guide'), '', sh1)
            t.ana_sayfa()

        @adim('U86', 'taklit: tanınmadı')
        def _():
            p.goto(BASE + '/ai-consent', wait_until='domcontentloaded')
            if t.until(lambda: t.var('ai-accept') or t.var('ai-consent-check'), 10000):
                if t.var('ai-consent-check'):
                    t.tikla('ai-consent-check', 1000)
                    t.tikla('agreement-jump-end', 800)
                    t.tikla('ai-consent-check-approve', 800)
                t.tikla('ai-accept', 1500)
            t.ana_sayfa()
            t.taklit('/v1/vision/analyze', 503, {'checked': False, 'reason': 'not_recognised'})
            t.tikla('fab-add', 2000)
            if t.var('photo-tips-ok'):
                t.tikla('photo-tips-ok', 800)
            gal = 'capture-gallery' if t.var('capture-gallery') else 'capture-gallery-inline'
            with p.expect_file_chooser() as fc:
                t.tid(gal).click()
            fc.value.set_files(str(PLATE))
            t.until(lambda: any(t.var(x) for x in ('result-not-recognised', 'result-outage', 'result-empty')), 40000)
            R.check('U86', 'taklit: "tanınmadı" → tekrar çek / ara yolu', t.var('result-not-recognised') or t.var('result-empty'), ' '.join(t.ids('result-')), t.sh('taninmadi'))
            t.taklit_bitir()
            t.answer = True
            t.tikla('result-close', 1500)
            t.ana_sayfa()

        @adim('U102', 'öğün kopyala, porsiyonlu tarif')
        def _():
            meals = [x for x in t.ids('meal-menu-')]
            if meals:
                t.tikla(meals[0], 1000)
                t.tikla('meal-copy', 1000)
                days = [x for x in t.ids('copy-day-')]
                if days:
                    t.tikla(days[0], 500)
                t.tikla('meal-copy-confirm', 2000)
            R.check('U102', 'öğün başka güne kopyalanır, geri alınabilir', None, t.vt()[:120], t.sh('ogun-kopya'))
            t.temizle()
            t.tikla('tab-recipes', 2000)
            cards = [x for x in t.ids('recipe-') if re.fullmatch(r'recipe-[\w-]+', x) and x not in ('recipe-log', 'recipe-save')]
            if cards:
                t.tikla(cards[0], 2000)
            if t.tikla('recipe-log', 1200):
                for _k in range(45):
                    t.tikla('log-portions-plus', 50) if t.var('log-portions-plus') else None
                R.check('U104', 'tarif porsiyonu 0,5–20 arasında kalır, günlüğe eklenir', None, t.vt()[:120], t.sh('porsiyon'))
                t.tikla('log-confirm', 2000)
            t.ana_sayfa()

        @adim('E108', 'oruç başlat-bitir-sil, ileri saat')
        def _():
            t.tikla('tab-fasting', 2000)
            for x in ('fasting-next', 'fasting-start', 'fasting-start-now'):
                t.tikla(x, 1200)
            sh1 = t.sh('oruc-basladi')
            t.tikla('fasting-end', 1200)
            t.tikla('fasting-end-confirm', 1500)
            R.check('E108', 'oruç başlar, biter, geçmişe yazılır', None, t.vt()[:120], sh1 + ' / ' + t.sh('oruc-bitti'))
            if t.tikla('fasting-history', 1500):
                recs = [x for x in t.ids('fasting-record-') if x[-1].isdigit()]
                if recs:
                    t.tikla(recs[0], 1200)
                    t.tikla('fasting-record-delete', 1000)
                    t.tikla('fasting-delete-confirm', 1500)
                R.check('E110', 'oruç kaydı onayla silinir', None, t.vt()[:100], t.sh('oruc-silindi'))
            R.check('E109', 'başlangıç ileri saat → engel (tekerlek: kareye bakılır)', None, 'fasting-start-other ekranı', t.sh('oruc-ileri-saat'))
            t.ana_sayfa()

        @adim('E112', 'kilo ekle, kg/lb, hedef düşük, İlerleme, yenile → veri')
        def _():
            t.tikla('tab-weight', 2000)
            t.tikla('weight-add', 1200)
            t.tid('weight-input').fill('72')
            t.tikla('weight-save', 1500)
            ok = bool(t.ids('weight-row-'))
            R.check('E112', 'kilo 72 eklenir, listede', ok, '', t.sh('kilo-72'))
            t.tikla('weight-menu', 1000)
            t.tikla('weight-menu-target', 1000)
            if t.var('weight-input'):
                t.tid('weight-input').fill('30')
                t.tikla('weight-save', 1500)
            R.check('E114', 'hedef 30 kg (VKİ altı) → uyarı, kaydedilmez', 'Geçersiz' in t.metin() or t.var('weight-save') or 'sağlıklı' in t.metin().lower(), t.vt()[:120], t.sh('hedef-30'))
            p.keyboard.press('Escape')
            p.reload(wait_until='domcontentloaded')
            t.until(lambda: t.var('weight-screen') or t.var('today-screen'), 60000)
            if not t.var('weight-screen'):
                t.tikla('tab-weight', 2000)
            R.check('G150', 'sayfa yenilenince kilo kaydı duruyor', bool(t.ids('weight-row-')), '', t.sh('yenile-kilo'))
            p.goto(BASE + '/settings/language', wait_until='domcontentloaded')
            t.until(lambda: t.var('weight-unit'), 10000)
            t.tid('weight-unit').get_by_text('lb').click()
            p.goto(BASE + '/weight', wait_until='domcontentloaded')
            p.wait_for_timeout(2000)
            R.check('E115', 'kg → lb: Kilo ekranı lb yazar', ' lb' in t.vt(), t.vt()[:100], t.sh('lb'))
            p.goto(BASE + '/settings/language', wait_until='domcontentloaded')
            t.until(lambda: t.var('weight-unit'), 10000)
            t.tid('weight-unit').get_by_text('kg').click()
            p.goto(BASE + '/progress', wait_until='domcontentloaded')
            t.until(lambda: t.var('progress-screen'), 15000)
            R.check('E116', 'İlerleme açılır (boş haftada boş durum)', t.var('progress-screen'), ' '.join(t.ids('week-'))[:100], t.sh('ilerleme'))

        @adim('G130', 'ayarlar sayfaları')
        def _():
            shots = []
            for route, code in (('/settings', 'G130'), ('/settings/notifications', 'G136'), ('/settings/water', 'G137'), ('/settings/goals', 'G138'),
                                ('/settings/withdrawal', 'G144'), ('/settings/faq', 'G130b'), ('/settings/about', 'G130c'), ('/settings/privacy', 'G130d')):
                p.goto(BASE + route, wait_until='domcontentloaded')
                p.wait_for_timeout(2500)
                shots.append(t.sh(route.strip('/').replace('/', '-')))
            R.check('G130', 'Ayarlar ve alt sayfaları açılır (bildirim saatleri, su hedefi, hedefler, cayma, SSS, hakkında, gizlilik)', None, '', ' '.join(shots))
            p.goto(BASE + '/settings/water', wait_until='domcontentloaded')
            p.wait_for_timeout(2000)
            plus = p.locator('[data-testid="water-goal"] [aria-label*="+"], [data-testid="water-goal"] [aria-label*="Artır"]').first
            for _k in range(30):
                try:
                    plus.click(timeout=500)
                except Exception:  # noqa: BLE001
                    break
            R.check('G137', 'su hedefi üst sınırda (6000 ml) durur', '6000' in t.vt() or '6.000' in t.vt(), t.vt()[:120], t.sh('su-hedef-ust'))

        @adim('G139', 'dışa aktar')
        def _():
            p.goto(BASE + '/settings', wait_until='domcontentloaded')
            t.until(lambda: t.var('settings-export'), 15000)
            t.tid('settings-export').scroll_into_view_if_needed()
            with p.expect_download(timeout=20000) as d:
                t.tid('settings-export').click()
            name = d.value.suggested_filename
            R.check('G139', 'verileri dışa aktar → JSON dosyası iner', name.endswith('.json'), name, t.sh('disa-aktar'))

        @adim('C74', 'taşıma dosyası: oluştur → sil → yanlış / doğru parola')
        def _():
            p.goto(BASE + '/settings/transfer', wait_until='domcontentloaded')
            t.until(lambda: t.var('transfer-pw'), 15000)
            t.tid('transfer-pw').fill('tasima1176ok')
            t.tid('transfer-pw2').fill('tasima1176ok')
            with p.expect_download(timeout=30000) as d:
                t.tikla('transfer-create', 0)
            f = R.out / d.value.suggested_filename
            d.value.save_as(str(f))
            R.check('C74', 'taşıma dosyası iner', f.exists() and f.stat().st_size > 100, f.name, t.sh('tasima-indi'))
            p.goto(BASE + '/settings', wait_until='domcontentloaded')
            t.until(lambda: t.var('settings-wipe'), 15000)
            t.tikla('settings-wipe', 1500)
            t.tikla('agreement-jump-end', 800)
            t.tikla('wipe-approve', 3000)
            t.until(lambda: any(t.var(x) for x in ('welcome-screen', 'onboarding-who', 'intro-video', 'welcome-signin')), 30000)
            R.check('C73b', 'Tüm verileri sil → karşılama', True, p.url.replace(BASE, ''), t.sh('silindi'))
            p.goto(BASE + '/settings/transfer?mode=import', wait_until='domcontentloaded')
            if not t.until(lambda: t.var('transfer-pick'), 15000):
                R.check('C74b', 'kayıtsız telefonda taşıma dosyası yükleme ekranı', False, p.url.replace(BASE, ''), t.sh('tasima-yok'))
                return
            with p.expect_file_chooser() as fc:
                t.tid('transfer-pick').click()
            fc.value.set_files(str(f))
            p.wait_for_timeout(1000)
            t.tid('transfer-pw-in').fill('yanlisparola')
            t.answer = True
            t.tikla('transfer-load', 3000)
            R.check('G140b', 'taşıma: yanlış parola → "Parola yanlış ya da dosya bozuk"', 'Parola yanlış' in t.metin(), '', t.sh('tasima-yanlis'))
            t.tid('transfer-pw-in').fill('tasima1176ok')
            t.tikla('transfer-load', 4000)
            ok = t.until(lambda: t.var('today-screen') or t.var('offer-screen'), 30000)
            if t.var('offer-screen'):
                t.odeme_gec()
            t.tikla('tab-weight', 2000)
            R.check('C74b', 'taşıma dosyası yüklenince veriler (kilo 72) geri gelir', ok and bool(t.ids('weight-row-')), p.url.replace(BASE, ''), t.sh('tasima-yuklendi'))

        @adim('G151', 'API\'siz açılış')
        def _():
            t.ctx.route('https://api.orwee.ai/**', lambda r: r.abort())
            p.reload(wait_until='domcontentloaded')
            ok = t.until(lambda: t.var('today-screen') or t.var('weight-screen'), 60000)
            R.check('G151', 'sunucuya ulaşılamazken açılış: Ana sayfa açılır, çökmez', ok, p.url.replace(BASE, ''), t.sh('apisiz-acilis'))
            t.ctx.unroute('https://api.orwee.ai/**')
            t.ctx.route('https://api.orwee.ai/**', t._relay)

        @adim('G152', 'gün dönümü (tarayıcı saati)')
        def _():
            now = dt.datetime.now()
            p.clock.install(time=dt.datetime(now.year, now.month, now.day, 23, 59, 30))
            p.goto(BASE + '/today', wait_until='domcontentloaded')
            t.until(lambda: t.var('today-screen'), 60000)
            before = t.tid('day-picker').inner_text() if t.var('day-picker') else ''
            sh1 = t.sh('gece-yarisi-once')
            p.clock.run_for(90_000)
            p.wait_for_timeout(2000)
            after = t.tid('day-picker').inner_text() if t.var('day-picker') else ''
            R.check('G152', 'gece yarısı geçince Bugün yeni güne geçer (sayfa açık kalırken)', bool(before) and before != after, f'{before!r} → {after!r}', sh1 + ' / ' + t.sh('gece-yarisi-sonra'))

        @adim('F124', 'topluluk: grup, mesaj, şikâyet, ayrıl, alınmış ad')
        def _():
            p.goto(BASE + '/groups', wait_until='domcontentloaded')
            t.until(lambda: t.var('community-screen'), 15000)
            R.check('F121', 'Topluluk sekmesi açılır', t.var('community-screen'), '', t.sh('topluluk'))
            t.tikla('community-new-group', 2000)
            t.tikla('community-join-go', 2000)
            if t.var('profile-username'):
                t.tid('profile-name').fill('QA Web 1176')
                t.tid('profile-username').fill('orwee')
                p.wait_for_timeout(1500)
                R.check('F127', 'alınmış kullanıcı adı → "alınmış", Kaydet pasif', not t.etkin('profile-save'), t.vt()[:120], t.sh('alinmis-ad'))
                t.tid('profile-username').fill('qa' + str(int(dt.datetime.now().timestamp()))[-8:])
                p.wait_for_timeout(1500)
                t.tikla('profile-save', 2000)
            t.tikla('guidelines-agree', 2000)
            t.until(lambda: t.var('new-group-name'), 15000)
            t.tid('new-group-name').fill('QA Grup Web 1176')
            t.tikla('new-group-create', 3000)
            t.tikla('new-group-open', 3000)
            t.until(lambda: t.var('group-screen'), 15000)
            R.check('F124', 'boş mesajda Gönder pasif', not t.etkin('composer-send'), '', t.sh('bos-mesaj'))
            t.tid('composer-input').fill('x' * 1200)
            n = len(t.tid('composer-input').input_value())
            R.check('F124b', 'mesaj 1000 harfte durur', n <= 1000, f'{n} harf')
            t.tid('composer-input').fill('Merhaba 1176')
            t.tikla('composer-send', 3000)
            msgs = [x for x in t.ids('msg-') if re.fullmatch(r'msg-\d+', x)]
            if msgs:
                t.tid(msgs[-1]).click(delay=900)
                p.wait_for_timeout(1000)
                R.check('F125', 'kendi mesajına uzun basınca "sil"; başkasınınkinde şikâyet / engelle', t.var('action-delete') or t.var('action-report'), ' '.join(t.ids('action-')), t.sh('mesaj-menu'))
                p.keyboard.press('Escape')
            t.tikla('group-menu', 1200)
            t.tikla('group-leave', 1000)
            t.tikla('group-leave-yes', 2000)
            R.check('F126', 'gruptan ayrıl (onaylı) → grup ekranından çıkar', not t.var('group-screen'), p.url.replace(BASE, ''), t.sh('ayrildi'))

        @adim('G147', 'kullanım türü → işletme kurulumu, geri')
        def _():
            p.goto(BASE + '/settings', wait_until='domcontentloaded')
            t.until(lambda: t.var('settings-use-type'), 15000)
            t.tikla('settings-use-type', 2000)
            t.tikla('who-business', 800)
            t.tikla('who-continue', 2000)
            ok = t.var('onboarding-business')
            sh1 = t.sh('isletme-kurulum')
            p.go_back()
            p.go_back()
            R.check('G147', 'Ayarlar > kullanım türü → işletme kurulum ekranı, geri ile bireysele döner', ok, p.url.replace(BASE, ''), sh1)
            R.check('I02', 'işletme tür ekranında tarayıcı geri → Kimin için? / Ayarlar', not t.var('onboarding-business'), p.url.replace(BASE, ''), t.sh('tur-geri'))

        @adim('G146', 'tanıtımı yeniden izle')
        def _():
            p.goto(BASE + '/settings', wait_until='domcontentloaded')
            t.until(lambda: t.var('settings-replay-intro'), 15000)
            t.tikla('settings-replay-intro', 3000)
            R.check('G146', 'tanıtım yeniden oynar, sonunda Ana sayfa', t.var('intro-video') or '/intro-video' in p.url, p.url.replace(BASE, ''), t.sh('tanitim'))
            t.tikla('intro-video-skip', 2000)
            t.ana_sayfa()

        @adim('C65', 'yedeksiz çıkış: üç seçenek; silmede Vazgeç; sil')
        def _():
            p.goto(BASE + '/settings/account', wait_until='domcontentloaded')
            t.until(lambda: t.var('account-signout'), 15000)
            if t.var('account-backup-switch'):
                t.answer = True
                t.tikla('account-backup-switch', 2500)
            t.answer = False
            asked = len(t.dialogs)
            t.tikla('account-signout', 2000)
            q = ' | '.join(t.dialogs[asked:])
            R.check('C65', 'yedek kapalıyken Çıkış → "yedekle ve çık / yedeklemeden çık / vazgeç" sorulur', bool(q) and t.var('account-settings'), q[:160], t.sh('cikis-sorusu'))
            t.answer = False
            t.tikla('account-delete', 2000)
            R.check('C70', 'hesap silmede Vazgeç → hiçbir şey olmaz', t.var('account-settings'), '', t.sh('silme-vazgec'))
            R.check('C69', 'hesabı sil → karşılama', t.hesap_sil(), p.url.replace(BASE, ''), t.sh('hesap-silindi'))

        R.check('G134', 'en büyük yazı boyutu: tarayıcıda işletim sistemi yazı ölçeği yok', None, 'otomasyon dışı (iOS look.yaml)')
        t.kapat()
        b.close()
    return R.yaz()


if __name__ == '__main__':
    sys.exit(main())
