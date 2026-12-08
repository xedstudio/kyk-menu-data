# kyk-menu-data

KYK (Kredi ve Yurtlar Kurumu) yemek listelerini **kykyemek.com**'dan çekip statik JSON olarak yayınlar.

Uygulama tarafında `MirrorMenuDataSource` şemasıyla birebir uyumludur.

## Veri dosyaları

| Dosya | İçerik |
|---|---|
| `data/kyk_menus.json` | Aylık arşiv: `by_date["YYYY-MM-DD"][slug]` |
| `data/kyk_today.json` | Bugünün menüleri: `menus[slug]` |
| `data/cities.json` | 81 il: `name`, `slug`, `has_today_menu` |

Şema örneği:

```json
{
  "by_date": {
    "2026-12-01": {
      "ankara": {
        "city": "Ankara",
        "city_slug": "ankara",
        "date": "2026-12-01",
        "breakfast": {
          "items": ["Kaşarlı Omlet", "Sosis Kızartması", "Dere Otlu Poğaça"],
          "details": ["500 ml Su", "Çeyrek Ekmek"],
          "calories": 960,
          "item_calories": {"Kaşarlı Omlet": 224, "Sosis Kızartması": 280},
          "source": "kykyemek",
          "source_url": "https://kykyemek.com/Menu/GetDailyMenu/Ankara"
        },
        "dinner": { "...": "..." }
      }
    }
  }
}
```

`meals`: `breakfast` = kahvaltı, `dinner` = akşam. `calories` kart toplamı, `item_calories` yemek başına kalori (kaynak yalnızca kahvaltıda veriyor; akşamda boş olabilir).

## Raw erişim

```
https://raw.githubusercontent.com/xedstudio/kyk-menu-data/main/data/kyk_menus.json
https://raw.githubusercontent.com/xedstudio/kyk-menu-data/main/data/kyk_today.json
https://raw.githubusercontent.com/xedstudio/kyk-menu-data/main/data/cities.json
```

## Çalışma biçimi

`.github/workflows/scrape.yml`:
- her gün **03:17 UTC** — bugünün menüsünü tazeler, arşivi biriktirir
- her ayın **1'i 04:23 UTC** — yeni ayın tamamını çeker
- elle: Actions → *scrape* → *Run workflow*

Kaynak `monthShift=0` ile **bir istekte ayın tamamını** (31 gün) döndürür; bu yüzden 81 il × 2 öğün = 162 istek tüm ayı kapsar.

Koruma: 403/429'da artan beklemeyle 3 kez tekrar denenir, 3 ardışık blok gelirse çalışma erken biter ve eldeki arşiv commit edilir. Varsayılan istek aralığı 4 sn (`--delay` ile değiştirilir).

## Yerelde çalıştırma

```bash
python scraper.py --out data --delay 10
python scraper.py --out data --city istanbul --meal breakfast   # tek il testi
```

Sadece standart kütüphane kullanır, `pip install` gerekmez.

## Not

Site kendi WAF'ı ile istek hızını sınırlıyor. Bu yüzden scraper yavaş çalışır, kısmi sonuçlarla ilerler ve arşivi asla silmez. Veri KYK tarafından yayınlanan kamuya açık menülerdir.
