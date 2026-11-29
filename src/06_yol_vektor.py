"""
ADIM A6 - Yol maskesini ORTA HAT cizgilerine (LineString) cevirme
=================================================================
Binalar ALANDIR -> poligon (A5).  Yollar AGDIR -> cizgi (bu adim).
Bir yol agini poligon olarak saklamak mumkun ama ag analizi (en kisa yol,
baglanti, uzunluk) icin CIZGI gerekir. Bu yuzden yolun ORTA HATTINI cikariyoruz.

Girdi : data/processed/yol_maske.tif
Cikti : outputs/vectors/yollar.gpkg
          yollar_ham -> iskeletten dogrudan gelen cizgiler (garaj yolu "disleri" dahil)
          yollar     -> NIHAI: budanmis + sadelestirilmis + oznitelikli
        outputs/figures/a6_1_iskelet_adimlari.png
        outputs/figures/a6_2_harita.png      (binalar + yollar: ilk vektor harita!)

Adimlar:
  1. ISKELET (skeletonize): Maskeyi kenarlarindan, sekli koparmadan, 1 piksel
     kalinliga kadar inceltir. Kalan cizgi = orta hat.
  2. PIKSEL -> CIZGI: Iskeletteki her komsu piksel cifti kucuk bir cizgi parcasi
     olur. shapely.line_merge bu parcalari kavsaktan kavsaga uzanan uzun
     cizgilere birlestirir.
  3. BUDAMA (pruning): Bir ucu bosta kalan KISA cizgiler (garaj yolu, iskelet
     cikintisi) silinir. Yol agi birbirine bagli kalir.
  4. Sadelestirme + oznitelik: uzunluk, ortalama genislik (mesafe donusumunden).
"""
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import rasterio
import shapely
from scipy import ndimage as ndi
from shapely.geometry import LineString
from skimage import morphology

ROOT = Path(__file__).resolve().parent.parent

# YONTEM SECIMI (B3) - aciklamasi 04_maske_temizleme.py'de. Kisaca:
#   "kural" veya "rf"; parametre verilmezse "rf".
YONTEM = sys.argv[1] if len(sys.argv) > 1 else "rf"
if YONTEM not in ("kural", "rf", "sam"):
    raise SystemExit(f"HATA: bilinmeyen yontem '{YONTEM}'. kural / rf / sam olmali.")
GIRDI = ROOT / "data" / "processed" / YONTEM / "yol_maske.tif"
GIRDI_RGB = ROOT / "data" / "raw" / "naip_aoi.tif"
BINALAR = ROOT / "outputs" / "vectors" / YONTEM / "binalar.gpkg"
CIKTI = ROOT / "outputs" / "vectors" / YONTEM / "yollar.gpkg"
FIG = ROOT / "outputs" / "figures"
EK = "" if YONTEM == "kural" else f"_{YONTEM}"
print(f">>> YONTEM = {YONTEM}\n")

# ---------------------------------------------------------------------------
# PARAMETRELER
# ---------------------------------------------------------------------------
PIKSEL_M = 0.3
YUMUSATMA_R = 3          # px: iskeletten once kenar puruzlerini yumusat (az cikinti olsun)
BUDAMA_UZUNLUK_M = 30    # m: bir ucu bosta ve bundan kisa cizgi -> sil (garaj yolu ~10-25 m)
BUDAMA_TEKRAR = 3        # budama birkac tur yapilir (bir dis silinince yenisi ortaya cikabilir)
MIN_PARCA_M = 40         # m: ag'a bagli olmayan ve bundan kisa izole cizgileri sil
SADE_TOLERANS_M = 1.0    # m: Douglas-Peucker


def gorsel_kaydet(yol, **kwargs):
    try:
        plt.savefig(yol, **kwargs)
    except OSError as hata:
        print(f"UYARI: {yol.name} kaydedilemedi ({hata.strerror}). Dosya acik olabilir.")


# ---------------------------------------------------------------------------
# 1) Oku ve iskelet cikar
# ---------------------------------------------------------------------------
with rasterio.open(GIRDI) as src:
    yol = src.read(1).astype(bool)
    transform = src.transform
    crs = src.crs

# Kenar puruzu iskelette "kil" gibi cikintilara donusur; once yumusatiyoruz
yol_yumusak = morphology.opening(morphology.closing(yol, morphology.disk(YUMUSATMA_R)),
                                 morphology.disk(YUMUSATMA_R))
iskelet = morphology.skeletonize(yol_yumusak)

# Mesafe donusumu: her yol pikselinin en yakin kenara uzakligi.
# Iskelet yolun ortasinda oldugu icin, iskeletteki deger = yari genislik.
mesafe = ndi.distance_transform_edt(yol_yumusak)
print(f"1) Iskelet piksel sayisi: {iskelet.sum()}  (~{iskelet.sum() * PIKSEL_M / 1000:.1f} km)")

# ---------------------------------------------------------------------------
# 2) Iskelet pikselleri -> cizgi parcalari -> birlesik cizgiler
# ---------------------------------------------------------------------------
# Her pikselin merkezini harita koordinatina cevir: (satir, sutun) -> (x, y)
satirlar, sutunlar = np.nonzero(iskelet)
H, W = iskelet.shape


def xy(r, c):
    return transform * (c + 0.5, r + 0.5)   # +0.5 -> pikselin merkezi


def isk(r, c):
    return 0 <= r < H and 0 <= c < W and iskelet[r, c]


parcalar = []
for r, c in zip(satirlar, sutunlar):
    # Her ciftin bir kez eklenmesi icin sadece "ileri" komsulara bakiyoruz:
    # sag, alt, sag-alt capraz, sol-alt capraz
    if isk(r, c + 1):
        parcalar.append((xy(r, c), xy(r, c + 1)))
    if isk(r + 1, c):
        parcalar.append((xy(r, c), xy(r + 1, c)))
    # Capraz baglanti: ayni koseyi zaten iki duz komsu baglamiyorsa ekle
    # (yoksa kosede kucuk ucgenler olusur)
    if isk(r + 1, c + 1) and not (isk(r, c + 1) or isk(r + 1, c)):
        parcalar.append((xy(r, c), xy(r + 1, c + 1)))
    if isk(r + 1, c - 1) and not (isk(r, c - 1) or isk(r + 1, c)):
        parcalar.append((xy(r, c), xy(r + 1, c - 1)))

# line_merge: uc uca eklenen parcalari, bir KAVSAGA (3+ cizginin bulustugu nokta)
# ya da bir UCA gelene kadar tek cizgide birlestirir.
birlesik = shapely.line_merge(shapely.MultiLineString(parcalar))
cizgiler = list(birlesik.geoms) if hasattr(birlesik, "geoms") else [birlesik]
ham = gpd.GeoDataFrame(geometry=cizgiler, crs=crs)
print(f"2) {len(parcalar)} piksel parcasi -> {len(ham)} cizgi (kavsaktan kavsaga)")

# ---------------------------------------------------------------------------
# 3) Budama: bir ucu bosta olan kisa cizgileri sil
# ---------------------------------------------------------------------------


def uclar(geom):
    """Cizginin baslangic ve bitis noktasi (yuvarlanmis -> karsilastirilabilir)."""
    return (tuple(np.round(geom.coords[0], 2)), tuple(np.round(geom.coords[-1], 2)))


cizgiler = list(ham.geometry)
for tur in range(1, BUDAMA_TEKRAR + 1):
    # Her uc noktasinin kac cizgide gectigini say. 1 ise -> bosta (cikmaz uc)
    sayac = Counter(p for g in cizgiler for p in uclar(g))
    once = len(cizgiler)
    cizgiler = [g for g in cizgiler
                if not (g.length < BUDAMA_UZUNLUK_M and min(sayac[p] for p in uclar(g)) == 1)]
    # Bir dis silinince geride kalan "kavsak" artik 2 cizgilik bir dirsek olur -> yeniden birlestir
    m = shapely.line_merge(shapely.MultiLineString(cizgiler))
    cizgiler = list(m.geoms) if hasattr(m, "geoms") else [m]
    print(f"3) Budama turu {tur}: {once} -> {len(cizgiler)} cizgi")

# Hicbir seye bagli olmayan kisa parcalari ve iskeletteki minik halkalari at (gurultu)
sayac = Counter(p for g in cizgiler for p in uclar(g))
cizgiler = [g for g in cizgiler
            if (g.length >= MIN_PARCA_M or max(sayac[p] for p in uclar(g)) > 1)
            and not (g.is_ring and g.length < MIN_PARCA_M)]

# ---------------------------------------------------------------------------
# 4) Sadelestir + oznitelikler
# ---------------------------------------------------------------------------
final = gpd.GeoDataFrame(geometry=cizgiler, crs=crs)
final["geometry"] = final.geometry.simplify(SADE_TOLERANS_M)


def ortalama_genislik(geom):
    """Cizgi boyunca her 1 m'de mesafe haritasini oku: genislik = 2 x yari genislik."""
    noktalar = [geom.interpolate(d) for d in np.arange(0, geom.length, 1.0)]
    degerler = []
    for p in noktalar:
        c, r = ~transform * (p.x, p.y)          # (x, y) -> (sutun, satir): ters transform
        r, c = int(r), int(c)
        if 0 <= r < H and 0 <= c < W:
            degerler.append(mesafe[r, c])
    return round(2 * float(np.median(degerler)) * PIKSEL_M, 1) if degerler else None


final["uzunluk_m"] = final.geometry.length.round(1)
final["genislik_m"] = final.geometry.apply(ortalama_genislik)
final["yol_id"] = np.arange(1, len(final) + 1)
final["yontem"] = YONTEM
final = final[["yol_id", "uzunluk_m", "genislik_m", "yontem", "geometry"]]

print(f"4) Nihai: {len(final)} yol parcasi, toplam {final.uzunluk_m.sum() / 1000:.2f} km")
print(final[["uzunluk_m", "genislik_m"]].describe().round(1).to_string())

# ---------------------------------------------------------------------------
# 5) Kaydet
# ---------------------------------------------------------------------------
if CIKTI.exists():
    try:
        CIKTI.unlink()
    except PermissionError:
        raise SystemExit(f"\nHATA: {CIKTI.name} baska bir programda acik. Kapatip tekrar calistir.")
ham.to_file(CIKTI, layer="yollar_ham", driver="GPKG")
final.to_file(CIKTI, layer="yollar", driver="GPKG")
print(f"\nKaydedildi: {CIKTI}")

with sqlite3.connect(CIKTI) as db:
    # Not: genislik MASKE genisligidir. A3'te yol kenarindaki koyu bordur/oluk
    # pikselleri yola dahil edilmedigi icin gercek kaplama genisliginden dardir.
    print("\n=== SQL: maske genisligine gore yol siniflari ===")
    sorgu = """
        SELECT CASE WHEN genislik_m >= 8 THEN 'genis (ana yol / kavsak)'
                    WHEN genislik_m >= 4 THEN 'standart (mahalle yolu)'
                    ELSE 'dar (eksik maske / baglanti)' END AS sinif,
               COUNT(*) AS adet,
               ROUND(SUM(uzunluk_m) / 1000.0, 2) AS km
        FROM yollar GROUP BY sinif ORDER BY km DESC
    """
    for satir in db.execute(sorgu):
        print("  ", satir)

# ---------------------------------------------------------------------------
# 6) Gorseller
# ---------------------------------------------------------------------------
with rasterio.open(GIRDI_RGB) as src:
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)
    b = src.bounds
kapsam = (b.left, b.right, b.bottom, b.top)

# Adim gorseli: 150 m x 150 m pencere
r0, c0, n = 950, 1000, 500
sl = (slice(r0, r0 + n), slice(c0, c0 + n))
x0, y0 = transform * (c0, r0)
x1, y1 = transform * (c0 + n, r0 + n)

fig, ax = plt.subplots(1, 4, figsize=(24, 6.5))
ax[0].imshow(yol[sl], cmap="gray")
ax[0].set_title("1. Yol maskesi (A4)")
ax[1].imshow(yol_yumusak[sl], cmap="gray", alpha=0.35)
ax[1].imshow(np.ma.masked_where(~iskelet[sl], iskelet[sl]), cmap="autumn",
             interpolation="nearest")
ax[1].set_title("2. Iskelet (1 piksel)")
for a, (gdf, baslik, renk) in zip(ax[2:], [(ham, "3. Ham cizgiler (disler dahil)", "orange"),
                                          (final, "4. Budanmis + sade (nihai)", "red")]):
    a.imshow(rgb, extent=kapsam)
    gdf.plot(ax=a, color=renk, linewidth=2.2)
    a.set_xlim(x0, x1)
    a.set_ylim(y1, y0)
    a.set_title(baslik)
for a in ax:
    a.set_xticks([]), a.set_yticks([])
plt.tight_layout()
gorsel_kaydet(FIG / f"a6_1_iskelet_adimlari{EK}.png", dpi=80)

# Ilk vektor harita: binalar + yollar
fig, ax = plt.subplots(figsize=(13, 12))
ax.imshow(rgb, extent=kapsam, alpha=0.75)
if BINALAR.exists():
    gpd.read_file(BINALAR, layer="binalar").plot(ax=ax, facecolor="#c0392b", edgecolor="none",
                                                 alpha=0.85)
final.plot(ax=ax, color="#ffd400", linewidth=2.0)
ax.set_xlim(b.left, b.right)
ax.set_ylim(b.bottom, b.top)
ax.ticklabel_format(useOffset=False, style="plain")
ax.set_title(f"[{YONTEM}] Raster -> Vektor sonucu: binalar (kirmizi poligon) + "
             f"yollar (sari cizgi, {final.uzunluk_m.sum() / 1000:.1f} km)")
ax.set_xlabel("Dogu (m, UTM 17N)")
ax.set_ylabel("Kuzey (m)")
plt.tight_layout()
gorsel_kaydet(FIG / f"a6_2_harita{EK}.png", dpi=90)

print(f"Gorseller kaydedildi: {FIG}")
plt.show()
