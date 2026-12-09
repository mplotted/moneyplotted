# AŞAMA 3: Marka Kimliği: Money, Plotted

## Temel kimlik
| Öğe | Değer |
|---|---|
| Kanal adı | **Money, Plotted** |
| Kullanıcı adı (handle) | **@MoneyPlotted**. Yedekler: @MoneyPlottedHQ, @TheMoneyPlot, @PlottedMoney |
| Yedek isimler (ad alınmışsa) | **The Cost Curve** (@TheCostCurve), **Ledgerline** (@LedgerlineMoney) |
| Slogan | *Every claim, a chart. Every chart, a source.* |
| Kısa vaat | "The real numbers behind everyday money decisions, plotted." |
| Kategori | Education (Eğitim). Finans içerikleri bu kategoride daha güvenilir algılanır. |
| Dil / ülke ayarı | Video dili: İngilizce. Kanal ülkesi: Türkiye (AdSense ve vergi için gerçek ülke girilmeli) |

> **Kullanılabilirlik:** Bu ortamdan YouTube'a erişilemediği için handle kontrolü yapılamadı. Web
> aramasında "Money Plotted" veya "MoneyPlotted" adında bir kanal **bulunamadı**. YouTube, handle'ın
> uygun olup olmadığını kanal oluşturma ekranında anında gösterir; alınmışsa sıradaki yedek kullanılır.
> `config/channel.yaml` dosyasındaki `channel.name` değiştirildiğinde bütün görseller yeniden üretilir:
> `python -m ytauto.cli brand`.

## Görsel dosyalar (`brand/` klasöründe, gerçek PNG)
| Dosya | Kullanım | Boyut |
|---|---|---|
| `profile_800.png` | Kanal profil fotoğrafı (daire kırpmaya uygun) | 800×800 |
| `banner_2560x1440.png` | Kanal banner'ı (önemli içerik 1546×423 güvenli alanda) | 2560×1440 |
| `banner_safe_area_preview.png` | Banner'ın mobilde görünen kısmının önizlemesi | 1546×423 |
| `watermark_150.png` | Video filigranı (Studio > Özelleştirme > Marka) | 150×150 |
| `logo_mark_1024.png` | Logo işareti (şeffaf arka plan) | 1024×1024 |
| `brand_sheet.png` | Renk ve tipografi referansı | 1600×900 |

**Logo fikri:** Bir veri çizgisi yükselir ve kehribar renkli bir **veri noktasında** biter: "bu sayı bir kaynaktan geliyor."
Küçük boyutta da okunur (48 px'te çizgi ve nokta seçilebilir).

## Renk paleti
| Rol | Ad | HEX |
|---|---|---|
| Arka plan | Ink | `#0B1220` |
| Kart ve panel | Panel | `#131C2E` |
| Grafik ızgarası | Grid | `#22304A` |
| Ana metin | Paper | `#F4F1EA` |
| İkincil metin | Muted | `#8A94A6` |
| **Ana vurgu: büyüme** | Mint | `#2EE59D` |
| Düşüş ve uyarı | Coral | `#FF5A5F` |
| Kilit rakam vurgusu | Amber | `#FFB020` |
| 2. veri serisi | Sky | `#4DA3FF` |
| 3. veri serisi | Violet | `#A78BFA` |

Kural: Yeşil her zaman "iyi / artış", mercan her zaman "kötü / azalış" anlamına gelir. Kehribar yalnızca ekrandaki **en önemli tek sayı** için kullanılır.

## Tipografi (hepsi OFL lisanslı ve ücretsiz, `assets/fonts/` içinde)
- **Space Grotesk Bold:** Başlıklar, thumbnail metinleri, büyük sayılar
- **Inter:** Altyazılar, etiketler, gövde metni
- **JetBrains Mono:** Rakamlar, kaynak satırları, eksen değerleri (tablo hissi ve güven)

## Thumbnail tasarım kimliği
- Koyu "Ink" zemin, tek bir dev sayı veya tek bir grafik.
- En fazla 4 kelime ve en fazla 2 renk vurgusu.
- Sol üstte küçük logo işareti (marka tanınırlığı), sağ altta YouTube süre etiketi için boş alan.
- Her video için 3 varyant üretilir: **A** "dev sayı", **B** "grafik + ok", **C** "karşılaştırma (X vs Y)".
  YouTube'un **"Test & Compare"** özelliği ile A/B/C testi yapılır (Studio'dan manuel, 1 dakika).

## Video görsel dili
- 1920×1080, 30 fps. Her sahne veriden kodla çizilir: çizgi grafik, çubuk karşılaştırma, sayaç, birim grafik (100 nokta), formül, zaman çizelgesi, iki sütunlu karşılaştırma.
- Her grafik sahnesinin altında **kaynak satırı** vardır (örn. "Source: FRED, CPIAUCSL").
- Hareket: yumuşak "ease-out" geçişler, 0,4-0,6 sn. Gereksiz efekt yok.
- Altyazılar videoya gömülü değildir. YouTube'a ayrı SRT olarak yüklenir (erişilebilirlik ve SEO). Shorts'ta ise kelime vurgulu büyük altyazı videoya gömülür.

## Seslendirme karakteri
- Motor: **Kokoro-82M** (Apache 2.0, ticari kullanıma açık, ücretsiz, CPU'da çalışır). Ses: `af_heart` (Kokoro'nun en yüksek kalite notu A).
- Ton: Sakin, net, hafif esprili; "akıllı bir arkadaşın matematiği anlatması" gibi. Abartı, korku dili ve "zengin ol" vaadi yok.
- Bütçe artarsa ElevenLabs'a geçilebilir (`tts.provider: elevenlabs`). Ses kimliği tutarlı kalsın diye tek bir ses kullanılır.

## Kanal açıklaması (Hakkında bölümü, YouTube'a yapıştırılacak)
```
Money, Plotted turns the numbers behind everyday money decisions into clear, animated charts.

Rent or buy? How much is "enough" to retire? Is that degree worth it? What does inflation really do to your paycheck? We run the math with real public data — and show every source on screen.

Every claim, a chart. Every chart, a source.

New data stories every Monday, Wednesday and Friday, plus daily one-chart Shorts.

Have a money question you want us to run the numbers on? Leave it in the comments — the best ones become episodes ("Run the Numbers" series).

Not financial advice. For education and entertainment. Visuals are generated from data; narration uses a synthetic (AI) voice.
```

## Kanal anahtar kelimeleri (Studio > Ayarlar > Kanal)
`personal finance, money explained, economics explained, compound interest, rent vs buy, retirement math, inflation explained, salary data, cost of living, data visualization, financial literacy, investing basics, housing market data, money charts`

## Oynatma listeleri (içerik sütunları)
1. **The Math Of…**: kişisel finans matematiği
2. **Priced Out**: konut ve yaşam maliyeti verisi
3. **Paycheck Data**: kariyer, maaş, eğitim getirisi
4. **True Cost**: sahip olmanın gerçek maliyeti
5. **Economy, Plotted**: makroekonomi ve güncel olaylar
6. **Myth vs Data**: yaygın para iddialarının testi
7. **Run the Numbers**: izleyici soruları
8. **One-Chart Shorts**

## Ana sayfa düzeni
1. Kanal fragmanı (abone olmayanlar için): "What is Money, Plotted?" (60 sn, `trailer` şablonu)
2. Öne çıkan video (aboneler için): en yüksek izlenme süresine sahip video (analytics modülü otomatik önerir)
3. Bölümler: Popüler videolar → The Math Of… → Priced Out → Paycheck Data → Shorts
