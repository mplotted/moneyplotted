# Money, Plotted: otonom YouTube kanalı

Kişisel finans ve günlük ekonomiyi gerçek veri ve animasyonlu grafiklerle anlatan, yüzsüz, İngilizce bir YouTube kanalı. Bu sistem kanalın operasyonunu uçtan uca yürütür: fikir üretir, senaryo yazar, doğruluk kontrolü yapar, seslendirir, grafikleri çizer, videoyu kurgular, altyazı ve kapakları hazırlar, kaliteyi denetler, YouTube'a yükler. Ardından analizleri okuyarak bir sonraki kararı kendisi verir. Hepsi telefondan yönetilebilir.

**Kanal:** Money, Plotted (@MoneyPlottedTV). Slogan: *Every claim, a chart. Every chart, a source.*

## Belgeler

| Dosya | İçerik |
|---|---|
| [docs/01-pazar-arastirmasi-ve-nis.md](docs/01-pazar-arastirmasi-ve-nis.md) | 30 niş puanlaması, ilk 10, ilk 3 analizi, dil ve pazar karşılaştırması, nihai seçim |
| [docs/02-rakip-analizi-ve-hedef-kitle.md](docs/02-rakip-analizi-ve-hedef-kitle.md) | 20 rakip, başarı kalıpları, boşluklar, hedef kitle |
| [docs/03-marka-kimligi.md](docs/03-marka-kimligi.md) | İsim, logo, renkler, yazı tipleri, kapak stili, ses tonu, oynatma listeleri |
| [docs/04-icerik-stratejisi-ve-takvim.md](docs/04-icerik-stratejisi-ve-takvim.md) | İçerik sütunları, 100 fikir, yayın takvimi, 180 günlük plan, haftalık iş akışı |
| [docs/05-ypp-ve-gelir.md](docs/05-ypp-ve-gelir.md) | YPP yol haritası, gelir çeşitlendirme, senaryolar, ölçeklendirme |
| [docs/06-teknik-mimari-ve-maliyet.md](docs/06-teknik-mimari-ve-maliyet.md) | Mimari (25 modül), üç maliyet modeli, güvenlik, kalıcı hafıza |
| `brand/` | Logo, profil, banner, filigran, marka sayfası (gerçek PNG dosyaları) |
| `output/ep001/` | İlk bölümün hazır videosu, altyazısı ve kapakları (yerelde üretildi; paket boyutu için ayrıca gönderildi) |

## Sistem ne yapıyor? (her 30 dakikada bir döngü)

1. **Telegram komutları:** telefondan gelen komutları uygular.
2. **YouTube senkronu:** kanal istatistiklerini çeker, yayına girmiş videoları işaretler.
3. **Fikir havuzu:** havuz 40'ın altına düşerse Claude ile yeni fikir üretir. Fikirler veri kaynağı, puan ve gerekçeyle gelir; aynı konunun tekrarı engellenir.
4. **Planlama:** önümüzdeki 7 günün boş yayın slotlarını doldurur (uzun video Pzt/Çar/Cum 15:00, Short her gün 12:00, ABD Doğu saati). Short'lar, doğruluğu kontrol edilmiş uzun videodan türetilir.
5. **Üretim:** önümüzdeki 3 günün videolarını üretir: senaryo (web araştırmalı), bağımsız doğruluk kontrolü, Kokoro TTS seslendirme, grafik animasyonları, telifsiz özgün müzik, altyazı, bölümler, 3 kapak ve otomatik kalite kontrol (QC).
6. **Yayın:** QC'yi geçen videoları resmî YouTube API ile yükler. Kapak, altyazı, oynatma listesi, ilk yorum ve "yapay içerik" beyanını da ekler.
7. **Analiz ve öğrenme:** 12 saatte bir YouTube Analytics verisini çeker. Kazananları ve kaybedenleri sınıflar, sütun ağırlıklarını günceller, düşük CTR'de başlık/kapak deneyi yapar, izleyici kaybı noktalarından ders çıkarır.
8. **Topluluk:** yorumları okur, sınıflar ve yanıt taslağı hazırlar. Yanıtlar sizin onayınızla gönderilir.
9. **Araştırma:** her hafta rakipleri ve sıra dışı başarılı videolarını izler. Her gün resmî veri yayınlarını (FRED) ve trendleri tarar.
10. **Rapor:** her sabah günlük, her pazartesi haftalık rapor gönderir. Hatalar ve sizden beklenen işlemler anında telefona gelir.

## Sizin yapmanız gerekenler (bir kerelik, ~60-90 dakika)

> Sistem bu adımları sizin yerinize yapamaz, çünkü hesap sahipliği, kimlik doğrulama ve ödeme gerektirirler. Her adımın sonunda ne elde etmeniz gerektiği yazıyor.

### 1. Google hesabı ve kanal (10 dk)
1. Kanal için ayrı bir Google hesabı açın veya mevcut hesabınızda bir **Marka Hesabı** oluşturun. Marka hesabı, kanalı ileride başkasına devretmeyi kolaylaştırır.
2. youtube.com'da **Kanal oluştur** adımını izleyin. Ad: `Money, Plotted`, tanıtıcı: `@MoneyPlotted`. Alınmışsa `@MoneyPlottedHQ` veya `@MoneyPlottedTV` deneyin ve sistemi tanıtıcıyla güncelleyin.
3. **Telefonla doğrulama:** youtube.com/verify. 15 dakikadan uzun video ve özel küçük resim yüklemek için gerekir.
4. YouTube Studio > Özelleştirme:
   - **Profil resmi:** `brand/profile_800.png`
   - **Banner:** `brand/banner_2560x1440.png`
   - **Filigran:** `brand/watermark_150.png`
   - **Açıklama ve bağlantılar:** `docs/03-marka-kimligi.md` içindeki "About" metni
5. **İki adımlı doğrulamayı** açın. YPP başvurusu ve hesap güvenliği için şart.

### 2. Google Cloud projesi (15 dk)
1. console.cloud.google.com'da yeni bir proje açın (ör. `moneyplotted`).
2. **APIs & Services > Library** altında şunları etkinleştirin: **YouTube Data API v3** ve **YouTube Analytics API**.
3. **OAuth consent screen:**
   - User type: **External**. Uygulama adını ve e-postanızı girin.
   - Scope eklemeniz gerekmez; sistem çalışırken yalnızca şu üçünü ister: `youtube.upload`, `youtube.force-ssl` (altyazı, oynatma listesi, yorum) ve `yt-analytics.readonly`.
   - **Publishing status'u "In production" yapın.** "Testing" modunda yenileme anahtarı 7 günde geçersiz olur ve sistem durur. Hassas kapsamlar nedeniyle "doğrulanmamış uygulama" uyarısı görebilirsiniz; uygulamanın sahibi siz olduğunuz için "Advanced > Go to … (unsafe)" ile devam edebilirsiniz.
4. **Credentials > Create credentials > OAuth client ID > Web application.**
   - Authorized redirect URI: `https://PANEL-ADRESINIZ/auth/callback`
   - OAuth Playground yolunu kullanacaksanız ayrıca: `https://developers.google.com/oauthplayground`
   - Çıkan **Client ID** ve **Client secret** değerlerini saklayın.
5. (İsteğe bağlı, önerilir) **Create credentials > API key.**
   - Anahtarı yalnızca *YouTube Data API v3* ile sınırlayın; bu `YT_API_KEY` olur ve rakip takibinde kullanılır.
6. **API denetimi (audit):**
   - Doğrulanmamış projelerden yüklenen videolar YouTube tarafından **özel (private) olarak kilitlenir**.
   - "YouTube API Services: Audit and Quota Extension Form" ile başvurun. Formda kanalınızı, sistemin ne yaptığını (kendi kanalına otomatik yükleme) ve bu belgeleri anlatın.
   - Onay gelene kadar sistem videoları özel yükler ve size "Studio'da şu saate zamanla" bildirimi gönderir. Bu, telefonda YouTube Studio uygulamasında 30 saniyelik bir iştir.
   - Onay gelince panelde **Ayarlar > "Google API denetimi onaylandı"** kutusunu işaretleyin. Bundan sonra zamanlama tamamen otomatik olur.

### 3. Anthropic API anahtarı (5 dk) ve bütçe
1. console.anthropic.com'da hesap açın ve ödeme yöntemi ekleyin. Bu sizin ödeme kararınızdır; sistem hiçbir satın alma yapmaz.
2. **API Keys** bölümünden bir anahtar oluşturun; bu `ANTHROPIC_API_KEY` olur.
3. Konsolda aylık harcama limiti koyun (önerilen: 40-60 USD). Sistem ayrıca kendi bütçe sınırını uygular: günlük 3 USD, aylık 40 USD. Bu sınırlar panelden değiştirilebilir ve dolunca ücretli çağrılar durur.

### 4. Telegram bildirimleri (3 dk, ücretsiz)
1. Telegram'da **@BotFather** ile konuşun, `/newbot` komutunu verin ve size verilen token'ı `TELEGRAM_BOT_TOKEN` olarak kaydedin.
2. Botunuza herhangi bir mesaj gönderin. Sonra sunucuda `python -m ytauto.cli telegram-chat-id` çalıştırın; çıkan numara `TELEGRAM_CHAT_ID` olur.

### 5. FRED anahtarı (2 dk, ücretsiz, önerilir)
fred.stlouisfed.org'da hesap açın ve API key alın; bu `FRED_API_KEY` olur. Videolardaki resmî ekonomik veriler (enflasyon, faiz, ev fiyatı) buradan gelir.

### 6. Sunucu: iki seçenek

**A) VPS + panel (önerilen, telefondan tam kontrol)**

Sunucu seçenekleri:
- **Oracle Cloud Always Free:** ARM, 4 çekirdek, 24 GB RAM, 0 USD. Kart doğrulaması ister; kapasite bölgeye göre bazen bulunmaz.
- **Hetzner CAX11:** yaklaşık 4 €/ay.

Sunucuya bilgisayardan bağlanmak zorunda değilsiniz. Android'de **Termux** ile `ssh` kullanabilirsiniz.

```bash
git clone <bu-proje> moneyplotted && cd moneyplotted
bash deploy/setup_vps.sh mp-ornek.duckdns.org   # ilk çalıştırmada .env oluşturur
nano .env                                        # anahtarları girin (aşağıdaki liste)
bash deploy/setup_vps.sh mp-ornek.duckdns.org   # kurulumu tamamlar, HTTPS dahil
```

- Alan adınız yoksa **duckdns.org** üzerinden ücretsiz bir alt alan adı alın ve sunucunun IP adresine yönlendirin.
- Oracle kullanıyorsanız VCN güvenlik listesinde 80 ve 443 numaralı portları açın.
- Panel adresi `https://mp-ornek.duckdns.org` olur. Telefonda açıp tarayıcı menüsünden **"Ana ekrana ekle"** deyin; panel uygulama gibi çalışır.
- Panelde **Ayarlar > Google ile bağla** düğmesine basın ve kanal hesabınızla onay verin. Yenileme anahtarı sunucuya kaydedilir; koda veya depoya yazılmaz.

**B) Sunucusuz: GitHub Actions (0 USD, panel yok, Telegram ile kontrol)**
1. Projeyi **özel (private)** bir GitHub deposuna yükleyin.
2. `config/.env.example` içindeki anahtarları **Settings > Secrets and variables > Actions** altına ekleyin.
3. `YT_REFRESH_TOKEN` değerini **OAuth Playground** ile alın; Android'de de çalışır:
   1. developers.google.com/oauthplayground adresine gidin. Dişli simgesine basın, "Use your own OAuth credentials" seçeneğini işaretleyin ve Client ID/Secret'ı girin.
   2. Sol tarafa şu kapsamları yazın: `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly`
   3. "Authorize APIs" ile kanal hesabınızı seçin, ardından "Exchange authorization code for tokens" deyin. Çıkan **Refresh token** değerini kopyalayın.
4. Döngü her 2 saatte bir çalışır. Özel depoda ayda yaklaşık 900-1.200 dakika kullanır; ücretsiz kota 2.000 dakikadır.

### 7. İlk bölüm (kendiliğinden sıraya girer)
`init` komutu (kurulum betiği ve GitHub Actions bunu zaten çalıştırır) şunları yapar:
- veritabanını kurar ve 100 fikri havuza ekler,
- hazır ve kontrol edilmiş ilk bölümü (*The Saver Who Quit at 35 Still Wins*) ilk boş Pzt/Çar/Cum slotuna koyar,
- ondan kesilmiş 3 Short'u sonraki günlere yerleştirir.

Bu bir kez yapılır ve Claude maliyeti yoktur. Render ve QC, yayın tarihine 3 gün kala normal döngüde yapılır.

Belirli bir tarih isterseniz `init` komutundan **önce** şunu çalıştırın. Ofsetsiz saat ABD Doğu saatidir; `15:00` = 20:00 UTC.
```bash
python -m ytauto.cli starter --slot 2026-12-14T15:00
python -m ytauto.cli init
```
Docker'da komutların başına `docker compose exec app` ekleyin. Kendi yazdığınız bir senaryoyu sıraya koymak için: `import-script DOSYA [--slot ...] [--parent last]`.

## Telefondan yönetim

- **Panel (VPS):** genel bakış, otomasyonu başlat/durdur, üretim kuyruğu, video önizleme, başlık/açıklama/kapak düzenleme, iptal (silmez), takvim, fikirler (ekle, reddet, öne al, yapay zekâyla üret), analiz, rakipler ve trendler, yorum yanıtı onayı, gelir ve maliyet, YPP ilerlemesi, API kotası, hata kayıtları, ayarlar (yayın günleri ve saatleri, bütçe, ses, sütun ağırlıkları).
- **Telegram:** `/status` `/queue` `/ypp` `/costs` `/ideas` `/drafts` `/approve <n>` `/pause` `/resume` `/produce`

## Güvenlik kuralları (kodda uygulanmış)

- Anahtarlar yalnızca `.env` dosyasında, GitHub Secrets'ta veya sunucudaki `data/secrets.env` dosyasında (izin 600) durur. Kodda ve depoda anahtar yoktur.
- YouTube erişimi resmî OAuth ile ve yalnızca üç kapsamla yapılır.
- Sistem hiçbir videoyu **silmez**. "İptal", videoyu özel yapar; panelde ayrıca onay kutusu ister.
- Bütçe sınırı aşılınca ücretli çağrılar durur. Sistem kendiliğinden abonelik veya satın alma başlatmaz.
- Sahte izlenme, abone, yorum ya da etkileşim yoktur. Yorum yanıtları varsayılan olarak onayınızla gider.
- Her videoda kaynaklar, "yatırım tavsiyesi değildir" uyarısı ve yapay ses beyanı bulunur. YouTube'un "değiştirilmiş veya yapay içerik" bayrağı da işaretlenir.
- Başlıklar, videonun gerçekten gösterdiği şeyi vaat eder. Kapaktaki her rakam QC'de senaryoyla karşılaştırılır.

## Komutlar

```
python -m ytauto.cli status | cycle | plan | produce [ID] | publish ID | cancel ID
python -m ytauto.cli ideas list|generate N|import    competitors    trends --web    analytics
python -m ytauto.cli report daily|weekly --send      dashboard --scheduler      set automation.enabled false
python -m unittest discover -s tests                 # mantık testleri
python scripts/test_render.py data/scripts/ep001_compound_interest.json /tmp/out 0 1   # 2 sahnelik deneme render'ı
```
