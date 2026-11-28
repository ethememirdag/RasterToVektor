"""
ADIM 1 - NAIP verisini bulma ve sadece calisma alanini (AOI) indirme
=====================================================================
Ne yapar?
  1. Calisma alanimizi (4 kose koordinati) bir kutu (bbox) olarak tanimlar.
  2. Microsoft Planetary Computer STAC katalogunda bu kutuyla kesisen
     NAIP goruntulerini arar  (STAC = uydu verileri icin "arama motoru" standardi).
  3. En guncel goruntuyu secer.
  4. Goruntu Cloud-Optimized GeoTIFF (COG) oldugu icin TUM dosyayi degil,
     sadece bizim kutumuza denk gelen pikselleri internetten okur (windowed read).
  5. Sonucu data/raw/naip_aoi.tif olarak kaydeder.

Calistirma:  PyCharm'da dosyaya sag tik -> Run   (ya da: python src/01_naip_indir.py)
"""
from pathlib import Path

import planetary_computer
import pystac_client
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

# --- 1) Calisma alani (WGS84 / EPSG:4326 derece) -----------------------------
# Verilen 4 kose noktasindan min/max alinarak kutu olusturuldu
lats = [34.1657, 34.1653, 34.1587, 34.1588]
lons = [-80.8917, -80.9004, -80.9003, -80.8910]
BBOX = (min(lons), min(lats), max(lons), max(lats))  # (batı, guney, dogu, kuzey)

# Proje kok klasoru = bu dosyanin (src/) bir ust klasoru
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "naip_aoi.tif"
OUT.parent.mkdir(parents=True, exist_ok=True)

# --- 2) STAC katalogunda arama ------------------------------------------------
catalog = pystac_client.Client.open(
    "https://planetarycomputer.microsoft.com/api/stac/v1",
    modifier=planetary_computer.sign_inplace,  # indirme linklerini imzalar (ucretsiz)
)
search = catalog.search(collections=["naip"], bbox=BBOX)
items = sorted(search.items(), key=lambda i: i.datetime, reverse=True)

print(f"Bulunan goruntu sayisi: {len(items)}")
for it in items:
    print(f"  {it.id:45s} {it.datetime.date()}  GSD={it.properties.get('gsd')} m")

if not items:
    raise SystemExit("Bu alan icin NAIP bulunamadi.")

item = items[0]  # en guncel
print(f"\nSecilen: {item.id}")

# --- 3-4) Sadece AOI penceresini oku ------------------------------------------
href = item.assets["image"].href
with rasterio.open(href) as src:
    print(f"Kaynak CRS: {src.crs}, bant sayisi: {src.count}, piksel: {src.res}")
    # Kutumuzu derece -> goruntunun kendi projeksiyonuna (UTM) cevir
    left, bottom, right, top = transform_bounds("EPSG:4326", src.crs, *BBOX)
    window = from_bounds(left, bottom, right, top, src.transform).round_offsets().round_lengths()
    data = src.read(window=window)              # (bant, satir, sutun)
    profile = src.profile.copy()
    profile.update(
        driver="GTiff",
        height=data.shape[1],
        width=data.shape[2],
        transform=src.window_transform(window),
        compress="deflate",
        tiled=True,
    )

# --- 5) Kaydet ---------------------------------------------------------------
with rasterio.open(OUT, "w", **profile) as dst:
    dst.write(data)
    dst.descriptions = ("Red", "Green", "Blue", "NIR")[: data.shape[0]]

print(f"\nKaydedildi: {OUT}")
print(f"Boyut: {data.shape[2]} x {data.shape[1]} piksel, {data.shape[0]} bant")
print(f"Dosya: {OUT.stat().st_size / 1e6:.2f} MB")
