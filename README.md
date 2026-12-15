# Dijital Eğitim Koçu

Pilot: 14-18 yaş için fizikte **kara delikler** öğrenme haritası. Proje bağlamı ve kararlar için bkz. [CLAUDE.md](CLAUDE.md).

## Kurulum

```bash
uv sync
uv run pytest
```

## Komutlar

```bash
uv run koc order --map black_holes      # haritayı doğrula, topolojik sırayı yazdır
uv run koc site --map black_holes       # _site/index.html üret
uv run koc recommend --step 3 --why     # adım 3 için 3 video + 3 yazılı kaynak, sinyal dökümüyle
uv run koc popularity                   # yazılı kaynakların atıf verisini OpenAlex'ten güncelle (ağ gerekir)
uv run koc kgi template                 # uzman puanları için boş CSV şablonu (Davis tekniği)
uv run koc kgi report data/gold/uzman_yanitlari.csv   # kapsam geçerlik indeksi (KGİ) raporu
```

## GitHub Pages

`main` dalına her push'ta `.github/workflows/pages.yml` testleri çalıştırır, siteyi üretir ve yayınlar.
İlk kez etkinleştirmek için: depoda **Settings → Pages → Build and deployment → Source: GitHub Actions**.

## Resmî öğretim programları

Haritadaki her adım `data/curricula/*.yaml` dosyalarındaki resmî program maddelerine (`official`) dayanır.
Maddeler belgeden birebir alıntıdır, sayfa numarası ve erişim tarihi ile kaydedilir; İngilizce maddelerin Türkçesi resmî olmayan çeviridir.
Resmî programlarda karşılığı olmayan kısımlar `beyond_official` ile açıkça belirtilir. Kaynak listesi sitede `kaynaklar.html` sayfasındadır.

## Video ve okuma önerileri

Her adım için 3 video ve 3 yazılı kaynak `data/resources/black_holes.yaml` aday havuzundan seçilir.

- **Videolar** yalnızca `config/platforms.yaml` içinde kâr amacı gütmeyen ya da kamu kurumu olarak işaretli ve
  reklamsız yayıncılardan gelebilir (Khan Academy, NASA, ESO, ESA, LIGO, TÜBİTAK). Bu kural kodda denetlenir.
  Başka sitelerin oynatıcısı gömülmez.
- **Yabancı videolara Türkçe destek** (videodaki `turkish` alanı):
  - `subtitles`: Yayıncının resmî İngilizce altyazısından bizim çevirdiğimiz Türkçe altyazı
    (`data/subtitles/<id>.tr.vtt`, resmî değil). Video `izle-<id>.html` sayfasında düz bir `<video>` ile
    oynatılır. Dosya yayıncının kendi sunucusundan, yalnızca oynat'a basınca yüklenir (`preload="none"`),
    repoya kopyalanmaz.
  - `no_speech`: Konuşmasız animasyonlar aynı oynatıcıda Türkçe açıklamayla gösterilir.
  - `publisher`: Yayıncının kendi Türkçe sürümü (ör. tr.khanacademy.org).
  - `none`: Henüz Türkçe destek yok.

  Eskimiş bilgi içeren videolara `update_note` ile güncelleme notu eklenir.
- **Yazılı kaynaklar**: popüler bilim makaleleri, hakemli makaleler, derlemeler, kitaplar (konferans bildirisi türü de destekli).
- **Puan** = alaka + düzey uyumu + kaynak güveni + dil + popülerlik (ağırlıklar `config/ranking.toml`, geçici).
  Popülerlik, OpenAlex atıf sayısının yayın yılına göre yüzdeliğidir (`data/resources/black_holes.popularity.json`).
- 14-15 yaş adımlarında ileri düzey araştırma makaleleri önerilmez; aynı yayıncıdan gelen öneriler indirimli puanlanır.
- Her öneri sitede "Neden bu kaynak?" altında sinyal dökümünü gösterir.

## Uzman görüşü (Davis tekniği)

Uzman görüş formu her maddeyi dört düzeyli Davis ölçeğiyle puanlatır: 4 Uygun, 3 Hafifçe gözden geçirilmeli,
2 Ciddi olarak gözden geçirilmeli, 1 Uygun değil. Form yaklaşık 5 sayfadır ve 42 madde içerir: B harita (9),
C önerilen kaynaklar (14: her adımın 3 videosu ve 3 okuması ayrı birer madde), D Türkçe altyazı (4), E etik (5),
F kullanılabilirlik (6), G genel değerlendirme (4).

1. Boş şablon `data/gold/uzman_yanitlari.csv` dosyasındadır. Excel'de doğrudan açılır (`;` ayraçlı, UTF-8).
   Yeniden üretmek için `uv run koc kgi template --experts 3 --force` komutunu kullanın.
2. Her uzmanın kâğıt ya da çevrim içi formundaki puanları kendi sütununa (`Uzman 1`, `Uzman 2`, ...) girilir.
   Dosyaya uzman adı yazılmaz.
3. Raporu üretmek için:

   ```bash
   uv run koc kgi report data/gold/uzman_yanitlari.csv --out docs/kgi_raporu.md
   ```

Madde KGİ = 4 ya da 3 veren uzman sayısı / puanlayan uzman sayısı. 0,80 ve üstündeki madde korunur, altındaki
madde düzeltilir ya da çıkarılır (Davis, 1992). Bölüm KGİ'si madde KGİ'lerinin ortalamasıdır. 3 uzmanla
çalışılırsa bir maddenin geçerli sayılması için üç uzmanın da 4 ya da 3 vermesi gerekir.

C maddeleri adımı ve birlikte puanlanan üç kaynağın kimliğini taşır. Bu, adım başına öneri kalitesini ölçer;
nDCG@3 için gereken kaynak başına puanlar ayrı bir altın küme çalışmasıyla toplanmalıdır. C maddeleri o anki
önerilerden üretilir. Öneriler değişirse şablon ile formdaki C tablosu
birlikte yenilenmelidir.

Davis, L. L. (1992). Instrument review: Getting the most from a panel of experts. *Applied Nursing Research,
5*(4), 194-197. https://doi.org/10.1016/S0897-1897(05)80008-4
