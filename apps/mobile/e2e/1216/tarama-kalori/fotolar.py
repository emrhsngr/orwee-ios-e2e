"""
QA 1216 tarama-kalori — the real photos of the scan checks, fetched from Wikimedia Commons (free licences, checked via
the Commons API on 18 Ara 2026). Not committed (no binaries in git): downloaded to .tmp/fotolar-1216/.

  python apps/mobile/e2e/1216/tarama-kalori/fotolar.py
"""
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
DEST = ROOT / '.tmp' / 'fotolar-1216'
T = 'https://thumb.wikimedia.org/wikipedia/commons/thumb/'
FOTOLAR = {
    # tabak (bowl): Amy's lentil vegetable soup — CC0
    'mercimek-corbasi.jpg': T + 'e/e6/Amy%27s_lentil_vegetable_soup.jpg/1280px-Amy%27s_lentil_vegetable_soup.jpg',
    # tabak: Caesar Salad - Nando's 2026-10-11 — CC0
    'salata-sezar.jpg': T + 'a/a3/Caesar_Salad_-_Nando%27s_2026-10-11.jpg/1280px-Caesar_Salad_-_Nando%27s_2026-10-11.jpg',
    # karışık tabak + içecek: Swedish Caesar Salad, Tiramisu, tea - IKEA Southampton — CC0
    'karisik-ikea.jpg': T + 'b/b4/Swedish_Caesar_Salad%2C_Tiramisu%2C_tea_-_IKEA_Southampton_2026-03-17.jpg/1280px-Swedish_Caesar_Salad%2C_Tiramisu%2C_tea_-_IKEA_Southampton_2026-03-17.jpg',
    # içecek: Orange juice 1 edit1 — public domain (USDA)
    'portakal-suyu.jpg': T + '6/67/Orange_juice_1_edit1.jpg/1280px-Orange_juice_1_edit1.jpg',
    # paketli ürün ön yüzü: Hershey's Milk Chocolate wrapper (2012-2015) — public domain
    'cikolata-ambalaj.png': 'https://upload.wikimedia.org/wikipedia/commons/1/1b/Hershey%27s_Milk_Chocolate_wrapper_%282012-2015%29.png',
    # yedek tabaklar: Spaghetti Brighton - Napoli Restaurant 2024-10-31 — CC0; Fruity tutty pancakes — CC0
    'spagetti.jpg': T + '7/78/Spaghetti_Brighton_-_Napoli_Restaurant_2024-10-31.jpg/1280px-Spaghetti_Brighton_-_Napoli_Restaurant_2024-10-31.jpg',
    'pankek.jpg': T + '7/7c/Fruity_tutty_pancakes_-_The_Orchard_Cafe_2026-08-07.jpg/1280px-Fruity_tutty_pancakes_-_The_Orchard_Cafe_2026-08-07.jpg',
    # yemek olmayan: Left side of Flying Pigeon (bicycle) — CC BY 2.0
    'bisiklet.jpg': T + '4/41/Left_side_of_Flying_Pigeon.jpg/1280px-Left_side_of_Flying_Pigeon.jpg',
}

DEST.mkdir(parents=True, exist_ok=True)
for name, url in FOTOLAR.items():
    out = DEST / name
    if out.exists() and out.stat().st_size > 10000:
        continue
    req = urllib.request.Request(url, headers={'User-Agent': 'qa-photo-fetch/1.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        out.write_bytes(r.read())
    print(name, out.stat().st_size)
    time.sleep(2)
print(DEST)
