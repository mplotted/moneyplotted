# 05: YPP yol haritası, gelir çeşitlendirme ve ölçeklendirme

> **Önemli:** Aşağıdaki gelir ve büyüme rakamları **senaryo tahminidir**. Kanalın gerçek performansı bilinmeden hiçbir gelir garanti edilemez. RPM aralıkları kamuya açık sektör raporlarından ve üretici beyanlarından derlenmiştir; kanal kanal büyük fark gösterir. Sistem gerçek veriyi `Gelir & Maliyet` ekranında gösterir; bu belgedeki tahminler değil, o veri esas alınır.

## 1. YPP eşikleri (Aralık 2026 itibarıyla; Studio > Earn'den doğrulayın)

| Seviye | Abone | Ek koşul | Açılanlar |
|---|---|---|---|
| **Genişletilmiş YPP** (fan finansmanı) | 500 | Son 90 günde 3 herkese açık video **ve** 12 ayda 3.000 izlenme saati **veya** 90 günde 3M Shorts izlenmesi | Kanal üyeliği, Süper Teşekkürler, Super Chat, YouTube Shopping |
| **Tam YPP** (reklam geliri), 1 Şubat 2027'den itibaren yeni başvurular | 1.000 | 12 ayda 8.000 herkese açık uzun video izlenme saati **veya** 90 günde 20M Shorts izlenmesi | Reklam geliri paylaşımı, YouTube Premium geliri |

Sistem `ytauto/analytics/monetization.py` ile her gün ilerlemeyi hesaplar:
- Son 28 günün hızına göre tahmini tarih (ETA) çıkarır.
- Eşik geçildiğinde Telegram'a "şimdi başvur" bildirimi gönderir.
- Başvuruyu siz yaparsınız: AdSense hesabı, iki adımlı doğrulama ve kimlik bilgisi gerektirir.

**Strateji neden uzun video ağırlıklı?** 8.000 saat, ortalama 4 dk izlenen videolarda yaklaşık 120.000 izlenme demektir. 20M Shorts izlenmesi ise yeni bir veri kanalı için çok daha zordur. Short'lar bu yüzden keşif ve abone hunisi olarak kullanılır; izlenme saatinin asıl kaynağı uzun videolardır.

## 2. YPP'ye giden yol (tahmini senaryolar)

Varsayımlar: haftada 3 uzun video ve 7 Short; uzun videolarda ortalama 7-9 dk süre ve %35-45 izlenme oranı (yaklaşık 3 dk ortalama izlenme).

| Senaryo | Ay 3 sonunda abone | Ay 6 sonunda abone | 8.000 saate tahmini ulaşma | Gerekli koşul |
|---|---|---|---|---|
| Kötümser | 100-300 | 400-900 | 12+ ay | Hiçbir video öneri sistemine girmez |
| Orta | 400-1.200 | 1.500-4.000 | 6-10. ay | Her 10 videodan 1'i ortalamanın 3-5 katına çıkar |
| İyimser | 2.000+ | 8.000+ | 4-6. ay | En az bir video 100K+ izlenir (finans/veri nişinde görülen bir durum) |

Sistemin senaryoları iyileştirmek için yaptıkları:
- Kazanan konulara takip videoları üretir.
- Düşük CTR'de başlık ve kapak deneyi yapar.
- İzleyici kaybı içgörülerini sonraki senaryolara aktarır.
- Seri oynatma listeleri kurar.
- Short'lardan uzun videoya yönlendirir ("Full breakdown on the channel").

## 3. Gelir kaynakları (öncelik sırası)

| # | Kaynak | Ne zaman | Tahmini potansiyel (senaryo) | Sistemde |
|---|---|---|---|---|
| 1 | **Reklam geliri (AdSense)** | Tam YPP | Finans nişinde ABD/İngiltere kitlesi için RPM tahminen **$8-20** (1.000 izlenme başına, kanala göre çok değişir). Örnek: ayda 100K uzun video izlenmesi yaklaşık $800-2.000 | Gelir ekranı, aylık giriş |
| 2 | **Satış ortaklığı** | Hemen (açıklamada, açıkça belirtilerek) | Bütçe uygulamaları, aracı kurumlar, yüksek faizli hesaplar. Komisyon tipik olarak kayıt başına sabit tutardır | Açıklama şablonuna eklenebilir (*sponsorlu/ortaklık* ibaresiyle) |
| 3 | **Dijital ürün** | ~1.000 abone | "Run the Numbers" Google Sheets hesaplayıcı paketi ($9-19). Videolardaki hesapların aynısı | Hesaplayıcılar `data.py` içinde zaten var; çıktısı ürüne dönüşebilir |
| 4 | **Sponsorluk** | ~5-10K abone | Finans nişi sponsorların aradığı bir kitledir. Fiyat izlenme başına ve pazarlığa bağlıdır | Sponsor teklifleri size iletilir; kabul kararı sizindir |
| 5 | **Kanal üyeliği ve Süper Teşekkürler** | Genişletilmiş YPP | Küçük ama düzenli | — |
| 6 | **Bülten (e-posta)** | ~2K abone | Haftalık "Chart of the Week". Uzun vadede sponsor geliri getirir | Aynı grafikler yeniden kullanılabilir |
| 7 | **Lisanslama** | Olgun kanal | Grafik animasyonlarının eğitim kurumlarına lisanslanması | — |

**Kurallar:**
- Satış ortaklığı ve sponsorluk her zaman açıkça belirtilir. YouTube'da "ücretli tanıtım" kutusu işaretlenir.
- Yatırım ürünü önerilmez; "finansal tavsiye değildir" uyarısı korunur.
- Sistem hiçbir sözleşmeyi kendi başına kabul etmez veya imzalamaz.

## 4. Maliyet ve kârlılık

| Kalem | Aylık (tahmini) |
|---|---|
| Claude API (12-13 uzun video + 30 Short + araştırma) | $25-40 (bütçe sınırı: $40) |
| Sunucu | $0 (Oracle Free / GitHub Actions) veya ~$4-5 (Hetzner) |
| Ses (Kokoro), müzik (üretilmiş), grafikler, veri (FRED/World Bank) | $0 |
| **Toplam** | **~$25-45** |

**Başa baş noktası:** RPM $10 varsayımıyla ayda yaklaşık 4.000 uzun video izlenmesi. Bu yalnızca YPP'ye girildikten sonra geçerlidir. YPP öncesinde gelir, satış ortaklığı ve ürün satışından gelir.

## 5. Ölçeklendirme (YPP sonrası, sizin onayınızla)

1. **Sıklık:** sonuçlar iyiyse uzun video sayısı haftada 4-5'e çıkar. Panelde tek ayar; bütçe orantılı artırılmalıdır.
2. **Ses kalitesi:** ElevenLabs'e geçiş (ücretli abonelik, kararı sizin). A/B karşılaştırması izlenme oranı verisiyle yapılır.
3. **İkinci dil:** Almanca veya İspanyolca kanal (pazar analizinde EN'den sonra DE ve ES geliyordu). Aynı veriler, aynı grafikler ve çevrilmiş anlatım kullanılır; kod yapısı bunu destekler (dil ayarı, ses seçimi).
4. **YouTube'un otomatik dublajı:** YouTube çok dilli ses izlerini destekliyor. Studio'da açılırsa ek maliyet olmadan uluslararası erişim sağlar.
5. **Kardeş kanal:** "Run the Numbers" kısa hesap videoları Shorts'ta iyi giderse ayrı bir Shorts kanalı açılabilir.

## 6. Riskler ve önlemler

| Risk | Önlem |
|---|---|
| "Yeniden kullanılmış / tekrarlayan içerik" politikası (yapay içerik kanallarında sık görülür) | Her video özgün senaryo, özgün grafik ve özgün analizden oluşur; şablon tekrarı yoktur. Sahne türleri çeşitlenir, ses tonu tutarlıdır. YouTube bu politikada "değer katan özgün yorum" arar; formatın özü budur |
| Finansal yanlış bilgi | Doğruluk zinciri (belge 04, bölüm 8), kaynak gösterimi ve izleyici düzeltmelerinin hızla işlenmesi |
| Yapay içerik beyanı | `containsSyntheticMedia` bayrağı ve açıklamada açık beyan |
| API denetimi gecikmesi | Videolar özel yüklenir ve siz zamanlarsınız; sistem çalışmaya devam eder |
| Bütçe aşımı | Kodda sert limit; günlük ve aylık sınırlar |
| Hesap güvenliği | İki adımlı doğrulama, marka hesabı, en az yetki ilkesi; yenileme anahtarı sunucuda 600 izinle saklanır |
