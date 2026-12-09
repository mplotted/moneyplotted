# 06: Teknik mimari, 25 modül, maliyet modelleri, güvenlik ve kalıcı hafıza

## 1. Genel akış

```
           ┌──────────── Telefon (panel / Telegram) ────────────┐
           │  başlat-durdur · onay · düzenle · bütçe · sıklık    │
           └───────────────┬─────────────────────────────────────┘
                           ▼
 ┌──────────── pipeline.run_cycle() (30 dk'da bir, kilitli, aşamalar izole) ─────────────┐
 │ araştırma → fikir havuzu → planlama → senaryo → doğruluk → ses → grafik → kurgu →     │
 │ altyazı/bölüm/kapak → QC → yükleme → senkron → analiz → optimizasyon → topluluk →     │
 │ rapor → bildirim                                                                       │
 └──────────────────────────────┬─────────────────────────────────────────────────────────┘
                                ▼
                  SQLite (state.db): projenin kalıcı hafızası
```

## 2. 25 modül

| # | Modül | Dosya | Görev | Durum |
|---|---|---|---|---|
| 1 | Yapılandırma | `config.py`, `config/channel.yaml` | YAML varsayılanları, panelden gelen ayarlar, gizli anahtarlar (.env) | Çalışıyor, test edildi |
| 2 | Kalıcı hafıza | `db.py` | 20 tablo: fikirler, videolar, işler, olaylar, maliyetler, kota, metrikler, içgörüler, kararlar, deneyler, yorumlar, lisanslar | Çalışıyor |
| 3 | Bütçe ve kota | `costs.py` | Sert bütçe limiti, token maliyeti, YouTube kota sayacı | Çalışıyor |
| 4 | LLM istemcisi | `llm.py` | Claude (opus-5-5), yapılandırılmış JSON çıktısı, web araması, istem önbelleği, ret yedeklemesi | Kod hazır; anahtar olmadığı için bu oturumda canlı çağrı yapılmadı |
| 5 | Fikir motoru | `research/ideas.py` | Başlangıç fikirleri, LLM üretimi, takip fikirleri, öncelik puanı, parmak iziyle tekrar engelleme | Çalışıyor (LLM kısmı anahtar bekliyor) |
| 6 | Rakip takibi | `research/competitors.py` | 21 kanal, haftalık istatistik, sıra dışı başarılı video tespiti | Kod hazır; API anahtarı bekliyor |
| 7 | Trend radarı | `research/trends.py` | FRED veri yayınları, YouTube popüler listesi, haftalık web taraması | Kod hazır; anahtar bekliyor |
| 8 | Takvim ve planlama | `pipeline.plan` | Slotlar (ABD Doğu saati), sütun dönüşümü, uzun videodan Short türetme | Çalışıyor, test edildi |
| 9 | Senaryo yazarı | `production/script.py` | Web araştırmalı senaryo, 5 başlık, 3 kapak, etiket, sabit yorum | Kod hazır; anahtar bekliyor |
| 10 | Doğruluk kontrolü | `script.fact_check` | Bağımsız ikinci geçiş, yanlış iddiaları düzeltme | Kod hazır; anahtar bekliyor |
| 11 | Veri katmanı | `production/data.py` | Hesaplayıcılar (FV, kredi, enflasyon, ücret), FRED ve World Bank API | Çalışıyor, test edildi |
| 12 | Seslendirme | `production/tts.py` | Kokoro (ücretsiz, yerel), sayıları sese çevirme, cümle bazlı zamanlama; ElevenLabs ve Google seçenekleri | Çalışıyor |
| 13 | Müzik ve efekt | `production/audio.py` | Prosedürel özgün müzik (telif yok), geçiş sesleri | Çalışıyor |
| 14 | Grafik sahneleri | `production/scenes.py` | 12 sahne türü: çizgi, çubuk, halka, karşılaştırma, zaman çizelgesi, formül... | Çalışıyor |
| 15 | Kurgu ve kodlama | `production/assemble.py` | Paralel render, ses ducking, -14 LUFS, Short düzeni | Çalışıyor |
| 16 | Altyazı ve bölümler | `production/subtitles.py` | SRT, kelime zamanlaması, YouTube bölümleri | Çalışıyor |
| 17 | Kapak | `production/thumbnail.py` | 3 stil (büyük sayı, grafik, karşılaştırma), 1280x720 | Çalışıyor |
| 18 | Kalite kontrol | `production/qc.py` | 20+ kontrol, ses seviyesini otomatik düzeltme | Çalışıyor |
| 19 | Yayıncı | `publishing/youtube.py` | Yeniden denemeli parçalı yükleme, tekrar yükleme engeli, kapak, altyazı, oynatma listesi, yorum, yapay içerik beyanı, iptal (silmez) | Kod hazır; OAuth bekliyor |
| 20 | Analiz | `analytics/fetch.py` | Kanal ve video metrikleri, izleyici tutma, trafik, ülke, cihaz, demografi | Kod hazır; OAuth bekliyor |
| 21 | Öğrenme ve optimizasyon | `analytics/optimize.py` | Kazanan/kaybeden sınıflaması, sütun ağırlıkları, CTR deneyleri, içgörüler | Kod hazır; veri bekliyor |
| 22 | YPP ve gelir | `analytics/monetization.py` | Eşik takibi, tahmini tarih, başvuru bildirimi | Çalışıyor (veri bekliyor) |
| 23 | Topluluk | `community.py` | Yorum sınıflama, yanıt taslağı, düzeltme uyarısı, yorumdan fikir | Kod hazır |
| 24 | Bildirim ve uzaktan kontrol | `notify.py`, `report.py` | Telegram bildirimleri, komutlar, günlük ve haftalık rapor | Kod hazır; token bekliyor |
| 25 | Panel ve zamanlayıcı | `dashboard/`, `cli.py` | Mobil panel (10 ekran), OAuth bağlantısı, arka planda zamanlayıcı, CLI | Çalışıyor, test edildi |

"Kod hazır; X bekliyor" ifadesi, modülün dış hizmete erişim gerektirdiği ve bu oturumda o erişim olmadığı için canlı olarak çalıştırılmadığı anlamına gelir. Yerelde test edilenler: üretim zinciri (ses → render → QC → metadata), takvim, fikir havuzu, panelin tüm ekranları ve mantık testleri.

## 3. Üç maliyet modeli

> Fiyatlar Aralık 2026 itibarıyladır: Claude Opus 5.5 için girdi/çıktı $4/$20, Haiku 5.5 için $0,10/$0,50 (milyon token başına); web araması 1.000 aramada $10. Video başı maliyetler **tahmindir**; gerçek tutar panelde video bazında görünür.

| | **A: Sıfır maliyetli altyapı** | **B: Dengeli (önerilen)** | **C: Premium** |
|---|---|---|---|
| Sunucu | GitHub Actions ($0) | Oracle Always Free ($0) veya Hetzner CAX11 (~$4-5) | Hetzner CAX21 / CPX31 (~$8-15) |
| Panel | Yok (Telegram) | Var | Var |
| Senaryo | Opus 5.5, effort `medium` | Opus 5.5, effort `high` + doğruluk kontrolü | Aynısı + daha fazla web araması |
| Ses | Kokoro ($0) | Kokoro ($0) | ElevenLabs Creator (~$22/ay, sizin aboneliğiniz) |
| Sıklık | 3 uzun + 7 Short / hafta | 3 uzun + 7 Short / hafta | 5 uzun + 14 Short / hafta |
| Uzun video başı LLM (tahmin) | ~$1,0-1,5 | ~$1,5-2,5 | ~$2-3 |
| Short başı (türetilmiş) | ~$0,10 | ~$0,15 | ~$0,15 |
| Araştırma, fikir, yorum | ~$2/ay | ~$3/ay | ~$5/ay |
| **Aylık toplam (tahmin)** | **~$20-25** | **~$25-45** | **~$80-130** |

Varsayılan ayar Model B'dir: aylık $40 ve günlük $3 sert limit. Limit dolduğunda ücretli çağrılar durur ve size bildirim gelir; limiti artırmak sizin kararınızdır.

## 4. Güvenlik

| Konu | Uygulama |
|---|---|
| Gizli anahtarlar | Yalnızca `.env` dosyası, GitHub Secrets veya `data/secrets.env` (izin 600). `.gitignore` ile depoya girmezler. Kodda anahtar yoktur. Panel anahtarları göstermez, yalnızca "tanımlı mı" bilgisini verir |
| YouTube yetkisi | Resmî OAuth 2.0. Yalnızca `youtube.upload`, `youtube.force-ssl` ve `yt-analytics.readonly` kapsamları istenir. Erişim istendiğinde myaccount.google.com/permissions üzerinden geri alınabilir |
| Panel | Tek şifre; imzalı, HttpOnly ve SameSite=Strict oturum çerezi; her formda CSRF jetonu; 15 dakikada 8 hatalı denemeden sonra engelleme; Caddy ile HTTPS ve güvenlik başlıkları; dizin dışına çıkma engeli |
| Geri alınamaz işlemler | Sistem video silmez. İptal, videoyu özel yapar ve panelde onay kutusu ister. Sahiplik veya yetki ayarı değiştiren kod yoktur |
| Harcama | Bütçe koruması ücretli her çağrıdan önce kontrol edilir. Abonelik veya satın alma kodu yoktur |
| Etkileşim | Otomatik yorum yalnızca kendi videolarındaki ilk yorumdur. Yanıtlar onayla gider. Sahte etkileşim kodu yoktur |
| Veri lisansları | Kullanılan her veri kaynağı, ses ve yazı tipi video bazında `licenses` tablosuna kaydedilir |

## 5. Kalıcı hafıza (projenin hatırladıkları)

`state.db` her şeyi saklar ve sistem her kararda buna bakar:
- **Ne üretildi:** tüm senaryolar, metadata, QC raporları, maliyetler, iş geçmişi.
- **Ne öğrenildi:** `insights` tablosu. Senaryo yazarı her yeni videoda bu dersleri okur.
- **Hangi kararlar alındı ve neden:** `decisions` tablosu. Ayar değişiklikleri, ağırlık güncellemeleri, QC geçersiz kılmaları burada tutulur.
- **Hangi deneyler yapıldı:** başlık ve kapak denemeleri, sonuçlarıyla birlikte.
- **Rakip ve trend geçmişi.**

Yedekleme:
- **VPS:** `data/` klasörünü yedekleyin. Örnek cron satırı: `0 4 * * * sqlite3 /opt/moneyplotted/data/state.db ".backup /opt/backup/state-$(date +\%u).db"`
- **GitHub Actions:** `state` dalında her çalıştırmada otomatik olarak yedeklenir.

## 6. Çalışma ortamı gereksinimleri

- Python 3.11+, ffmpeg, yaklaşık 2 GB disk (modeller, yazı tipleri, çalışma dosyaları). Yayınlanan videoların yerel kopyaları 14 gün sonra silinir; ana kopya YouTube'dadır.
- **Render süresi (ölçüldü, bu oturumun sunucusunda):** 7 dakikalık uzun video yaklaşık 6-7 dakikada üretildi (ses + 21 sahne paralel + miks + QC). Oracle ARM'de (4 çekirdek) benzer, 2 çekirdekli GitHub makinesinde yaklaşık 2 kat süre beklenir.
- Kokoro TTS modeli: yaklaşık 90 MB, ilk çalıştırmada GitHub sürümlerinden indirilir. Apache-2.0 lisanslıdır.
