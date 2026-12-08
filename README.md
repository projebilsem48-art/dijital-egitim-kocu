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
```

## GitHub Pages

`main` dalına her push'ta `.github/workflows/pages.yml` testleri çalıştırır, siteyi üretir ve yayınlar.
İlk kez etkinleştirmek için: depoda **Settings → Pages → Build and deployment → Source: GitHub Actions**.
