"""
13_sam_iyilestirme_olcum.py  -  Bolum C2: her iyilestirmeyi AYRI olc, once/sonra goster
======================================================================================
12_'nin kaydettigi SAM maskelerinden bina katmani uretir ve her adimi MS referansina
gore olcer. Her deney bir oncekinden TEK bir ayar farkiyla ayrilir:

  C2-0  eski istem,     esik 0,80, dikdortgen kurali   (10_+05_'in tekrari = ONCE)
  C2-1  BOLUNMUS istem, esik 0,80, dikdortgen kurali   -> istem bolmenin etkisi
  C2-2  secilen istem*, ESIK = referansa gore en iyi    -> esik seciminin etkisi
  C2-3  secilen istem*, en iyi esik, ORTOGONAL kural    -> duzenlestirmenin etkisi (= SONRA)
  * bolme F1'i dusurduyse eski istem seti kullanilir.

Cikti: outputs/vectors/sam2|sam3/binalar.gpkg (katman 'binalar'), metrikler CSV'ye eklenir,
gorseller c2_* (rf istemleri) ya da c3_* (rf2 istemleri; C3 = iyilestirilmis RF + SAM).
Parametre: [rf|rf2] (12_ ile ayni).   Calistirma:.venv\\Scripts\\python.exe src\\13_sam_iyilestirme_olcum.py

KAVRAMLAR
---------
* Skor esigi: SAM her maske icin "bu maske ne kadar iyi" tahmini (0-1) verir.
  Esik yukselirse: daha az ama daha emin bina -> precision artar, recall duser.
  En iyi esik = F1'in tepe noktasi. Bunu referansa bakarak seciyoruz; bu bir
  "ayar (kalibrasyon)" adimidir. Durust olmak icin: secimi alanin BATI yarisinda
  yapip DOGU yarisinda da kontrol ediyoruz (asiri uyum/overfitting var mi?).
* Ust uste binen maskeler: Bolunmus istemlerde iki maske ayni pikseli isteyebilir.
  Yuksek skorlu maske once boyanir, digeri sadece bos piksellere yazar
  ("skoru yuksek olan kazanir"; 10_'da "ilk gelen kazanir"di).
* Ortogonal kural: bkz. src/duzenle.py

ARAC REHBERI (Python  ->  SQL/PostGIS  ->  QGIS)
------------------------------------------------
* rasterio.features.shapes  -> ST_DumpAsPolygons(rast);  QGIS: Polygonize
* gdf.dissolve(by="id")      -> SELECT id, ST_Union(geom) ... GROUP BY id;  QGIS: Dissolve
* gdf[gdf.area >= 30]        -> WHERE ST_Area(geom) >= 30
* gpd.clip(g, kutu)          -> ST_Intersection(geom, kutu)
* olcum.olc / duzenle.duzenle_seri -> bkz. ilgili dosyalarin basligi
"""
import sys
from pathlib import Path

import geopandas as gpd
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.features import shapes
from shapely.geometry import box, shape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duzenle
import olcum

# =============================================================================
# 1) YOLLAR / AYARLAR
# =============================================================================
ROOT = Path(__file__).resolve().parent.parent
NAIP = ROOT / "data" / "raw" / "naip_aoi.tif"
KAYNAK = sys.argv[1] if len(sys.argv) > 1 else "rf"   # 12_ hangi RF ile calistirildi
K = "c2" if KAYNAK == "rf" else "c3"                  # deney/gorsel kodu
KU = K.upper()
SAM_AD = "sam2" if KAYNAK == "rf" else "sam3"         # klasor adi
MASKE = ROOT / "data" / "processed" / SAM_AD
CIKTI = ROOT / "outputs" / "vectors" / SAM_AD / "binalar.gpkg"
FIG = ROOT / "outputs" / "figures"
CSV = ROOT / "outputs" / "metrikler" / "bina_metrikleri.csv"
CIKTI.parent.mkdir(parents=True, exist_ok=True)
MIN_ALAN_M2 = 30                       # 05_ ile ayni
ESKI_ESIK = 0.80                       # 10_'daki SKOR_MIN
ESIKLER = np.round(np.arange(0.80, 0.951, 0.01), 2)   # 0,95 ustunde neredeyse hic maske kalmiyor
KESIT = (2060, 1760, 300)

with rasterio.open(NAIP) as src:
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)
    transform, sinir, crs = src.transform, src.bounds, src.crs
H, W = rgb.shape[:2]
AOI = box(*sinir)
ref = olcum.referans_oku()
maskeler = {ad: joblib.load(MASKE / f"maskeler_{ad}.joblib") for ad in ("eski", "bolunmus")}


# =============================================================================
# 2) MASKELER -> BINA POLIGONLARI
# =============================================================================
def poligonlar(liste, esik):
    """Esigi gecen maskeleri skor sirasiyla boya, poligona cevir (ham, sadelestirmesiz)."""
    etiket = np.zeros((H, W), "int32")
    secili = sorted((m for m in liste if m["skor"] >= esik), key=lambda m: -m["skor"])
    for i, m in enumerate(secili, start=1):
        h, w = m["maske"].shape
        bolge = etiket[m["r0"]:m["r0"] + h, m["c0"]:m["c0"] + w]   # gorunum (kopya degil)
        bolge[m["maske"] & (bolge == 0)] = i                     # sadece bos piksellere
    kayit = [{"id": int(v), "geometry": shape(g)}
             for g, v in shapes(etiket, mask=etiket > 0, connectivity=4, transform=transform)]
    g = gpd.GeoDataFrame(kayit, crs=crs).dissolve(by="id", as_index=False)
    return g[g.area >= MIN_ALAN_M2].reset_index(drop=True)


def duzenli(ham, kural):
    geom, sekil = duzenle.duzenle_seri(ham.geometry, kural)
    g = gpd.GeoDataFrame({"sekil": sekil}, geometry=geom, crs=crs)
    g = gpd.clip(g[g.area >= MIN_ALAN_M2], AOI).reset_index(drop=True)
    g["bina_id"] = np.arange(1, len(g) + 1)
    return g


sonuc, satir = {}, []


def deney(kod, aciklama, istem, esik, kural):
    ham = poligonlar(maskeler[istem], esik)
    g = duzenli(ham, kural)
    s = olcum.olc(g, ref, etiket=kod)
    s.update(yontem=SAM_AD, aciklama=aciklama)
    sonuc[kod] = (g, s); satir.append(s)
    print(f"{kod}: {aciklama:<45} n={len(g):4d} P={s['precision']:.3f} R={s['recall']:.3f} "
          f"F1={s['F1']:.3f} alanIoU={s['alan_IoU']:.3f} kose={s['kose_medyan']:.0f} "
          f"dik={s['dik_aci_orani']:.2f}")
    return ham


deney(f"{K}_0", "eski istem, esik 0,80, dikdortgen", "eski", ESKI_ESIK, "dikdortgen")
deney(f"{K}_1", "bolunmus istem, esik 0,80, dikdortgen", "bolunmus", ESKI_ESIK, "dikdortgen")
# Bolme F1'i dusurduyse sonraki adimlarda ESKI istemle devam et (A ve B'deki kuralla ayni:
# ise yaramayan ayar zincire tasinmaz).
ISTEM = "bolunmus" if sonuc[f"{K}_1"][1]["F1"] >= sonuc[f"{K}_0"][1]["F1"] else "eski"
print(f"  Sonraki adimlarda kullanilacak istem seti: {ISTEM}")

# --- Esik taramasi (secilen istem seti, hizli olsun diye sadece dikdortgen kurali) ---
bati = box(sinir.left, sinir.bottom, (sinir.left + sinir.right) / 2, sinir.top)
dogu = box((sinir.left + sinir.right) / 2, sinir.bottom, sinir.right, sinir.top)
ref_b, ref_d = gpd.clip(ref, bati), gpd.clip(ref, dogu)
tarama = []
for e in ESIKLER:
    g = duzenli(poligonlar(maskeler[ISTEM], e), "dikdortgen")
    s = olcum.olc(g, ref)
    sb = olcum.olc(gpd.clip(g, bati), ref_b)["F1"]
    sd = olcum.olc(gpd.clip(g, dogu), ref_d)["F1"]
    tarama.append((e, s["precision"], s["recall"], s["F1"], sb, sd))
    print(f"  esik {e:.2f}: P={s['precision']:.3f} R={s['recall']:.3f} F1={s['F1']:.3f} "
          f"(bati {sb:.3f}, dogu {sd:.3f})")
tarama = np.array(tarama)
EN_IYI = float(tarama[np.argmax(tarama[:, 4]), 0])      # BATI yarisinda en iyi F1
print(f"Secilen esik (bati yarisina gore): {EN_IYI:.2f}  "
      f"(tum alanda en iyi: {tarama[np.argmax(tarama[:, 3]), 0]:.2f})")

deney(f"{K}_2", f"{ISTEM} istem, esik {EN_IYI:.2f}, dikdortgen", ISTEM, EN_IYI, "dikdortgen")
deney(f"{K}_3", f"{ISTEM} istem, esik {EN_IYI:.2f}, ORTOGONAL", ISTEM, EN_IYI, "ortogonal")
olcum.kaydet(satir, CSV)

final = sonuc[f"{K}_3"][0]
final["alan_m2"] = final.area.round(1)
final["yontem"] = SAM_AD
if CIKTI.exists():
    CIKTI.unlink()
final.to_file(CIKTI, layer="binalar", driver="GPKG")
print(f"Kaydedildi: {CIKTI}  ({len(final)} bina)")

# =============================================================================
# 3) GORSELLER
# =============================================================================
kapsam = (sinir.left, sinir.right, sinir.bottom, sinir.top)
r0, c0, n = KESIT
x_sol, y_ust = transform * (c0, r0)
x_sag, y_alt = transform * (c0 + n, r0 + n)


def once_sonra(kod_a, kod_b, baslik, dosya):
    fig, ax = plt.subplots(1, 2, figsize=(14, 7.4))
    for a, kod, ust in zip(ax, (kod_a, kod_b), ("ONCE", "SONRA")):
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
    plt.tight_layout(rect=(0, 0.03, 1, 0.94))
    plt.savefig(FIG / dosya, dpi=85)
    plt.close()


once_sonra(f"{K}_0", f"{K}_1", f"{KU}-1  Istem bolme: birlesik RF poligonu -> her eve ayri istem",
           f"{K}_1b_istem_bolme_sonuc.png")
once_sonra(f"{K}_1", f"{K}_2", f"{KU}-2  Skor esigi 0,80 -> {EN_IYI:.2f} (referansla kalibrasyon)",
           f"{K}_2b_esik_sonuc.png")
once_sonra(f"{K}_2", f"{K}_3", f"{KU}-3  Duzenlestirme: dikdortgen-ya-da-hic -> ortogonallestirme",
           f"{K}_3_ortogonal.png")
once_sonra(f"{K}_0", f"{K}_3", f"{KU}  Toplam: tum iyilestirmeler birlikte", f"{K}_4_toplam_once_sonra.png")

# --- Esik -> F1 grafigi ------------------------------------------------------
fig, ax = plt.subplots(figsize=(9, 5))
ax.plot(tarama[:, 0], tarama[:, 1], color="#2a78d6", lw=2, label="Precision")
ax.plot(tarama[:, 0], tarama[:, 2], color="#eb6834", lw=2, label="Recall")
ax.plot(tarama[:, 0], tarama[:, 3], color="#1baf7a", lw=2.5, label="F1 (tum alan)")
ax.plot(tarama[:, 0], tarama[:, 5], color="#1baf7a", lw=1.5, ls="--", label="F1 (dogu yarisi, test)")
ax.axvline(EN_IYI, color="#52514e", lw=1, ls=":")
ax.text(EN_IYI + 0.003, 0.05, f"secilen esik {EN_IYI:.2f}\n(bati yarisinda en iyi F1)", fontsize=9)
ax.set_xlabel("SAM skor esigi"); ax.set_ylabel("deger"); ax.set_ylim(0, 1)
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, loc="lower left")
ax.set_title(f"{KU}-2  SAM skor esigi -> precision / recall / F1")
plt.tight_layout(); plt.savefig(FIG / f"{K}_2_esik_f1.png", dpi=90); plt.close()

# --- Metrik ozeti (adim adim) ------------------------------------------------
kodlar = [f"{K}_0", f"{K}_1", f"{K}_2", f"{K}_3"]
etiketler = ["Once\n(10_+05_)", "+ istem\nbolme", "+ esik\nkalibrasyonu", "+ ortogonal\nduzenleme"]
fig, ax = plt.subplots(1, 2, figsize=(14, 5))
for k, renk, ad in (("F1", "#1baf7a", "F1"), ("alan_IoU", "#2a78d6", "Alan IoU")):
    ax[0].plot(range(4), [sonuc[c][1][k] for c in kodlar], "o-", color=renk, lw=2, ms=8, label=ad)
    for i, c in enumerate(kodlar):
        ax[0].text(i, sonuc[c][1][k] + 0.015, f"{sonuc[c][1][k]:.2f}", ha="center", fontsize=9)
ax[0].set_ylim(0.4, 1); ax[0].set_title("Dogruluk"); ax[0].legend(frameon=False)
for k, renk, ad, kay in (("dik_aci_orani", "#eb6834", "Dik aci orani", -0.07),
                         ("dikdortgensellik", "#6250d6", "Dikdortgensellik", 0.03)):
    ax[1].plot(range(4), [sonuc[c][1][k] for c in kodlar], "o-", color=renk, lw=2, ms=8, label=ad)
    for i, c in enumerate(kodlar):          # kay: etiketler ust uste binmesin (biri alta)
        ax[1].text(i + 0.12, sonuc[c][1][k] + kay, f"{sonuc[c][1][k]:.2f}", fontsize=9)
ax[1].set_ylim(0, 1.1); ax[1].set_title("Duzgunluk (MS referansi ~1,0)"); ax[1].legend(frameon=False)
for a in ax:
    a.set_xticks(range(4), etiketler); a.spines[["top", "right"]].set_visible(False)
fig.suptitle(f"{KU}  Adim adim iyilestirme (her adim bir oncekine TEK ayar ekler)", fontsize=13)
plt.tight_layout(); plt.savefig(FIG / f"{K}_5_adim_adim_metrik.png", dpi=90); plt.close()
print(f"Gorseller: {K}_1b, {K}_2, {K}_2b, {K}_3, {K}_4, {K}_5")

# --- (sadece rf2) C2 sonucu -> C3 sonucu: iyilestirilmis RF istemlerinin etkisi ---
if KAYNAK != "rf":
    onceki = gpd.read_file(ROOT / "outputs" / "vectors" / "sam2" / "binalar.gpkg", layer="binalar")
    s = olcum.olc(onceki, ref, etiket="c2_3_tekrar")
    s.update(aciklama="C2 sonucu (08_ RF istemleri)")
    sonuc["c2_son"] = (onceki, s)
    once_sonra("c2_son", f"{K}_3", "C3  Iyilestirilmis RF (rf2) istemleri: C2 sonucu -> C3 sonucu",
               "c3_6_rf2_istem_etkisi.png")
    print("Gorsel: c3_6_rf2_istem_etkisi.png")
