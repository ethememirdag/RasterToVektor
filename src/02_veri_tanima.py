"""
ADIM A2 - Veriyi tanima (kesifsel analiz)
==========================================
Amac: Siniflandirma kurallarini (A3) TAHMINLE degil, VERIYE BAKARAK yazmak.

Bu script ne yapar?
  1. Goruntunun "kimlik kartini" yazdirir: boyut, CRS, piksel boyu, veri tipi
  2. Her bant icin istatistik verir: min, max, ortalama, std, yuzdelikler
  3. Gorseller uretir (outputs/figures/):
       a2_1_rgb_ve_yalanci_renk.png  -> gercek renk ve yalanci renk (NIR-R-G)
       a2_2_bantlar.png              -> 4 bandi ayri ayri gri tonlu
       a2_3_histogramlar.png         -> her bandin deger dagilimi
       a2_4_yakin_plan.png           -> 0.3 m cozunurlugu gormek icin zoom

Temel fikir: Bir raster aslinda bir SAYI MATRISIDIR.
  data.shape = (bant, satir, sutun) = (4, 2590, 2891)
  data[0, 100, 200] -> 100. satir, 200. sutundaki pikselin KIRMIZI degeri (0-255)

Calistirma: PyCharm'da sag tik -> Run
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parent.parent
GIRDI = ROOT / "data" / "raw" / "naip_aoi.tif"
FIG = ROOT / "outputs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

BANT_ADLARI = ["Kirmizi (R)", "Yesil (G)", "Mavi (B)", "Yakin Kizilotesi (NIR)"]
BANT_RENK = ["tab:red", "tab:green", "tab:blue", "tab:purple"]

# ---------------------------------------------------------------------------
# 1) Goruntuyu ac ve kimlik bilgilerini oku
with rasterio.open(GIRDI) as src:
    data = src.read()               # numpy dizisi: (bant, satir, sutun)
    print("=== GORUNTU KIMLIK KARTI ===")
    print(f"Dosya        : {GIRDI.name}")
    print(f"Boyut        : {src.width} sutun x {src.height} satir, {src.count} bant")
    print(f"Veri tipi    : {src.dtypes[0]}  (0-255 arasi tam sayi)")
    print(f"CRS          : {src.crs}  (UTM -> birim metre)")
    print(f"Piksel boyu  : {src.res[0]} m x {src.res[1]} m")
    print(f"Alan         : {src.width * src.res[0]:.0f} m x {src.height * src.res[1]:.0f} m"
          f" = {src.width * src.res[0] * src.height * src.res[1] / 10_000:.1f} hektar")
    print(f"Sinirlar     : {src.bounds}")
    # transform: piksel (satir, sutun) <-> harita koordinati (x, y) donusumu
    print(f"Transform    :\n{src.transform}")
    x, y = src.xy(0, 0)
    print(f"Sol ust pikselin merkezi: x={x:.1f}, y={y:.1f}")

# ---------------------------------------------------------------------------
# 2) Bant istatistikleri
# ---------------------------------------------------------------------------
print("\n=== BANT ISTATISTIKLERI ===")
print(f"{'Bant':26s} {'min':>5s} {'p2':>5s} {'ort':>7s} {'std':>6s} {'p98':>5s} {'max':>5s}")
for i, ad in enumerate(BANT_ADLARI):
    b = data[i]
    p2, p98 = np.percentile(b, [2, 98])
    print(f"{ad:26s} {b.min():5d} {p2:5.0f} {b.mean():7.1f} {b.std():6.1f} {p98:5.0f} {b.max():5d}")

# Bantlar arasi korelasyon: R, G, B birbirine cok benzer mi? NIR farkli mi?
kor = np.corrcoef(data.reshape(data.shape[0], -1))
print("\n=== BANTLAR ARASI KORELASYON ===")
print(" " * 8 + "".join(f"{k:>8s}" for k in ["R", "G", "B", "NIR"]))
for k, satir in zip(["R", "G", "B", "NIR"], kor):
    print(f"{k:8s}" + "".join(f"{v:8.2f}" for v in satir))


# ---------------------------------------------------------------------------
# Yardimci: bir RGB uclusunu ekranda gosterilebilir hale getir (kontrast germe)
# ---------------------------------------------------------------------------
def kontrast_ger(bantlar):
    """Her bandi %2-%98 araligina gerip 0-1 arasina olcekler.
    Neden? Ham degerler dar bir araliga sikismis olabilir; germe detaylari acar."""
    out = np.zeros(bantlar.shape, dtype="float32")
    for i in range(bantlar.shape[0]):
        lo, hi = np.percentile(bantlar[i], [2, 98])
        out[i] = np.clip((bantlar[i] - lo) / (hi - lo), 0, 1)
    return np.transpose(out, (1, 2, 0))  # (bant,satir,sutun) -> (satir,sutun,bant)


# ---------------------------------------------------------------------------
# 3a) Gercek renk ve yalanci renk
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(1, 2, figsize=(16, 7.5))
ax[0].imshow(kontrast_ger(data[[0, 1, 2]]))          # R,G,B
ax[0].set_title("Gercek renk (R-G-B)")
ax[1].imshow(kontrast_ger(data[[3, 0, 1]]))          # NIR,R,G
ax[1].set_title("Yalanci renk (NIR-R-G): bitki KIRMIZI gorunur")
for a in ax:
    a.axis("off")
plt.tight_layout()
plt.savefig(FIG / "a2_1_rgb_ve_yalanci_renk.png", dpi=110)

# ---------------------------------------------------------------------------
# 3b) Bantlar tek tek
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(2, 2, figsize=(14, 12.5))
for i, a in enumerate(ax.flat):
    im = a.imshow(data[i], cmap="gray", vmin=0, vmax=255)
    a.set_title(BANT_ADLARI[i])
    a.axis("off")
    fig.colorbar(im, ax=a, shrink=0.7)
plt.tight_layout()
plt.savefig(FIG / "a2_2_bantlar.png", dpi=90)

# ---------------------------------------------------------------------------
# 3c) Histogramlar
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(11, 5.5))
for i in range(data.shape[0]):
    ax.hist(data[i].ravel(), bins=256, range=(0, 255), histtype="step",
            linewidth=1.6, color=BANT_RENK[i], label=BANT_ADLARI[i])
ax.set_xlabel("Piksel degeri (0-255)")
ax.set_ylabel("Piksel sayisi")
ax.set_title("Bant histogramlari: tepeler = goruntude bol bulunan yuzey turleri")
ax.legend()
plt.tight_layout()
plt.savefig(FIG / "a2_3_histogramlar.png", dpi=110)

# ---------------------------------------------------------------------------
# 3d) Yakin plan: 0.3 m cozunurlukte bir bina ne kadar piksel?
# ---------------------------------------------------------------------------
r0, c0, boy = 1000, 1050, 300            # 300 x 300 piksel = 90 m x 90 m
kesit = data[:, r0:r0 + boy, c0:c0 + boy]
fig, ax = plt.subplots(1, 2, figsize=(14, 7))
ax[0].imshow(kontrast_ger(kesit[[0, 1, 2]]))
ax[0].set_title(f"Yakin plan RGB ({boy * 0.3:.0f} m x {boy * 0.3:.0f} m)")
ax[1].imshow(kontrast_ger(kesit[[3, 0, 1]]))
ax[1].set_title("Ayni yer, yalanci renk")
for a in ax:
    a.set_xlabel("sutun (piksel)")
    a.set_ylabel("satir (piksel)")
plt.tight_layout()
plt.savefig(FIG / "a2_4_yakin_plan.png", dpi=110)

print(f"\nGorseller kaydedildi: {FIG}")
plt.show()   # PyCharm'da pencerede/SciView'da gosterir
