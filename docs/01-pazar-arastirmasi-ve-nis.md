# AŞAMA 1: Pazar Araştırması ve Niş Seçimi

Tarih: 8 Aralık 2026. Hazırlayan: otomasyon sistemi (Claude).

> **Veri dürüstlüğü notu:** Bu ortamda YouTube, Social Blade ve Google Trends'e doğrudan erişim yok.
> RPM, CPM ve rekabet rakamları web aramasında bulunan **üçüncü taraf tahminleridir.** Kaynaklar
> birbirinden 2-3 kat farklı rakamlar veriyor. Arama hacmi rakamı uydurmadım. Puanlar, aşağıdaki
> kaynaklardan ve uzman muhakemesinden türetilmiş **tahmini** değerlendirmelerdir. Sistemin
> `research` modülü, YouTube Data API anahtarı eklendiğinde gerçek arama ve rakip verilerini
> çekip bu tabloyu günceller.

## 1. Kararı belirleyen kritik bulgular

| Bulgu | Etkisi | Kaynak |
|---|---|---|
| **1 Şubat 2027'den itibaren** yeni başvurularda tam YPP eşiği: 1.000 abone + **8.000** herkese açık izlenme saati (12 ay) **veya 20 milyon** Shorts izlenmesi (90 gün). Şu anki eşik 4.000 saat / 10M. | Kanal bugün açılsa bile eşik büyük ihtimalle yeni kurallarla aşılacak. Strateji **uzun format + yüksek izlenme süresi** üzerine kurulmalı. Shorts keşif aracı olmalı, gelir motoru değil. | vidIQ, YouMind, Heymark (ikincil kaynaklar; Studio'daki "Para kazan" sekmesinden doğrulanmalı) |
| Alt kademe (genişletilmiş YPP): 500 abone + 90 günde 3 video + 3.000 saat **veya** 3M Shorts izlenmesi. Bu eşik değişmiyor. Türkiye, Google'ın listelerinden birinde yer alıyor. | Kanal üyelikleri, Super Thanks ve Alışveriş (affiliate) için ara hedef. | support.google.com/youtube/answer/13429240 |
| YouTube "tekrarlayan içerik" kuralını **"inauthentic content"** (özgün olmayan içerik) olarak yeniden adlandırdı. Hedef, AI veya yüzsüz kanallar değil; **şablondan seri üretilmiş, birbirinin tekrarı** içerikler. Ocak 2026'da 16 yüzsüz kanal silindi. Kasım 2026'da topluca para kazanmanın kapatıldığına dair iddialar var (doğrulanmamış). | Kalite kontrolü, editoryal değer, özgün görseller ve kaynaklı veri **zorunlu**. "Stok video + AI ses + liste" formatı en riskli format. | revid.ai, scalelab, tubeleader (ikincil) |
| Kişisel finans, en yüksek RPM'e sahip niş. ABD izleyicisinde tahminler 1.000 izlenme başına yaklaşık $8-10 ile $28-40 arasında. Eğitim $4-15, tarih $3-10. | Gelir ağırlığı yüksek olan kriterde finans öne çıkıyor. | outlierkit, ytcalculators, fluxnote (tahmin) |
| Ülke farkı çok büyük. ABD CPM tahmini $12-36, Almanya $6-22, İspanya $3-14, Türkiye $1-4 (2025 medyanı $0.87). | Aynı izlenme sayısında İngilizce içerik, Türkçe içerikten **10-30 kat** fazla gelir getirebilir. | worldpopulationreview, upgrowth, digitalinformationworld |
| API ile yüklenen videolar, doğrulanmamış Google Cloud projelerinde **"özel"** olarak kilitlenir. Herkese açık yayın için **denetim (audit) başvurusu** gerekir. Varsayılan kota günde 10.000 birim. | Otomatik yayın için Google denetim başvurusu **ilk gün** yapılmalı. Onaya kadar sistem videoları özel yükler, sen YouTube Studio uygulamasından tek dokunuşla "zamanla/yayınla" yaparsın. | developers.google.com (arama özetleri) |

## 2. Puanlama yöntemi

Promptta istenen 20 kriteri ağırlıklı 7 boyutta topladım (toplam 100 puan):

| Boyut | Ağırlık | Kapsadığı kriterler |
|---|---|---|
| T: Talep | 15 | İzleyici talebi, arama hacmi, uzun vadeli izlenme |
| R: Rekabet (ters) | 10 | Rekabet seviyesi (düşük rekabet = yüksek puan) |
| V: Büyüme ve viral potansiyel | 10 | Büyüme trendi, viral olma, abone kazanma |
| G: Gelir | 20 | CPM/RPM, sponsorluk, affiliate, uluslararası gelir |
| O: Otomasyon | 15 | AI ile üretilebilirlik, otomasyona uygunluk, maliyet, düzenli üretim |
| P: Politika güvenliği | 15 | Telif riski, YPP uygunluğu, "inauthentic" riski, reklamveren dostu olma |
| F: Farklılaşma ve sürdürülebilirlik | 15 | Rakipten ayrışma, uzun vadeli sürdürülebilirlik |

## 3. 30 nişin puanları (İngilizce pazar, aksi belirtilmedikçe)

| # | Niş | T | R | V | G | O | P | F | **Toplam** |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **Gerçek veriyle, animasyonlu grafiklerle kişisel finans ve günlük ekonomi** | 13 | 6 | 7 | 19 | 13 | 13 | 14 | **85** |
| 2 | Genel para ipuçları (stok video + AI ses) | 13 | 2 | 6 | 17 | 12 | 6 | 4 | 60 |
| 3 | Günlük borsa haberleri | 12 | 3 | 6 | 18 | 10 | 9 | 5 | 63 |
| 4 | Kripto haberleri | 9 | 3 | 6 | 14 | 11 | 6 | 5 | 54 |
| 5 | Şirket ve iş dünyası belgeselleri | 13 | 4 | 8 | 15 | 9 | 11 | 9 | 69 |
| 6 | Teknoloji ("nasıl çalışır") açıklamaları | 12 | 5 | 7 | 14 | 9 | 12 | 10 | 69 |
| 7 | AI araçları ve haberleri | 13 | 3 | 8 | 16 | 10 | 9 | 6 | 65 |
| 8 | Bilim ve uzay açıklamaları | 13 | 3 | 8 | 11 | 9 | 10 | 8 | 62 |
| 9 | Tarih belgeselleri | 13 | 4 | 7 | 9 | 8 | 10 | 9 | 60 |
| 10 | Coğrafya ve ülke karşılaştırmaları (veri) | 12 | 5 | 8 | 10 | 13 | 13 | 11 | 72 |
| 11 | Sağlık ve beslenme bilimi | 13 | 4 | 7 | 15 | 9 | 6 | 8 | 62 |
| 12 | Psikoloji ve kişisel gelişim | 12 | 3 | 7 | 12 | 10 | 9 | 6 | 59 |
| 13 | Stoacılık ve motivasyon | 11 | 2 | 7 | 9 | 12 | 5 | 3 | 49 |
| 14 | Gerçek suç (true crime) | 13 | 4 | 8 | 9 | 8 | 5 | 7 | 54 |
| 15 | Gizemler ve açıklanamayanlar | 12 | 4 | 8 | 8 | 10 | 8 | 6 | 56 |
| 16 | Reddit hikâyesi seslendirme | 12 | 2 | 9 | 7 | 14 | 3 | 2 | 49 |
| 17 | "Top 10" bilgi listeleri | 11 | 2 | 7 | 8 | 13 | 4 | 3 | 48 |
| 18 | **Konut ve emlak verisi (kira mı alım mı, fiyat/maaş)** | 11 | 7 | 6 | 18 | 13 | 13 | 12 | **80** |
| 19 | **Kariyer ve maaş verisi (meslek, eğitim getirisi)** | 12 | 6 | 7 | 15 | 13 | 13 | 11 | **77** |
| 20 | Çocuk eğitim animasyonu | 14 | 3 | 6 | 5 | 8 | 7 | 6 | 49 |
| 21 | Türklere İngilizce öğretimi (TR) | 12 | 5 | 6 | 5 | 11 | 13 | 9 | 61 |
| 22 | Yemek tarifleri (AI ile) | 13 | 3 | 6 | 9 | 4 | 9 | 5 | 49 |
| 23 | Seyahat rehberi (stok görüntü) | 11 | 4 | 6 | 11 | 9 | 8 | 6 | 55 |
| 24 | Uyku ve ortam sesleri | 11 | 3 | 4 | 6 | 15 | 4 | 3 | 46 |
| 25 | AI lo-fi müzik | 10 | 2 | 4 | 5 | 15 | 4 | 2 | 42 |
| 26 | Oyun hikâyeleri ve haberleri | 13 | 3 | 7 | 6 | 8 | 8 | 7 | 52 |
| 27 | Araba sahip olma maliyeti karşılaştırmaları | 11 | 6 | 6 | 16 | 12 | 12 | 10 | 73 |
| 28 | Hukuk açıklamaları ("Bu yasal mı?") | 10 | 6 | 6 | 17 | 11 | 10 | 10 | 70 |
| 29 | Vergi ve sigorta açıklamaları (ABD) | 10 | 6 | 5 | 19 | 12 | 10 | 9 | 71 |
| 30 | Excel ve Sheets formülleri (animasyonlu) | 11 | 5 | 5 | 13 | 11 | 14 | 9 | 68 |

## 4. En yüksek potansiyele sahip 10 nişin karşılaştırması

| Sıra | Niş | Puan | En güçlü yanı | En büyük riski |
|---|---|---|---|---|
| 1 | Veriyle finans ve günlük ekonomi | 85 | En yüksek RPM. Kod ile üretilen özgün grafikler telif ve "inauthentic" riskini düşürür. | YMYL (hayatı etkileyen) konu, hatalı bilgi riski var. Kaynak doğrulama zorunlu. |
| 2 | Konut ve emlak verisi | 80 | Çok yüksek arama niyeti, emlak ve ipotek reklamverenleri | Ülkeye özel veri ve dar konu havuzu |
| 3 | Kariyer ve maaş verisi | 77 | Geniş kitle, merak uyandıran başlıklar | Orta düzey RPM, veri ülkeye özel |
| 4 | Araba sahip olma maliyeti | 73 | Sigorta ve otomotiv CPM'i yüksek | Dar ve mevsimsel |
| 5 | Coğrafya ve ülke verisi | 72 | Viral, otomasyona çok uygun | Düşük RPM (izleyici küresel) |
| 6 | Vergi ve sigorta | 71 | RPM tepe seviyede | Mevsimsel, hata riski yüksek |
| 7 | Hukuk açıklamaları | 70 | Yüksek CPM | Hukuki tavsiye riski, yargı bölgesine bağlı |
| 8 | Şirket belgeselleri | 69 | Uzun izlenme süresi | Arşiv görüntü telifi, büyük rakipler |
| 9 | Teknoloji açıklamaları | 69 | Geniş talep | Görsel üretimi zor |
| 10 | Excel animasyonları | 68 | Çok düşük politika riski | Orta düzey talep, viral potansiyeli düşük |

## 5. İlk 3 nişin derin analizi

### A) Veriyle kişisel finans ve günlük ekonomi (85)
- **Talep:** "compound interest", "rent vs buy", "how much to retire", "inflation explained" gibi konular kalıcı (her yıl tekrar aranan) aramalardır. Q4'te finans RPM'i 1,5-2 kat artıyor (tahmin).
- **Rekabet:** Genel finans alanı kalabalık. Ancak "her iddia bir grafik, her grafik bir kaynak" formatında, **kişisel karar matematiğini** gerçek veriyle anlatan ve düzenli paylaşım yapan kanal az. Büyük oyuncular (Economics Explained, How Money Works, Two Cents) ayda yalnızca 2-6 video yayınlıyor.
- **Otomasyon:** Görseller 100% kodla, veriden üretilir (grafik, sayaç, karşılaştırma, birim grafikleri). Stok video veya AI video şart değil. Bu yüzden maliyet düşük, telif riski sıfıra yakın, her video doğal olarak benzersiz.
- **Risk:** YMYL. Önlemler: Kaynaksız tek bir rakam kullanılmaz; "finansal tavsiye değildir" uyarısı eklenir; iki aşamalı doğrulama yapılır (senaryo + bağımsız kontrol); hesaplamalar kodla yapılır.

### B) Konut ve emlak verisi (80)
Çok güçlü bir alan, ama tek başına dar. **A'nın içinde bir içerik sütunu olarak** daha verimli.

### C) Kariyer ve maaş verisi (77)
Geniş kitle, yüksek merak. Bu da **A'nın içinde bir sütun** olarak daha verimli.

**Sonuç:** B ve C, A'nın alt kategorileri olarak birleşince hem konu havuzu genişliyor hem de marka tutarlı kalıyor.

## 6. Dil ve pazar karşılaştırması (aynı niş, farklı diller)

| Dil | T | R | V | G | O | P | F | Toplam | Not |
|---|---|---|---|---|---|---|---|---|---|
| **İngilizce (küresel: ABD, UK, CA, AU)** | 13 | 6 | 7 | 19 | 13 | 13 | 14 | **85** | En büyük kitle ve en yüksek RPM. Kokoro TTS İngilizcede en iyi kalitede. |
| Almanca | 10 | 8 | 5 | 16 | 12 | 13 | 12 | 76 | Yüksek CPM, daha az yüzsüz rakip. Ama kitle küçük ve kaliteli Almanca TTS ücretli. |
| İspanyolca | 12 | 7 | 7 | 9 | 12 | 13 | 12 | 72 | Dev kitle, düşük CPM |
| Portekizce (BR) | 11 | 7 | 7 | 7 | 12 | 13 | 11 | 68 | Büyüyor, düşük CPM |
| Türkçe | 8 | 8 | 6 | 4 | 13 | 13 | 10 | 62 | Daha az rekabet, ama CPM 10-30 kat düşük ve ücretsiz kaliteli Türkçe TTS sınırlı |

**Karar:** Kanal dili **İngilizce**, hedef ülkeler ABD, Birleşik Krallık, Kanada ve Avustralya.
- Kanalın sahibinin Türkiye'de olması sorun değil. Reklam geliri izleyicinin ülkesine göre ödenir.
- Gün 90'dan sonra en iyi performans gösteren videolara **Almanca ve İspanyolca ses parçası** eklenir (YouTube çok dilli ses özelliği). Ayrı kanal açılmaz, böylece izlenmeler tek kanalda toplanır.

## 7. NİHAİ KARAR

**Niş:** Gerçek verilerle ve animasyonlu grafiklerle anlatılan kişisel finans ve günlük ekonomi.
**Kanal:** *Money, Plotted* (@MoneyPlotted), İngilizce.
**Konumlandırma:** "Every claim, a chart. Every chart, a source." Paranın arkasındaki gerçek rakamlar, kaynaklarıyla çiziliyor.

Neden kazanır:
1. En yüksek RPM'e sahip niş, en yüksek CPM'e sahip ülkeler.
2. Görseller veriden kodla üretiliyor. Her video doğal olarak özgün; "inauthentic content" riskine karşı en güçlü savunma bu.
3. Hesaplamalar kodla yapılıyor ve kaynaklar açıklamada listeleniyor. Doğruluk, kitlenin güvenini kazanmayı sağlıyor.
4. Kalıcı konular aylarca izlenme saati üretiyor. Bu, 8.000 saat hedefi için kritik.
5. Video başına maliyet düşük (tahminen $0,3-1, bkz. maliyet belgesi).

## Kaynaklar
- [YouTube Partner Program overview & eligibility](https://support.google.com/youtube/answer/72851?hl=en)
- [Overview of the expanded YouTube Partner Program](https://support.google.com/youtube/answer/13429240?hl=en)
- [vidIQ: YouTube Monetization Requirements Are Changing in 2027](https://vidiq.com/blog/post/youtube-partner-program-changes-2027/)
- [YouMind: YPP 2027 Changes 8K Hours & 20M Shorts](https://youmind.com/blog/youtube-partner-program-2027-requirements-changes-guide)
- [Heymark: YPP requirements now and from February 2027](https://heymark.ai/en/guides/youtube-partner-program-requirements/)
- [revid.ai: YouTube AI Monetization Policy (2026)](https://www.revid.ai/youtube-ai-monetization-policy)
- [ScaleLab: YouTube's AI content crackdown in 2026](https://scalelab.com/en/why-youtube-is-cracking-down-on-ai-generated-content-in-2026)
- [TubeLeader: Faceless channels & inauthentic content policy](https://www.tubeleader.com/resources/faceless-youtube-inauthentic-content-policy)
- [OutlierKit: YouTube RPM Finance Niche 2026](https://outlierkit.com/blog/youtube-rpm-finance-niche)
- [ytcalculators: YouTube RPM by Niche 2026](https://ytcalculators.com/blog/youtube-rpm-by-niche/)
- [fluxnote: YouTube RPM by Niche 2026](https://fluxnote.io/blog/youtube-rpm-by-niche-2026)
- [World Population Review: CPM Rates by Country 2026](https://worldpopulationreview.com/country-rankings/cpm-rates-by-country)
- [Digital Information World: YouTube CPM 2025 by location](https://www.digitalinformationworld.com/2025/08/youtube-cpm-rates-in-2025-how-location.html)
- [YouTube Data API quota calculator](https://developers.google.com/youtube/v3/determine_quota_cost)
- [Quota and Compliance Audits](https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits)
