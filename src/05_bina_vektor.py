"""
ADIM A5 - Bina maskesini VEKTORE (poligon) cevirme
==================================================
Tezin cekirdek adimi: raster -> vektor.

Girdi : data/processed/bina_etiket.tif  (her binanin bir numarasi var: 1..N)
Cikti : outputs/vectors/binalar.gpkg   (GeoPackage, 3 katman)
          binalar_ham   -> piksel kenarlarini takip eden "merdiven" poligonlar
          binalar_sade  -> Douglas-Peucker ile sadelestirilmis
          binalar       -> NIHAI: duzenlestirilmis (dikdortgen ya da sade) + oznitelikler
        outputs/figures/a5_1_vektorlestirme_adimlari.png
        outputs/figures/a5_2_binalar.png

Adimlar ve nedenleri:
  1. rasterio.features.shapes : Ayni degere sahip bitisik pikselleri bir poligonun
     icine alir. Koordinatlari raster'in transform'u ile METRE'ye cevirir.
     Sonuc: piksel kenarlarini takip eden, tirtikli (merdiven) poligonlar.
  2. Douglas-Peucker (shapely simplify): Bir cizgide, kendisinden "tolerans"
     kadar sapmayan ara noktalari siler. Yuzlerce kose -> birkac kose.
  3. Duzenlestirme: Gercek binalar dik acili. Poligona oturan en kucuk dondurulmus
     dikdortgen (minimum_rotated_rectangle) poligona yeterince benziyorsa
     (IoU yuksekse) dikdortgen kullanilir; L-bina gibi karmasik sekillerde
     sadelestirilmis poligon korunur.

GeoPackage nedir? Tek dosyalik bir SQLite veritabani. Icindeki katmanlar birer
TABLO; geometriler bir sutun. Yani SQL ile sorgulanabilir (en altta ornek var).
"""
import sqlite3
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parent.parent

# YONTEM SECIMI (B3) - aciklamasi 04_maske_temizleme.py'de. Kisaca:
#   "kural" veya "rf"; parametre verilmezse "rf".
YONTEM = sys.argv[1] if len(sys.argv) > 1 else "rf"
if YONTEM not in ("kural", "rf", "sam"):
    raise SystemExit(f"HATA: bilinmeyen yontem '{YONTEM}'. kural / rf / sam olmali.")
GIRDI = ROOT / "data" / "processed" / YONTEM / "bina_etiket.tif"
GIRDI_RGB = ROOT / "data" / "raw" / "naip_aoi.tif"
CIKTI = ROOT / "outputs" / "vectors" / YONTEM / "binalar.gpkg"   # vectors/rf/binalar.gpkg
FIG = ROOT / "outputs" / "figures"
EK = "" if YONTEM == "kural" else f"_{YONTEM}"                  # gorsel adi eki
print(f">>> YONTEM = {YONTEM}\n")
CIKTI.parent.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# PARAMETRELER (metre)
# ---------------------------------------------------------------------------
SADE_TOLERANS_M = 0.75   # Douglas-Peucker: bundan az sapan koseler silinir (~2.5 piksel)
DIKDORTGEN_IOU_MIN = 0.80  # dikdortgen ile poligonun ortusmesi bundan buyukse -> dikdortgen kullan
MIN_ALAN_M2 = 30         # vektorlestirmeden sonra da kucukleri ele


def gorsel_kaydet(yol, **kwargs):
    """PNG'yi kaydeder. Dosya o an baska bir programda acik/kilitliyse
    (resim goruntuleyici, PyCharm onizleme, antivirus taramasi) script
    COKMEZ; uyari verip devam eder. Vektor ciktisi zaten kaydedilmis olur."""
    try:
        plt.savefig(yol, **kwargs)
    except OSError as hata:
        print(f"UYARI: {yol.name} kaydedilemedi ({hata.strerror}). "
              f"Dosya baska bir programda acik olabilir; kapatip tekrar calistir.")

# ---------------------------------------------------------------------------
# 1) Raster -> poligon
# ---------------------------------------------------------------------------
with rasterio.open(GIRDI) as src:
    etiket = src.read(1)
    transform = src.transform
    crs = src.crs

# shapes() bir "uretec" (generator) dondurur: her eleman (geojson_geometri, deger)
#   mask=etiket > 0  -> sadece bina piksellerini isle (0 = bina degil)
#   connectivity=4   -> sadece yan yana pikseller ayni poligona girer (A4 ile tutarli)
kayitlar = [
    {"bina_id": int(deger), "geometry": shape(geom)}
    for geom, deger in shapes(etiket, mask=etiket > 0, connectivity=4, transform=transform)
]
ham = gpd.GeoDataFrame(kayitlar, crs=crs)

# Ayni bina_id'den birden fazla parca cikabilir (kopuk pikseller) -> tek kayitta birlestir.
# SQL karsiligi: SELECT bina_id, ST_Union(geom) FROM ... GROUP BY bina_id
ham = ham.dissolve(by="bina_id", as_index=False)
print(f"1) Ham poligon sayisi      : {len(ham)}")
print(f"   Ortalama kose sayisi    : {ham.geometry.count_coordinates().mean():.0f}")

# ---------------------------------------------------------------------------
# 2) Douglas-Peucker sadelestirme
# ---------------------------------------------------------------------------
sade = ham.copy()
sade["geometry"] = sade.geometry.simplify(SADE_TOLERANS_M, preserve_topology=True)
# simplify bazen MultiPolygon parcalari birakir; buffer(0) gecersiz geometriyi onarir
sade["geometry"] = sade.geometry.buffer(0)
print(f"2) Sadelestirme sonrasi ortalama kose sayisi: "
      f"{sade.geometry.count_coordinates().mean():.0f}")

# ---------------------------------------------------------------------------
# 3) Duzenlestirme (dikdortgenlestirme)
# ---------------------------------------------------------------------------
dikdortgen = sade.geometry.minimum_rotated_rectangle()

# IoU (Intersection over Union) = kesisim alani / birlesim alani. 1 = birebir ayni.
kesisim = sade.geometry.intersection(dikdortgen).area
birlesim = sade.geometry.union(dikdortgen).area
iou = kesisim / birlesim

final = sade.copy()
dikdortgen_mi = iou >= DIKDORTGEN_IOU_MIN
final.loc[dikdortgen_mi, "geometry"] = dikdortgen[dikdortgen_mi]
final["sekil"] = np.where(dikdortgen_mi, "dikdortgen", "karmasik")
print(f"3) Dikdortgene cevrilen    : {dikdortgen_mi.sum()} / {len(final)} "
      f"(%{dikdortgen_mi.mean() * 100:.0f})")

# ---------------------------------------------------------------------------
# 4) Oznitelikler (attribute) - tezde istatistik ve filtre icin
# ---------------------------------------------------------------------------
final["alan_m2"] = final.geometry.area.round(1)
final["cevre_m"] = final.geometry.length.round(1)
# Kompaktlik (Polsby-Popper) = 4*pi*Alan / Cevre^2  -> daire = 1, kare ~0.785, ince uzun -> 0'a yakin
final["kompaktlik"] = (4 * np.pi * final.alan_m2 / final.cevre_m ** 2).round(3)
final["dikdortgen_iou"] = iou.round(3)
final["kose_sayisi"] = final.geometry.count_coordinates() - 1   # kapanis noktasi tekrar sayilmaz
final["yontem"] = YONTEM     # tabloda hangi yontemle uretildigi yazsin (karsilastirmada lazim)

final = final[final.alan_m2 >= MIN_ALAN_M2].reset_index(drop=True)
final["bina_id"] = np.arange(1, len(final) + 1)
print(f"4) Nihai bina sayisi       : {len(final)}")
print(final[["alan_m2", "cevre_m", "kompaktlik", "kose_sayisi"]].describe().round(1).to_string())

# ---------------------------------------------------------------------------
# 5) GeoPackage'a yaz (3 katman, ayni dosya)
# ---------------------------------------------------------------------------
if CIKTI.exists():
    try:
        CIKTI.unlink()      # her calistirmada temiz dosya
    except PermissionError:
        raise SystemExit(f"\nHATA: {CIKTI.name} baska bir programda acik (QGIS / Global Mapper?).\n"
                         f"Dosyayi o programda kapatip scripti tekrar calistir.")
ham.to_file(CIKTI, layer="binalar_ham", driver="GPKG")
sade.to_file(CIKTI, layer="binalar_sade", driver="GPKG")
final.to_file(CIKTI, layer="binalar", driver="GPKG")
print(f"\nKaydedildi: {CIKTI}")

# ---------------------------------------------------------------------------
# 6) SQL ile sorgulama ornegi - GeoPackage aslinda bir SQLite veritabani!
# ---------------------------------------------------------------------------
with sqlite3.connect(CIKTI) as db:
    print("\n=== SQL: sekil tipine gore ozet ===")
    sorgu = """
        SELECT sekil,
               COUNT(*)                AS adet,
               ROUND(AVG(alan_m2), 0)  AS ort_alan_m2,
               ROUND(SUM(alan_m2) / 10000.0, 2) AS toplam_ha
        FROM binalar
        GROUP BY sekil
        ORDER BY adet DESC
    """
    for satir in db.execute(sorgu):
        print("  ", satir)

# ---------------------------------------------------------------------------
# 7) Gorseller
# ---------------------------------------------------------------------------
with rasterio.open(GIRDI_RGB) as src:
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)
    b = src.bounds
kapsam = (b.left, b.right, b.bottom, b.top)   # imshow'u harita koordinatina oturt

# Yakin plan: 90 m x 90 m pencere (A2/A3'teki ayni yer)
x0, y0 = transform * (1050, 1000)               # (sutun, satir) -> (x, y) metre
pencere = (x0, x0 + 90, y0 - 90, y0)

fig, ax = plt.subplots(1, 3, figsize=(20, 7))
for a, (gdf, baslik, renk) in zip(ax, [
    (ham, "1. Ham (piksel kenari)", "yellow"),
    (sade, f"2. Douglas-Peucker ({SADE_TOLERANS_M} m)", "cyan"),
    (final, "3. Duzenlestirilmis (nihai)", "red"),
]):
    a.imshow(rgb, extent=kapsam)
    gdf.boundary.plot(ax=a, color=renk, linewidth=1.8)
    a.set_xlim(pencere[0], pencere[1])
    a.set_ylim(pencere[2], pencere[3])
    ort_kose = gdf.cx[pencere[0]:pencere[1], pencere[2]:pencere[3]].geometry.count_coordinates().mean()
    a.set_title(f"{baslik}\nort. {ort_kose:.0f} kose/bina")
    a.set_xticks([]), a.set_yticks([])
plt.tight_layout()
gorsel_kaydet(FIG / f"a5_1_vektorlestirme_adimlari{EK}.png", dpi=90)

fig, ax = plt.subplots(figsize=(13, 12))
ax.imshow(rgb, extent=kapsam)
final[final.sekil == "dikdortgen"].plot(ax=ax, facecolor="none", edgecolor="red", linewidth=0.8)
final[final.sekil == "karmasik"].plot(ax=ax, facecolor="none", edgecolor="yellow", linewidth=0.8)
ax.set_title(f"[{YONTEM}] Nihai binalar: {len(final)} adet  (kirmizi = dikdortgen, sari = karmasik)")
ax.set_xlim(b.left, b.right)
ax.set_ylim(b.bottom, b.top)
ax.ticklabel_format(useOffset=False, style="plain")   # 3.78e6 yerine tam koordinat yaz
ax.set_xlabel("Dogu (m, UTM 17N)")
ax.set_ylabel("Kuzey (m)")
plt.tight_layout()
gorsel_kaydet(FIG / f"a5_2_binalar{EK}.png", dpi=90)

print(f"Gorseller kaydedildi: {FIG}")
plt.show()
