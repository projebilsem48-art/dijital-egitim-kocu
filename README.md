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
