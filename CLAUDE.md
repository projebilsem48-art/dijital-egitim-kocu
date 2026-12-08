# Dijital Eğitim Koçu — Proje Bağlamı

Bu dosya Claude Code için proje bağlamıdır. Kararlar, kısıtlar ve ilk görevler burada. Belirsiz maddeler **[DOĞRULA]** ile işaretli; bunlara dayanan kod yazmadan önce resmî kaynaktan kontrol et.

## 1. Amaç

Uzun vadeli hedef: Bir alanı (sanat, spor, bilim…) öğrenmek isteyen kişi için şunları yapan yerel/hibrit bir yapay zekâ asistanı:
- Yaş, eğitim durumu ve bilgi düzeyini kısa ve seçenekli sorularla belirlemek
- Konunun öğrenme haritasını (kavramlar + önkoşullar) çıkarmak
- Her adım için video ve yazılı kaynak bulup basitten karmaşığa sıralamak
- Çalışma planı, hatırlatma, geri bildirim, haber ve etkinlik takibi sunmak

**Şu anki kapsam (pilot):** Yalnızca 14-18 yaş için fizikte **kara delikler** konusu.
1. Öğrenme haritası (7 adım, aşağıda)
2. Her adım için en ilgili **3 yazılı kaynak** ve **3 YouTube videosu** önermek
3. Önerileri uzman etiketli bir "altın küme"ye göre ölçmek

Hatırlatma, haber, etkinlik ve sınav takibi, TikTok ve Instagram **kapsam dışı**. Bunlar ancak Faz 4'ten sonra gelecek.

## 2. Temel kararlar ve gerekçeleri

| Karar | Gerekçe |
|---|---|
| Önce yazılı/OER hattı, video ikinci aşamada | Açık veri, düşük politika riski, olgun sinyaller |
| Video kaynağı yalnızca YouTube Data API v3 | TikTok Research API ticari/Türkiye kullanımına uygun değil. Instagram yalnızca hashtag araması sunuyor (7 günde 30 hashtag). |
| Embedding = **alaka** sinyali, kalite sinyali değil | Embedding pedagojik kaliteyi veya duygu durumunu ölçmez |
| Popülerlik düşük ağırlıklı yardımcı sinyal | Literatürde izlenme ve beğeni ile eğitim kalitesi arasındaki ilişki zayıf ve tutarsız |
| Ham atıf yerine alan × yıl yüzdeliği | Atıf oranları alana göre çok değişir (Leiden Manifestosu) |
| "Basitten karmaşığa" sırayı önkoşul grafı belirler | Belge metrikleri sırayı belirlemez |
| Ağırlıklar elle değil, etiketli veriyle öğrenilir | Önce yalnızca-embedding tabanı kurulur, sonra sinyaller tek tek eklenip katkısı ölçülür (ablation) |
| Hibrit mimari | Harita konu başına bir kez güçlü bir modelle üretilip uzman onayından geçer. Öğrenci başına çalışan kısım hafif ve yerel kalır. Öğrenci verisi cihazda tutulur (reşit olmayanlar, KVKK). |

## 3. Kısıtlar (ihlal etme)

**YouTube Data API v3** [DOĞRULA: politikalar sık değişiyor]
- Varsayılan kota: günde 10.000 birim. `search.list` pahalı (yaklaşık 100 birim), bu yüzden sonuçları önbelleğe al ve kota sayacı tut.
- Beğenmeme sayısı yok (2021'den beri). Wilson sınırı kullanılamaz, beğeni/izlenme oranı için Bayes büzmesi kullan.
- Başkalarının videolarının altyazısı resmî API'den alınamaz. Video indirme veya kazıma (scraping) **yapma**.
- API verisinden türetilmiş bileşik metrikler ve saklama süresi kısıtlıdır (başlık, açıklama ve yorumlar 30 gün içinde yenilenmeli veya silinmeli). Saklanan her YouTube kaydında `fetched_at` alanı olsun ve süresi geçenleri temizleyen bir görev yaz.
- Ürünleştirmeden önce YouTube'a danışılmalı ve hukuki görüş alınmalı.

**İçerik lisansı**
- OpenStax, kitaplarının izinsiz biçimde LLM veya üretken yapay zekâ ürünlerine alınmasına izin vermiyor. Bağlantı vermek serbest, ama metni embed edip RAG'e alma. LibreTexts kopyası CC BY 4.0 görünüyor [DOĞRULA].
- Her kaynak kaydında `license` alanı zorunlu.

**Gizlilik**
- Hedef kitle reşit değil. Öğrenci profili ve ilerleme verisi yerelde kalır, dış API'ye gönderilmez.
- Loglara kişisel veri yazma.

## 4. Veri kaynakları

| Kaynak | Ne için | Not |
|---|---|---|
| OpenAlex | Makale metadatası, atıf, kavramlar | CC0 lisanslı, snapshot indirilebilir. API anahtarı ücretsiz [DOĞRULA: kullanım limiti]. |
| Semantic Scholar | Etkili atıf, TLDR özetleri, SPECTER2 gömmeleri | API anahtarı başvurusu |
| DergiPark / TR Dizin | Türkçe akademik kaynak | Programatik erişim [DOĞRULA] |
| OER (OpenStax, LibreTexts, MIT OCW, NASA, TÜBİTAK Bilim Çocuk/Genç, Bilim ve Teknik) | Başlangıç düzeyi asıl kaynaklar | Lisanslar tek tek kontrol edilir |
| YouTube Data API v3 | Video adayları | Faz 3 |
| Kurumsal sayfalar (NASA SVS, PBS) | Transkripti hazır videolar | API'siz alaka puanlaması için. Kullanım şartlarını kontrol et. |
| MEB Astronomi ve Uzay Bilimleri programı (9-12) | Müfredat hizası | Harita doğrulaması |

## 5. Model

- **EmbeddingGemma 2** (yaklaşık 740M parametre, Apache 2.0, çok kipli, 8K bağlam). Yalnızca **metin çekirdeğini** kullan: başlık, açıklama, özet ve varsa transkript. [DOĞRULA: Hugging Face model kimliği ve sentence-transformers/Ollama desteği]
- Bilimsel metinde SPECTER2 ile A/B karşılaştırması yap.
- Türkçe başarımını kendi test kümende ölç, varsayma.
- Yeniden sıralama için küçük bir cross-encoder veya LLM kullan.
- Embedding modeli tek bir arayüzün arkasında dursun (`Embedder` protokolü). Model değiştirmek tek satır olmalı.

## 6. Sıralama hatları

**Yazılı kaynak**
1. Aday havuzu: OpenAlex + Semantic Scholar + DergiPark + OER listesi
2. Alaka: embedding kosinüs benzerliği, ardından yeniden sıralama
3. Tür/düzey sınıflandırması: `textbook | tutorial | review | primary` × `sezgisel | formüllü | ileri`
4. Kalite: normalize atıf yüzdeliği, kaynak güven puanı, güncellik, lisans
5. Uygunluk: Başlangıç düzeyinde ders kitabı ve derleme, ileri düzeyde birincil araştırma

**Video**
1. Her öğrenme adımı için LLM ile 3-5 sorgu üret, kotaya dikkat ederek ara
2. Filtre: dil, süre aralığı, lisans, kanal türü
3. Alaka: embedding + yeniden sıralama
4. Kalite: pedagojik özellikler, kanal güven puanı, düşük ağırlıklı popülerlik (videonun yaşı ve kanal büyüklüğüne göre normalize edilmiş, Bayes büzmesiyle düzeltilmiş)
5. Çeşitlilik: MMR ile üç sonucun aynı anlatımı tekrarlamasını önle
6. Türkçe kanalları öncelikli tara (ör. Bilim Genç)

**Kaynak güven puanı kritik.** Pilotta Türkçe genel aramanın ilk sonuçları çoğunlukla forum ve haber sitelerinden geldi. Alan adı tabanlı bir güven tablosu tut (`config/source_trust.yaml`): TÜBİTAK, MEB, NASA, üniversiteler ve OER yüksek; forum ve sözlükler düşük.

## 7. Değerlendirme

- Altın küme: Uzmanlar her (adım, kaynak) çiftini 1-5 arası puanlar: alaka, düzey uyumu, bilimsel doğruluk, anlaşılırlık. Form `docs/` altında.
- Ölçütler: **nDCG@3**, **Precision@3**, etiketleyici uyumu için **Cohen κ**, çalışmayan bağlantı oranı.
- Karşılaştırma tabanları: YouTube'un kendi arama sırası, yalnızca-embedding sırası, genel asistanlar (ChatGPT, Gemini, Claude) için kör karşılaştırma.
- Başarı ölçütü: Tabanları nDCG@3'te anlamlı biçimde geçmek. Geçilemiyorsa karmaşık puanlamaya gerek yok.

## 8. Fazlar

- **Faz 0:** Pilot alanı sabitle (bitti: kara delikler, 14-18 yaş). 2-3 uzman bul.
- **Faz 1:** Öğrenme haritası. Kavram + önkoşul grafı (JSON/YAML), LLM önerir, uzman doğrular. Ölçüt: uzmanlarla uyum ve kapsama.
- **Faz 2:** Yazılı/OER önerisi. Önce taban, sonra ablation. ← **ŞU AN BURADAYIZ**
- **Faz 3:** YouTube pilotu (önce uyum/denetim süreci).
- **Faz 4:** Kullanıcı çalışması: 20-30 öğrenci, 4 hafta, ön/son test, plana uyum, devam oranı.

## 9. Pilot öğrenme haritası (kara delikler)

Çekirdek yol 14-15 yaş için 1-4. adımlar, 16-18 yaş için derinleşme 5-7. adımlar.

```yaml
- id: 1
  title: Yerçekimi ve kaçış hızı
  prereq: []
  goal: "v = sqrt(2GM/R); ışığın bile kaçamaması fikrinin Newton fiziğindeki sezgisi"
- id: 2
  title: Yıldızın ölümü ve kara deliğin doğuşu
  prereq: [1]
  goal: "Çekirdek ~3 Güneş kütlesini aşarsa kara deliğe çöker; Güneş neden kara delik olmaz"
- id: 3
  title: Anatomi ve boyut
  prereq: [1, 2]
  goal: "Olay ufku, tekillik, R = 2GM/c^2 (Güneş kütlesi başına ~3 km)"
- id: 4
  title: Kara delikleri nasıl görürüz?
  prereq: [3]
  goal: "Akresyon diski, yıldız yörüngeleri (2020 Nobel), EHT görüntüsü (2019)"
- id: 5
  title: Uzay-zaman eğriliği
  prereq: [3, 4]
  level: 16-18
- id: 6
  title: Kütleçekim dalgaları
  prereq: [4]   # 5 önerilir
  goal: "LIGO, GW150914, GW190521"
- id: 7
  title: Yanılgılar ve güncel gelişmeler
  prereq: [3, 4, 5, 6]
  level: 16-18
  goal: "'Kozmik süpürge' yanılgısı; GW250114 ve Hawking alan teoremi"
```

Elle seçilmiş aday kaynaklar ve uzman formu: `docs/pilot_kara_delikler.md` (önceki çalışmadan aktarılacak).

## 10. Önerilen dizin yapısı

```
.
├── CLAUDE.md
├── pyproject.toml            # Python 3.11+, uv
├── config/
│   ├── source_trust.yaml     # alan adı → güven puanı
│   └── settings.toml         # API anahtarları ortam değişkeninden okunur
├── data/
│   ├── maps/black_holes.yaml # öğrenme haritası
│   ├── gold/                 # uzman etiketleri (CSV)
│   └── cache/                # API yanıtları (gitignore)
├── src/koc/
│   ├── maps/                 # harita yükleme, önkoşul grafı, topolojik sıralama
│   ├── sources/              # openalex.py, semantic_scholar.py, oer.py, youtube.py
│   ├── embed/                # Embedder protokolü + EmbeddingGemma uygulaması
│   ├── rank/                 # features.py, scorer.py, mmr.py
│   ├── eval/                 # ndcg, precision, kappa, link checker
│   └── cli.py                # `koc recommend --map black_holes --step 3`
├── tests/
└── docs/
```

Depolama için SQLite (+ vektör eklentisi) veya DuckDB kullan; sunucu gerektiren bir veritabanı kurma.

## 11. Çalışma kuralları

- Ağ çağrıları `sources/` modülünde yapılır ve önbelleğe alınır. Testler ağsız, fixture'larla çalışır.
- API anahtarları yalnızca ortam değişkeninden okunur, repoya girmez.
- Her öneri bir "neden bu kaynak?" açıklaması taşır: sinyallerin dökümü.
- Yeni bir sinyal eklendiğinde ablation sonucu `docs/experiments.md` dosyasına yazılır.
- Kod yorumları ve değişken adları İngilizce, kullanıcıya dönük metinler Türkçe.

## 12. İlk görevler

1. `pyproject.toml`, dizin yapısı ve boş modülleri oluştur.
2. `data/maps/black_holes.yaml` dosyasını yükle, önkoşul grafını doğrula (döngü kontrolü) ve topolojik sıra üret.
3. `Embedder` protokolünü yaz; önce küçük bir yedek modelle çalıştır, sonra EmbeddingGemma 2'yi bağla.
4. OpenAlex istemcisi: her adım için sorgu → aday listesi → önbellek.
5. Yalnızca-embedding tabanı ile adım başına ilk 3 sonucu öneren CLI.
6. `eval/`: altın küme CSV'sinden nDCG@3 ve P@3 hesapla.
