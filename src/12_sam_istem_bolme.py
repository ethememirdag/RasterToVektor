"""
12_sam_istem_bolme.py  -  Bolum C2-1: Birlesik RF binalarini bolup HER EVE AYRI istem
=====================================================================================
Sorun (C1'de gorduk): RF bazen 2-3 bitisik evi TEK poligon yapiyor. 10_ bu poligonun
kutusunu SAM'e verince SAM ya hepsini tek bina sanıyor ya da birini secip digerini
kaciriyor.
Cozum: RF poligonunu "mesafe donusumu" ile bol; her parcaya ayri kutu + nokta ver.
Ustune: kardes parcalarin noktalarini NEGATIF nokta olarak ekle ("bunu degil").

Bu script SAM'i IKI istem setiyle calistirir (goruntu parcalari bir kez kodlanir):
  * eski   : 10_ ile ayni (her RF poligonu = 1 istem)        -> "once"
  * bolunmus: mesafe donusumu tepeleriyle bolunmus istemler   -> "sonra"
SKOR ESIGI UYGULAMAZ: her maskeyi skoruyla kaydeder. Esik 13_'te referansa gore secilir.
Cikti: data/processed/sam2/maskeler_eski.joblib, maskeler_bolunmus.joblib
Sure : CPU'da ~6-8 dk.   Calistirma: .venv\\Scripts\\python.exe src\\12_sam_istem_bolme.py

KAVRAMLAR
---------
* Mesafe donusumu (distance transform): Bina maskesindeki her pikselin EN YAKIN
  bina-disi piksele uzakligi. Evin ortasi = buyuk deger (tepe), kenarlar = kucuk.
  Iki ev dar bir boyunla birlesmisse iki ayri TEPE olusur.
* Yerel tepe (local maximum): Etrafindaki pencerede en buyuk deger. Her tepe = bir ev adayi.
  min_distance: iki tepe arasi en az bu kadar piksel (ayni evde iki tepe cikmasin).
* Watershed (havza): Tepelerden baslayarak su doldurur gibi bolgeyi buyutur; iki
  havzanin bulustugu yer = sinir. A4'te de kullandik.
* Negatif nokta (point_label=0): SAM'e "bu piksel istedigim nesneye AIT DEGIL" demek.
  Komsu evin merkezini negatif verince SAM maskeyi o eve tasirmaz.
* Kirpilmis maske: Her maskeyi tum goruntu boyutunda (2590x2891) degil, sadece
  kapladigi kutu kadar sakliyoruz -> bellek 100 kat az.

ARAC REHBERI (Python  ->  SQL/PostGIS  ->  QGIS)
------------------------------------------------
* rasterio.features.rasterize(...) -> ST_AsRaster(geom, ...); QGIS: Rasterize (vector to raster)
* scipy.ndimage.distance_transform_edt -> (PostGIS'te yok) QGIS: GDAL Proximity (raster distance)
* skimage.feature.peak_local_max   -> (yok) QGIS/SAGA: "Local minima and maxima"
* skimage.segmentation.watershed   -> (yok) QGIS/SAGA: "Watershed segmentation"
* scipy.ndimage.find_objects        -> her etiketin kutusu; ~ SELECT id, ST_Envelope(geom)
* SamPredictor.predict(point_coords, point_labels, box) -> SAM'e istem gonder (DL modeli)
* joblib.dump / load  -> Python nesnesini diske yaz/oku (QGIS karsiligi yok; "kaydet")
"""
import sys
import time
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
import torch
from rasterio.features import rasterize
from scipy import ndimage as ndi
from segment_anything import SamPredictor, sam_model_registry
from skimage.feature import peak_local_max
from skimage.segmentation import watershed

# =============================================================================
# 1) YOLLAR ve AYARLAR
# =============================================================================
ROOT = Path(__file__).resolve().parent.parent
GIRDI_RGB = ROOT / "data" / "raw" / "naip_aoi.tif"
KAYNAK = sys.argv[1] if len(sys.argv) > 1 else "rf"      # hangi RF'nin binalari istem olacak
GIRDI_RF = ROOT / "outputs" / "vectors" / KAYNAK / "binalar.gpkg"
KOD = "c2" if KAYNAK == "rf" else "c3"                    # gorsel/klasor eki
MODEL = ROOT / "models" / "sam_vit_b_01ec64.pth"
CIKTI = ROOT / "data" / "processed" / ("sam2" if KAYNAK == "rf" else "sam3")
FIG = ROOT / "outputs" / "figures"
CIKTI.mkdir(parents=True, exist_ok=True)

PARCA, ADIM = 1024, 768   # 10_ ile ayni parcalama
KUTU_PAY_PX = 4           # kutuyu her yonden 1,2 m buyut (10_ ile ayni)
KUTU_DENEME_ESIK = 0.80   # kutu+nokta skoru bundan dusukse sadece noktayla tekrar sor (10_ ile ayni)
ALAN_MAX_M2 = 1000        # sadece-nokta denemesinde bundan buyuk aday = bina degil
# --- bolme ayarlari ---
TEPE_MIN_MESAFE_PX = 20   # iki ev merkezi en az 6 m uzak (buradaki evler 10-20 m)
TEPE_MIN_DEGER_PX = 6     # tepe en az 1,8 m "ic derinlikte" olmali (ince kollar ev degil)
PARCA_MIN_M2 = 40         # bolunen parca bundan kucukse ayri ev sayma (garaj ucu, cikinti)
KESIT = (2060, 1760, 300)

# =============================================================================
# 2) VERI
# =============================================================================
with rasterio.open(GIRDI_RGB) as src:
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)
    transform, sinir = src.transform, src.bounds
H, W = rgb.shape[:2]
rf = gpd.read_file(GIRDI_RF, layer="binalar")
rf["bina_id"] = np.arange(1, len(rf) + 1)     # 1..N sirali olsun (rasterize + find_objects icin)
# RF poligonlarini rastere geri bas: her poligonun pikselleri = kendi bina_id'si
# SQL: ST_AsRaster; QGIS: Rasterize
rf_etiket = rasterize(zip(rf.geometry, rf.bina_id), out_shape=(H, W),
                      transform=transform, fill=0, dtype="int32")
print(f"RF binasi: {len(rf)}")

# =============================================================================
# 3) ISTEMLER
# =============================================================================
def kutu_yap(dilim):
    """find_objects dilimi (satir, sutun) -> SAM kutusu [x0, y0, x1, y1] + pay."""
    rs, cs = dilim
    return [max(cs.start - KUTU_PAY_PX, 0), max(rs.start - KUTU_PAY_PX, 0),
            min(cs.stop - 1 + KUTU_PAY_PX, W - 1), min(rs.stop - 1 + KUTU_PAY_PX, H - 1)]


kutular = ndi.find_objects(rf_etiket)    # kutular[id-1] = o binanin (satir, sutun) dilimi
istem_eski, istem_bol = [], []
bolunen_rf = 0
for bid in rf.bina_id:
    dilim = kutular[bid - 1]
    if dilim is None:
        continue
    r0, c0 = dilim[0].start, dilim[1].start
    maske = rf_etiket[dilim] == bid                       # sadece bu binanin pikselleri
    # --- (a) ESKI: tek kutu + representative_point benzeri ic nokta --------
    mesafe = ndi.distance_transform_edt(maske)            # kenara uzaklik (px)
    pr, pc = np.unravel_index(np.argmax(mesafe), mesafe.shape)   # en derin nokta
    istem_eski.append({"rf_id": bid, "kutu": kutu_yap(dilim),
                       "poz": [(c0 + pc, r0 + pr)], "neg": []})
    # --- (b) BOLUNMUS: mesafe donusumu tepeleri -----------------------------
    tepeler = peak_local_max(mesafe, min_distance=TEPE_MIN_MESAFE_PX,
                             threshold_abs=TEPE_MIN_DEGER_PX, labels=maske.astype(int),
                             exclude_border=False)
    if len(tepeler) <= 1:                                 # tek ev -> eski istemle ayni
        istem_bol.append(istem_eski[-1] | {"parca": 0})   # "|" : sozluge alan ekle
        continue
    isaret = np.zeros(maske.shape, int)
    for k, (tr, tc) in enumerate(tepeler, start=1):
        isaret[tr, tc] = k
    havza = watershed(-mesafe, isaret, mask=maske)        # tepelerden su doldur
    alt = []
    for k, (tr, tc) in enumerate(tepeler, start=1):
        if (havza == k).sum() * 0.09 < PARCA_MIN_M2:
            continue                                      # cok kucuk parca: ev degil
        rr, cc = ndi.find_objects((havza == k).astype(int))[0]
        alt.append(((slice(r0 + rr.start, r0 + rr.stop), slice(c0 + cc.start, c0 + cc.stop)),
                    (c0 + tc, r0 + tr)))
    if len(alt) <= 1:
        istem_bol.append(istem_eski[-1] | {"parca": 0})
        continue
    bolunen_rf += 1
    for k, (d, nokta) in enumerate(alt):
        kardes = [n for j, (_, n) in enumerate(alt) if j != k]   # diger evlerin merkezleri
        istem_bol.append({"rf_id": bid, "kutu": kutu_yap(d), "poz": [nokta],
                          "neg": kardes, "parca": k + 1})
print(f"Istem: eski {len(istem_eski)}, bolunmus {len(istem_bol)} "
      f"({bolunen_rf} RF poligonu {len(istem_bol) - len(istem_eski) + bolunen_rf} eve bolundu)")

# =============================================================================
# 4) PARCALARA ATA (10_ ile ayni mantik)
# =============================================================================
def baslangiclar(n):
    b = list(range(0, n - PARCA, ADIM)); b.append(n - PARCA); return b


parcalar = [(r, c) for r in baslangiclar(H) for c in baslangiclar(W)]


def ata(istemler):
    d = defaultdict(list)
    for i in istemler:
        x0, y0, x1, y1 = i["kutu"]
        for r, c in parcalar:
            if c <= x0 and x1 < c + PARCA and r <= y0 and y1 < r + PARCA:
                d[(r, c)].append(i); break
    return d


atama = {"eski": ata(istem_eski), "bolunmus": ata(istem_bol)}

# =============================================================================
# 5) SAM: her parcayi BIR KEZ kodla, iki istem setini de sor
# =============================================================================
sam = sam_model_registry["vit_b"](checkpoint=str(MODEL)).to("cpu")
tahminci = SamPredictor(sam)


def sor(istem, r, c):
    """Pozitif + negatif noktalar ve kutu ile sor; olmazsa sadece noktalarla.
    Donus: (maske, skor)"""
    noktalar = np.array([(x - c, y - r) for x, y in istem["poz"] + istem["neg"]], float)
    etiketler = np.array([1] * len(istem["poz"]) + [0] * len(istem["neg"]))
    x0, y0, x1, y1 = istem["kutu"]
    m, s, _ = tahminci.predict(point_coords=noktalar, point_labels=etiketler,
                               box=np.array([x0 - c, y0 - r, x1 - c, y1 - r]),
                               multimask_output=False)
    if s[0] >= KUTU_DENEME_ESIK:
        return m[0], float(s[0])
    m, s, _ = tahminci.predict(point_coords=noktalar, point_labels=etiketler,
                               multimask_output=True)
    s = np.where(m.sum(axis=(1, 2)) * 0.09 <= ALAN_MAX_M2, s, 0)
    k = int(np.argmax(s))
    return m[k], float(s[k])


sonuc = {"eski": [], "bolunmus": []}
tum_parcalar = sorted(set(atama["eski"]) | set(atama["bolunmus"]))
t_bas = time.perf_counter()
for i, (r, c) in enumerate(tum_parcalar, start=1):
    tahminci.set_image(rgb[r:r + PARCA, c:c + PARCA])     # AGIR ADIM (bir kez)
    for ad in ("eski", "bolunmus"):
        for istem in atama[ad].get((r, c), []):
            m, s = sor(istem, r, c)
            if m.sum() == 0:
                continue
            dilim = ndi.find_objects(m.astype(int))[0]    # maskenin kutusu
            sonuc[ad].append({
                "rf_id": istem["rf_id"], "parca": istem.get("parca", 0), "skor": s,
                "r0": r + dilim[0].start, "c0": c + dilim[1].start,
                "maske": m[dilim].copy(),                  # sadece kutu kadar (kirpilmis)
            })
    print(f"  parca {i:>2}/{len(tum_parcalar)}  toplam {time.perf_counter() - t_bas:5.0f} sn")

for ad, liste in sonuc.items():
    joblib.dump(liste, CIKTI / f"maskeler_{ad}.joblib", compress=3)
    print(f"{ad:>8}: {len(liste)} maske kaydedildi")

# =============================================================================
# 6) GORSEL: istem bolme once/sonra (yakin plan)
# =============================================================================
kapsam = (sinir.left, sinir.right, sinir.bottom, sinir.top)
r0, c0, n = KESIT
x_sol, y_ust = transform * (c0, r0)
x_sag, y_alt = transform * (c0 + n, r0 + n)
fig, ax = plt.subplots(1, 2, figsize=(14, 7))
for a, (ad, liste, baslik) in zip(ax, [
        ("eski", istem_eski, "ONCE: her RF poligonu = 1 istem"),
        ("bolunmus", istem_bol, "SONRA: mesafe donusumu tepeleri = her eve 1 istem")]):
    a.imshow(rgb, extent=kapsam)
    rf.boundary.plot(ax=a, color="#eb6834", lw=1.2)
    for ist in liste:
        x0, y0, x1, y1 = ist["kutu"]
        (X0, Y0), (X1, Y1) = transform * (x0, y0), transform * (x1, y1)
        a.add_patch(plt.Rectangle((X0, Y1), X1 - X0, Y0 - Y1, fill=False,
                                  ec="white", lw=0.8, ls="--"))
        for x, y in ist["poz"]:
            X, Y = transform * (x, y); a.plot(X, Y, "o", ms=7, mfc="#1baf7a", mec="white")
        for x, y in ist["neg"]:
            X, Y = transform * (x, y); a.plot(X, Y, "x", ms=6, mew=2, color="#e34948")
    a.set_xlim(x_sol, x_sag); a.set_ylim(y_alt, y_ust)
    a.set_xticks([]); a.set_yticks([]); a.set_title(baslik, fontsize=11)
fig.text(0.5, 0.02, "turuncu = RF poligonu   beyaz kesikli = SAM kutusu   "
         "yesil nokta = pozitif istem   kirmizi x = negatif istem (komsu ev)",
         ha="center", fontsize=10)
fig.suptitle(f"{KOD.upper()}-1  ({KAYNAK} istemleri) Birlesik RF binalarini bolme: her eve ayri istem", fontsize=13)
plt.tight_layout(rect=(0, 0.04, 1, 1))
plt.savefig(FIG / f"{KOD}_1_istem_bolme.png", dpi=85)
print(f"Gorsel: {KOD}_1_istem_bolme.png   Sonraki adim: 13_sam_iyilestirme_olcum.py {KAYNAK}")
