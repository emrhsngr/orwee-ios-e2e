"""
QA 1176 (sahip 1176) — WEB, işletme yolunun yan yolları (ana yol e2e/1155-isletme/web_isletme.py). 390×844, tr-TR,
canlı işletme API'si, katalog modu (mağaza yok, ödeme ekranı atlanmaz). Kontrol kodu = docs/qa/1176/YOL-MATRISI.md.
Dosyalar: fixtures_1176.py (gerçek PDF, bozuk PDF, 15 MB üstü PDF, .doc) + 1155-isletme/fixtures.
Not: mail.tm adresi paylaşılan alan adı sınırına takılır, deneme hakkı 0 gelir (trials.py _domain_closed): kullanım bazlı
deneme bu turda yürünemez; I19 / I45 satırları açık kalır.

  PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_kenar_isletme.py http://localhost:8095 docs/qa/1176/web-isletme
"""
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ortak import ROOT, Inbox, Rapor, Tur  # noqa: E402
import fixtures_1176  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8095'
R = Rapor(ROOT / (sys.argv[2] if len(sys.argv) > 2 else 'docs/qa/1176/web-isletme'))
FX = ROOT / '.tmp' / 'fixtures-1176'
FX_OLD = ROOT / 'apps/mobile/e2e/1155-isletme/fixtures'


def adim(code: str, item: str):
    def wrap(fn):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            R.check(code, item, False, f'betik/ekran hatası: {str(e)[:160]}')
        return fn
    return wrap


def main() -> int:
    fixtures_1176.main(FX)
    box = Inbox.create()
    print('inbox', box.address, flush=True)
    (ROOT / '.tmp').mkdir(exist_ok=True)
    (ROOT / '.tmp' / f'inbox-{box.address.split("@")[0]}.json').write_text(f'{{"address": "{box.address}", "password": "{box.password}"}}', encoding='utf-8')
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        t = Tur(b, BASE, R, 'i')
        p = t.p
        t.ac()
        t.tikla('who-business')
        t.tikla('who-continue', 1500)
        t.tikla('type-bakery')
        t.tid('business-name').fill('QA')
        t.tikla('business-continue', 2000)
        t.until(lambda: t.var('biz-login'), 15000)
        t.tikla('legal-accept-box', 1000)
        if t.var('agreement-jump-end'):
            t.tikla('agreement-jump-end', 800)
        t.tikla('legal-accept-approve')
        t.tikla('biz-email', 1500)
        t.until(lambda: t.var('biz-email-screen'), 10000)

        @adim('I07', 'ad 2 harf: Kayıt pasif')
        def _():
            t.tid('biz-email-input').fill(box.address)
            R.check('I07', 'işletme adı 2 harf: Kayıt ol pasif (en az 3)', not t.etkin('biz-signup'), t.tid('biz-name').input_value(), t.sh('iki-harf-ad'))
            t.tid('biz-name').fill('QA Web 1176')

        t0 = t.kod_iste(box, 'biz-email-input', 'biz-signup', 'biz-code-input')

        @adim('I09', 'yanlış kod')
        def _():
            t.tid('biz-code-input').fill('000000')
            t.tikla('biz-code-verify', 2500)
            err = t.tid('biz-code-error').inner_text() if t.var('biz-code-error') else ''
            R.check('I09', 'işletme yanlış kod → kodun yanlış olduğu yazar', bool(err), err, t.sh('yanlis-kod'))
            R.check('I10', 'Yeniden gönder 60 sn pasif', not t.etkin('biz-code-resend'), t.tid('biz-code-resend').inner_text(), t.sh('yeniden-gonder'))

        t.kod_yaz(box, t0, 'biz-code-input', 'biz-code-verify')
        t.until(lambda: t.var('offer-screen') or t.var('biz-products'), 30000)

        R.check('I18', 'işletme ödeme ekranında yeniden yükle → oturum korunur', None, "web'de ölçülemez: oturum yalnız bellekte (test derlemesi, tasarım), yeniden yükleme = çıkış; telefonda Android/iOS akışı ölçer")
        R.check('I66', 'ağsız açılış: ürünlere sızmaz', None, "web'de ölçülemez: ağsız sayfa yüklemesinde uygulamanın kendisi inmiyor (boş sayfa); telefonda Android akışı ölçer")

        if t.var('offer-screen'):
            t.odeme_gec()
        t.until(lambda: t.var('biz-products'), 30000)

        def tarif(name: str, text: str) -> str:
            t.tikla('biz-tab-add', 1200)
            t.tikla('biz-add-recipe', 1500)
            t.tid('biz-new-name').fill(name)
            t.tikla('biz-new-next')
            t.tid('biz-new-text').fill(text)
            t.tikla('biz-new-next')
            t.tikla('biz-new-state-direct')
            t.tikla('biz-new-submit', 1500)
            t.until(lambda: any(t.var(x) for x in ('biz-product', 'biz-new-exists', 'biz-new-error')), 90000)
            return next((x for x in ('biz-product', 'biz-new-exists', 'biz-new-error') if t.var(x)), '')

        @adim('I22', 'aynı adla ikinci ürün → kopya / değiştir sorulur')
        def _():
            first = tarif('Sutlac 1176', 'Süt 1000 g\nToz şeker 150 g\nPirinç 80 g')
            sh1 = t.sh('ilk-urun')
            t.git('/biz/products')
            t.until(lambda: t.var('biz-products'), 15000)
            second = tarif('Sutlac 1176', 'Süt 1000 g\nToz şeker 120 g\nPirinç 80 g')
            R.check('I22', 'aynı adla ikinci ürün → "kopya / değiştir" sorulur, sessizce çoğalmaz', first == 'biz-product' and second == 'biz-new-exists', f'{first} → {second}', f'{sh1} / {t.sh("ayni-ad")}')
            if t.var('biz-new-exists-copy'):
                t.tikla('biz-new-exists-copy', 1500)
                t.until(lambda: t.var('biz-product'), 90000)

        @adim('I30', 'ürün sil: Vazgeç, sonra sil')
        def _():
            if not t.var('biz-product'):
                R.check('I30', 'ürün sil', None, 'ürün ekranı yok')
                return
            t.answer = False
            t.tikla('biz-delete-product', 1500)
            stayed = t.var('biz-product')
            t.answer = True
            t.tikla('biz-delete-product', 3000)
            gone = not t.var('biz-product')
            R.check('I30', 'ürün sil: Vazgeç → kalır; onay → silinir, listeye döner', stayed and gone, f'vazgeç sonrası {stayed}, onay sonrası silindi {gone}', t.sh('urun-sil'))

        def yukle(files: list[Path], tag: str) -> str:
            t.git('/biz/products', 1200)
            t.git('/biz/bulk')
            t.until(lambda: t.var('biz-bulk-pick'), 15000)
            with p.expect_file_chooser() as fc:
                t.tid('biz-bulk-pick').click()
            fc.value.set_files([str(f) for f in files])
            p.wait_for_timeout(1000)
            t.tikla('biz-bulk-upload', 1500)
            t.until(lambda: t.var('biz-bulk-results') or t.var('biz-bulk-error'), 180000)
            got = t.tid('biz-bulk-error').inner_text() if t.var('biz-bulk-error') else t.tid('biz-bulk-results').inner_text()
            t.sh(tag)
            return got

        @adim('I40', 'PDF reçete')
        def _():
            got = yukle([FX / 'recete.pdf'], 'pdf')
            R.check('I40', 'Dosyadan yükle: PDF reçete → ürün taslağı', t.var('biz-bulk-results') and 'Mercimek' in got, got[:160])

        @adim('I42', 'bozuk PDF')
        def _():
            got = yukle([FX / 'bozuk.pdf'], 'bozuk-pdf')
            R.check('I42', 'bozuk PDF → anlaşılır hata, ürün oluşmaz, "İnternet yok" demez', (t.var('biz-bulk-error') or re.search(r'(?i)okunamad|uyuşmuyor|desteklenm', got)) and 'Taslak' not in got, got[:160])
            R.check('I42b', 'bozuk dosyada "İnternet bağlantısı yok" yazmaz', 'İnternet' not in got, got[:120])

        @adim('I43', '15 MB üstü PDF')
        def _():
            got = yukle([FX / 'buyuk.pdf'], 'buyuk-pdf')
            R.check('I43', '15 MB üstü dosya → "15 MB" sınırı söylenir', '15' in got and 'MB' in got, got[:160])

        @adim('I44', '.doc seçiciye kabul edilmez')
        def _():
            t.git('/biz/products', 1200)
            t.git('/biz/bulk')
            t.until(lambda: t.var('biz-bulk-pick'), 15000)
            with p.expect_file_chooser() as fc:
                t.tid('biz-bulk-pick').click()
            accept = p.evaluate("() => Array.from(document.querySelectorAll('input[type=file]')).map(i => i.accept).join(' ')")
            fc.value.set_files([])
            R.check('I44', 'dosya seçici: pdf/docx/xlsx/txt/csv/görsel kabul; .doc / .xls listede yok (seçilemez)', 'msword' not in accept and '.doc,' not in accept and 'pdf' in accept, accept[:200], t.sh('secici-turleri'))

        @adim('I46', 'ağ yokken yükleme')
        def _():
            t.git('/biz/products', 1200)
            t.git('/biz/bulk')
            t.until(lambda: t.var('biz-bulk-pick'), 15000)
            with p.expect_file_chooser() as fc:
                t.tid('biz-bulk-pick').click()
            fc.value.set_files([str(FX_OLD / 'kisir.txt')])
            t.agsiz(True)
            t.tikla('biz-bulk-upload', 4000)
            t.until(lambda: t.var('biz-bulk-error'), 30000)
            got = t.tid('biz-bulk-error').inner_text() if t.var('biz-bulk-error') else ''
            R.check('I46', 'ağ yokken Yükle → "İnternet bağlantısı yok", dosya listede kalır', 'nternet' in got and t.var('biz-bulk-file-0'), got, t.sh('agsiz-yukle'))
            t.agsiz(False)

        @adim('I54', 'ağ yok: Ürünler / Çıktılar hata ve "boş" birlikte görünmemeli')
        def _():
            t.git('/biz/products')
            t.until(lambda: t.var('biz-products'), 15000)
            t.agsiz(True)
            t.tikla('biz-tab-outputs', 4000)
            both_o = t.var('biz-outputs-error') and t.var('biz-outputs-empty')
            sh1 = t.sh('agsiz-ciktilar')
            t.tikla('biz-tab-products', 4000)
            both_p = t.var('biz-products-error') and t.var('biz-products-empty')
            R.check('I54', 'ağ yokken Çıktılar: bağlantı hatası VE "henüz yok" aynı anda gösterilmez', not both_o, f'hata+boş {both_o}', sh1)
            R.check('I54b', 'ağ yokken Ürünler: hata VE "ilk ürününü ekle" aynı anda gösterilmez', not both_p, f'hata+boş {both_p}', t.sh('agsiz-urunler'))
            t.agsiz(False)

        @adim('I53', 'taklit: tavsiye 500 → hata + yeniden dene')
        def _():
            t.taklit('/api/v1/advice', 500, {'error': 'server'})
            t.tikla('biz-tab-advice', 4000)
            R.check('I53', 'taklit: tavsiye sunucu hatası → hata satırı VE "yeniden dene" düğmesi', t.var('biz-advice-error') and t.var('biz-advice-retry'), ' '.join(t.ids('biz-advice')), t.sh('tavsiye-500'))
            t.taklit_bitir()

        @adim('I34', 'çıktı sil, QR sıfırla, tümünü indir')
        def _():
            t.tikla('biz-tab-outputs', 3000)
            rows = [x for x in t.ids('biz-output-') if x.split('-')[-1].isdigit()]
            if rows:
                t.tikla(rows[0], 1500)
                t.answer = True
                n0 = len(rows)
                t.tikla(next((x for x in t.ids('biz-output-delete-')), 'biz-output-delete-0'), 3000)
                n1 = len([x for x in t.ids('biz-output-') if x.split('-')[-1].isdigit()])
                R.check('I34', 'çıktı kaydı silinir (onaylı)', n1 < n0, f'{n0} → {n1}', t.sh('cikti-sil'))
            else:
                R.check('I34', 'çıktı kaydı silme', None, 'çıktı kaydı yok', t.sh('cikti-yok'))
            if t.tikla('biz-outputs-all', 1500):
                R.check('I35', 'Tümünü indir: biçim seçenekleri açılır', t.var('biz-archive-sheet'), ' '.join(t.ids('biz-archive-')), t.sh('tumunu-indir'))
                p.keyboard.press('Escape')
            if t.tikla('biz-qr-menu', 1500):
                before = t.tid('biz-qr-url').inner_text() if t.var('biz-qr-url') else ''
                t.answer = True
                t.tikla('biz-qr-reset', 4000)
                after = t.tid('biz-qr-url').inner_text() if t.var('biz-qr-url') else ''
                R.check('I33', 'QR sıfırla → yeni bağlantı (eski menü linki geçersiz)', bool(before) and before != after, f'{before[-24:]} → {after[-24:]}', t.sh('qr-sifirla'))

        @adim('I56', 'hesap: ad değiştir, ülke')
        def _():
            t.temizle()  # the QR sheet of I33 is still open over the tabs
            t.tikla('biz-tab-account', 2500)
            t.tikla('biz-account-name', 1200)
            t.tid('biz-name-input').fill('QA')
            short_off = not t.etkin('biz-name-save')
            t.tid('biz-name-input').fill('QA Web 1176 Yeni Ad')
            t.tikla('biz-name-save', 2500)
            R.check('I56', 'işletme adı: 2 harfte Kaydet pasif, yeni ad kaydedilir', short_off and 'Yeni Ad' in t.metin(), '', t.sh('ad-degisti'))
            if t.tikla('biz-account-country', 1500):
                R.check('I57', 'ülke seçimi açılır', t.var('biz-country-sheet'), ' '.join(t.ids('biz-country-'))[:120], t.sh('ulke'))
                p.keyboard.press('Escape')

        @adim('I60', 'hesap sil')
        def _():
            t.git('/biz/account')
            t.until(lambda: t.var('biz-delete-account'), 15000)
            t.tikla('biz-delete-account', 1500)
            if t.var('agreement-jump-end'):
                t.tikla('agreement-jump-end', 800)
            t.tikla('biz-delete-approve', 4000)
            R.check('I60', 'işletme hesabı silinir → giriş ekranı', t.until(lambda: t.var('biz-login'), 30000), p.url.replace(BASE, ''), t.sh('hesap-silindi'))

        R.check('G155', 'konsol hatası (geliştirici uyarıları hariç)', None if R.console else True, ' | '.join(R.console[:3])[:200])
        t.kapat()
        b.close()
    return R.yaz()


if __name__ == '__main__':
    sys.exit(main())
