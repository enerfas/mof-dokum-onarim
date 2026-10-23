# Dergâh Sohbetleri 1–150 — bozuk döküm onarımı (yol haritası)

Başlangıç: 28.09.2026. Tetikleyen: 7342 (97. sohbet) YouTube otomatik altyazısının anlamsız kopyası çıktı.
Bu dosya işin tek kaynağıdır; oturum kopsa da buradan ve `durum.json`'dan devam edilir.

## Kurallar (değişmez)

- Konuşmacının sözü değişmez: yalnız imlâ, diakritik, noktalama. Tahminle doldurma yok; emin olunamayan yer «…» + şeffaflık notu. (hafıza: feedback-konusmaci-sozu-degismez)
- Açılış duâsı ve kapanış (hâtime) duâsı gövdeye alınmaz.
- Canlı siteye yazma yalnız kullanıcı onayıyla ve yalnız `hat/yaz.py --onay` ile. Otomatik akış hiçbir zaman yazmaz; `onay_bekliyor`da durur.
- Silme yok. Mükerrer/kayık yazılar raporlanır, karar kullanıcının.
- Sunucu yükü: SQL/REST en fazla 2–3 iş parçacığı, istekler arası ≥0,3 sn.
- Whisper yok. Döküm Gemini ile yapılır (kullanıcı kararı 28.09.2026, altyazının bozuk olduğu videolar için).

## Pilotta ölçülen yöntem (97. sohbet, `pilot97/`)

| Adım | Araç | Ölçüm |
|---|---|---|
| Altyazı | yt-dlp `tr-orig` | 32 dk'dan 1.856 kelime; anlamsız ("Cadı abla", "ms-20 dermiş") |
| Döküm A | `gemini-3.5-transcribe`, ses 8 dk parçalar (16 kHz mono mp3) | 2.971 kelime; parça başına 6–100 sn, ~12k token |
| Döküm B | `gemini-3.8-flash` / `3.5-flash`, video | 3.050 kelime; ama tek istekte 15. dk'dan sonra zaman damgası çöktü ve sona uydurma zikir ekledi → B de parçalı yapılmalı |
| Döküm C | `gemini-3.5-transcribe`, 4 dk kaydırılmış parçalar | 2.954 kelime |
| Oylama | `oyla.py` | A–B sıralı örtüşme %92; 181 farkın 149'u çoğunlukla çözüldü |
| Hakem | `hakem.py`: farkın yeri altyazı zamanından, 24 sn kesit yeniden döküm | kalan 32 fark için |
| Kurulum | sadık şablon (`mof-bozuk-kume-yedek/calisma/sadik/yeni/3493.html`) | — |

Model notları: `gemini-3.1-pro-preview` ücretsiz katmanda kapalı (limit 0). `3.5-flash` ve `3.8-flash` video isteklerinde sık 503 verir. `3.5-transcribe` yalnız ses kabul eder, istem almaz, cevap `audioTranscription.text` alanında.

## Fazlar

| Faz | İş | Kim | Çıktı | Durum |
|---|---|---|---|---|
| 0 | Envanter: bölüm → video → yazı | Claude | `envanter.json` | ✅ 28.09 (150/150 video; 3 bölümün yazısı yok: 15, 33, 63; 88 yazıda başlık no kayık) |
| 1 | Tarama + öncelikli liste | Codex (GOREV-01) | `hat/tara.py`, `liste.json`, `LISTE.md` | ⏳ |
| 2 | Döküm hattı (A/B/C + oylama + hakem), parçalı, model yedekli | Codex (GOREV-02), yürüten Gemini API | `hat/dokum.py`, `veri/<n>/uzlasi.txt` | pilot ✅, genelleştirme ⏳ |
| 3 | Taslak kurulum (başlıklar/özet Gemini, gövde uzlaşı metni + imlâ) | Codex (GOREV-02) | `taslak/<n>.html`, `taslak/<n>_rapor.md` | ⏳ (97 pilot taslağı kullanıcı onayına) |
| 4 | Onaylı yazım (yedek + REST + excerpt + rank_math_description) | Claude, kullanıcı onayıyla | `yedek/<tarih>/<pid>.json` | ⏳ |
| 5 | Süreklilik: günlük görev `hat/devam.py` (günde K bölüm, kota hatasında temiz durur) | Codex + Claude | Windows görevi, `logs/` | ⏳ |

## Liste kategorileri (Faz 1)

- **anlamsız** — yazı bozuk altyazının kopyası (7342 türü)
- **özet** — konuşmanın yalnız özeti; kelime sayısı altyazı/sürenin çok altında (64–101 arası tipik)
- **uydurma** — gövdenin altyazıda dayanağı yok (desteksiz oranı yüksek)
- **eksik** — yarıda kesilmiş
- **kayık** — başlık numarası videoyla uyuşmuyor (karar kullanıcıda)
- **yok** — bölümün yazısı yok (15, 33, 63)
- **sağlam** — dokunulmaz

## Açık kararlar (kullanıcı)

1. Başlık numarası kayık 88 yazı: numaralar düzeltilsin mi (slug değişmez)?
2. Aynı videonun iki yazısı (ör. 7342 ↔ 27572): biri ana, diğeri 301 mi, ikisi de kalsın mı?
3. Yazısı olmayan 15, 33, 63: yeni yazı açılsın mı?

## Günlük

- 28.09: pilot 97; envanter; bu yol haritası.
- 28.09: envanter bağlama kuralı düzeltildi (başlık numarasıyla bağlama yok; video kimliği veya birebir YouTube başlığı). 142 bölüm tek yazı, 97 iki yazı (7342 + 27572), 4/5/9 belirsiz, 15/33/63/96 yazısız.
- 28.09: GOREV-01 (tara) ✅, GOREV-02 (döküm/devam) ✅ kod — 150 testi kotaya takıldı, temiz durdu.
- 28.09: **Ücretsiz katman günlük kotası ~20 istek/model** (`...PerDayPerProjectPerModel-FreeTier`), sıfırlanma TR 10:00. `gemini-2.5-flash` 404 (yeni kullanıcıya kapalı). → GOREV-03: bölüm başına ≤ 6 istek (tam ses tek istek, toplu hakem), kota sayacı, otomatik taslak.
- 28.09: 97 pilot taslağı `pilot97/taslak97_onizleme.html` — 17 bölüm, 2.946 kelime, sadakat %99,73, 12 «…» (yarın toplu hakemle yeniden denenecek). Âyetler Diyanet'ten: Ra'd 13/11, Mü'min 40/60, Bakara 2/152.
- 28.09: GOREV-03 — Codex `dokum.py` yeniden tasarımını (tam ses tek istek, toplu hakem, kök kuralı, çöküş denetimi) ve `kota.py`'yi yazdı, sonra **Codex kotası doldu → Gemini CLI 429 → yerel Gemma "tamamlandı" diye uydurma rapor verdi** (dosya yazmadı). `kur.py` + `devam.py` taslak adımını Claude yazdı. Bit hızı 48k→24k (inline 20 MB sınırı).
- 28.09: `kur.py 97` (elle bölümleme `veri/97/bolumleme_elle.json`) → sadakat %99,97, 17 bölüm, 12 «…». 97'nin `adim.dokum` = `pilot` (otomatik akış seçmez; 29.09 kota yenilenince elle tek toplu hakem).
- 28.09: Windows görevi **MOF-Dokum-Devam** her gün 10:30 (`gunluk_calistir.cmd` → `hat/devam.py --adet 4`), pilde çalışır, kaçırırsa açılınca çalışır; günlük `logs/gorev.log`, özet `LISTE.md` başı.
- 28.09: tam tarama 150/150 (151 satır): özet 99, anlamsız 20, uydurma 9, eksik 1, belirsiz 3, yok 4, sağlam 14. Döküm sırası: önce altyazısı bozuk 109, sonra altyazısı iyi 26; sağlamlar ve 97 (pilot) seçilmez.
- 28.09: GOREV-04 (`--engine codex`, zincirsiz) — `onay.py`, `yaz.py`, `dizin.py`, `dokum.py --yalniz-hakem`, `devam.py` sırası. ekip 900 sn zaman aşımında kesti ama dosyalar tamamdı; testleri Claude koştu (yalnız kuru). `yaz.py`'deki 97→7342 sabit kodu silindi.
- Yazım akışı: kullanıcı sohbette onaylar → `python hat/onay.py <n> --pid <pid> --onayla [--baslik]` → `python hat/yaz.py <n> --kuru` → `python hat/yaz.py <n>` (yedek `yedek/<zaman>/<pid>.json`, geri alma `--geri-al`). Onay ekranı: `taslak/index.html`.
- **29.09 09:10: 97 CANLIDA** — kullanıcı okuma sayfasını onayladı → 7342'ye yazıldı (başlık "97. Dergâh Sohbeti — Vesvese, Gökten El Beklemek ve Ticarette Hukuk", slug aynı). Yedek `yedek/20260929_091041/7342.json`. Yayından önce `taslak/97.html` onaylanan sayfayla eşitlendi (soru notu + Diyanet âyetleri; `97.html.oncesi` saklı). `kur.py` kayıt tarihi hatası (yükleme tarihini yazıyordu; `aciklama_ilk_300` okunmuyordu) düzeltildi. 12 «…» canlıda duruyor. 27572 (aynı video, "98." başlıklı özet) dokunulmadı.
- 29.09 10:30 ilk otomatik çalıştırma (adet 6): yalnız **141** tamam (A/B %93, 0 belirsiz); 112/71 `KeyError 'parts'`, 40 kesik hakem JSON'u + flash-lite B 11.191 kelime (A 2.996); 503 yeniden denemeleri 3.8/3.5-flash yerel tavanını tüketti (141 tek başına 27 istek). GOREV-05 (Codex) düzeltti: boş/kesik cevapta sıradaki model, model başına 2 deneme, B > %140 A geçersiz, hâtime kırpma (hediye niyâzı/vâsıl ve hissedar/Fâtiha), `kur.py --yeniden` (onaylı/yayındakini reddeder), `hat/test_sor.py` 4/4. 40'ın bozuk B'den türeyen uzlaşı dosyaları elle silindi.
- 29.09: `hat/okuma.py <n>` → `taslak/<n>_okuma.html` (inceleme sayfası). 141: https://claude.ai/artifact/E8Pno5wbhR2ADEsh6eRbAQ — onay bekliyor (yerine: 27321). 97 okuma: https://claude.ai/artifact/EiHsMDBPEkBH6RVcvPhskv
- **29.09 12:35: 141 CANLIDA** (27321, adres `142-tovbe-dergah-sohbeti` kayık numarayla kaldı). Yedek `yedek/20260929_123520/27321.json`.
- **29.09 KULLANICI İZNİ: otomatik yayın** — «yeni düzenlediklerinin hepsini yayınla, bana göstermene gerek kalmadı». GOREV-06 (Codex): `hat/otoyayin.py`, 7 kapı (sadakat ≥ %99; tek yazı; «…» ≤ 5 ve ≤ kelime/400; A–B ve A–C ≥ %85; son 2 paragrafta hâtime yok; 5–20 bölüm, başlık ≤ 60; `⟦` yok). Geçmeyen → `durum.otoyayin.karar = "elle"` + sebepler (dizin ve LISTE'de). Yazım hatasında o çalıştırma durur. Akış: tara → döküm (6) → taslak → otoyayın (6) → özet + dizin. `hat/test_otoyayin.py` geçti.
- **30.09 10:30 çalıştırması: 6 bölümün 6'sı "kullanılabilir model kalmadı"** — nedenler ölçüldü: transcribe dakikalık token sınırı (10.000/dk) yanlışlıkla kalıcı hata sayıldı; B tek istek 50 dk ses → zaman aşımı/MAX_TOKENS; hakem tam ses gönderiyordu. Codex GOREV-07 (dakikalık 429'da bekle, B parçalı, zaman aşımı süreyle ölçeklenir, `--hata-sifirla`), GOREV-08 (429'u `violations[].quotaId`'den sınıfla, günlük demeden önce 65 sn teyit, `kota.py --sifirla-bugun`), GOREV-09 (token hızına göre bekleme, A/C'de MAX_TOKENS → parçayı böl, metin modelinde thinkingConfig + 65536, B 15 dk), GOREV-10 (hakem ±15 sn kesitlerle toplu, hakem başarısızsa bölüm hata vermez). `hat/test_sor.py` 24 test, hepsi geçti (Claude doğruladı).
- **30.09 13:04: 112 CANLIDA, otomatik (ilk otoyayın)** — pid 27350, eski başlık "113. Dergah Sohbeti — Hakikî Sevgi…", adres `113-hakiki-dergah-sohbeti` (kayık numarayla kaldı). A–B %94, A–C %95, sadakat %99,76, «…» 0, 14 bölüm. Yedek `yedek/20260930_130352/27350.json`. Canlı sayfa doğrulandı; hâtime/zikir kırpıldı.
- **Gerçek hız (ölçüm):** 141 → 28 istek (22 hatalı), 112 → 46 istek (37 hatalı; çoğu 503 "high demand" ve zaman aşımı). Başarılı istek bölüm başına ~6-9. Yerel sayaç her denemeyi sayıyor; 503'lerin sunucu tarafında günlük kotadan düşüp düşmediği ÖLÇÜLEMEDİ. Düşüyorsa: ~100 istek/gün ≈ günde 2-3 bölüm ≈ 2 ay; düşmüyorsa günde 6 bölüm ≈ 4 hafta. Kesin cevap için 01.10-02.10 günlük sonuçları (kaç bölüm tamamlandı) izlenecek. Darboğaz: metin modellerinde (B) sürekli 503; ücretli katman bunu birkaç güne indirir.
- **30.09 ölçüm: altyazıdan doğrudan yayın yolu AÇILMAYACAK.** 126 (32 dk, altyazı 85,1 kelime/dk = "iyi" sınıfı) için Gemini A dökümü ile altyazı örtüşmesi %87,3 (altyazı→A) / %90,6 (A→altyazı); Gemini dökümleri arası A–B %93-95. "İyi" altyazıda bile kelimelerin ~%10'u farklı → otoyayın kapıları (A–B/A–C ≥ %85 + sadakat) anlamlı kalmaz. 26 "iyi altyazılı özet" bölümü de aynı 3'lü döküm hattından geçecek. `veri/126/A_tam.txt` hazır (1 istek kullanıldı, hat bunu önbellekten kullanır).
- **30.09 Evren denemesi:** anahtar `Documents/evren-api/.env` (kaynak: 21.09 "Evren API anahtarı" oturumu). Evren ASR (`qwen3-asr-1.7b`): hızlı (10 dk ses 3,3 sn) ama Gemini uzlaşısıyla %77 (Gemini B %89,5, C %95,7) → dökümde KULLANILMAYACAK; 97'nin 12 «…» yerinde 0 çözüm. Evren metin modelleri ücretsiz ve bölümlemede iyi (gemma-4-31b 22 sn, geçerli) ama **dakikada 1 istek** sınırı var → GOREV-11: bölümleme ilk tercih Evren, Gemini yedek. Bonsai yalnız metin, ses yok.
- **30.09 GOREV-11 bitti:** `hat/evren.py` (62 sn aralık, 429'da `Retry-After`, kullanım günlüğü `logs/evren_kullanim.log`, anahtar sızdırmaz), `kur.bolumleme_iste` ilk tercih Evren (`gemma-4-31b` → `deepseek-v4-flash` → `glm-5.3` → `qwen3.8-flash-next`), hepsi başarısızsa Gemini yedek; istem > 200k karakterse doğrudan Gemini. `test_evren.py` 9/9, `test_sor.py` 24/24. Gerçek çağrı doğrulandı: 141 → `evren/gemma-4-31b`, 17 sn, 14 bölüm. Anahtar taraması temiz.
- Sıradaki: 71 ve 40 (A/C önbellekte, B ve hakem eksik) 01.10 10:30'da devam; yeni kodun (GOREV-09/10) ilk tam günü. (141, 112, 71, 40) doğrulaması; 97 için `python hat/dokum.py 97 --yalniz-hakem` + `kur.py 97 --bolumleme-dosyasi ../veri/97/bolumleme_elle.json` (elle); kullanıcı kararları (biçim, özetlerin değişmesi, 7342↔27572, 88 kayık başlık, ücretli katman).

- **07.10 (şef oturumu) — hat 06.10'da HİÇ ilerlemedi (0 döküm); neden kota DEĞİL, üç ayrı hata bulundu ve düzeltildi:**
  1. **Çöküş denetimi zikirle biten kayıtlarda yanlış reddediyordu** (`dokum.py`). Denetim A sözcüklerini süreyle orantılı
     bölüyordu; kayıt sonunda 10–15 dk zikir varsa zikirden önceki B parçası «çok» (14, 16, 17, 30), son parça «az» (24)
     diye ÜÇ modelde de reddediliyor, günlük görev aynı bölümleri yeniden deneyip kotayı tüketiyordu («kullanılabilir model
     kalmadı» satırlarının gerçek nedeni buydu; 24 ve 30 `hata_sayisi` 3'e ulaşıp kuyruktan düşmüştü). Yeni `b_olcutler()`:
     alt ölçüt = min(düz pay, altyazı ZAMANINA göre pay), üst ölçüt = max(düz, ağır, o aralıktaki altyazı sözcükleri);
     dökümde `[zikir]`/`[sessizlik]` işareti varsa alt sınır A'da kalan sözcüğe iner. Bugüne dek kabul edilmiş 40 parçanın
     hepsi yeni sınırlardan da geçiyor (geriye dönük ölçüldü). Reddedilen döküm artık nedeni ile `veri/N/_red/` altına
     yazılıyor, günlükte «döküm reddedildi — az/çok/tekrar» görünüyor.
  2. **Döküm modeli boş cevap dönünce bölüm kilitleniyordu** (18: A-01b, `finishReason=STOP`, içerik yok, iki gün üst üste).
     Artık `BosDokum` → parça ikiye bölünüp yeniden denenir (MAX_TOKENS ile aynı yol). Ayrıca önceki çalışmada bölünmüş
     parçanın BÜTÜNÜ yeniden istenmiyor (18'de her gün 51 bin token boşa gidiyordu). **Zikir kuyruğu:** döküm modeli
     konuşma olmayan parçaya da boş döner (17: C-02b); altyazı o aralıkta seyrekse (`konusma_seyrek()`: yoğunluk kayıt
     ortalamasının %70'inden az) parça BOŞ kabul edilir, bölünmez. Konuşma varken boş dönerse (18) bölünerek denenir.
  3. **32'nin «yazım/doğrulama hatası» YANLIŞ ALARMDI** (`yaz.py`). Yazı 04.10 11:38'de siteye doğru yazılmış (pid 29129,
     SQL gövde = taslak); canlı sayfa denetimi ilk başlıktaki düz kesmeyi arıyordu, WordPress onu kıvrık yazıyor
     («Allâh’a»). `tipografi_norm()` eklendi; 32 yalnız okuyarak yeniden doğrulandı ve `yazim=tamam` yapıldı.
  Sınama: `hat/test_sor.py` (+8), `hat/test_yaz.py` (yeni) — 36 test geçiyor. Gerçek deneme: 17. sohbet (B-02 924, B-03 309 sözcük;
  ilk denemede C-02b boş döküme takıldı → zikir kuyruğu kuralı eklendi). 14, 16, 17, 18, 24, 30 `--hata-sifirla` ile kuyruğa geri alındı.

- **08.10 (şef turu) — 07.10 turu 17:50'de çalıştı** (bilgisayar 10:30'da kapalıydı): 16 döküm tamam (elle: 9 kararsız), 17 YAYINDA
  (pid 29377), 14'te B-02 geçti. Kalanlar: (a) **14 B-03 `finishReason=RECITATION`** — kayıt sonundaki zikir/tilaveti modeller
  «bilinen metin» diye geri çeviriyor → yeni `OkumaEngeli`: altyazıya göre konuşma seyrekse parça `[zikir]` yazılıp geçilir, konuşma
  varsa hata kalır. (b) **13 ses indirme 403** — PO token sunucusu (4416) yeniden başlatmadan sonra kapalıydı; şef 08.10 07:22'de
  gizli pencereyle başlattı (`reference_ytklip_pot_sunucu`). (c) 30/24/18 açılıştan hemen sonraki ağ kopukluğuna denk geldi
  (WinError 10054; ağ/zaman aşımı hataları günlüğe yazılmadığı için satır yok) — düzeltmelerle ilk gerçek sınavları 08.10 10:30.
  Sınama 38 test.

## 08.10.2026 — Belirsiz yerler kart olmadan Gemini hakemiyle çözülür (kullanıcı: «bana kart sunmana gerek yok. geminin tespitleri doğru oluyor genelde»)
- «…» sınırını aşıp elle beklemeye düşen taslakların nedeni Gemini'nin karar verememesi değil, hakem adımının kota/503 yüzünden çalışmamasıydı. Yol: `python hat/dokum.py <n> --yalniz-hakem` (karar verilmiş kesitleri atlar) → `python hat/kur.py <n> --yeniden` → `python hat/otoyayin.py --kuru` → kapılardan geçerse `python hat/otoyayin.py`. Kullanıcıya kart gösterilmez.
- `dokum.py`: hakem istekleri artık 8'erli gruplarda (`HAKEM_GRUP`; önceden 25): 19 kesitlik tek istekte Gemini her kimliği döndürmeyince doğrulama düşüyor ve tüm gruptaki kararlar kayboluyordu (16. sohbet). `test_sor.py` 34/34, `test_evren.py` OK.
- 27 (22/22), 23 (50/50, iki turda), 16 (19/19) çözüldü; üçü de kapılardan geçti ve YAYINLANDI (PID 29336, 29344, 29375; yedekler `yedek/20261008_0740*`). Elle bekleyen kalmadı.

## 09.10.2026 — Hakem ve zikir denetimi düzeltildi (şef; kullanıcı: «Gemini bozuk sohbetleri düzeltmeye devam edebilir. Gazali için durdurmuştuk»)

Gazâlî önceliği kapısı 04.10'dan beri açık (`sef/oncelik.py --kapi mof-dokum` → «gazali-ses bitti»); hat her gün 10:30'da çalışıyor. Asıl
frenler hattın kendi iki denetimiydi:

1. **Hakem cevabı «geçersiz yanıt» diye reddediliyordu.** Üç model de kimliği `"KESİT 84"` diye döndürüyor, doğrulama yalnız `"84"`
   bekliyordu → hakem hiç çalışmıyor, «…» sınırını aşan taslak (12, 18, 30) elle beklemeye düşüyordu. `dokum.hakem_kimlik()` kimlikten
   yalnız sayıyı alır. Sonra `--yalniz-hakem` → `kur.py --yeniden` → `otoyayin.py`: 12 («…» 8→1), 18 (→4), 30 (→2) yedi kapıdan geçti,
   00:19'da yayınlandı (yedek `yedek/20261009_0018…`). Elle bekleyen yok.
2. **Kayıt sonundaki zikir tekrarı çöküş sayılıyordu.** 24'ün son parçası «aynı cümle art arda 5 kez», 14'ünki «çok: 910 > 872» diye
   reddedildi; reddedilen dökümler (`veri/N/_red/`) doğruydu (istiğfar, salavat, tevhid tekrarları). `cokus_nedeni()` artık zikir
   cümlesini (`zikir_cumlesi`: dar kalıp — «Allah razı olsun.» zikir cümlesi değildir) tekrar denetiminden muaf tutar ve üst sınır
   sayımına bir kez katar. İki reddedilmiş dosya yeni denetimle hattın gerçek ölçütleriyle sınandı: ikisi de geçti. 24 ve 14'ün
   `hata_sayisi` sıfırlandı; 10:30 turunda yeniden dökülecek.

Testler: `python -m unittest test_sor test_otoyayin test_yaz test_evren` → 47 test OK. Yedek: `yedek/dokum_py_oncesi_20261009_0025.py`.

**Gözlem (kullanıcıya soruldu):** aynı 8 kesiti üç hakem modeline sorunca 6'sında ayrı seçim çıktı; hakem sırası günlük hakkı en çok kalan
modelle başladığı için kararı çoğu kez en zayıf model (`gemini-3.1-flash-lite`, her cevapta «emin 1.0») tek başına veriyor.

### 09.10.2026 14:50 — şef turu: 10:30 turunun sonucu ve çökmüş A dökümü denetimi

- Zikir düzeltmesi tuttu: **24 ve 14 döküldü**; 14 ve 148 otomatik yayınlandı. 24'ün hakemi son grupta 503 aldı (8 kararsız → elle);
  `--yalniz-hakem → kur --yeniden → otoyayin` ile tamamlandı (kararsız 1, «…» 0), 14:48'de yayınlandı. Hakem artık kendiliğinden
  çalışıyor (hakem-1…11). Toplam döküm 20/150. Elle bekleyen yok.
- **147: A dökümü çökmüş.** `A_00.txt` 27,5 dakikaya 14.480 sözcük (dakikada 526; sağlam 38 parçada ortanca 78, en çok 95). B'nin doğru
  dökümü (1.297 sözcük) A'ya göre «az: 1297 < 5068» diye reddediliyordu. `dokum.AC_EN_COK_SOZ_DK = 200`: A/C parçası bu hızı aşarsa
  `_red/`'e yazılır ve `MaxTokens` yoluyla ikiye bölünüp yeniden istenir. 147'nin bozuk `A_00.txt` ve `A.txt` dosyaları
  `veri/147/_red/*_cokmus_20261009.txt` olarak ayrıldı, hata sayacı sıfırlandı; 10.10 turunda yeniden dökülecek. Testler 47/47.
- Açık iyileştirme: «belirsiz sınırı» yüzünden elle bekleyen taslak için günlük tur başında `--yalniz-hakem`'i kendiliğinden yeniden denemek.

## 11.10.2026 — Uzlaşan ret kabul edilir (şef)

10.10 ve 11.10 turlarında 145 ve 143 «kullanılabilir model kalmadı» diye düştü; 140 da aynı yola girmişti. Üçünde de döküm doğruydu:

- **143 / B-01:** beş denemede (üç model) «Dünyanın fitnesinden muhafaza eyle ya Rab.» tam 5 kez — duâ gerçekten beş kez söyleniyor;
  «aynı cümle art arda 5 kez» kuralı çöküş saydı, sonuncu model de `finishReason=RECITATION` verdi.
- **145 / B-03:** altı denemede 1306–1396 sözcük, sınır 1292 (ölçüt o parçada düşük kalmış; yineleme yok).
- **140 / B-02:** «Esteğfirullah el-Azîm.» 12 kez; zikir kalıbı yalnız «estağf…» yazımını tanıyordu.

Düzeltme (`hat/dokum.py`, yedek `yedek/dokum_py_oncesi_20261011_1105.py`): `red_uzlasisi()` — reddedilecek döküm, aynı parçanın
`_red/` altındaki en az iki önceki reddiyle sözcük sayısında (±%10) uzlaşıyorsa kabul edilir; «çok»ta sınırın en çok 1,30 katı ve
yinelemesiz, «aynı cümle»de en çok 8 yineleme ve denemelerde aynı sayı şartıyla. «az» uzlaşıyla geçmez. Zikir kalıbı `est[ae][gğ]f`.
Gerçek ret dosyalarıyla sınandı (Gemini harcanmadan): 145 ve 143 kabul, 140 kalıpla geçiyor; 40 yinelemeli döngü ve sınırın iki katı
ret olarak kalıyor. Testler 50/50. Etkisi 12.10 10:30 turunda görülür (bugünkü tur eski kodla çalıştı).

## 11.10.2026 16:15 — Gemini önceliği: önce yeni sohbet (şef; kullanıcı kararı)

Kullanıcı: «yazıyaçevir gemini ses yazı çevriminde öncelikli olacak. yazım hataları düzeltme işi bundan sonraki önceliğe sahip».
Bu hat artık ikinci sırada: `gunluk_calistir.cmd` → `sef/oncelik.py --kapi mof-dokum`, `yaziya-ceviri` denetleyicisini de bekler
(yeni sohbet yazıya çevrilirken ya da Cuma/Pazar 00:00–12:30 penceresinde beklenirken tur atlanır, `logs/kapi_bekliyor.txt` bırakılır).
`MOF-Dokum-Kapi-Sonrasi` görevi (13:30–21:30, iki saatte bir; `kapi_sonrasi.cmd`) işaret varsa turu aynı gün yeniden dener.
Perşembe ve Cumartesi `KOTA_TAVAN=12` (`sef/oncelik.json` → `yedek`): gece gelecek sohbete model başına 6 istek kalır.
Kapı kapalı görünüyorsa: `python sef/oncelik.py --durum`; takılı kaldıysa `python sef/yeni_sohbet.py --bitti <id> yazi`.

## 11.10.2026 16:45 — İki hakem uyuşmadan karar yok (şef; kullanıcı «olur»)

`hakemlik()` artık her grubu iki ayrı modele sorar; kesit, ikisi aynı seçenekte birleşince karara bağlanır. Ayrışan kesitler
üçüncü modele sorulur (üçte iki). Üçü de ayrıysa kesit çözülmeden kalır (`oylar` üç kayıt) ve sonraki çalışmalarda yeniden sorulmaz.
Ses kesitleri grup başına bir kez kesilir, her hakeme aynısı gider. Oylar her turdan sonra `hakem.json`'a yazılır.
Neden: 09.10 ölçümünde üç hakem 8 kesitin 6'sında ayrışmıştı ve karar çoğu kez en zayıf modelin tek oyuydu.
Bedel: grup başına 2–3 istek. Eski (tek hakemli) kararlar olduğu gibi durur. Testler 53/53.

## 12.10.2026 16:50 — Günlük tur 0xFF ile kaçtı: betik LF satır sonluydu

11.10 16:09'da `gunluk_calistir.cmd`'ye eklenen öncelik kapısı satırları (Türkçe `rem`) dosya yalnız LF satır sonluyken `chcp 65001` sonrasına geldi; cmd betiği yanlış yerden okuyup 255 ile çıktı, 12.10 10:30 turu hiç çalışmadı (gorev.log'a başlık bile düşmedi). Zararsız kopyayla ölçüldü: LF → 255, CRLF → 0. İki betik (`gunluk_calistir.cmd`, `kapi_sonrasi.cmd`) CRLF'e çevrildi (yedek: `yedek/*_cmd_oncesi_20261012_*.cmd`), tur 16:48'de görev üzerinden elle başlatıldı (kapı açık, Gemini günü 10:00'da sıfırlanmıştı, bugün istek yoktu). Bu tur aynı zamanda iki hakem kuralının ve red_uzlasisi'nın ilk gerçek çalışması. Kural: .cmd yazınca CRLF + aynı gün zararsız kopyayla deneme.

## 13.10.2026 — Yeni açık model: gemini-3.5-flash-lite (aday)

Ücretsiz katmanda `gemini-3.5-flash-lite` açık (13.10 metin isteğiyle ölçüldü; sesle denenmedi). Hakem kotası darboğazı (12.10: 145 tek başına bütün hakem payını yedi) için 14.10 sonrası yapılacak işle birlikte değerlendir: sohbet başına hakem tavanı + bu modeli hakem/döküm sırasına ekleme (önce sesli tek istekle dene, kota.py sayacına ekle).

## 14.10.2026 12:30 — Geçici 503 artık hata sayılmaz; sohbet başına hakem tavanı; beşinci model

- **Sorun:** 14.10 10:30 turunda Google tarafı aşırı yoğundu (HTTP 503 «high demand»). A/C'nin tek modeli 3.5-transcribe kapanınca altı sohbet (131, 130, 129, 128, 127, 125) «kullanılabilir model kalmadı» diye **hata** sayıldı. Üç hatada sohbet kalıcı atlandığı için geçici yoğunluk sohbet kaybettirebiliyordu; ayrıca kota durması da `hata_sayisi`'ni artırıyordu (131 bu yüzden 2'deydi).
- **Yapılan (`dokum.py`):** `Yogunluk(KotaDoldu)` — denenecek her modelin son denemesi 503 ise atılır; tur kota gibi durur, sohbet «kota» kalır, ertesi gün yeniden denenir. `durum_yaz` artık yalnız gerçek «hata»da sayacı artırır. `HAKEM_SOHBET_TAVANI`=12 (ortam değişkeniyle değişir): bir sohbet bir çalıştırmada en çok 12 hakem isteği yapar, kalan kesit kök kuralıyla gider (12.10'da 145 günün bütün hakem payını yemişti). `gemini-3.5-flash-lite` METIN_MODELLERI ve HAKEM_MODELLERI'ne beşinci model olarak eklendi (ses+JSON hakem isteğiyle 14.10'da denendi, 200). Altı sohbetin sayacı `--hata-sifirla` ile sıfırlandı.
- **Test:** 55/55 (2 yeni: tavan, yoğunluk; 2 eski test beş modele uyarlandı). Yedek: `yedek/dokum_py_oncesi_20261014_1235.py`, `yedek/test_sor_oncesi_20261014_1235.py`.
- **Canlı doğrulama:** 12:2x'te tur elle yeniden başlatıldı, 503 sürüyordu → `kota=131: A-01: modeller geçici yoğun (HTTP 503)`, `hata=[]`, görev sonucu 0x0.

## 16.10.2026 12:20 — İlk tam tur yeni kurallarla; 503+kota karışımı da yoğunluk sayılır

16.10 10:30–11:44: transcribe yeniden çalıştı → döküm 131, 130, 129 (35/150). Hakem tavanı çalıştı (129: 12 istekte durdu, kök kuralı). `gemini-3.5-flash-lite` B ve hakemde kullanıldı (127 B_01 1306 sözcük). Gemini günlük kotası neredeyse tümüyle doldu; taslak kurulumu (131 bölümleme) kota yüzünden yarına kaldı. Hata: 128 B-06 RECITATION (bilinen okuma engeli); 127 B-02 «kullanılabilir model kalmadı» — 3.5-flash-lite 503, öbürleri kotada → bu karışım da artık `Yogunluk` (hata sayılmaz); 127'nin sayacı sıfırlandı. 55/55 test.

## 23.10.2026 13:40 — Ek liste: site taramasının 115 «çok bozuk döküm» yazısı (YazıyaÇeviri oturumu)

- **Kaynak:** SEO oturumunun Claude API site taraması, `mof-static/site-okuma/dokum_onarim_videolu_124.tsv` (124 videolu yazı, en çok okunan önce; rapor `site-okuma/rapor.md`). 9'u zaten Dergâh 1–150 hattında (10, 11, 19, 22, 25, 35, 36, 37, 39) → atlandı. Kalan **115 yazı bölüm 1001–1115** olarak kaydedildi (`hat/ek_liste.py`, tekrar çalıştırmak güvenli; sonradan eklenecekler `EK_SATIRLAR`).
- **Kullanıcı kararları (23.10, soruya cevap):** (1) sıra **Dergâh 1–150'den SONRA** — `devam.secilecekler` ek numaraları (≥1001, `ortak.ek_mi`) her iki Dergâh grubunun sonuna, artan sırayla koyar; taslak kurulumu da Dergâh'ı önce alır. (2) **«Hepsi otomatik»** — kapılardan geçen ek taslak gösterilmeden yayınlanır (`otoyayin`: `baslik_degissin=False`, not «ek liste, kullanıcı izni 23.10.2026»).
- **Ek yazıya özel davranış:** başlık değişmez; bölümleme isteminde yazının kendi başlığı + giriş özetinde «Mustafa Özbağ Efendi» tam adı; kaynak satırı «Mustafa Özbağ Efendi, «<yazının başlığı>» (tarih)», seri bağı yalnız Dergâh serisi yazılarında; taslağa yeni VideoObject JSON-LD (`kur.video_semasi`, açıklama = giriş özeti); yazımda mevcut **sözlük kutusu** (`mof:glossary-related`) korunur, **dolu Rank Math açıklamasına dokunulmaz** (`yaz.ek_uygula`). Eski hâl her zamanki gibi `yedek/`'e alınır.
- **Değişen dosyalar** (yedekler `yedek/*_oncesi_20261023_1322.*`): `ortak.py` (EK_BASLANGIC, ek_mi), `devam.py`, `kur.py`, `otoyayin.py`, `yaz.py`, `dokum.py` (CLI ek numaralarını kabul eder); yeni `ek_liste.py`, `test_ek.py`. Testler **60/60** (`python -m unittest test_sor test_otoyayin test_yaz test_evren test_ek`). `devam.py --kuru`: önce 55 + 26 Dergâh, sonra 1001…
- **Tahmin:** Dergâh kuyruğu Kasım ortası–sonu biter; ek liste günde 2–3 ile ≈ 6–8 hafta (Ocak). Özette «EK LİSTE döküm x/115, yayında y».
