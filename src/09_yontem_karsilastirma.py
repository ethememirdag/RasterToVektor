"""
ADIM B3 / C2 - Yontemlerin VEKTOR sonuclarinin karsilastirilmasi
================================================================
Ayni vektorlestirme zincirinden gecmis sonuclari yan yana koyuyoruz:
    outputs/vectors/kural/   (A3 kurallari -> A4 -> A5/A6)
    outputs/vectors/rf/      (B2 Random Forest -> A4 -> A5/A6)
    outputs/vectors/sam/     (C1 RF istemli SAM -> A5)   <- varsa otomatik eklenir
SAM sadece binalar icin kullanildi; SAM'in yol katmani olarak RF'nin yollari gosterilir.

ONEMLI: Bu bir DOGRULUK olcumu DEGIL. Elimizde "gercek" bina haritasi
(referans / ground truth) yok; sadece yontemlerin birbirine ne kadar
BENZEDIGINI ve NEREDE AYRISTIGINI olcuyoruz. Gercek dogruluk icin bir
referans veri (ornegin Microsoft Building Footprints) gerekir -> sonraki adim.

Cikti:
  Ekrana karsilastirma tablosu
  outputs/figures/b3_1_vektor_karsilastirma.png    (yontemler yan yana, tum alan + yakin plan)
  outputs/figures/b3_2_bina_uyumu_kural_rf.png     (ortak / sadece A / sadece B)
  outputs/figures/b3_2_bina_uyumu_rf_sam.png       (SAM varsa)


#############################################################################
#                ARAC REHBERI - bu dosyada yeni olan "kelimeler"             #
#############################################################################
---------------------------------------------------------------- PANDAS
import pandas as pd      -> tablo kutuphanesi. GeoPandas bunun uzerine kurulu
                            (GeoDataFrame = DataFrame + geometry sutunu).
pd.DataFrame(sozluk)     -> sozlukten tablo uret: {"sutun_adi": [degerler], ...}
tablo.to_string()        -> tabloyu ekrana duzgun hizali yazdir

---------------------------------------------------------------- GEOPANDAS (yeni)
gpd.overlay(a, b, how="intersection")   -> iki katmanin KESISIMI
                                          (QGIS: Vector > Geoprocessing > Intersection)
                                          (PostGIS: ST_Intersection)
gpd.overlay(a, b, how="difference")     -> a'nin b ile ORTUSMEYEN kismi
                                          (QGIS: Difference)
gpd.sjoin(a, b, predicate="intersects") -> MEKANSAL BIRLESTIRME (spatial join):
                                          a'nin her satirina, kesistigi b satirlarini ekler.
                                          SQL: SELECT ... FROM a JOIN b ON ST_Intersects(a.geom, b.geom)
a.index.isin(liste)      -> satir numarasi listede mi? (SQL: WHERE id IN (...))

---------------------------------------------------------------- PYTHON
def f(...) -> dict:      -> "-> dict" bir IPUCUDUR (type hint): "bu fonksiyon sozluk dondurur".
                            Python bunu kontrol etmez; okuyana ve PyCharm'a bilgi verir.
sozluk.get(anahtar, varsayilan) -> anahtar yoksa varsayilani dondur (hata verme)
#############################################################################
"""
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
import rasterio
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parent.parent
VEKTOR = ROOT / "outputs" / "vectors"
GIRDI_RGB = ROOT / "data" / "raw" / "naip_aoi.tif"
FIG = ROOT / "outputs" / "figures"

# klasor adi -> gosterim adi. Sira = grafikteki sutun sirasi.
TUM_YONTEMLER = {"kural": "Kural tabanli (A)", "rf": "Random Forest (B)", "sam": "RF + SAM (C)"}
YOL_KAYNAGI = {"sam": "rf"}        # SAM yol uretmedi -> RF'nin yollarini kullan
UYUM_CIFTLERI = [("kural", "rf"), ("rf", "sam")]   # ikili uyum haritalari

# Yakin plan pencereleri: (x_min, y_min, kenar_m) UTM metre. 150 m x 150 m.
#   1) yogun bitisik nizam
#   2) guneydeki ana yol (A'da koyu asfalt kaciriliyordu, RF bina sandi)
PENCERELER = [(509690, 3779800, 150), (509420, 3779757, 150)]


# =============================================================================
# 1) OKU - sadece ciktisi olan yontemleri al
# =============================================================================
YONTEMLER = {k: ad for k, ad in TUM_YONTEMLER.items()
             if (VEKTOR / k / "binalar.gpkg").exists()}
# Sozluk uretici + kosul: sadece binalar.gpkg dosyasi olan yontemleri tut.
# SQL: SELECT * FROM tum_yontemler WHERE dosya_var_mi
if len(YONTEMLER) < 2:
    raise SystemExit("HATA: karsilastirma icin en az 2 yontemin ciktisi gerekli "
                     "(once 04/05/06'yi 'kural' ve 'rf' ile calistir).")
print(f"Karsilastirilan yontemler: {list(YONTEMLER)}")

binalar, yollar = {}, {}            # iki bos sozluk: yontem -> GeoDataFrame
for k in YONTEMLER:
    binalar[k] = gpd.read_file(VEKTOR / k / "binalar.gpkg", layer="binalar")
    yol_klasoru = YOL_KAYNAGI.get(k, k)          # sam -> "rf", digerleri -> kendisi
    yollar[k] = gpd.read_file(VEKTOR / yol_klasoru / "yollar.gpkg", layer="yollar")


# =============================================================================
# 2) OZET TABLO
# =============================================================================
def ozet_cikar(b, y) -> dict:
    """Bir yontemin bina (b) ve yol (y) katmanindan karsilastirma olculeri."""
    return {
        "bina sayisi": len(b),
        "toplam bina alani (ha)": round(b.alan_m2.sum() / 10_000, 2),
        "medyan bina alani (m2)": round(b.alan_m2.median(), 0),
        "dikdortgen bina (%)": round((b.sekil == "dikdortgen").mean() * 100, 0),
        # (b.sekil == "dikdortgen") True/False sutunu; .mean() -> True orani
        "ortalama kose sayisi": round(b.kose_sayisi.mean(), 1),
        "medyan kompaktlik": round(b.kompaktlik.median(), 2),
        "yol parcasi": len(y),
        "toplam yol (km)": round(y.uzunluk_m.sum() / 1000, 2),
        "medyan yol genisligi (m)": y.genislik_m.median(),
    }


tablo = pd.DataFrame({ad: ozet_cikar(binalar[k], yollar[k]) for k, ad in YONTEMLER.items()})
# Sozluk uretici: {sutun_adi: {olcu: deger, ...}, ...} -> her yontem bir SUTUN olur.
print("=" * 70)
print("1) OZET KARSILASTIRMA")
print("=" * 70)
print(tablo.to_string())


# =============================================================================
# 3) MEKANSAL UYUM: iki yontem AYNI binalari mi buldu?
# =============================================================================
def uyum(a, b):
    """a ve b yontemlerinin bina katmanlarini karsilastirir, ekrana yazar ve
    ciziminde kullanilacak (ortak, sadece_a, sadece_b, iou) degerlerini dondurur."""
    ba, bb = binalar[a], binalar[b]
    ad_a, ad_b = TUM_YONTEMLER[a], TUM_YONTEMLER[b]
    print(f"\n--- {ad_a}  <->  {ad_b} ---")

    # Alan bazli: toplam bina alanlarinin IoU'su (A5'te tek bina icin kullanmistik)
    ortak = gpd.overlay(ba, bb, how="intersection", keep_geom_type=True)
    # keep_geom_type=True: "sonucta sadece POLIGON kalsin". Iki bina sadece bir kenardan
    # DEGIYORSA kesisimleri bir CIZGI, bir koseden degiyorsa bir NOKTA olur. Alani 0 olan
    # bu parcalari atmak istiyoruz. Varsayilan ayar da atar ama "attim" diye UYARI verir;
    # acikca True yazinca bunu bilerek istedigimizi soylemis oluruz ve uyari kesilir.
    ortak_alan = ortak.area.sum()
    iou = ortak_alan / (ba.area.sum() + bb.area.sum() - ortak_alan)   # kesisim / birlesim
    print(f"Ortak bina alani : {ortak_alan / 10_000:.2f} ha   |   alan bazli IoU: {iou:.2f}")

    # Nesne bazli: bir binanin, diger yontemde kesistigi bir bina var mi?
    #   sjoin her eslesme icin bir satir uretir; index_right = eslesen binanin satir no.
    eslesme = gpd.sjoin(ba, bb, predicate="intersects", how="inner")
    a_bulunan = ba.index.isin(eslesme.index)
    b_bulunan = bb.index.isin(eslesme.index_right)
    print(f"{ad_a} binalarinin karsiligi olan: {a_bulunan.sum()} / {len(ba)} "
          f"(%{a_bulunan.mean() * 100:.0f})")
    print(f"{ad_b} binalarinin karsiligi olan: {b_bulunan.sum()} / {len(bb)} "
          f"(%{b_bulunan.mean() * 100:.0f})")

    sadece_a = gpd.overlay(ba, bb, how="difference", keep_geom_type=True)
    sadece_b = gpd.overlay(bb, ba, how="difference", keep_geom_type=True)
    return ortak, sadece_a, sadece_b, iou


print("\n" + "=" * 70)
print("2) MEKANSAL UYUM (referans degil, yontemlerin birbirine gore durumu)")
print("=" * 70)
uyumlar = {}
for a, b in UYUM_CIFTLERI:
    if a in YONTEMLER and b in YONTEMLER:
        uyumlar[(a, b)] = uyum(a, b)
print("\nHangisi gercek bina, hangisi hata? -> Referans veriyle (sonraki adim).")

# =============================================================================
# 4) GORSELLER
# =============================================================================
with rasterio.open(GIRDI_RGB) as src:
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)
    s = src.bounds
kapsam = (s.left, s.right, s.bottom, s.top)


def harita_ciz(ax, yontem, pencere=None, baslik=""):
    """Bir eksene RGB + o yontemin binalari (kirmizi) + yollari (sari) cizer.
    pencere=None ise tum alan; (x, y, kenar) verilirse yakin plan."""
    ax.imshow(rgb, extent=kapsam, alpha=0.8)
    binalar[yontem].plot(ax=ax, facecolor="#c0392b", edgecolor="white", linewidth=0.4, alpha=0.8)
    yollar[yontem].plot(ax=ax, color="#ffd400", linewidth=2.2 if pencere else 1.4)
    if pencere:
        x, y, kenar = pencere
        ax.set_xlim(x, x + kenar)
        ax.set_ylim(y, y + kenar)
    else:
        ax.set_xlim(s.left, s.right)
        ax.set_ylim(s.bottom, s.top)
    ax.set_xticks([]), ax.set_yticks([])
    ax.set_xlabel(""), ax.set_ylabel("")   # geopandas'in otomatik "Easting [metre]" yazisini sil
    ax.set_title(baslik, fontsize=13)


# --- b3_1: 3 satir (tum alan + 2 yakin plan) x yontem sayisi kadar sutun ---
n = len(YONTEMLER)
fig, ax = plt.subplots(3, n, figsize=(7.5 * n, 22))
for sutun, (k, ad) in enumerate(YONTEMLER.items()):
    t = tablo[ad]
    harita_ciz(ax[0, sutun], k, None,
               f"{ad}\n{int(t['bina sayisi'])} bina, {t['toplam yol (km)']} km yol")
    # int(): tablo hem tam sayi hem ondalik icerdigi icin pandas her seyi ondalik
    # (float) yapti -> 716.0. int() ile tekrar tam sayiya ceviriyoruz.
    for satir, pencere in enumerate(PENCERELER, start=1):    # start=1 -> satir 1 ve 2
        harita_ciz(ax[satir, sutun], k, pencere, f"Yakin plan {satir}")
    # Tum alan haritasinda yakin plan kutularini goster
    for i, (x, y, kenar) in enumerate(PENCERELER, start=1):
        ax[0, sutun].add_patch(plt.Rectangle((x, y), kenar, kenar, fill=False,
                                             edgecolor="cyan", linewidth=2))
        ax[0, sutun].text(x, y + kenar + 8, str(i), color="cyan", fontsize=14, weight="bold")
fig.legend(handles=[Patch(facecolor="#c0392b", label="bina"),
                    Line2D([], [], color="#ffd400", linewidth=3, label="yol"),
                    Patch(facecolor="none", edgecolor="cyan", label="yakin plan alani")],
           loc="lower center", ncol=3, fontsize=13)
plt.tight_layout(rect=(0, 0.02, 1, 1))
plt.savefig(FIG / "b3_1_vektor_karsilastirma.png", dpi=75)

# --- b3_2: her cift icin bina uyum haritasi: ortak / sadece A / sadece B ---
for (a, b), (ortak, sadece_a, sadece_b, iou) in uyumlar.items():
    katmanlar = [(ortak, "#7b3294", "ikisi de bina dedi"),
                 (sadece_a, "#2b83ba", f"sadece {TUM_YONTEMLER[a]}"),
                 (sadece_b, "#fdae61", f"sadece {TUM_YONTEMLER[b]}")]
    fig, ax = plt.subplots(1, 2, figsize=(22, 10.5))
    for eksen, pencere in zip(ax, [None, PENCERELER[0]]):
        eksen.imshow(rgb, extent=kapsam, alpha=0.7)
        for gdf, renk, _ in katmanlar:
            gdf.plot(ax=eksen, facecolor=renk, edgecolor="none", alpha=0.85)
        if pencere:
            x, y, kenar = pencere
            eksen.set_xlim(x, x + kenar), eksen.set_ylim(y, y + kenar)
            eksen.set_title("Yakin plan 1", fontsize=14)
        else:
            eksen.set_xlim(s.left, s.right), eksen.set_ylim(s.bottom, s.top)
            eksen.set_title(f"{TUM_YONTEMLER[a]} vs {TUM_YONTEMLER[b]} - alan bazli IoU = "
                            f"{iou:.2f}", fontsize=14)
        eksen.set_xticks([]), eksen.set_yticks([])
        eksen.set_xlabel(""), eksen.set_ylabel("")
    fig.legend(handles=[Patch(facecolor=r, label=f"{ad} ({g.area.sum() / 10_000:.2f} ha)")
                        for g, r, ad in katmanlar], loc="lower center", ncol=3, fontsize=13)
    plt.tight_layout(rect=(0, 0.05, 1, 0.97))
    plt.savefig(FIG / f"b3_2_bina_uyumu_{a}_{b}.png", dpi=75)

print(f"\nGorseller kaydedildi: {FIG}")
plt.show()
