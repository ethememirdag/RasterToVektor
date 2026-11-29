"""
ADIM A4 - Maske temizleme (matematiksel morfoloji + nesne ayirma)
=================================================================
Amac: A3'un urettigi gurultulu sinif rasterindan, vektore cevrilmeye HAZIR
iki temiz maske uretmek:
  - BINA: her binanin kendi numarasi oldugu bir "etiket" rasteri (1, 2, 3, ...)
  - YOL : yol olan pikseller = 1, digerleri = 0

Neden gerekli?
  A3 ciktisini dogrudan vektore cevirirsek: binlerce 1-2 piksellik poligon,
  icinde delik olan catilar, birbirine yapismis evler ve "bina" sanilan
  asfalt ana yol elde ederiz. Temizlik, vektor kalitesinin %80'idir.

Kullanilan araclar - MATEMATIKSEL MORFOLOJI (ikili maske uzerinde sekil islemleri):
  Asindirma (erosion)  : Nesneyi kenarindan iceri dogru kemirir.
  Genisletme (dilation): Nesneyi kenarindan disari buyutur.
  ACMA (opening)       = once asindir, sonra genislet.
                         -> Ince cikintilari, ince kopruleri ve kucuk noktalari SILER.
  KAPAMA (closing)     = once genislet, sonra asindir.
                         -> Ince catlaklari ve kucuk bosluklari DOLDURUR.
  "disk(r)" = islemin ne kadar guclu oldugu (r piksel yaricapli daire).

  WATERSHED (su havzasi): Birbirine degen nesneleri ayirir. Her pikselin
  kenara uzakligi hesaplanir; binanin ortasi "tepe" olur. Tepelerden su
  doldurur gibi buyuyen bolgeler birlestikleri yerde sinir cizer.

Cikti:
  data/processed/bina_etiket.tif   (int32: 0 = bina degil, 1..N = bina numarasi)
  data/processed/yol_maske.tif     (uint8: 1 = yol)
  outputs/figures/a4_1_bina_adimlar.png
  outputs/figures/a4_2_sonuc.png
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import rasterio
from scipy import ndimage as ndi
from skimage import color, feature, measure, morphology, segmentation

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# YONTEM SECIMI  (B3'te eklendi - "refactoring")
# ---------------------------------------------------------------------------
# Bu script artik HANGI siniflandirmayi temizleyecegini bir parametreden okur:
#   "kural" -> A3'un kural tabanli sonucu  (data/processed/kural/siniflandirma.tif)
#   "rf"    -> B2'nin Random Forest sonucu (data/processed/rf/siniflandirma.tif)
# Boylece ayni temizleme kodu iki yonteme de AYNEN uygulanir -> adil karsilastirma.
#
# sys.argv = scripti calistirirken yazilan kelimelerin listesi.
#   "python 04_maske_temizleme.py kural"  ->  sys.argv = ["04_maske_temizleme.py", "kural"]
#   sys.argv[0] her zaman scriptin adi; [1] ilk parametre.
#   Parametre verilmezse (PyCharm'da yesil oka basinca) len(sys.argv) == 1 -> varsayilan "rf".
# PyCharm'da parametre vermek: Run > Edit Configurations... > "Script parameters" kutusu.
# Ya da asagidaki "rf" kelimesini "kural" yapip calistir. Ikisi de olur.
YONTEM = sys.argv[1] if len(sys.argv) > 1 else "rf"
if YONTEM not in ("kural", "rf", "sam"):
    raise SystemExit(f"HATA: bilinmeyen yontem '{YONTEM}'. kural / rf / sam olmali.")

ISLENMIS = ROOT / "data" / "processed" / YONTEM      # .../processed/rf
GIRDI_SINIF = ISLENMIS / "siniflandirma.tif"
GIRDI_RGB = ROOT / "data" / "raw" / "naip_aoi.tif"
CIKTI_BINA = ISLENMIS / "bina_etiket.tif"
CIKTI_YOL = ISLENMIS / "yol_maske.tif"
FIG = ROOT / "outputs" / "figures"
# Gorsel adi eki: kural icin eski adlar korunur (ANLATIM_Bolum_A.md o adlara bagli),
# diger yontemlerde sona "_rf" eklenir:  a4_2_sonuc.png  /  a4_2_sonuc_rf.png
EK = "" if YONTEM == "kural" else f"_{YONTEM}"
print(f">>> YONTEM = {YONTEM}   (girdi: {GIRDI_SINIF.relative_to(ROOT)})\n")

# ---------------------------------------------------------------------------
# PARAMETRELER  (metre cinsinden dusunup piksele ceviriyoruz: 1 piksel = 0.3 m)
# ---------------------------------------------------------------------------
PIKSEL_M = 0.3
PIKSEL_ALAN = PIKSEL_M ** 2                 # 0.09 m2

BINA_KAPAMA_R = 2          # px: cati icindeki ince catlaklari kapat
BINA_DELIK_MAX_M2 = 20     # m2: bundan kucuk delikleri doldur (cati penceresi, baca)
BINA_ACMA_R = 3            # px: ince kopruleri kes, kenar puruzlerini temizle
BINA_MIN_M2 = 30           # m2: bundan kucuk parcalar bina degildir (arac, kulube)
SERIT_UZUNLUK_M = 100      # m: bundan uzun ...
SERIT_SOLIDITY = 0.6       # ... ve bundan "daginik" olan parca bina degil, YOLDUR
SEKIL_FILTRESI_ACIK = YONTEM == "kural"
# ^ Sekil filtresi A3'un ozel bir hatasini (koyu asfaltin "cati" sanilmasi) duzeltmek
#   icin yazildi. RF asfalti zaten "yol" olarak buluyor; RF'de filtre acik kalinca
#   bitisik EV SIRALARINI "uzun + daginik" bulup yola aktariyordu (B3'te goruldu).
#   Ders: bir yonteme gore ayarlanmis duzeltme, baska yontemde zarar verebilir.
#   (YONTEM == "kural") ifadesi True/False uretir; parantez olmadan da ayni sey.
WS_MIN_MESAFE_PX = 15     # px (4.5 m): iki bina merkezi en az bu kadar uzak olmali

YOL_KAPAMA_R = 3           # px: yol uzerindeki arac/golge bosluklarini kapat
YOL_DELIK_MAX_M2 = 50      # m2
YOL_ACMA_R = 2             # px: yola ince bagli gurultuyu kes
YOL_MIN_M2 = 300           # m2: yol AG'dir; kucuk izole parcalar parlak cim/beton yamasidir

# Adim gorseli icin bitisik evlerin yogun oldugu bolge (satir, sutun)
KESIT = (2060, 1760, 300)


def m2_to_px(m2):
    return int(round(m2 / PIKSEL_ALAN))


# ---------------------------------------------------------------------------
# 1) Oku
# ---------------------------------------------------------------------------
with rasterio.open(GIRDI_SINIF) as src:
    sinif = src.read(1)
    profil = src.profile.copy()
with rasterio.open(GIRDI_RGB) as src:
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)

adimlar = {}   # gorsel icin ara sonuclari sakla

# ---------------------------------------------------------------------------
# 2) BINA maskesi
# ---------------------------------------------------------------------------
bina = sinif == 2
adimlar["1. Ham (A3 cati sinifi)"] = bina.copy()

bina = morphology.closing(bina, morphology.disk(BINA_KAPAMA_R))
bina = morphology.remove_small_holes(bina, max_size=m2_to_px(BINA_DELIK_MAX_M2))
adimlar["2. Kapama + delik doldurma"] = bina.copy()

bina = morphology.opening(bina, morphology.disk(BINA_ACMA_R))
adimlar["3. Acma"] = bina.copy()

# 2b) Sekil filtresi: uzun ve daginik parcalar asfalt yoldur
#   regionprops her bagli parca icin sekil olcumleri verir:
#   axis_major_length : parcaya oturan elipsin uzun ekseni
#   solidity          : alan / disbukey zarf alani (1 = dolu, kompakt; dusuk = dallanmis)
etiket = measure.label(bina, connectivity=1)
serit = np.zeros_like(bina)
print("=== SEKIL FILTRESI: binadan yola aktarilan parcalar ===")
for p in measure.regionprops(etiket):
    uzunluk_m = p.axis_major_length * PIKSEL_M
    if SEKIL_FILTRESI_ACIK and uzunluk_m > SERIT_UZUNLUK_M and p.solidity < SERIT_SOLIDITY:
        serit[etiket == p.label] = True
        print(f"  parca {p.label}: {p.area * PIKSEL_ALAN:.0f} m2, uzunluk {uzunluk_m:.0f} m, "
              f"solidity {p.solidity:.2f}")
bina &= ~serit
adimlar["4. Sekil filtresi (asfalt cikti)"] = bina.copy()

# 2c) Watershed ile bitisik binalari ayir
mesafe = ndi.distance_transform_edt(bina)       # her bina pikselinin kenara uzakligi (px)
tepeler = feature.peak_local_max(
    mesafe, min_distance=WS_MIN_MESAFE_PX, threshold_abs=4, labels=measure.label(bina))
isaret = np.zeros(bina.shape, dtype="int32")
isaret[tuple(tepeler.T)] = np.arange(1, len(tepeler) + 1)   # her tepeye bir numara
bina_etiket = segmentation.watershed(-mesafe, isaret, mask=bina)
bina_etiket = morphology.remove_small_objects(bina_etiket, max_size=m2_to_px(BINA_MIN_M2))
bina_etiket, _, _ = segmentation.relabel_sequential(bina_etiket)   # numaralari 1..N yap
adimlar["5. Watershed + kucukleri sil"] = bina_etiket.copy()

# ---------------------------------------------------------------------------
# 3) YOL maskesi
# ---------------------------------------------------------------------------
yol = (sinif == 4) | serit                       # A3 yollari + sekil filtresinden gelen asfalt
yol = morphology.closing(yol, morphology.disk(YOL_KAPAMA_R))
yol = morphology.remove_small_holes(yol, max_size=m2_to_px(YOL_DELIK_MAX_M2))
yol = morphology.opening(yol, morphology.disk(YOL_ACMA_R))
yol = morphology.remove_small_objects(yol, max_size=m2_to_px(YOL_MIN_M2))

# ---------------------------------------------------------------------------
# 4) Ozet
# ---------------------------------------------------------------------------
alanlar = np.bincount(bina_etiket.ravel())[1:] * PIKSEL_ALAN
print("\n=== SONUC ===")
print(f"Bina sayisi        : {bina_etiket.max()}")
print(f"Bina alani (m2)    : medyan {np.median(alanlar):.0f}, "
      f"%5-%95 araligi {np.percentile(alanlar, 5):.0f}-{np.percentile(alanlar, 95):.0f}")
print(f"Toplam bina alani  : {alanlar.sum() / 10_000:.2f} ha")
print(f"Toplam yol alani   : {yol.sum() * PIKSEL_ALAN / 10_000:.2f} ha")

# ---------------------------------------------------------------------------
# 5) Kaydet
# ---------------------------------------------------------------------------
p_bina = profil.copy()
p_bina.update(dtype="int32", nodata=0, compress="deflate")
p_bina.pop("photometric", None)
with rasterio.open(CIKTI_BINA, "w", **p_bina) as dst:
    dst.write(bina_etiket.astype("int32"), 1)

p_yol = profil.copy()
p_yol.update(dtype="uint8", nodata=0, compress="deflate")
with rasterio.open(CIKTI_YOL, "w", **p_yol) as dst:
    dst.write(yol.astype("uint8"), 1)
print(f"\nKaydedildi:\n  {CIKTI_BINA}\n  {CIKTI_YOL}")

# ---------------------------------------------------------------------------
# 6) Gorseller
# ---------------------------------------------------------------------------
r0, c0, n = KESIT
sl = (slice(r0, r0 + n), slice(c0, c0 + n))

fig, ax = plt.subplots(2, 3, figsize=(16, 11))
ax = ax.ravel()
ax[0].imshow(rgb[sl])
ax[0].set_title("Girdi RGB (yogun yerlesim)")
for a, (baslik, maske) in zip(ax[1:], adimlar.items()):
    if maske.dtype == bool:
        a.imshow(maske[sl], cmap="gray")
    else:   # etiketli: her bina farkli renk
        a.imshow(color.label2rgb(maske[sl], bg_label=0))
    a.set_title(baslik)
for a in ax:
    a.axis("off")
plt.suptitle(f"Bina maskesi: adim adim temizlik  [{YONTEM}]", fontsize=14)
plt.tight_layout()
plt.savefig(FIG / f"a4_1_bina_adimlar{EK}.png", dpi=80)

fig, ax = plt.subplots(1, 2, figsize=(18, 8.5))
ax[0].imshow(segmentation.mark_boundaries(rgb, bina_etiket, color=(1, 0, 0)))
ax[0].set_title(f"Binalar: {bina_etiket.max()} adet (kirmizi sinirlar)")
ax[1].imshow(rgb)
ax[1].imshow(np.ma.masked_where(~yol, yol), cmap="autumn", alpha=0.6)
ax[1].set_title("Yol maskesi (turuncu)")
for a in ax:
    a.axis("off")
plt.tight_layout()
plt.savefig(FIG / f"a4_2_sonuc{EK}.png", dpi=90)

print(f"Gorseller kaydedildi: {FIG}")
plt.show()
