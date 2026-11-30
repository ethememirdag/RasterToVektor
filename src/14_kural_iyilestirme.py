"""
14_kural_iyilestirme.py  -  Bolum A-iyilestirme: her ayari AYRI olc, once/sonra goster
======================================================================================
A4'un (04_maske_temizleme.py, 'kural') bina adimlarini burada tekrar kurar ve uc ayari
TEK TEK dener. Her deney bir oncekine TEK degisiklik ekler:

  A-0  A4 + 05 aynen (watershed tepe mesafesi 15 px, dikdortgen kurali)  -> ONCE
  A-1  Watershed tepe mesafesi taramasi (10...40 px) -> en iyi F1         -> asiri bolunme
  A-2  Golgeli cati yarisini bitisik catiya kat                           -> eksik kaplama
  A-3  Ortogonal duzenlestirme (src/duzenle.py)                            -> dik aci (= SONRA)

Cikti: outputs/vectors/kural2/binalar.gpkg, metrik CSV'ye eklenir, gorseller a7_*.
Calistirma: .venv\\Scripts\\python.exe src\\14_kural_iyilestirme.py

KAVRAMLAR
---------
* Asiri bolunme (over-segmentation): Watershed bir evi 2-3 parcaya boler, cunku
  L bicimli catida mesafe donusumunun birden fazla tepesi var. Tepeler arasi en az
  mesafeyi (min_distance) buyutmek = "bu kadar yakin iki tepe ayni evdir" demek.
  Cok buyutursek bitisik iki ev tek olur (eksik bolunme). Arada bir tepe noktasi var.
* Golgeli cati yarisi: Kirma catinin gunes almayan yuzu karanlik gorunur; A3 onu
  "golge" (sinif 3) yapar -> ev yarim cizilir. Katma kurali (uc sart birden):
    1. Golge parcasi bir bina parcasina DEGIYOR (komsu),
    2. Bitki degil: ortalama NIR - R < GOLGE_NIR_R_MAX (golgedeki cim NIR'de hala parlak),
    3. Katinca bina "daha dikdortgen" oluyor ya da cok az bozuluyor
       (dikdortgensellik dususu <= GOLGE_DIKD_TOLERANS). Yere dusen golge seridi
       binaya eklenince sekil L/U olur -> dikdortgensellik duser -> reddedilir.
* Ortogonal duzenlestirme: bkz. src/duzenle.py basligi.

ARAC REHBERI (Python  ->  SQL/PostGIS  ->  QGIS)
------------------------------------------------
* morphology.closing/opening(disk(r))  -> (PostGIS: ST_Buffer(+r) / ST_Buffer(-r) zinciri)
                                        -> QGIS/SAGA: Morphological filter
* measure.label / regionprops           -> ST_DumpAsPolygons + ST_Area vb.; QGIS: Sieve/Polygonize
* ndi.distance_transform_edt            -> QGIS: Proximity (raster distance)
* feature.peak_local_max + watershed    -> SAGA: Watershed segmentation
* ndi.binary_dilation(maske)            -> ST_Buffer(geom, 1 piksel) (komsuluk testi)
* rasterio.features.shapes              -> ST_DumpAsPolygons;  QGIS: Polygonize
"""
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bina_isleme
import olcum

# =============================================================================
# 1) YOLLAR / AYARLAR (04_ ile ayni degerler + yeni denenecekler)
# =============================================================================
ROOT = Path(__file__).resolve().parent.parent
NAIP = ROOT / "data" / "raw" / "naip_aoi.tif"
SINIF = ROOT / "data" / "processed" / "kural" / "siniflandirma.tif"
CIKTI = ROOT / "outputs" / "vectors" / "kural2" / "binalar.gpkg"
FIG = ROOT / "outputs" / "figures"
CSV = ROOT / "outputs" / "metrikler" / "bina_metrikleri.csv"
CIKTI.parent.mkdir(parents=True, exist_ok=True)

WS_ESKI = 15                               # 04_'teki WS_MIN_MESAFE_PX
WS_ADAYLAR = [10, 15, 20, 25, 30, 35, 40]  # denenecek tepe mesafeleri (px)
# Diger ayarlar (A4 degerleri, golge katma esikleri): src/bina_isleme.py
KESIT = (2060, 1760, 300)

with rasterio.open(NAIP) as src:
    bant = src.read().astype("float32")          # R, G, B, NIR
    transform, sinir, crs = src.transform, src.bounds, src.crs
rgb = bant[:3].transpose(1, 2, 0).astype("uint8")
nir_eksi_r = bant[3] - bant[0]
with rasterio.open(SINIF) as src:
    sinif = src.read(1)
AOI = box(*sinir)
ref = olcum.referans_oku()


# =============================================================================
# 2) A4 bina maskesi + ayarlar: ortak modulde (src/bina_isleme.py)
# =============================================================================
from bina_isleme import a4_maske, watershed_bol  # noqa: E402


def golge_kat(bina):
    return bina_isleme.golge_kat(bina, sinif, nir_eksi_r)


def poligon(etiket, kural):
    return bina_isleme.poligon(etiket, kural, transform, crs, AOI)


sonuc, satir = {}, []


def kaydet(kod, aciklama, g):
    s = olcum.olc(g, ref, etiket=kod)
    s.update(yontem="kural2", aciklama=aciklama)
    sonuc[kod] = (g, s); satir.append(s)
    print(f"{kod}: {aciklama:<42} n={len(g):4d} P={s['precision']:.3f} R={s['recall']:.3f} "
          f"F1={s['F1']:.3f} alanIoU={s['alan_IoU']:.3f} kose={s['kose_medyan']:.0f} "
          f"dik={s['dik_aci_orani']:.2f}")


# =============================================================================
# 3) DENEYLER
# =============================================================================
maske = a4_maske(sinif == 2)
kaydet("a_0", f"A4+05 aynen (tepe mesafesi {WS_ESKI} px)", poligon(watershed_bol(maske, WS_ESKI), "dikdortgen"))

tarama = []
for m in WS_ADAYLAR:
    g = poligon(watershed_bol(maske, m), "dikdortgen")
    s = olcum.olc(g, ref)
    tarama.append((m, s["precision"], s["recall"], s["F1"], len(g)))
    print(f"  tepe mesafesi {m:2d} px: n={len(g)} P={s['precision']:.3f} R={s['recall']:.3f} F1={s['F1']:.3f}")
tarama = np.array(tarama)
WS_IYI = int(tarama[np.argmax(tarama[:, 3]), 0])
kaydet("a_1", f"tepe mesafesi {WS_IYI} px", poligon(watershed_bol(maske, WS_IYI), "dikdortgen"))

maske_g = golge_kat(maske)
kaydet("a_2", f"+ golgeli cati katma (tepe {WS_IYI} px)", poligon(watershed_bol(maske_g, WS_IYI), "dikdortgen"))
# Golge katma iyilestirmediyse sonraki adimda kullanma (durust karsilastirma)
golge_iyi = sonuc["a_2"][1]["F1"] >= sonuc["a_1"][1]["F1"]
temel = maske_g if golge_iyi else maske
kaydet("a_3", "+ ORTOGONAL duzenleme" + ("" if golge_iyi else " (golge katmasiz)"),
       poligon(watershed_bol(temel, WS_IYI), "ortogonal"))
olcum.kaydet(satir, CSV)

final = sonuc["a_3"][0]
final["alan_m2"] = final.area.round(1); final["yontem"] = "kural2"
if CIKTI.exists():
    CIKTI.unlink()
final.to_file(CIKTI, layer="binalar", driver="GPKG")
print(f"Kaydedildi: {CIKTI}")

# =============================================================================
# 4) GORSELLER
# =============================================================================
kapsam = (sinir.left, sinir.right, sinir.bottom, sinir.top)
r0, c0, n = KESIT
x_sol, y_ust = transform * (c0, r0)
x_sag, y_alt = transform * (c0 + n, r0 + n)


def once_sonra(ka, kb, baslik, dosya):
    fig, ax = plt.subplots(1, 2, figsize=(14, 7.4))
    for a, kod, ust in zip(ax, (ka, kb), ("ONCE", "SONRA")):
        g, s = sonuc[kod]
        _, _, t_ok, r_ok = olcum.eslestir(g, ref)
        a.imshow(rgb, extent=kapsam)
        ref[~r_ok].boundary.plot(ax=a, color="yellow", lw=1.2, linestyle="--")
        g[t_ok].boundary.plot(ax=a, color="#1baf7a", lw=1.8)
        g[~t_ok].boundary.plot(ax=a, color="#e34948", lw=1.8)
        a.set_xlim(x_sol, x_sag); a.set_ylim(y_alt, y_ust)
        a.set_xticks([]); a.set_yticks([]); a.set_xlabel(""); a.set_ylabel("")
        a.set_title(f"{ust}: {s['aciklama']}\nF1={s['F1']:.2f}  P={s['precision']:.2f}  "
                    f"R={s['recall']:.2f}  alan IoU={s['alan_IoU']:.2f}  "
                    f"dik aci={s['dik_aci_orani']:.2f}  kose={s['kose_medyan']:.0f}", fontsize=10)
    fig.text(0.5, 0.015, "yesil = dogru bina (IoU>=0,5)   kirmizi = eslesmeyen cizim   "
             "sari kesikli = kacan referans bina", ha="center", fontsize=10)
    fig.suptitle(baslik, fontsize=13)
    plt.tight_layout(rect=(0, 0.03, 1, 0.94)); plt.savefig(FIG / dosya, dpi=85); plt.close()


once_sonra("a_0", "a_1", f"A-1  Watershed tepe mesafesi {WS_ESKI} -> {WS_IYI} px", "a7_1_watershed_mesafe.png")
once_sonra("a_1", "a_2", "A-2  Golgeli cati yarisini bitisik catiya katma", "a7_2_golge_katma.png")
once_sonra("a_2" if golge_iyi else "a_1", "a_3", "A-3  Ortogonal duzenlestirme", "a7_3_ortogonal.png")
once_sonra("a_0", "a_3", "A  Toplam: tum iyilestirmeler birlikte", "a7_4_toplam_once_sonra.png")

fig, ax = plt.subplots(figsize=(9, 5))
ax.plot(tarama[:, 0], tarama[:, 1], "o-", color="#2a78d6", lw=2, label="Precision")
ax.plot(tarama[:, 0], tarama[:, 2], "o-", color="#eb6834", lw=2, label="Recall")
ax.plot(tarama[:, 0], tarama[:, 3], "o-", color="#1baf7a", lw=2.5, label="F1")
ax.axvline(WS_ESKI, color="#52514e", ls=":", lw=1); ax.text(WS_ESKI + 0.3, 0.05, "eski", fontsize=9)
ax.axvline(WS_IYI, color="#0b0b0b", ls="--", lw=1); ax.text(WS_IYI + 0.3, 0.12, "secilen", fontsize=9)
ax.set_xlabel("watershed tepe mesafesi (piksel, 1 px = 0,3 m)"); ax.set_ylim(0, 1)
ax.spines[["top", "right"]].set_visible(False); ax.legend(frameon=False, loc="lower right")
ax.set_title("A-1  Tepe mesafesi -> precision / recall / F1")
plt.tight_layout(); plt.savefig(FIG / "a7_1b_watershed_tarama.png", dpi=90); plt.close()
print("Gorseller: a7_1, a7_1b, a7_2, a7_3, a7_4")
