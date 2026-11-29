"""
ADIM A3 - Kural tabanli piksel siniflandirma
============================================
Amac: Her piksele bir sinif etiketi vermek (bina / yol / bitki / golge / diger).
Bu, ileride vektore cevirecegimiz MASKELERIN kaynagidir.

Yontem: Elle yazilmis "eger ... ise" kurallari (karar agaci gibi dusun).
  Kurallardaki esik degerleri TAHMIN DEGIL: asagidaki ORNEK_NOKTALAR'dan
  (goruntude elle secilmis bilinen yuzeyler) olculmustur. Script once bu
  olcumleri tablo olarak yazdirir, sonra kurallari uygular.

Kullanilan oznitelikler (feature):
  NIR      : Yakin kizilotesi bant. CATILAR burada cok DUSUK (~40-95),
             bitki/cim/yol YUKSEK (~120-170). En guclu ayirici bu.
  NIR - R  : Bitki kirmiziyi emer, NIR'i yansitir -> bitkide fark buyuk.
             (Bunun normalize edilmis hali NDVI'dir; Bolum E'de isleyecegiz.)
  parlaklik: (R+G+B)/3. Yollar en parlak yuzeyler; golgeler en karanlik.
  B - R    : Mavilik. Su ve golge mavimsi (pozitif), catilar notr (~0).
             Catiyla ayni dusuk NIR'e sahip golet bu sayede ayrilir.
  doku     : 9x9 penceredeki parlaklik standart sapmasi. Yol PUSURSUZ (dusuk),
             cim/agac PURUZLU (yuksek). Rengi benzeyen yol ile cimi bu ayirir.

Cikti:
  data/processed/siniflandirma_kural.tif   (her piksel 0-4 arasi sinif kodu)
  outputs/figures/a3_1_siniflandirma.png
  outputs/figures/a3_2_yakin_plan.png

Calistirma: PyCharm'da sag tik -> Run
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parent.parent
GIRDI = ROOT / "data" / "raw" / "naip_aoi.tif"
CIKTI = ROOT / "data" / "processed" / "kural" / "siniflandirma.tif"   # B3: yonteme gore klasor
FIG = ROOT / "outputs" / "figures"
CIKTI.parent.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Sinif tanimlari: kod -> (ad, harita rengi)
# ---------------------------------------------------------------------------
SINIFLAR = {
    0: ("Diger (kuru cim / toprak)", "#d8c99b"),
    1: ("Bitki (agac, yesil cim)", "#2e8b3a"),
    2: ("Bina (cati)", "#c0392b"),
    3: ("Golge / su", "#1f3b73"),
    4: ("Yol / beton", "#e8e8e8"),
}

# ---------------------------------------------------------------------------
# ESIK DEGERLERI  (degistirip tekrar calistirarak etkisini gozlemle!)
# ---------------------------------------------------------------------------
BITKI_NIR_EKSI_R = -25   # NIR - R bundan buyukse -> bitki
CATI_NIR_MAX = 105       # NIR bundan kucukse -> cati veya golge
GOLGE_PARLAK_MAX = 120   # dusuk NIR'li piksellerden bundan karanlik olanlar -> golge
SU_MAVILIK_MIN = 15       # dusuk NIR'li piksellerde B - R bundan buyukse -> su/golge
                         # (catilar notr gri/kahve: B-R ~ 0 veya negatif;
                         #  su ve golge mavimsi: B-R pozitif)
YOL_PARLAK_MIN = 180     # yol en az bu kadar parlak
YOL_DOKU_MAX = 6.0       # yol puruzsuz: 9x9 std bundan kucuk
DOKU_PENCERE = 9         # doku penceresi (piksel) = 2.7 m

# Esikleri belirlemek icin olculen ornek noktalar: (satir, sutun)
# Bu noktalari outputs/figures/a2_4_yakin_plan.png gorselindeki
# 300x300 kesitten secildi (kesit: satir 1000-1300, sutun 1050-1350).
ORNEK_NOKTALAR = {
    "yol":        [(1150, 1235), (1180, 1270), (1220, 1200), (1060, 1215), (1190, 1330)],
    "garaj yolu": [(1100, 1185), (1230, 1130), (1290, 1180), (1255, 1165)],
    "cati":       [(1080, 1160), (1095, 1175), (1250, 1110), (1150, 1080), (1065, 1300)],
    "agac":       [(1085, 1265), (1115, 1265), (1110, 1330), (1220, 1080), (1245, 1240)],
    "kuru cim":   [(1050, 1090), (1130, 1170), (1210, 1300), (1150, 1270)],
    "golge":      [(1095, 1148), (1280, 1230)],
    "su (golet)": [(1250, 2860), (1200, 2880), (1350, 2850)],
}


def yerel_std(x, boyut):
    """Kayan pencere standart sapmasi: std^2 = E[x^2] - E[x]^2
    uniform_filter her pikselin etrafindaki boyut x boyut pencerenin ortalamasini alir."""
    ort = ndi.uniform_filter(x, boyut)
    ort_kare = ndi.uniform_filter(x * x, boyut)
    return np.sqrt(np.maximum(ort_kare - ort * ort, 0))


# ---------------------------------------------------------------------------
# 1) Veriyi oku, oznitelikleri hesapla
# ---------------------------------------------------------------------------
with rasterio.open(GIRDI) as src:
    data = src.read().astype("float32")   # uint8 -> float: cikarma islemlerinde tasma olmasin
    profil = src.profile.copy()

R, G, B, NIR = data
parlak = (R + G + B) / 3
nir_eksi_r = NIR - R
doku = yerel_std(parlak, DOKU_PENCERE)

# ---------------------------------------------------------------------------
# 2) Ornek noktalarda oznitelik degerlerini yazdir (esiklerin dayanagi)
# ---------------------------------------------------------------------------
print("=== ORNEK NOKTALARDA OZNITELIKLER (5x5 piksel ortalamasi) ===")
print(f"{'sinif':12s} {'NIR':>11s} {'NIR-R':>13s} {'parlaklik':>11s} {'doku':>11s} {'B-R':>11s}")


def pencere_ort(dizi, r, c):
    return dizi[r - 2:r + 3, c - 2:c + 3].mean()


for ad, noktalar in ORNEK_NOKTALAR.items():
    def aralik(dizi):
        v = [pencere_ort(dizi, r, c) for r, c in noktalar]
        return f"{min(v):5.0f}-{max(v):<5.0f}"
    print(f"{ad:12s} {aralik(NIR):>11s} {aralik(nir_eksi_r):>13s} {aralik(parlak):>11s} "
          f"{aralik(doku):>11s} {aralik(B - R):>11s}")

# ---------------------------------------------------------------------------
# 3) KURALLAR - sira onemli: sonraki kural oncekinin ustune yazmaz,
#    cunku her kural "~bitki" gibi kosullarla oncekileri disarida birakir.
# ---------------------------------------------------------------------------
sinif = np.zeros(R.shape, dtype="uint8")                    # varsayilan: 0 = diger

bitki = nir_eksi_r > BITKI_NIR_EKSI_R
dusuk_nir = (NIR < CATI_NIR_MAX) & ~bitki
mavimsi = (B - R) > SU_MAVILIK_MIN
golge = dusuk_nir & ((parlak <= GOLGE_PARLAK_MAX) | mavimsi)
cati = dusuk_nir & ~golge
yol = ~bitki & ~dusuk_nir & (parlak > YOL_PARLAK_MIN) & (doku < YOL_DOKU_MAX)

sinif[bitki] = 1
sinif[cati] = 2
sinif[golge] = 3
sinif[yol] = 4

print("\n=== SINIF DAGILIMI ===")
piksel_alani = abs(profil["transform"].a * profil["transform"].e)  # 0.3*0.3 = 0.09 m2
for kod, (ad, _) in SINIFLAR.items():
    n = int((sinif == kod).sum())
    print(f"{kod} {ad:28s} %{n / sinif.size * 100:5.1f}   {n * piksel_alani / 10_000:6.2f} ha")

# ---------------------------------------------------------------------------
# 4) Siniflandirilmis rasteri kaydet (ayni CRS ve transform -> haritada ust uste oturur)
# ---------------------------------------------------------------------------
profil.update(count=1, dtype="uint8", nodata=255, compress="deflate")
with rasterio.open(CIKTI, "w", **profil) as dst:
    dst.write(sinif, 1)
    # QGIS / Global Mapper'da renkli acilsin diye renk tablosu
    dst.write_colormap(1, {k: tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (255,)
                           for k, (_, c) in SINIFLAR.items()})
print(f"\nKaydedildi: {CIKTI}")

# ---------------------------------------------------------------------------
# 5) Gorseller
# ---------------------------------------------------------------------------
cmap = ListedColormap([c for _, c in SINIFLAR.values()])
lejant = [Patch(color=c, label=f"{k}: {ad}") for k, (ad, c) in SINIFLAR.items()]
rgb = np.clip(np.transpose(data[:3], (1, 2, 0)) / 255, 0, 1)

fig, ax = plt.subplots(1, 2, figsize=(18, 8.5))
ax[0].imshow(rgb)
ax[0].set_title("Girdi (RGB)")
ax[1].imshow(sinif, cmap=cmap, vmin=0, vmax=4, interpolation="nearest")
ax[1].set_title("Kural tabanli siniflandirma")
ax[1].legend(handles=lejant, loc="lower left", fontsize=9, framealpha=0.9)
for a in ax:
    a.axis("off")
plt.tight_layout()
plt.savefig(FIG / "a3_1_siniflandirma.png", dpi=90)

r0, c0, boy = 1000, 1050, 300
fig, ax = plt.subplots(1, 2, figsize=(14, 7))
ax[0].imshow(rgb[r0:r0 + boy, c0:c0 + boy])
ax[0].set_title("Yakin plan RGB (90 m x 90 m)")
ax[1].imshow(sinif[r0:r0 + boy, c0:c0 + boy], cmap=cmap, vmin=0, vmax=4, interpolation="nearest")
ax[1].set_title("Yakin plan siniflandirma")
ax[1].legend(handles=lejant, loc="lower left", fontsize=8, framealpha=0.9)
plt.tight_layout()
plt.savefig(FIG / "a3_2_yakin_plan.png", dpi=100)

print(f"Gorseller kaydedildi: {FIG}")
plt.show()
