"""
11_referans_dogruluk.py  -  Bolum D: OLCUM CETVELI (baseline)
=============================================================
Ne yapar?
  1. Microsoft Building Footprints (MS) bina poligonlarini Planetary Computer'dan
     indirir (bir kez; sonra data/referans/ms_binalar.gpkg'den okur).
  2. Calisma alanina kirpar, NAIP ile ayni projeksiyona (EPSG:26917) cevirir.
  3. kural / rf / sam bina katmanlarini bu referansa gore olcer
     (precision, recall, F1, alan IoU, duzgunluk) -> outputs/metrikler/bina_metrikleri.csv
  4. Sunum gorselleri: d_1 (referans dogru mu?), d_2 (metrik grafigi),
     d_3 (her yontemin hata haritasi).
Calistirma:  .venv\\Scripts\\python.exe src\\11_referans_dogruluk.py

KAVRAMLAR
---------
* Baseline (temel cizgi): Hicbir iyilestirme yapmadan once olculen deger.
  Sonraki her ayar bu sayilarla karsilastirilir ("once" = baseline).
* GeoParquet: Sutun bazli, sikistirilmis tablo dosyasi (+ geometri sutunu).
  Cok buyuk vektor veriyi parcalara (partition) bolup saklamaya yarar.
* Quadkey: Dunyayi 4'e, her parcayi tekrar 4'e bolen kare izgaranin adresi
  (web harita karolari). MS verisi 9. seviye quadkey'lere bolunmus; bizim alan
  '032003300' karesinde. Sadece o dosyayi indiriyoruz (~27 MB), ABD'nin tamamini degil.
* Olcum tanimlari (TP/FP/FN, IoU, F1...) icin bkz. src/olcum.py basligi.

ARAC REHBERI (Python  ->  SQL/PostGIS  ->  QGIS)
------------------------------------------------
* pystac_client.Client.open(...).get_item(...)
      -> (SQL karsiligi yok) STAC = uydu/vektor veri katalogu; QGIS: STAC eklentisi
* adlfs.AzureBlobFileSystem: Azure bulut depolamaya dosya sistemi gibi erisim
* gpd.read_parquet(f)       -> ogr2ogr ile parquet okumak; QGIS: katman ekle (GDAL >= 3.5)
* gdf.cx[xmin:xmax, ymin:ymax]  -> WHERE geom && ST_MakeEnvelope(...)  (kutu filtresi)
* gdf.to_crs(26917)          -> ST_Transform(geom, 26917);  QGIS: Reproject layer
* gpd.clip(gdf, kutu)        -> ST_Intersection(geom, kutu);  QGIS: Clip
* olcum.olc(...)             -> bkz. src/olcum.py (sjoin = ST_Intersects JOIN)
"""
import json
import math
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")                      # ekransiz cizim (pencere acmadan PNG kaydet)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from shapely.affinity import translate
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent))   # src/ klasorunu import yoluna ekle
import olcum                                               # bizim ortak olcum modulumuz

# =============================================================================
# 1) YOLLAR ve AYARLAR
# =============================================================================
ROOT = Path(__file__).resolve().parent.parent
NAIP = ROOT / "data" / "raw" / "naip_aoi.tif"
REF = ROOT / "data" / "referans" / "ms_binalar.gpkg"
VEKTOR = ROOT / "outputs" / "vectors"
FIG = ROOT / "outputs" / "figures"
METRIK = ROOT / "outputs" / "metrikler"
for d in (REF.parent, FIG, METRIK):
    d.mkdir(parents=True, exist_ok=True)

YONTEMLER = ["kural", "rf", "sam"]
RENK = {"kural": "#2a78d6", "rf": "#eb6834", "sam": "#1baf7a"}   # sabit renk = sabit yontem
AD = {"kural": "A  Kural", "rf": "B  RF", "sam": "C  RF+SAM"}
KESIT = (2060, 1760, 300)   # yakin plan (satir, sutun, boyut px) - onceki bolumlerle ayni yer
MS_ITEM = "United-States_2022-07-06"

with rasterio.open(NAIP) as src:
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)
    sinir, transform, crs = src.bounds, src.transform, src.crs
AOI = box(*sinir)                                   # calisma alani kutusu (EPSG:26917)


# =============================================================================
# 2) REFERANSI INDIR (sadece ilk calistirmada)
# =============================================================================
def quadkey(lon, lat, z):
    """(boylam, enlem) noktasinin z seviyesindeki quadkey adresi."""
    n = 2 ** z
    x = int((lon + 180) / 360 * n)                                   # karo sutunu
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)  # karo satiri
    # Her seviyede x'in ve y'nin bir bitini birlestir: rakam = xbit + 2*ybit (0-3)
    return "".join(str(((x >> i) & 1) + 2 * ((y >> i) & 1)) for i in range(z - 1, -1, -1))


if not REF.exists():
    import adlfs
    import planetary_computer as pc
    import pystac_client

    print("MS Building Footprints indiriliyor (ilk sefer)...")
    katalog = pystac_client.Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace)
    varlik = katalog.get_collection("ms-buildings").get_item(MS_ITEM).assets["data"]
    fs = adlfs.AzureBlobFileSystem(**varlik.extra_fields["table:storage_options"])

    aoi_wgs = gpd.GeoSeries([AOI], crs=crs).to_crs(4326).iloc[0]   # kutuyu dereceye cevir
    merkez = aoi_wgs.centroid
    klasor = varlik.href.replace("abfs://", "") + f"/quadkey={quadkey(merkez.x, merkez.y, 9)}"
    parcalar = []
    for dosya in fs.ls(klasor):                    # klasordeki parquet dosyalari
        with fs.open(dosya) as f:
            g = gpd.read_parquet(f)
        xmin, ymin, xmax, ymax = aoi_wgs.bounds
        parcalar.append(g.cx[xmin:xmax, ymin:ymax])   # sadece kutuya degenler
    ms = gpd.GeoDataFrame(pd.concat(parcalar), crs=parcalar[0].crs)   # parcalari alt alta ekle (UNION ALL)
    ms = ms.to_crs(crs)                             # EPSG:26917 (metre)
    ms = gpd.clip(ms, AOI)                          # kenardaki binalari kutu sinirinda kes
    ms = ms[ms.geom_type.isin(["Polygon", "MultiPolygon"])][["geometry"]]
    ms = ms.reset_index(drop=True)
    ms["ref_id"] = np.arange(1, len(ms) + 1)
    ms.to_file(REF, layer="ms_binalar", driver="GPKG")
    print(f"Kaydedildi: {REF}  ({len(ms)} bina)")

ref_ham = gpd.read_file(REF, layer="ms_binalar")
# Kenarda kesilip kirintiya donen referanslari at (< 10 m2: bina degil, kesim artigi)
ref_ham = ref_ham[ref_ham.area >= 10].reset_index(drop=True)
print(f"Referans (MS) bina: {len(ref_ham)}, toplam {ref_ham.area.sum() / 1e4:.2f} ha")

katman = {}
for y in YONTEMLER:
    g = gpd.read_file(VEKTOR / y / "binalar.gpkg", layer="binalar")
    katman[y] = gpd.clip(g, AOI)                   # ayni sinir: adil karsilastirma

# =============================================================================
# 3) REFERANS KAYMASI: MS poligonlari NAIP'e gore kaymis mi?
# =============================================================================
# MS binalari BASKA bir goruntuden (farkli yil, farkli bakis acisi) cizildi.
# Hata haritasinda sari kesikli kutular catilara gore hep ayni yone kaymisti.
# Butun referansi (dx, dy) kadar kaydirip, uc yontemin ORTALAMA alan IoU'sunu
# en yuksek yapan kaymayi ariyoruz (izgara arama, 0,3 m = 1 piksel adim).
# Sadece 2 sayi (dx, dy) ogreniyoruz: binalarin sekli degismez, bu yuzden
# hicbir yontemi kayirmaz. SQL karsiligi: ST_Translate(geom, dx, dy).
birlesik = {y: katman[y].union_all() for y in YONTEMLER}   # her yontem tek parca
R0 = ref_ham.union_all()
adim = np.round(np.arange(-3, 3.01, 0.3), 2)
skor = np.zeros((len(adim), len(adim)))
for i, dy in enumerate(adim):
    for j, dx in enumerate(adim):
        Rk = translate(R0, dx, dy)
        skor[i, j] = np.mean([Rk.intersection(T).area / Rk.union(T).area
                              for T in birlesik.values()])
i, j = np.unravel_index(np.argmax(skor), skor.shape)
DX, DY = float(adim[j]), float(adim[i])
print(f"Referans kaymasi: dx={DX:+.1f} m, dy={DY:+.1f} m  "
      f"(ort. alan IoU {skor[len(adim)//2, len(adim)//2]:.3f} -> {skor[i, j]:.3f})")
(REF.parent / "kayma.json").write_text(json.dumps({"dx": DX, "dy": DY}))
ref = olcum.referans_oku()                     # kaydirilmis referans (sonraki scriptler de bunu kullanir)

# =============================================================================
# 4) OLC (baseline) - hem ham hem kaydirilmis referansla
# =============================================================================
satirlar = []
for y in YONTEMLER:
    for ad, r in (("hamref", ref_ham), ("", ref)):
        s = olcum.olc(katman[y], r, etiket=f"baseline_{y}" + (f"_{ad}" if ad else ""))
        s["yontem"] = y
        satirlar.append(s)
        print(f"{y:>6} {ad or 'kaydirilmis':>11}: n={s['tahmin_n']:4d}  P={s['precision']:.3f}  "
              f"R={s['recall']:.3f}  F1={s['F1']:.3f}  alanIoU={s['alan_IoU']:.3f}  "
              f"kose={s['kose_medyan']:.0f}  dik={s['dik_aci_orani']:.2f}")
# Referansin kendi duzgunlugu: "hedef" deger olarak tabloya koy
d = olcum.duzgunluk(ref)
satirlar.append({"etiket": "referans_ms", "yontem": "ms", "tahmin_n": len(ref), **d})
tablo = olcum.kaydet(satirlar, METRIK / "bina_metrikleri.csv")
print(f"Metrikler: {METRIK / 'bina_metrikleri.csv'}")

# =============================================================================
# 5) GORSELLER
# =============================================================================
kapsam = (sinir.left, sinir.right, sinir.bottom, sinir.top)
r0, c0, n = KESIT
x_sol, y_ust = transform * (c0, r0)               # piksel -> harita (m)
x_sag, y_alt = transform * (c0 + n, r0 + n)
YAKIN = (x_sol, x_sag, y_alt, y_ust)


def zemin(ax, pencere=None, baslik=""):
    ax.imshow(rgb, extent=kapsam)
    if pencere:
        ax.set_xlim(pencere[0], pencere[1]); ax.set_ylim(pencere[2], pencere[3])
    ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(''); ax.set_ylabel('')
    ax.set_title(baslik, fontsize=11)


# --- d_1: Referans dogru mu? (genel + yakin plan) ----------------------------
fig, ax = plt.subplots(1, 2, figsize=(14, 7))
zemin(ax[0], baslik=f"MS Building Footprints - {len(ref)} bina (tum alan)")
ref.boundary.plot(ax=ax[0], color="yellow", linewidth=0.6)
ax[0].add_patch(plt.Rectangle((x_sol, y_alt), x_sag - x_sol, y_ust - y_alt,
                              fill=False, ec="white", lw=1.5))
zemin(ax[1], YAKIN, f"Yakin plan: ham (kirmizi kesikli) / {DX:+.1f}, {DY:+.1f} m kaydirilmis (sari)")
ref_ham.boundary.plot(ax=ax[1], color="#e34948", linewidth=1.2, linestyle="--")
ref.boundary.plot(ax=ax[1], color="yellow", linewidth=1.5)
fig.suptitle("D1  Olcum cetveli: Microsoft Building Footprints (2022) - referans da hatali olabilir",
             fontsize=13)
plt.tight_layout()
plt.savefig(FIG / "d_1_referans_kontrol.png", dpi=85)
plt.close()

# --- d_2: Baseline metrikleri ------------------------------------------------
# Iki ayri panel: dogruluk (0-1) ve duzgunluk (farkli olcek -> ayri eksen, cift eksen YOK)
t = tablo[tablo.etiket.isin([f"baseline_{y}" for y in YONTEMLER])].set_index("yontem").loc[YONTEMLER]
fig, ax = plt.subplots(1, 2, figsize=(14, 5), gridspec_kw={"width_ratios": [3, 2]})
olcutler = [("precision", "Precision"), ("recall", "Recall"), ("F1", "F1"),
            ("alan_IoU", "Alan IoU")]
gen = 0.26
for i, y in enumerate(YONTEMLER):
    x = np.arange(len(olcutler)) + (i - 1) * gen
    v = [t.loc[y, k] for k, _ in olcutler]
    ax[0].bar(x, v, gen * 0.92, color=RENK[y], label=AD[y])
    for xi, vi in zip(x, v):
        ax[0].text(xi, vi + 0.01, f"{vi:.2f}", ha="center", fontsize=8, color="#52514e")
ax[0].set_xticks(np.arange(len(olcutler)), [a for _, a in olcutler])
ax[0].set_ylim(0, 1); ax[0].set_title("Dogruluk (MS referansina gore, IoU >= 0,5)")
ax[0].legend(frameon=False, loc="upper right")
ms_d = tablo[tablo.etiket == "referans_ms"].iloc[0]
duz = [("dik_aci_orani", "Dik aci orani"), ("dikdortgensellik", "Dikdortgensellik")]
for i, y in enumerate(YONTEMLER):
    x = np.arange(len(duz)) + (i - 1) * gen
    v = [t.loc[y, k] for k, _ in duz]
    ax[1].bar(x, v, gen * 0.92, color=RENK[y], label=AD[y])
    for xi, vi in zip(x, v):
        ax[1].text(xi, vi + 0.01, f"{vi:.2f}", ha="center", fontsize=8, color="#52514e")
for j, (k, _) in enumerate(duz):                   # referansin degeri = hedef cizgisi
    ax[1].hlines(ms_d[k], j - 0.45, j + 0.45, colors="#0b0b0b", linestyles="--", lw=1)
ax[1].text(1.47, ms_d["dikdortgensellik"], "MS", va="center", fontsize=8)
ax[1].set_xticks(np.arange(len(duz)), [a for _, a in duz])
ax[1].set_ylim(0, 1.05); ax[1].set_title("Duzgunluk (kesikli cizgi = MS referansi)")
for a in ax:
    a.spines[["top", "right"]].set_visible(False)
fig.suptitle("D2  Baseline: iyilestirmeden ONCE uc yontem", fontsize=13)
plt.tight_layout()
plt.savefig(FIG / "d_2_baseline_metrikler.png", dpi=90)
plt.close()

# --- d_3: Hata haritasi (yakin plan): dogru / fazla / kacan ------------------
fig, ax = plt.subplots(1, 3, figsize=(18, 6.5))
for a, y in zip(ax, YONTEMLER):
    g = katman[y].reset_index(drop=True)
    _, _, t_ok, r_ok = olcum.eslestir(g, ref)
    s = t.loc[y]
    zemin(a, YAKIN, f"{AD[y]}  F1={s.F1:.2f}  P={s.precision:.2f}  R={s.recall:.2f}")
    ref[~r_ok].boundary.plot(ax=a, color="yellow", lw=1.2, linestyle="--")  # kacan (FN)
    g[t_ok].boundary.plot(ax=a, color="#1baf7a", lw=1.6)                    # dogru (TP)
    g[~t_ok].boundary.plot(ax=a, color="#e34948", lw=1.6)                   # fazla/kotu (FP)
fig.text(0.5, 0.02, "yesil = dogru bina (IoU>=0,5)   kirmizi = eslesmeyen cizim (FP)   "
         "sari kesikli = kacan referans bina (FN)", ha="center", fontsize=11)
fig.suptitle("D3  Hata haritasi - yakin plan", fontsize=13)
plt.tight_layout(rect=(0, 0.04, 1, 1))
plt.savefig(FIG / "d_3_hata_haritasi.png", dpi=85)
plt.close()
print("Gorseller: d_1_referans_kontrol.png, d_2_baseline_metrikler.png, d_3_hata_haritasi.png")
