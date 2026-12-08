"""Elimizdeki basarili Ankara yanitindan baslangic arsivi uretir."""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scraper import parse, CITIES

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "ka.json")
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

body = open(SRC, encoding="utf-8", errors="replace").read()
cards = parse(body)
print("kart:", len(cards))

archive = {}
for card in cards:
    entry = archive.setdefault(card["date"], {}).setdefault("ankara", {
        "city": "Ankara", "city_slug": "ankara", "date": card["date"],
    })
    entry["breakfast"] = {
        "items": card["items"],
        "details": card["details"],
        "calories": card["calories"],
        "item_calories": card["item_calories"],
        "source": "kykyemek",
        "source_url": "https://kykyemek.com/Menu/GetDailyMenu/Ankara",
    }

json.dump({"generated_at": "2026-12-08T19:30:00+00:00", "source": "https://kykyemek.com",
           "by_date": archive},
          open(os.path.join(OUT, "kyk_menus.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1, sort_keys=True)

json.dump({"date": "2026-12-08", "last_updated": "2026-12-08T19:30:00+00:00",
           "total_cities_with_menu": 0, "menus": {}},
          open(os.path.join(OUT, "kyk_today.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1, sort_keys=True)

json.dump([{"name": n, "slug": s, "has_today_menu": False} for _, n, s in CITIES],
          open(os.path.join(OUT, "cities.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

print("gun:", len(archive), "| dosyalar yazildi:", sorted(os.listdir(OUT)))
