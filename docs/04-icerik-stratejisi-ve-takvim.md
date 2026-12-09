# 04: İçerik stratejisi, 100 fikir, takvim ve 180 günlük plan

> **Veri dürüstlüğü notu:** Bu belgedeki arama ve viral puanları **editoryal tahminlerdir**, ölçülmüş arama hacmi değildir. Sistem kanal verisi biriktikçe bu tahminleri gerçek performansla değiştirir: sütun ağırlıkları, kazanan konular için takip fikirleri ve izleyici kaybı içgörüleri. Gelir ve büyüme rakamları senaryodur, söz değildir.

## 1. Strateji özeti

| Karar | Seçim | Neden |
|---|---|---|
| Ana format | 8-12 dk uzun video, haftada 3 (Pzt/Çar/Cum 15:00 ET) | YPP için 4.000/8.000 izlenme saati uzun videodan gelir; öneri sistemi oturum süresini ödüllendirir |
| Destek formatı | Günde 1 Short (12:00 ET), uzun videodan türetilmiş | Keşif ve abone hunisi. Doğrulanmış veriyi yeniden kullandığı için ucuz (~$0,15) ve yeni olgusal risk taşımıyor |
| Söz | "Her iddia bir grafik, her grafiğin bir kaynağı" | Kalabalık finans nişinde güven, en savunulabilir fark |
| Ton | Sakin, net, merak uyandıran; panik ve hype yok | YouTube'un "yanıltıcı içerik" ve "finansal tavsiye" risklerinden uzak durur |
| Hedef | ABD, Birleşik Krallık, Kanada ve Avustralya'da 22-45 yaş | En yüksek RPM'li İngilizce pazarlar (bkz. 01) |

## 2. İçerik sütunları ve oranlar

| Sütun | Anahtar | Başlangıç ağırlığı | Örnek | Rolü |
|---|---|---|---|---|
| The Math Of… | `math_of` | 1,0 | Bileşik faiz, borç, 4% kuralı | Kalıcı (evergreen) arama trafiği |
| Priced Out | `priced_out` | 1,0 | Kira mı, satın alma mı; ev/gelir oranı | Paylaşım ve tartışma doğurur |
| Paycheck Data | `paycheck` | 1,0 | Medyan maaş, %10'luk dilim | Yüksek arama hacmi |
| True Cost | `true_cost` | 1,0 | Araba, çocuk, köpek | Somut ve kişisel konular |
| Economy, Plotted | `economy` | 0,8 | Enflasyon, Fed, borç | Güncel veri yayınlarına bağlanır |
| Myth vs Data | `myth_vs_data` | 1,0 | "Kira para çöpe atmaktır" | Yüksek CTR, yorum üretir |
| Run the Numbers | `run_the_numbers` | 0,6 | 1 milyon dolarla emeklilik | Hesap makinesi tipi arama |

Ağırlıklar en az 6 yayınlanmış uzun videodan sonra her gün güncellenir. Formül: yeni ağırlık = 0,7 × eski + 0,3 × (sütunun medyan performans oranı), [0,3; 2,0] aralığında sınırlı. Aynı sütun üst üste 3 kez kullanılmaz.

## 3. Bir videonun yapısı (senaryo motorunun uyguladığı şablon)

1. **0:00-0:25 Kanca:** tek bir şaşırtıcı ve doğru iddia ("10 yıl yatırıp duran, 30 yıl yatıranı geçebilir").
2. **Kurallar:** varsayımlar açıkça ekranda (getiri oranı, enflasyon, vergi).
3. **Ana grafik:** yarış, karşılaştırma, birikim.
4. **"Neden?" bölümü:** mekanizma, ikinci grafik türü.
5. **Stres testi:** farklı varsayımlarla sonuç değişiyor mu?
6. **Gerçeklik kontrolü:** günlük karşılığı, enflasyon, ücretler.
7. **"Bu ne anlama geliyor?":** tavsiye değil, çerçeve.
8. **Son kart:** ilgili sonraki video.

Sahne türleri arka arkaya en fazla 2 kez tekrarlanır. Her sayının üzerinde ekranda kaynağı yazar.

## 4. 100 fikir (tam liste: `data/ideas_seed.json`)

80 uzun video ve 20 Short. Her fikirde başlık, sütun, açı, anahtar kelimeler, veri kaynağı, tahmini arama ve viral puan, kalıcılık ve maliyet bulunur. Başlangıçta en yüksek öncelikli 15 uzun video:

| # | Başlık | Sütun | Ana veri kaynağı |
|---|---|---|---|
| 0 | **The Saver Who Quit at 35 Still Wins: Compound Interest, Plotted** (üretildi) | math_of | Hesaplama |
| 1 | Rent vs Buy: The Math Nobody Shows You | priced_out | FRED + hesaplama |
| 2 | How Many Years of Salary a House Costs: 1985 vs Today | priced_out | FRED MSPUS, Census |
| 3 | The Income You Need to Buy a Median-Priced Home | priced_out | FRED, Census |
| 4 | How Much You Need to Earn to Be in the Top 10% | paycheck | Census CPS, IRS SOI |
| 5 | Do Trade Jobs Pay More Than College Jobs? The Data | paycheck | BLS OES |
| 6 | Is Renting Throwing Money Away? The Data | myth_vs_data | FRED + hesaplama |
| 7 | How Much Should You Have Saved by 30, 40 and 50? | run_the_numbers | Fed SCF |
| 8 | Can You Retire on $1 Million? Run the Numbers | run_the_numbers | Hesaplama, SSA |
| 9 | What the Median American Earns (And Why the Average Misleads) | paycheck | BLS |
| 10 | Salary by College Major: Starting vs Mid-Career Pay | paycheck | NY Fed |
| 11 | Mortgage Rates Since 1971: Why 3% Was the Exception | priced_out | FRED MORTGAGE30US |
| 12 | Are Millennials Worse Off Than Their Parents? The Data | myth_vs_data | Fed SCF, Census |
| 13 | The True Cost of Owning a Car for 10 Years | true_cost | AAA |
| 14 | Paying the Minimum on $5,000 at 24% APR: How Long It Takes | math_of | Hesaplama, Fed G.19 |

Fikir havuzu kendiliğinden yenilenir:
- Havuz 40'ın altına inince Claude yeni fikir üretir.
- Kazanan videolara 4 takip fikri eklenir.
- İzleyici soruları, rakiplerde sıra dışı başarılı konular (≥2x) ve yeni FRED veri yayınları da fikre dönüşür.
- Her yeni fikir, parmak izi ve benzerlik kontrolünden geçer; aynı konu iki kez üretilmez.

## 5. Yayın takvimi

| Gün | 12:00 ET | 15:00 ET |
|---|---|---|
| Pazartesi | Short (önceki uzun videodan) | **Uzun video** |
| Salı | Short | |
| Çarşamba | Short | **Uzun video** |
| Perşembe | Short | |
| Cuma | Short | **Uzun video** |
| Cumartesi | Short | |
| Pazar | Short | |

- Haftada **3 uzun video ve 7 Short**. Her uzun videodan 3 Short türetilir ve bu Short'lar uzun videonun yayınından sonra çıkar.
- Saatler panelden değiştirilebilir. 15:00 ET; Londra 20:00, Sidney 07:00 (ertesi gün) demektir.
- Sistem 3 gün önceden üretir. Bir video QC'den kalırsa bir kez otomatik onarılır; yine kalırsa size bildirilir, takvim kaymaz ve sonraki hazır video öne alınır.

## 6. 180 günlük plan

> Büyüme rakamları **tahmindir**. Yeni bir kanalın ilk aylarında sonuçlar çok değişken olur; sistem gerçek veriye göre karar verir.

| Dönem | Hedef | Ne yapılır | Başarı ölçütü (tahmin, değerlendirme için) |
|---|---|---|---|
| **Gün 0-7** kurulum | Altyapı çalışır | README adımları, ilk bölüm ve 2 uzun video daha hazır. API denetimi başvurusu yapılır | 3 uzun video + 7 Short kuyrukta |
| **Gün 8-30** keşif | Hangi sütunlar tutuyor? | Haftada 3+7. Her sütun en az bir kez denenir. Kapaklarda YouTube "Test & Compare" kullanılır | 12 uzun video yayınlandı; ilk CTR ve izlenme oranı tabanı oluştu |
| **Gün 31-60** odak | Kazananı büyüt | Sütun ağırlıkları devreye girer; kazananlara takip videoları gelir. CTR'si düşük videolara başlık/kapak deneyi yapılır | Ortalama izlenme oranı ≥ %40; abone/izlenme oranı ölçülür |
| **Gün 61-90** seri | Seri ve oynatma listeleri | "Priced Out" ve "Paycheck" gibi seriler kurulur, uç ekranlar seriye bağlanır. İlk aylık "Economy, Plotted" veri güncellemesi yayınlanır | Oturum süresi artar. Genişletilmiş YPP eşikleri yakınsa başvurulur |
| **Gün 91-120** derinlik | Daha uzun, daha iyi | En iyi konularda 12-15 dk derin analizler. Gerekirse ElevenLabs ses denemesi (onayınızla, ücretli) | İzlenme saati büyüme hızı tahmini ETA'yı belirler |
| **Gün 121-180** para | Gelir çeşitlendirme | YPP'ye uygunsa başvuru. Satış ortaklığı (aracı kurum veya bütçe uygulaması) ve ilk dijital ürün (Google Sheets hesaplayıcı paketi) eklenir. Haftalık bülten başlar | Bkz. belge 05 |

## 7. Haftalık işleyiş (sizin payınız haftada ~15 dakika)

| Ne zaman | Sistem | Siz |
|---|---|---|
| Her gün 07:00 UTC | Günlük rapor Telegram'a gelir | 1 dk göz atın |
| API denetimi öncesi her video | "Özel yüklendi, şu saate zamanla" bildirimi gelir | Studio uygulamasında zamanlayın (30 sn) |
| Her video sonrası | İlk yorum yazılır (API sabitleyemez) | Studio'da yorumu sabitleyin (10 sn) ve uç ekranı ekleyin ("En uygun video" ayarı) |
| Haftada bir | Yorum yanıt taslakları hazırlanır | Panelde veya `/drafts` ile onaylayın |
| Pazartesi | Haftalık rapor: kazananlar, kararlar, öğrenilenler | 3 dk okuyun |
| Ayda bir | Maliyet raporu | AdSense veya sponsor gelirini panelde "Gelir"e girin |

## 8. Kalite ve doğruluk zinciri

1. **Senaryo:** Claude (web araştırmalı) yazar. Sayılar mümkün olduğunda koddaki hesaplayıcılardan veya FRED/World Bank API'lerinden gelir, modelden değil.
2. **Doğrulama:** ayrı bir Claude çağrısı her olgusal cümleyi web aramasıyla kontrol eder. "Yanlış" bulunan iddia düzeltilir ve video yeniden yazılır.
3. **Doğrulayıcı kod:** yasak ifadeler ("garantili getiri" vb.), sahne çeşitliliği, uzunluk ve kaynak eksikliği kontrol edilir.
4. **QC:** çözünürlük, süre, ses yüksekliği (-14 LUFS ±2, otomatik düzeltilir), siyah kare, uzun sessizlik, altyazı, kapak boyutu, bölümler, açıklama uyarıları, kapaktaki rakamların videoda geçmesi ve başlığın eski videolara benzerliği denetlenir.
5. **Yayın sonrası:** izleyici "bu rakam yanlış" derse size anında bildirim gelir ve düzeltme önerilir.
