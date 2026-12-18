# 1176 — yan yollar (sahip 1176: "her adım, her yol, iOS + Android, onlarca ihtimal")

> **Sahip 1181: ürünün web hali yok — web akışları TEST KANITI SAYILMAZ.** `web/` betikleri yalnız bilgi verir; matriste
> Web sütunu sayılmaz. Web'e özgü akışların telefon karşılığı: iki tarayıcı → `ikinci-cihaz.js` ("ikinci telefon": aynı
> hesap canlı sunucuya başka cihaz olarak girer) ile `android|ios/oturum-iki-cihaz.yaml` ve `isletme-iki-cihaz.yaml`;
> istek kesme → Android uçak modu (iOS otomasyon dışı); saat ilerletme ve sunucu cevabı taklidi → telefonda otomasyon dışı.
> Taşıma dosyası (C74) telefonun kendisinde oluşturulur ve yüklenir (Android paylaşım → İndirilenler, iOS "Dosyalar'a
> Kaydet"); web'e bağlı değil.

Yol matrisi: [`docs/qa/1176/YOL-MATRISI.md`](../../../../docs/qa/1176/YOL-MATRISI.md) (üreteç `docs/qa/1176/matris.py`).
Buradaki akışlar matrisin **YOK** satırlarını kapatmak için yazıldı; satır kodu (K09, O57, I42 …) akışta kare adında ya
da yorumda geçer. **Hiçbiri koşulmadı** (sıra lideri bekliyor). Beklenenden sapan her adım `X-` önekli ek kare bırakır,
akış durmaz; koşucular sonunda `X-` karelerini listeler. Ana yollar ayrı kalır (`e2e/1155`, `e2e/1155-isletme`,
`e2e/maestro/1162`); burada yalnız onların yürümediği ihtimaller var.

| Platform | Dosya | Ne | Tahmini süre |
|---|---|---|---|
| Android (Expo Go, Maestro) | `android/bireysel-kenar.yaml` | kayıt (boş / geçersiz e-posta, yanlış kod, yeniden gönder, geri tuşu, e-postayı değiştir), yedek (geri, Hayır), sorular (geri, yarıda öldür-aç), koşulsuz başlat, ödeme (planlar, kutusuz Başlat, öldür-aç, arkaya at, geri → hediye bir kez, hediye sonrası geri, Koşullar, Ayarlar → Hesap), kamera izni iki kez red, ağsız barkod, elle ürün sınırları, sil + geri al, su / kilo sınırı, öldür-aç veri, oruç bildirim izni reddi, karanlık mod, dil, yedeksiz çıkış, giriş, silmede Vazgeç, sil | 30–40 dk |
| Android | `android/isletme-kenar.yaml` | tür seçilmeden Devam, 2 harfli ad, geçersiz e-posta, yanlış kod, yeniden gönder, ödemede öldür-aç, ağsız Ürünler / Çıktılar, anlamsız tarif, PDF / bozuk PDF / 15 MB üstü / .doc / xlsx, foto rızası + kamera izni reddi, çıkış | 25–35 dk |
| iOS KRİTİK PAKET (simülatör) | `ios/run-1176.sh` → `ios/odeme-kenar.yaml` (mağaza derlemesi), `ios/kayit-kenar.yaml`, `ios/isletme-kenar.yaml` (tester) | kayıt + oturum + izin reddi, gerçek ödeme ekranının yan yolları, işletme kaydı + PDF / bozuk PDF + kamera reddi | **≈ 50 dk tek cihaz (16pro-tr)**: kurulum ~6 + ödeme ~12 + kayıt ~18 + işletme ~14 |
| Web (Playwright 390×844) | `web/web_kenar_bireysel.py` | e-posta / kod hataları (ağsız, 429, 503 taklit, çok deneme, 60 sn sonra yeni kod), yarıda yenile, ödeme yan yolları, aile / davet kodu, taklit günlük sınır + kesinti, ağsız tarama → kuyruk → ağ gelince (1 ücretli tarama), elle ürün sınırları, sil + geri al, su / kilo sınırı, gelecek gün, tarif bulucu, karanlık mod, taşıma parolası, destek, topluluk kodu, tüm verileri sil, giriş, hesap sil | 15–20 dk |
| Web | `web/web_kenar_isletme.py` | 2 harfli ad, yanlış kod, ödemede yenile, ağsız açılış, aynı adla ürün, ürün sil (Vazgeç / onay), PDF / bozuk / 15 MB / .doc / ağsız yükleme, ağsız Ürünler / Çıktılar, taklit tavsiye hatası, çıktı sil, zip, QR sıfırla, ad / ülke, hesap sil | 15–20 dk |
| Web | `web/web_iki_cihaz.py` | tek cihaz oturumu: iki tarayıcı = iki telefon (bireysel kilit + veri korunur; kilitli telefonda başka hesap → yabancı veri sorusu K22; tüm cihazlardan çık C68; işletme yeni cihaz kodu, yanlış kod, eski cihaz çıkar) | 15–20 dk |

**İkinci dalga** (lider: "hâlâ YOK kalanlar, önce riskliler"):

| Platform | Dosya | Ne | Tahmini süre |
|---|---|---|---|
| Android | `android/bireysel-ek.yaml` (+ `sorular-ozel.yaml`) | film sonuna kadar, seçimsiz Devam, yasal bağlantılar, ağsız kod, 6 yanlış kod, kod ekranında öldür-aç, uç cevaplı sorular (31 harf ad, doğum / boy / kilo uçları, düşük hedef, hamile, davet kodu), fiyat metni, deneme anahtarı, aile kodu, rıza VER + foto (1 ücretli tarama), Düzelt, kaydetmeden X, ağsız foto → kuyruk → ağ gelince, tarama sürerken öldür, barkod bulunan / bulunmayan, sesli (yazarak), gün seçici, öğün kopyala, tarif bulucu / domuz / filtre, oruç sil, düşük hedef, kg/lb, İlerleme, derin bağlantılar, Sağlık, topluluk (alınmış ad, grup, mesaj, ayrıl, kod, istek), Arapça, bildirim izni reddi, ayarlar sayfaları, davet kodu, kullanım türü, tanıtım, ağsız açılış, Tüm verileri sil, taşıma dosyası (telefonda oluştur → İndirilenler → yükle), hesap sil | 60–75 dk |
| Android | `android/isletme-ek.yaml` (+ `isletme-kayit.yaml`) | ağsız açılış, porsiyon 0, doymuş yağ, kopyala, düzenle (gram, kayıp 150), aynı ad, gramsız liste, ürün sil Vazgeç / onay, okunamayan satır, ağsız yükleme, metin modu + rapor, sonuçsuz arama, çıktı sil / zip, ad / ülke, hesap sil, kayıt ↔ giriş, İşletme > Giriş yap | 35–45 dk |
| Android | `android/isletme-deneme.yaml` | Y-I19 kullanım bazlı deneme (3 tarif → 4.'de kilit). Lider kararı 1176: koruma değişmez; kutu başka sağlayıcı / alan adından (`geciciposta.py`: mail.tm, mail.gw, Guerrilla Mail; kod okuyan `getcode.js` sağlayıcıyı `MAIL_PROVIDER` ile seçer). Koşucu denenmemiş ilk alan adını seçer, ilk karede hakkı açık mı bakar; kapalıysa `X-I19-DENEME-YOK-<alan>` bırakıp durur ve alanı `.tmp/deneme-alanlari.json`'a "kapali" yazar | 15 dk |
| iOS EK PAKET | `ios/run-1176.sh` + `PAKET=ek` → `ios/bireysel-ek.yaml`, `ios/isletme-ek.yaml` | iOS'ta YOK kalan bireysel ve işletme satırları (yukarıdakilerin iOS karşılığı + mikrofon reddi, ödeme ekranı fiyat / geri yükle / tek kutu / Ayarlar, xlsx / 15 MB / .doc, EN içindekiler) | ≈ 65 dk (kritik paketten sonra ayrı koşu) |
| Web | `web/web_ek_bireysel.py` | film, seçimsiz Devam, kodda yenile, E-postayı değiştir, yedek Hayır, uç sorular, deneme anahtarı, Koşullar, abone ödeme ekranı, rıza reddi, barkod, taklit "tanınmadı", öğün kopyala, porsiyon, oruç, kilo / hedef / lb, yenile → veri, İlerleme, ayarlar sayfaları, dışa aktar, **taşıma dosyası** (oluştur → sil → yanlış / doğru parola), API'siz açılış, **gün dönümü** (tarayıcı saati), topluluk, kullanım türü, tanıtım, yedeksiz çıkış, silmede Vazgeç, hesap sil | 25–35 dk |
| Web | `web/web_ek_isletme.py` | kayıt ↔ giriş, çeviri düzenleme, iki paket (işletme → bireysel → işletme), iki hesap silinir | 15–20 dk |

**Tek cihaz oturumu telefonda** (sahip 1181 sonrası):

| Platform | Dosya | Ne | Tahmini süre |
|---|---|---|---|
| Android | `android/oturum-iki-cihaz.yaml` (+ `giris.yaml`) | ikinci cihaz girer → telefon kilitli (C71) → telefon yeniden girer, kilo duruyor, ikinci cihaz kapandı (C72) → Tüm cihazlardan çık (C68) → kilitli telefonda başka hesap: soru, Vazgeç, Sil ve devam et (K22) | 20–25 dk |
| Android | `android/isletme-iki-cihaz.yaml` | **SAHİP 1192:** ikinci cihaz girer, ek cihaz kodu istenmez (I61b) → telefonda "başka cihazdan giriş yapıldı" (I61) → telefon yeniden girer, cihaz kodu ekranı gelmez (I62) → ikinci cihaz kapandı → sil. Ek cihaz kodu ekranı ve uçları 6e9a4e563 ile kalktı | 15 dk |
| iOS | `ios/oturum-iki-cihaz.yaml`, `ios/isletme-iki-cihaz.yaml` (Android'den üretildi) | aynısı; `run-1176.sh` `PAKET=iki-cihaz`; bireysel ikinci cihaz uygulama anahtarını ister: `ORWEE_APP_KEY` (yazdırılmaz) | ≈ 35 dk |

Android koşucusu uygulama anahtarını worktree'nin `.env`'inden okur (`EXPO_PUBLIC_APP_KEY`), yazdırmaz; ikinci hesap için
ikinci bir mail.tm kutusu açar. Hesaplar sunucuda kalır: koşucu adresleri yazar, lider temizler.

## Komutlar (koşmadan önce: lider sırası, tek emülatör, 8081 / wt-owner-test'e dokunma)

    # Android: kendi Metro'n (README 1155), JDK 17, Maestro ≥ 1.38 (setAirplaneMode; makinede 2.14.0)
    JAVA_HOME=…/jdk17 python apps/mobile/e2e/1176/android/run_1176_android.py emulator-5558 8095 bireysel-kenar.yaml
    JAVA_HOME=…/jdk17 python apps/mobile/e2e/1176/android/run_1176_android.py emulator-5558 8095 isletme-kenar.yaml

    JAVA_HOME=…/jdk17 python apps/mobile/e2e/1176/android/run_1176_android.py emulator-5558 8095 bireysel-ek.yaml
    JAVA_HOME=…/jdk17 python apps/mobile/e2e/1176/android/run_1176_android.py emulator-5558 8095 oturum-iki-cihaz.yaml
    JAVA_HOME=…/jdk17 python apps/mobile/e2e/1176/android/run_1176_android.py emulator-5558 8095 isletme-iki-cihaz.yaml
    JAVA_HOME=…/jdk17 python apps/mobile/e2e/1176/android/run_1176_android.py emulator-5558 8095 isletme-ek.yaml
    JAVA_HOME=…/jdk17 python apps/mobile/e2e/1176/android/run_1176_android.py emulator-5558 8095 isletme-deneme.yaml   # alan adı kendiliğinden; ya da QA_MAIL_PROVIDER=guerrilla QA_MAIL_DOMAIN=grr.la

    # iOS: ios-sim-e2e.yml'nin "Run" adımına tek satır gerekir (iş akışı paylaşımlı, lidere bırakıldı):
    #   1176) bash apps/mobile/e2e/1176/ios/run-1176.sh "$RELEASE_APP" "$TESTER_APP" "$RUNNER_TEMP/out" "$RUNS" ;;
    # sonra: gh workflow run ios-sim-e2e.yml --ref design/calai-pass -f suite=1176 -f runs=16pro-tr -f release_url=… -f tester_url=…

    # Web: Metro 8095, sahibin .env'i (README 1155)
    PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_kenar_bireysel.py http://localhost:8095 docs/qa/1176/web-bireysel
    PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_kenar_isletme.py http://localhost:8095 docs/qa/1176/web-isletme
    PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_iki_cihaz.py http://localhost:8095 docs/qa/1176/web-iki-cihaz
    PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_ek_bireysel.py http://localhost:8095 docs/qa/1176/web-ek-bireysel
    PYTHONIOENCODING=utf-8 python apps/mobile/e2e/1176/web/web_ek_isletme.py http://localhost:8095 docs/qa/1176/web-ek-isletme
    # iOS ek paket: aynı iş akışı, ortam değişkeni PAKET=ek (iş akışının Run adımına env olarak eklenmeli)

## Bilinmesi gerekenler

- **Taklit** (yalnız web, `Tur.taklit`): günün 20. ücretli taraması, sunucu kesintisi, 429 / 503 gerçek turda istenince
  oluşturulamıyor; o kontroller tek uç noktaya sabit cevap verir ve adında "taklit" yazar. Ekranın o cevaba ne dediğini
  ölçer, sunucunun kendisini değil.
- **İşletme denemesi** (3 tarif / 3 foto / 1 dosya): sunucu aynı alan adında 30 günde 3 kişiye + cihaz başına bir
  deneme verir (`trials.py`); mail.tm'in tek alanı (euploading.com) dolu. Lider kararı 1176: koruma değişmez, test kutusu
  başka ücretsiz geçici sağlayıcıdan açılır (`geciciposta.py`; 17 Ara'da erişilen: mail.tm euploading.com, Guerrilla Mail'in
  8 alanı; mail.gw yanıt vermedi). Kişisel adres asla. Her alan adı 30 günde en çok 3 deneme verir: koşucu sonucu
  `.tmp/deneme-alanlari.json`'a yazar.
- **Ağ kesme:** Android'de Maestro `setAirplaneMode` (Metro `adb reverse` ile gelir, kesilmez); iOS simülatörde Maestro
  ağı kesemez (matriste "otomasyon dışı"); web'de `context.set_offline`.
- **Mağaza satın alma** (iptal, bekleyen, başka hesap, geri yükleme, ikinci deneme) Expo Go'da ve simülatörde yok: yalnız
  gerçek cihaz + sandbox / dahili test hesabıyla (matriste "otomasyon dışı").
- Dosyalar: `fixtures_1176.py` gerçek PDF, bozuk PDF, 15 MB üstü PDF ve `.doc` üretir (git'e ikili dosya girmez);
  1155-isletme/fixtures yeniden kullanılır.
