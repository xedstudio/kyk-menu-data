#!/usr/bin/env python3
"""
KYK yemek listesi scraper'i — kykyemek.com

Kaynak : https://kykyemek.com/Menu/GetDailyMenu/{Il}?city={Il}&mealType={0|1}&monthShift=0
         monthShift=0 tek istekte icinde bulunulan ayin TUM gunlerini (31 kart) verir.
         mealType=false -> kahvalti, true -> aksam.

Cikti (uygulamanin MirrorMenuDataSource semasi):
  data/kyk_menus.json  {"generated_at","source","by_date":{"YYYY-MM-DD":{slug:{...}}}}
  data/kyk_today.json  {"date","last_updated","total_cities_with_menu","menus":{slug:{...}}}
  data/cities.json     [{"name","slug","has_today_menu"}]

Arsiv her calismada mevcut dosyaya EKLENIR; kismi hata eski veriyi silmez.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

BASE = "https://kykyemek.com"
SOURCE = "kykyemek"
HEADERS = {
    # Mac Chrome UA: sitenin kanitlanmis calisan scraper'i ile ayni imza
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "X-Requested-With": "XMLHttpRequest",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
    "Referer": "https://kykyemek.com/",
}

MONTHS = {
    "Ocak": 1, "Şubat": 2, "Mart": 3, "Nisan": 4, "Mayıs": 5, "Haziran": 6,
    "Temmuz": 7, "Ağustos": 8, "Eylül": 9, "Ekim": 10, "Kasım": 11, "Aralık": 12,
}

# (plaka, ad, slug) — slug uygulamanin KykCity.code degeriyle ayni
CITIES = [
    (1, "Adana", "adana"), (2, "Adıyaman", "adiyaman"), (3, "Afyonkarahisar", "afyonkarahisar"),
    (4, "Ağrı", "agri"), (5, "Amasya", "amasya"), (6, "Ankara", "ankara"),
    (7, "Antalya", "antalya"), (8, "Artvin", "artvin"), (9, "Aydın", "aydin"),
    (10, "Balıkesir", "balikesir"), (11, "Bilecik", "bilecik"), (12, "Bingöl", "bingol"),
    (13, "Bitlis", "bitlis"), (14, "Bolu", "bolu"), (15, "Burdur", "burdur"),
    (16, "Bursa", "bursa"), (17, "Çanakkale", "canakkale"), (18, "Çankırı", "cankiri"),
    (19, "Çorum", "corum"), (20, "Denizli", "denizli"), (21, "Diyarbakır", "diyarbakir"),
    (22, "Edirne", "edirne"), (23, "Elazığ", "elazig"), (24, "Erzincan", "erzincan"),
    (25, "Erzurum", "erzurum"), (26, "Eskişehir", "eskisehir"), (27, "Gaziantep", "gaziantep"),
    (28, "Giresun", "giresun"), (29, "Gümüşhane", "gumushane"), (30, "Hakkâri", "hakkari"),
    (31, "Hatay", "hatay"), (32, "Isparta", "isparta"), (33, "Mersin", "mersin"),
    (34, "İstanbul", "istanbul"), (35, "İzmir", "izmir"), (36, "Kars", "kars"),
    (37, "Kastamonu", "kastamonu"), (38, "Kayseri", "kayseri"), (39, "Kırklareli", "kirklareli"),
    (40, "Kırşehir", "kirsehir"), (41, "Kocaeli", "kocaeli"), (42, "Konya", "konya"),
    (43, "Kütahya", "kutahya"), (44, "Malatya", "malatya"), (45, "Manisa", "manisa"),
    (46, "Kahramanmaraş", "kahramanmaras"), (47, "Mardin", "mardin"), (48, "Muğla", "mugla"),
    (49, "Muş", "mus"), (50, "Nevşehir", "nevsehir"), (51, "Niğde", "nigde"),
    (52, "Ordu", "ordu"), (53, "Rize", "rize"), (54, "Sakarya", "sakarya"),
    (55, "Samsun", "samsun"), (56, "Siirt", "siirt"), (57, "Sinop", "sinop"),
    (58, "Sivas", "sivas"), (59, "Tekirdağ", "tekirdag"), (60, "Tokat", "tokat"),
    (61, "Trabzon", "trabzon"), (62, "Tunceli", "tunceli"), (63, "Şanlıurfa", "sanliurfa"),
    (64, "Uşak", "usak"), (65, "Van", "van"), (66, "Yozgat", "yozgat"),
    (67, "Zonguldak", "zonguldak"), (68, "Aksaray", "aksaray"), (69, "Bayburt", "bayburt"),
    (70, "Karaman", "karaman"), (71, "Kırıkkale", "kirikkale"), (72, "Batman", "batman"),
    (73, "Şırnak", "sirnak"), (74, "Bartın", "bartin"), (75, "Ardahan", "ardahan"),
    (76, "Iğdır", "igdir"), (77, "Yalova", "yalova"), (78, "Karabük", "karabuk"),
    (79, "Kilis", "kilis"), (80, "Osmaniye", "osmaniye"), (81, "Düzce", "duzce"),
]
BY_SLUG = {slug: (pid, name) for pid, name, slug in CITIES}
MEALS = [("breakfast", "false"), ("dinner", "true")]

TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")
ABORT_AFTER_BLOCKS = 3  # ardisik 403 -> calismayi erken bitir, arsivi koru


def log(msg: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


def clean(fragment: str) -> str:
    return WS.sub(" ", html.unescape(TAG.sub(" ", fragment))).strip()


def fetch(city: str, meal_flag: str, timeout: int = 30) -> tuple[int, str]:
    query = urllib.parse.urlencode({
        "city": city, "mealType": meal_flag, "hidePast": "false", "monthShift": "0",
    })
    url = f"{BASE}/Menu/GetDailyMenu/{urllib.parse.quote(city)}?{query}"
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}"


def fetch_with_retry(city: str, meal_flag: str, max_tries: int = 3) -> tuple[int, str]:
    for attempt in range(1, max_tries + 1):
        code, body = fetch(city, meal_flag)
        if code == 200:
            return code, body
        if code in (400, 404):
            return code, body
        if attempt == max_tries:
            return code, body
        wait = 60 * (2 ** (attempt - 1)) + random.uniform(0, 10)
        log(f"    ! HTTP {code}, {int(wait)} sn sonra tekrar ({attempt}/{max_tries})")
        time.sleep(wait)
    return code, body


def parse(body: str) -> list[dict]:
    try:
        raw = json.loads(body).get("html", "")
    except Exception:  # noqa: BLE001
        raw = body
    doc = html.unescape(raw or "")
    if "areaAll_" not in doc:
        return []

    starts = [m.start() for m in re.finditer(r'id="areaAll_\d+"', doc)]
    cards: list[dict] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(doc)
        chunk = doc[start:end]

        date_text = ""
        dm = re.search(r'class="[^"]*cardDate[^"]*"[^>]*>(.*?)</p>', chunk, re.S)
        if dm:
            date_text = clean(dm.group(1))
        iso = None
        m = re.match(r"(\d{1,2})\s+(\S+)\s+(\d{4})", date_text)
        if m and m.group(2) in MONTHS:
            iso = f"{int(m.group(3)):04d}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"

        items = [clean(f) for f in re.findall(r'class="food-main-text"[^>]*>(.*?)</p>', chunk, re.S)]
        items = [it for it in items if it and "Al Götür Menü" not in it]
        details = [clean(f) for f in re.findall(r'class="[^"]*food-detail-text[^"]*"[^>]*>(.*?)</p>', chunk, re.S)]
        details = [d for d in details if d]

        kcal = re.search(r"~(\d+)\s*kcal", chunk)
        per_dish: dict[str, int] = {}
        df = re.search(r"data-foods='(\[.*?\])'", chunk, re.S)
        if df:
            try:
                for entry in json.loads(html.unescape(df.group(1))):
                    name = (entry.get("name") or "").strip()
                    cal = entry.get("calori")
                    if name and isinstance(cal, (int, float)) and cal > 0:
                        per_dish[name] = int(cal)
            except Exception:  # noqa: BLE001
                pass

        if not iso or not items:
            continue
        cards.append({
            "date": iso,
            "items": items,
            "details": details,
            "calories": int(kcal.group(1)) if kcal else None,
            "item_calories": per_dish,
        })
    return cards


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    ap.add_argument("--delay", type=float, default=4.0, help="istekler arasi bekleme (sn)")
    ap.add_argument("--city", help="tek il slug (test)")
    ap.add_argument("--meal", choices=["breakfast", "dinner"])
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    archive_path = os.path.join(args.out, "kyk_menus.json")
    today_path = os.path.join(args.out, "kyk_today.json")
    cities_path = os.path.join(args.out, "cities.json")

    archive: dict = {}
    if os.path.exists(archive_path):
        try:
            archive = json.load(open(archive_path, encoding="utf-8")).get("by_date") or {}
            log(f"mevcut arsiv: {len(archive)} gun")
        except Exception as exc:  # noqa: BLE001
            log(f"arsiv okunamadi ({exc}); sifirdan")

    targets = list(CITIES)
    if args.city:
        if args.city not in BY_SLUG:
            log(f"bilinmeyen slug: {args.city}")
            return 2
        pid, name = BY_SLUG[args.city]
        targets = [(pid, name, args.city)]
    meals = MEALS if not args.meal else [(args.meal, "false" if args.meal == "breakfast" else "true")]

    today_iso = date.today().isoformat()
    total = len(targets) * len(meals)
    done = 0
    ok_cities: set[str] = set()
    failures: list[tuple[str, str, int]] = []
    blocked_streak = 0

    for pid, name, slug in targets:
        for meal_key, flag in meals:
            if blocked_streak >= ABORT_AFTER_BLOCKS:
                log(f"    !! {ABORT_AFTER_BLOCKS} ardisik blok; kalan {total - done} istek atlandi")
                break
            done += 1
            code, body = fetch_with_retry(name, flag)
            if code == 200:
                cards = parse(body)
                blocked_streak = 0
                if not cards:
                    log(f"[{done}/{total}] {name}/{meal_key} -> kart yok")
                    failures.append((slug, meal_key, 204))
                else:
                    for card in cards:
                        entry = archive.setdefault(card["date"], {}).setdefault(slug, {
                            "city": name, "city_slug": slug, "date": card["date"],
                        })
                        entry[meal_key] = {
                            "items": card["items"],
                            "details": card["details"],
                            "calories": card["calories"],
                            "item_calories": card["item_calories"],
                            "source": SOURCE,
                            "source_url": f"{BASE}/Menu/GetDailyMenu/{urllib.parse.quote(name)}",
                        }
                    ok_cities.add(slug)
                    log(f"[{done}/{total}] {name}/{meal_key} -> {len(cards)} gun")
            else:
                blocked_streak += 1 if code in (403, 429) else 0
                log(f"[{done}/{total}] {name}/{meal_key} -> HTTP {code}")
                failures.append((slug, meal_key, code))
            if done < total and blocked_streak < ABORT_AFTER_BLOCKS:
                time.sleep(args.delay * random.uniform(0.8, 1.25))
        if blocked_streak >= ABORT_AFTER_BLOCKS:
            break

    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(archive_path, "w", encoding="utf-8") as f:
        json.dump({"generated_at": generated, "source": BASE, "by_date": archive},
                  f, ensure_ascii=False, indent=1, sort_keys=True)

    today_entry = archive.get(today_iso, {})
    with open(today_path, "w", encoding="utf-8") as f:
        json.dump({
            "date": today_iso,
            "last_updated": generated,
            "total_cities_with_menu": len(today_entry),
            "menus": today_entry,
        }, f, ensure_ascii=False, indent=1, sort_keys=True)

    with open(cities_path, "w", encoding="utf-8") as f:
        json.dump([{"name": name, "slug": slug, "has_today_menu": slug in today_entry}
                   for _, name, slug in CITIES], f, ensure_ascii=False, indent=1)

    log("--- ozet ---")
    log(f"gun: {len(archive)} | bugun menulu il: {len(today_entry)} | basarili: {len(ok_cities)} | hata: {len(failures)}")
    if failures:
        log("hatalar: " + ", ".join(f"{s}/{m}={c}" for s, m, c in failures[:25]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
