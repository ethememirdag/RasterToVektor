"""
15_rf_iyilestirme.py  -  Bolum B-iyilestirme: her ayari AYRI olc, once/sonra goster
==================================================================================
08_'deki RF'yi burada yeniden egitir ve ayarlari TEK TEK ekler:

  B-0  08_'in 11 ozniteligi, tum egitim poligonlari, 04_+05_ islemesi   -> ONCE
  B-1  + KENAR/GRADYAN oznitelikleri (3 yeni oznitelik)                 -> cati kenari
  B-2  + COGUNLUK FILTRESI (5x5 piksel) siniflandirma rasterine          -> tuz-biber gurultu
  B-3a + watershed tepe mesafesi 25 px (A'da en iyisi)  } her biri ayri olculur;
  B-3b + golgeli cati katma                            } F1'i dusuren ayar
  B-3c + ortogonal duzenleme                           } sonraki adima tasinmaz
  B-4  + ZOR ORNEKLER (egitim.gpkg'de 'zor_ornekler' katmani VARSA)       -> kullanici cizer

Cikti: data/processed/rf2/siniflandirma.tif (en iyi), outputs/vectors/rf2/binalar.gpkg,
metrikler CSV'ye eklenir, gorseller b4_*.   Sure: ~5-10 dk (her model tum goruntuyu tahmin eder).
Calistirma: .venv\\Scripts\\python.exe src\\15_rf_iyilestirme.py

KAVRAMLAR
---------
* Gradyan (egim) buyuklugu: Komsu pikseller arasindaki parlaklik farki. Cati kenari,
  yol kenari = buyuk; duz cati ici, duz asfalt = kucuk. Sobel filtresi ile hesaplanir:
      gx = yatay fark, gy = dikey fark, buyukluk = karekok(gx^2 + gy^2)
  RF'ye "burada bir kenar var mi?" bilgisini verir; komsu siniflari ayirmayi kolaylastirir.
* Cogunluk (mod) filtresi: Her pikseli, 5x5 komsulugunda EN COK gorulen sinifa cevirir.
  Catinin ortasindaki tek tuk "yol" pikselleri yok olur. (QGIS: Majority filter)
  Hizli yontem: her sinif icin "komsulukta bu siniftan kac piksel var" sayisini
  ortalama filtresiyle bul, en buyugu sec (argmax).
* Zor ornek (hard example): Modelin en cok karistirdigi yerlerden (araba yolu, kaldirim,
  gölgeli cati) ekstra egitim poligonu. Modele "tam burada yanilıyorsun" demek.
* Adil karsilastirma: B-0 ile B-1 ayni egitim pikselleri, ayni agac ayarlari, ayni
  tohum (seed); tek fark oznitelik listesi.

ARAC REHBERI (Python  ->  SQL/PostGIS  ->  QGIS)
------------------------------------------------
* ndi.sobel(dizi, axis)        -> (PostGIS: ST_MapAlgebra ile 3x3 komsuluk) QGIS: SAGA "Sobel"
                                  ya da GDAL "Terrain: slope" mantigi (egim = gradyan)
* ndi.uniform_filter(dizi, n)  -> ST_MapAlgebra(..., 'MEAN', n, n); QGIS: r.neighbors (average)
* cogunluk filtresi            -> QGIS: r.neighbors (method=mode) / SAGA Majority filter
* RandomForestClassifier.fit   -> (SQL yok) QGIS: dzetsaka / SCP eklentisi
* rasterize(...)               -> ST_AsRaster; QGIS: Rasterize
"""
import sys
import time
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pyogrio
import rasterio
from rasterio.features import rasterize
from scipy import ndimage as ndi
from shapely.geometry import box
from sklearn.ensemble import RandomForestClassifier

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bina_isleme
import olcum

# =============================================================================
# 1) YOLLAR / AYARLAR (08_ ile ayni RF ayarlari)
# =============================================================================
ROOT = Path(__file__).resolve().parent.parent
NAIP = ROOT / "data" / "raw" / "naip_aoi.tif"
EGITIM = ROOT / "data" / "egitim" / "egitim.gpkg"
CIKTI_SINIF = ROOT / "data" / "processed" / "rf2" / "siniflandirma.tif"
CIKTI = ROOT / "outputs" / "vectors" / "rf2" / "binalar.gpkg"
FIG = ROOT / "outputs" / "figures"
CSV = ROOT / "outputs" / "metrikler" / "bina_metrikleri.csv"
for d in (CIKTI_SINIF.parent, CIKTI.parent):
    d.mkdir(parents=True, exist_ok=True)
TOHUM, AGAC_SAYISI, MIN_YAPRAK, MAX_PIKSEL_SINIF = 42, 150, 3, 10_000
DOKU_KUCUK, DOKU_BUYUK = 9, 25
COGUNLUK_PENCERE = 5        # 5x5 piksel = 1,5 m
WS_ESKI, WS_YENI = 15, 25   # A-1'de bulunan en iyi tepe mesafesi
KESIT = (2060, 1760, 300)

with rasterio.open(NAIP) as src:
    bant = src.read().astype("float32")
    transform, sinir, crs, profil = src.transform, src.bounds, src.crs, src.profile.copy()
R, G, B, NIR = bant
H, W = R.shape
rgb = bant[:3].transpose(1, 2, 0).astype("uint8")
AOI = box(*sinir)
ref = olcum.referans_oku()


# =============================================================================
# 2) OZNITELIKLER
# =============================================================================
def ort(d, n):
    return ndi.uniform_filter(d, size=n)


def std(d, n):
    return np.sqrt(np.maximum(ort(d * d, n) - ort(d, n) ** 2, 0))


def gradyan(d):
    """Sobel gradyan buyuklugu: kenar = buyuk deger."""
    return np.hypot(ndi.sobel(d, axis=0), ndi.sobel(d, axis=1))


parlak = (R + G + B) / 3
with np.errstate(divide="ignore", invalid="ignore"):
    ndvi = np.where(NIR + R > 0, (NIR - R) / (NIR + R), 0)
eski_ozn = {                                   # 08_ ile birebir ayni 11 oznitelik
    "R": R, "G": G, "B": B, "NIR": NIR, "NDVI": ndvi, "parlaklik": parlak,
    "mavilik (B-R)": B - R,
    f"doku_{DOKU_KUCUK}": std(parlak, DOKU_KUCUK), f"doku_{DOKU_BUYUK}": std(parlak, DOKU_BUYUK),
    f"NDVI_ort_{DOKU_BUYUK}": ort(ndvi, DOKU_BUYUK), f"NIR_ort_{DOKU_BUYUK}": ort(NIR, DOKU_BUYUK),
}
kenar = gradyan(parlak)
yeni_ozn = eski_ozn | {                        # "|" = iki sozlugu birlestir
    "kenar_parlak": kenar,                     # parlaklik gradyani
    "kenar_NIR": gradyan(NIR),                 # NIR gradyani (bitki/cati siniri)
    f"kenar_ort_{DOKU_KUCUK}": ort(kenar, DOKU_KUCUK),   # cevrede ne kadar kenar var
}


# =============================================================================
# 3) EGITIM ve TAHMIN
# =============================================================================
def egitim_pikselleri(katmanlar):
    """Verilen katmanlardaki poligonlarin piksel indeksleri ve siniflari."""
    gdf = gpd.GeoDataFrame(
        __import__("pandas").concat([gpd.read_file(EGITIM, layer=k) for k in katmanlar]),
        crs=crs).reset_index(drop=True)
    pid = rasterize(zip(gdf.geometry, np.arange(1, len(gdf) + 1)), out_shape=(H, W),
                    transform=transform, fill=0, dtype="int32")
    m = pid > 0
    y = gdf.sinif.to_numpy()[pid[m] - 1]
    rng = np.random.default_rng(TOHUM)
    sec = []
    for k in np.unique(y):                     # her siniftan en fazla 10.000 piksel
        i = np.flatnonzero(y == k)
        sec.append(rng.choice(i, min(len(i), MAX_PIKSEL_SINIF), replace=False))
    sec = np.concatenate(sec)
    return np.flatnonzero(m.ravel())[sec], y[sec], len(gdf)


def egit_tahmin(ozn, katmanlar):
    t0 = time.perf_counter()
    kup = np.stack(list(ozn.values())).astype("float32").reshape(len(ozn), -1)  # (n_ozn, H*W)
    idx, y, n_pol = egitim_pikselleri(katmanlar)
    model = RandomForestClassifier(n_estimators=AGAC_SAYISI, min_samples_leaf=MIN_YAPRAK,
                                   class_weight="balanced", n_jobs=-1, random_state=TOHUM)
    model.fit(kup[:, idx].T, y)
    sinif = np.zeros(H * W, "uint8")
    for s in range(0, H * W, 256 * W):         # 256 satirlik seritler (bellek)
        sinif[s:s + 256 * W] = model.predict(kup[:, s:s + 256 * W].T)
    print(f"  {len(ozn)} oznitelik, {n_pol} poligon, {len(y)} piksel: "
          f"{time.perf_counter() - t0:.0f} sn")
    return sinif.reshape(H, W), dict(zip(ozn, model.feature_importances_))


def cogunluk(sinif, n=COGUNLUK_PENCERE):
    sayim = np.stack([ort((sinif == k).astype("float32"), n) for k in range(5)])
    return sayim.argmax(0).astype("uint8")     # en cok gorulen sinif


# =============================================================================
# 4) DENEYLER
# =============================================================================
sonuc, satir, siniflar = {}, [], {}


def binalar(sinif, ws, golge, kural):
    m = bina_isleme.a4_maske(sinif == 2, sekil_filtresi=False)   # 04_ 'rf' modu gibi
    if golge:
        m = bina_isleme.golge_kat(m, sinif, NIR - R)
    return bina_isleme.poligon(bina_isleme.watershed_bol(m, ws), kural, transform, crs, AOI)


def kaydet(kod, aciklama, g):
    s = olcum.olc(g, ref, etiket=kod)
    s.update(yontem="rf2", aciklama=aciklama)
    sonuc[kod] = (g, s); satir.append(s)
    print(f"{kod}: {aciklama:<40} n={len(g):4d} P={s['precision']:.3f} R={s['recall']:.3f} "
          f"F1={s['F1']:.3f} alanIoU={s['alan_IoU']:.3f} kose={s['kose_medyan']:.0f} "
          f"dik={s['dik_aci_orani']:.2f}")


siniflar["b_0"], _ = egit_tahmin(eski_ozn, ["egitim"])
kaydet("b_0", "08_ oznitelikleri (11), 04_+05_", binalar(siniflar["b_0"], WS_ESKI, False, "dikdortgen"))
siniflar["b_1"], onem = egit_tahmin(yeni_ozn, ["egitim"])
kaydet("b_1", "+ kenar/gradyan oznitelikleri (14)", binalar(siniflar["b_1"], WS_ESKI, False, "dikdortgen"))
siniflar["b_2"] = cogunluk(siniflar["b_1"])
kaydet("b_2", "+ cogunluk filtresi 5x5", binalar(siniflar["b_2"], WS_ESKI, False, "dikdortgen"))
# B-3a/b/c: A'da ise yarayan uc ayar TEK TEK; F1'i dusuren ayar sonraki adima tasinmaz
# (durust karsilastirma: "A'da ise yaradi" RF'de de ise yarar demek degil).
ayar = {"ws": WS_ESKI, "golge": False}
onceki, son = "b_2", "b_2"
for kod, aciklama, degisiklik in (
        ("b_3a", "+ tepe mesafesi 25 px", {"ws": WS_YENI}),
        ("b_3b", "+ golgeli cati katma", {"golge": True})):
    deneme = ayar | degisiklik
    kaydet(kod, aciklama, binalar(siniflar["b_2"], deneme["ws"], deneme["golge"], "dikdortgen"))
    siniflar[kod] = siniflar["b_2"]
    if sonuc[kod][1]["F1"] >= sonuc[son][1]["F1"]:
        ayar, son = deneme, kod                   # ise yaradi -> tut
    else:
        print(f"  {kod} F1'i dusurdu -> sonraki adimlarda KULLANILMAYACAK")
kaydet("b_3c", "+ ORTOGONAL duzenleme", binalar(siniflar["b_2"], ayar["ws"], ayar["golge"], "ortogonal"))
siniflar["b_3c"] = siniflar["b_2"]
onceki_ortogonal, son = son, "b_3c"
if "zor_ornekler" in [k for k, _ in pyogrio.list_layers(EGITIM)]:
    s4, _ = egit_tahmin(yeni_ozn, ["egitim", "zor_ornekler"])
    siniflar["b_4"] = cogunluk(s4)
    kaydet("b_4", "+ ZOR ORNEKLER (kullanici cizdi)", binalar(siniflar["b_4"], ayar["ws"], ayar["golge"], "ortogonal"))
    son = "b_4"
else:
    print("  (zor_ornekler katmani yok -> B-4 atlandi)")
olcum.kaydet(satir, CSV)

p = profil.copy(); p.update(count=1, dtype="uint8", nodata=None, compress="deflate")
p.pop("photometric", None)
with rasterio.open(CIKTI_SINIF, "w", **p) as dst:
    dst.write(siniflar[son], 1)
final = sonuc[son][0]
final["alan_m2"] = final.area.round(1); final["yontem"] = "rf2"
if CIKTI.exists():
    CIKTI.unlink()
final.to_file(CIKTI, layer="binalar", driver="GPKG")
print(f"Kaydedildi: {CIKTI_SINIF.name}, {CIKTI}  ({son})")
print("Oznitelik onemi (B-1):", {k: round(v, 3) for k, v in sorted(onem.items(), key=lambda x: -x[1])})

# =============================================================================
# 5) GORSELLER
# =============================================================================
kapsam = (sinir.left, sinir.right, sinir.bottom, sinir.top)
r0, c0, n = KESIT
x_sol, y_ust = transform * (c0, r0)
x_sag, y_alt = transform * (c0 + n, r0 + n)
from matplotlib.colors import ListedColormap  # noqa: E402
PALET = ListedColormap(["#d8c99b", "#2e8b3a", "#c0392b", "#1f3b73", "#e8e8e8"])  # 08_ renkleri


def once_sonra(ka, kb, baslik, dosya, sinif_goster=False):
    fig, ax = plt.subplots(1, 2, figsize=(14, 7.4))
    for a, kod, ust in zip(ax, (ka, kb), ("ONCE", "SONRA")):
        g, s = sonuc[kod]
        a.imshow(rgb, extent=kapsam)
        if sinif_goster:
            a.imshow(siniflar[kod], extent=kapsam, cmap=PALET, vmin=0, vmax=4, alpha=0.45,
                     interpolation="nearest")
        _, _, t_ok, r_ok = olcum.eslestir(g, ref)
        ref[~r_ok].boundary.plot(ax=a, color="yellow", lw=1.2, linestyle="--")
        g[t_ok].boundary.plot(ax=a, color="#1baf7a", lw=1.8)
        g[~t_ok].boundary.plot(ax=a, color="#e34948", lw=1.8)
        a.set_xlim(x_sol, x_sag); a.set_ylim(y_alt, y_ust)
        a.set_xticks([]); a.set_yticks([]); a.set_xlabel(""); a.set_ylabel("")
        a.set_title(f"{ust}: {s['aciklama']}\nF1={s['F1']:.2f}  P={s['precision']:.2f}  "
                    f"R={s['recall']:.2f}  alan IoU={s['alan_IoU']:.2f}  "
                    f"dik aci={s['dik_aci_orani']:.2f}  kose={s['kose_medyan']:.0f}", fontsize=10)
    fig.text(0.5, 0.015, "yesil = dogru bina (IoU>=0,5)   kirmizi = eslesmeyen cizim   "
             "sari kesikli = kacan referans bina" + ("   (zemin: siniflandirma)" if sinif_goster else ""),
             ha="center", fontsize=10)
    fig.suptitle(baslik, fontsize=13)
    plt.tight_layout(rect=(0, 0.03, 1, 0.94)); plt.savefig(FIG / dosya, dpi=85); plt.close()


once_sonra("b_0", "b_1", "B-1  Kenar/gradyan oznitelikleri", "b4_1_kenar_oznitelik.png", True)
once_sonra("b_1", "b_2", "B-2  Cogunluk filtresi (5x5)", "b4_2_cogunluk_filtresi.png", True)
once_sonra("b_2", "b_3a", "B-3a  Watershed tepe mesafesi 15 -> 25 px", "b4_3a_watershed.png")
once_sonra("b_3a", "b_3b", "B-3b  Golgeli cati katma (RF'de)", "b4_3b_golge_katma.png", True)
once_sonra(onceki_ortogonal, "b_3c", "B-3c  Ortogonal duzenlestirme", "b4_3c_ortogonal.png")
if son == "b_4":
    once_sonra("b_3c", "b_4", "B-4  Zor ornek poligonlari", "b4_4_zor_ornekler.png", True)
once_sonra("b_0", son, "B  Toplam: tum iyilestirmeler birlikte", "b4_5_toplam_once_sonra.png")
print("Gorseller: b4_*")
