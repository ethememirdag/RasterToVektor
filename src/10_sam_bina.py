"""
ADIM C1 - Derin ogrenme: SAM (Segment Anything Model) ile bina sinirlari
=======================================================================
Amac: RF binalari BULUYOR ama sinirlari "yamuk" ve catinin etrafinda bir "hale"
var (B3'te gorduk). SAM, nesne SINIRINI cizmekte cok iyi bir derin ogrenme
modeli. Burada HIBRIT bir yontem kuruyoruz:

        Random Forest  ->  "Burada bir bina var"  (konum + kaba kutu)
        SAM            ->  "Binanin sinirlari tam olarak bunlar"  (keskin maske)

Girdi : data/raw/naip_aoi.tif
        outputs/vectors/rf/binalar.gpkg   (RF binalari -> SAM'e "istem" olacak)
        models/sam_vit_b_01ec64.pth       (Meta'nin egittigi SAM agirliklari)
Cikti : data/processed/sam/bina_etiket.tif  (A4 ciktisi ile ayni bicim -> 05 dogrudan kullanir)
        outputs/figures/c1_1_sam_istemler.png
        outputs/figures/c1_2_sam_skorlar.png
Sonra : python src/05_bina_vektor.py sam   -> outputs/vectors/sam/binalar.gpkg


#############################################################################
#                       KAVRAMLAR - once bunlari oku                         #
#############################################################################

1) YAPAY SINIR AGI (neural network)
   Bir "noron" cok basit bir hesaptir:
        cikti = aktivasyon( w1*x1 + w2*x2 + ... + b )
   yani girdilerin AGIRLIKLI TOPLAMI (SQL: SUM(deger * agirlik)) ve ardindan
   basit bir egme fonksiyonu (orn. negatifse 0 yap). Binlerce noron katman katman
   dizilir; bir katmanin ciktisi sonrakinin girdisidir. "DERIN" = cok katmanli.
   "Egitim" = milyonlarca w (agirlik) degerini, tahmin hatasi azalacak sekilde
   adim adim ayarlamak. Bu ayarlanmis sayilar bir DOSYADA saklanir:
   bizim indirdigimiz sam_vit_b_01ec64.pth = ~91 milyon agirlik.

2) RF'den FARKI: oznitelikleri kim tasarliyor?
   B2'de oznitelikleri BIZ tasarladik: NDVI, doku_9 (9x9 pencerede std),
   NDVI_ort_25 ... Bunlar elle secilmis "filtreler".
   Derin ogrenme oznitelikleri KENDISI ogrenir. Evrisimli (convolutional) bir ag,
   uniform_filter gibi pencere filtreleri kullanir ama filtre degerlerini veriden
   ogrenir - ve bunu yuzlerce katmanda, binlerce filtreyle yapar.
   Ilk katmanlar kenar/kose, orta katmanlar doku/desen, son katmanlar
   "cati", "arac" gibi kavramlari yakalar.
   Bedeli: cok veri (milyonlarca ornek) ve guclu ekran karti (GPU) ister.

3) TEMEL MODEL (foundation model) ve SIFIR ORNEKLE OGRENME (zero-shot)
   Biz model EGITMIYORUZ. Meta, SAM'i 11 milyon goruntu ve 1.1 milyar maske ile
   aylarca GPU kumelerinde egitti. Biz o egitimin sonucunu (agirliklari) indirip
   sadece KULLANIYORUZ (cikarim / inference). SAM bizim bolgemizi hic gormedi ama
   "nesne siniri" kavramini o kadar genel ogrendi ki burada da calisir.
   CBS benzetmesi: CBS yazilimi yazmak yerine QGIS'i indirip kullanmak.
   Bu yuzden 940MX ekran kartli bir dizustunde, islemciyle, dakikalar icinde calisir.

4) SAM NASIL CALISIR? (3 parca)
      a) GORUNTU KODLAYICI (image encoder) - AGIR KISIM (~15-30 sn / parca)
         ViT (Vision Transformer): goruntuyu 16x16 piksellik kareciklere boler,
         her karecigin diger tum kareciklerle iliskisine bakar ("dikkat" /
         attention). Sonuc: goruntunun sayisal bir OZETI (embedding).
         Goruntu BASINA BIR KEZ yapilir.
      b) ISTEM KODLAYICI (prompt encoder) - "ne istiyorsun?"
         Nokta ("su piksel nesnenin icinde"), kutu ("nesne bu kutuda") ya da kaba maske.
      c) MASKE COZUCU (mask decoder) - HAFIF KISIM (~0.1 sn / istem)
         Ozet + istem -> nesnenin maskesi + guven skoru (tahmini IoU).
   Bu yuzden ONCE goruntuyu bir kez kodlar, SONRA yuzlerce bina icin hizlica
   maske isteriz. Pahali isi tekrarlamamak = hizin sirri.

5) SAM SINIF BILMEZ (class-agnostic)
   SAM "bu bir bina" demez; sadece "bu bir nesne, siniri burasi" der. Kendi
   basina calistirirsan catilar kadar arabalari, agaclari, havuzlari da keser.
   Bu yuzden "nerede bina var" bilgisini RF'den veriyoruz (HIBRIT yontem).
   Sonuc: SAM, RF'nin sinirlarini iyilestirir, ama RF'nin YANLIS buldugu bir
   "binayi" (orn. otoyol parcasi) duzeltmez - o kutuda yine bir nesne keser.
   (Alternatif: metinle istem veren "LangSAM / segment-geospatial" -> "building"
    yazarsin. Daha agir kurulum ister; tezde "gelecek calisma" olarak anilabilir.)

6) VIT-B / VIT-L / VIT-H
   SAM'in 3 boyu var: B (91M agirlik, 375 MB), L (308M), H (636M, 2.5 GB).
   Buyuk olan biraz daha iyi ama cok daha yavas. CPU icin B en mantiklisi.


#############################################################################
#                ARAC REHBERI - bu dosyada yeni olan "kelimeler"             #
#############################################################################
---------------------------------------------------------------- PYTORCH (torch)
Derin ogrenmenin numpy'si. Temel veri yapisi "tensor" = GPU'ya da gidebilen numpy dizisi.
torch.cuda.is_available() -> CUDA'li ekran karti kullanilabilir mi? (bizde False -> CPU)
torch.get_num_threads()   -> kac islemci cekirdegi kullaniliyor

---------------------------------------------------------------- SEGMENT_ANYTHING
from segment_anything import sam_model_registry, SamPredictor
sam = sam_model_registry["vit_b"](checkpoint=yol)
        -> "vit_b" mimarisini kur, agirliklari dosyadan yukle. (Bos beyin + hafiza)
        sam_model_registry bir SOZLUKTUR: {"vit_b": fonksiyon, "vit_h": ...}.
        ["vit_b"] fonksiyonu getirir, (checkpoint=...) onu calistirir.
tahminci = SamPredictor(sam)          -> modeli kullanmayi kolaylastiran "sarmalayici"
tahminci.set_image(rgb)               -> AGIR ADIM: goruntuyu kodla. rgb: (H, W, 3) uint8
maskeler, skorlar, _ = tahminci.predict(
        point_coords=np.array([[x, y]]),   # istem noktalari, PIKSEL (sutun, satir)
        point_labels=np.array([1]),        # 1 = "nesnenin icinde", 0 = "disinda"
        box=np.array([x0, y0, x1, y1]),    # istem kutusu (piksel)
        multimask_output=False)            # tek (en iyi) maske dondur
        -> maskeler: (1, H, W) True/False, skorlar: (1,) tahmini kalite 0-1

---------------------------------------------------------------- GEOMETRI / KOORDINAT
gdf.bounds               -> her geometrinin kapsami: minx, miny, maxx, maxy sutunlari
geom.representative_point()
        -> poligonun ICINDE oldugu GARANTI bir nokta. centroid (agirlik merkezi)
           L-seklinde bir binada binanin DISINA dusebilir; bu dusmez. (ST_PointOnSurface)
~transform * (x, y)      -> HARITA koordinati (metre) -> PIKSEL (sutun, satir).
        transform piksel->harita ceviriyordu; "~" onun TERSINI alir (A6'da kullandik).

---------------------------------------------------------------- PYTHON
from collections import defaultdict
d = defaultdict(list)    -> olmayan bir anahtara erisince otomatik bos liste olusturan sozluk.
d["parca_1"].append(x)   -> "parca_1" yoksa once [] yaratir, sonra ekler. (if kontrolune gerek kalmaz)
enumerate(liste, start=1) -> (sira_no, eleman) ciftleri: 1, 2, 3 ...
#############################################################################
"""

# =============================================================================
# 0) KUTUPHANELER
# =============================================================================
import time
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import rasterio
import torch
from matplotlib.patches import Rectangle
from segment_anything import SamPredictor, sam_model_registry

# =============================================================================
# 1) DOSYA YOLLARI
# =============================================================================
ROOT = Path(__file__).resolve().parent.parent
GIRDI_RGB = ROOT / "data" / "raw" / "naip_aoi.tif"
GIRDI_RF = ROOT / "outputs" / "vectors" / "rf" / "binalar.gpkg"
MODEL = ROOT / "models" / "sam_vit_b_01ec64.pth"
CIKTI = ROOT / "data" / "processed" / "sam" / "bina_etiket.tif"
FIG = ROOT / "outputs" / "figures"
CIKTI.parent.mkdir(parents=True, exist_ok=True)

for dosya in (GIRDI_RF, MODEL):
    if not dosya.exists():
        raise SystemExit(f"HATA: {dosya} bulunamadi.\n"
                         f"  rf binalari icin: 04/05 scriptlerini 'rf' ile calistir.\n"
                         f"  model icin: models/ klasorune sam_vit_b_01ec64.pth indirilmeli.")

# =============================================================================
# 2) PARAMETRELER
# =============================================================================
PARCA = 1024        # piksel: SAM goruntuyu 1024x1024'e olcekler; tam bu boyutta vermek
                    # = olcekleme yok = detay kaybi yok.
ADIM = 768          # parcalar arasi kayma -> 1024 - 768 = 256 px (77 m) ortusme.
                    # Neden ortusme? Parca kenarinda kesilen bir bina, komsu parcada tam
                    # olarak bulunsun. 77 m, buradaki en buyuk binadan (~45 m) genis.
KUTU_PAY_PX = 4     # RF kutusunu her yonden 4 px (1.2 m) buyut: RF siniri catiyi
                    # biraz kesiyorsa SAM'in tum catiyi gormesi icin.
SKOR_MIN = 0.80     # SAM'in kendi tahmini kalitesi bundan dusukse maskeyi kullanma
ALAN_MAX_M2 = 1000  # ikinci denemede (sadece nokta) bundan buyuk maske = bina degil
                    # (yol seridi, cimenlik). Buradaki en buyuk bina ~1000 m2.
KESIT = (2060, 1760, 300)   # yakin plan (satir, sutun, boyut) - A4/B2 ile ayni yer

# =============================================================================
# 3) VERIYI OKU
# =============================================================================
with rasterio.open(GIRDI_RGB) as src:
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)    # (H, W, 3) uint8 - SAM bunu ister
    profil = src.profile.copy()
    transform = src.transform
    sinir = src.bounds
H, W = rgb.shape[:2]          # shape = (2590, 2891, 3) -> [:2] ilk ikisi

rf = gpd.read_file(GIRDI_RF, layer="binalar")
print(f"RF binasi (istem olarak kullanilacak): {len(rf)}")

# =============================================================================
# 4) HER RF BINASI ICIN ISTEM: kutu + nokta (PIKSEL koordinatinda)
# =============================================================================
ters = ~transform                     # harita (m) -> piksel
istemler = []                         # her bina icin bir sozluk
for bina_id, geom in zip(rf.bina_id, rf.geometry):
    minx, miny, maxx, maxy = geom.bounds
    c0, r0 = ters * (minx, maxy)      # sol-UST kose -> (sutun, satir)
    c1, r1 = ters * (maxx, miny)      # sag-ALT kose
    # Dikkat: haritada y YUKARI artar, rasterde satir ASAGI artar. Bu yuzden
    # kutunun ust kenari (r0) maxy'den, alt kenari (r1) miny'den gelir.
    nokta = geom.representative_point()
    pc, pr = ters * (nokta.x, nokta.y)
    istemler.append({
        "bina_id": bina_id,
        "kutu": [max(c0 - KUTU_PAY_PX, 0), max(r0 - KUTU_PAY_PX, 0),
                 min(c1 + KUTU_PAY_PX, W - 1), min(r1 + KUTU_PAY_PX, H - 1)],
        # max(.., 0) / min(.., W-1): pay eklerken goruntunun disina tasmasin
        "nokta": [pc, pr],
    })

# =============================================================================
# 5) GORUNTUYU PARCALARA BOL ve HER BINAYI BIR PARCAYA ATA
# =============================================================================
def parca_baslangiclari(uzunluk):
    """0, 768, 1536, ... ve son parca goruntunun sonuna dayansin."""
    bas = list(range(0, uzunluk - PARCA, ADIM))
    bas.append(uzunluk - PARCA)       # son parca: kenara tam otursun (kesik kalmasin)
    return bas


parcalar = [(r, c) for r in parca_baslangiclari(H) for c in parca_baslangiclari(W)]
# Ic ice "for" iceren liste uretici: her satir baslangici x her sutun baslangici.
# SQL karsiligi: SELECT r, c FROM satirlar CROSS JOIN sutunlar

parca_binalari = defaultdict(list)    # (r, c) -> o parcada islenecek istemler
atanamayan = 0
for istem in istemler:
    x0, y0, x1, y1 = istem["kutu"]
    for r, c in parcalar:
        if c <= x0 and x1 < c + PARCA and r <= y0 and y1 < r + PARCA:
            parca_binalari[(r, c)].append(istem)   # kutu bu parcanin TAMAMEN icinde
            break                                   # ilk uyan parca yeter; dongudan cik
    else:
        atanamayan += 1
        # "for ... else": dongu break OLMADAN biterse (hicbir parcaya sigmadiysa) calisir.
print(f"Parca sayisi: {len(parcalar)} (islenecek: {len(parca_binalari)}), "
      f"parcaya sigmayan bina: {atanamayan}")

# =============================================================================
# 6) SAM'i YUKLE
# =============================================================================
cihaz = "cuda" if torch.cuda.is_available() else "cpu"
print(f"Cihaz: {cihaz}  ({torch.get_num_threads()} is parcacigi)")
t0 = time.perf_counter()
sam = sam_model_registry["vit_b"](checkpoint=str(MODEL))   # str(): Path -> metin
sam.to(cihaz)                                              # modeli CPU/GPU bellegine tasi
tahminci = SamPredictor(sam)
print(f"Model yuklendi: {time.perf_counter() - t0:.1f} sn, "
      f"{sum(p.numel() for p in sam.parameters()) / 1e6:.0f} milyon agirlik")
# sam.parameters() -> modelin tum agirlik tensorleri; .numel() -> her birindeki sayi adedi

# =============================================================================
# 7) SEGMENTASYON: parca parca kodla, bina bina maske iste
# =============================================================================
def sam_sor(px, py, kutu=None):
    """SAM'e bir bina sor. Once KUTU + NOKTA ile (1. deneme). Basarisizsa
    SADECE NOKTA ile (2. deneme).

    Neden iki deneme? RF bazen iki bitisik evi TEK poligonda birlestirmis.
    O zaman kutu iki evi kapsar ve SAM "hangisini kastettin?" diye kararsiz
    kalir (dusuk skor). Nokta ise tek bir evin USTUNDE; sadece noktayla
    sorunca SAM o evi keser. multimask_output=True: SAM 3 aday maske verir
    (kucuk parca / nesne / buyuk butun); en yuksek skorluyu seceriz.
    Donus: (maske, skor, kacinci_deneme)"""
    if kutu is not None:
        maskeler, skorlar, _ = tahminci.predict(
            point_coords=np.array([[px, py]]), point_labels=np.array([1]),
            box=np.array(kutu), multimask_output=False)
        if skorlar[0] >= SKOR_MIN:
            return maskeler[0], float(skorlar[0]), 1

    maskeler, skorlar, _ = tahminci.predict(
        point_coords=np.array([[px, py]]), point_labels=np.array([1]),
        multimask_output=True)
    alanlar = maskeler.sum(axis=(1, 2)) * 0.09             # her aday maskenin alani (m2)
    skorlar = np.where(alanlar <= ALAN_MAX_M2, skorlar, 0)  # cok buyuk adaylari ele
    en_iyi = int(np.argmax(skorlar))                        # en yuksek skorun sirasi
    return maskeler[en_iyi], float(skorlar[en_iyi]), 2


etiket = np.zeros((H, W), dtype="int32")    # 0 = bina yok, 1..N = bina numarasi
skorlar_tum, reddedilen = [], 0
deneme_sayaci = {1: 0, 2: 0}                # kac bina hangi denemede basarili oldu
yeni_id = 0
t_bas = time.perf_counter()

for i, ((r, c), liste) in enumerate(parca_binalari.items(), start=1):
    t0 = time.perf_counter()
    tahminci.set_image(rgb[r:r + PARCA, c:c + PARCA])     # AGIR ADIM: goruntu kodlayici
    t_kod = time.perf_counter() - t0

    for istem in liste:
        x0, y0, x1, y1 = istem["kutu"]
        px, py = istem["nokta"]
        maske, skor, deneme = sam_sor(
            px - c, py - r,                                # parca icindeki konum: kaydir
            [x0 - c, y0 - r, x1 - c, y1 - r])
        skorlar_tum.append(skor)
        if skor < SKOR_MIN or maske.sum() == 0:
            reddedilen += 1
            continue                     # bu binayi atla, sonrakine gec
        deneme_sayaci[deneme] += 1

        # Maskeyi buyuk (tum goruntu) etiket rasterine yerlestir. Baska bir binanin
        # daha once yazdigi piksellerin USTUNE yazma (ilk gelen kazanir).
        bolge = etiket[r:r + PARCA, c:c + PARCA]     # "gorunum": bolge'yi degistirmek
                                                     # etiket'i de degistirir (kopya degil)
        yeni_id += 1
        bolge[maske & (bolge == 0)] = yeni_id

    print(f"  parca {i:>2}/{len(parca_binalari)}  (satir {r:>4}, sutun {c:>4}): "
          f"{len(liste):>3} bina, kodlama {t_kod:4.1f} sn, "
          f"toplam {time.perf_counter() - t_bas:5.0f} sn")

skorlar_tum = np.array(skorlar_tum)
print(f"\nSAM maskesi: {yeni_id} kabul, {reddedilen} reddedildi (skor < {SKOR_MIN})")
print(f"  1. deneme (kutu + nokta) basarili: {deneme_sayaci[1]}")
print(f"  2. deneme (sadece nokta) basarili: {deneme_sayaci[2]}")
print(f"Skor: medyan {np.median(skorlar_tum):.3f}, %10'luk {np.percentile(skorlar_tum, 10):.3f}")
print(f"Toplam bina alani: {np.count_nonzero(etiket) * 0.09 / 10_000:.2f} ha")

# =============================================================================
# 8) KAYDET (A4'un bina_etiket.tif'i ile ayni bicim -> 05 dogrudan okuyabilir)
# =============================================================================
p = profil.copy()
p.update(count=1, dtype="int32", nodata=0, compress="deflate")
p.pop("photometric", None)
with rasterio.open(CIKTI, "w", **p) as dst:
    dst.write(etiket, 1)
print(f"Kaydedildi: {CIKTI}")
print("Sonraki adim:  05_bina_vektor.py'yi 'sam' parametresiyle calistir.")
# Neden A4'u (morfoloji temizligi) atliyoruz? SAM maskeleri zaten temiz ve her bina
# ayri numarali. A4'un isi (delik doldurma, kopru kesme, watershed) burada gereksiz.

# =============================================================================
# 9) GORSELLER
# =============================================================================
kapsam = (sinir.left, sinir.right, sinir.bottom, sinir.top)
r0, c0, n = KESIT
x_sol, y_ust = transform * (c0, r0)                  # piksel -> harita
x_sag, y_alt = transform * (c0 + n, r0 + n)
etiket_maskeli = np.ma.masked_equal(etiket, 0)       # 0'lar seffaf olsun

# --- c1_1: istemler -> SAM maskeleri ---
fig, ax = plt.subplots(1, 3, figsize=(21, 7.5))
for a in ax:
    a.imshow(rgb, extent=kapsam)
    a.set_xlim(x_sol, x_sag), a.set_ylim(y_alt, y_ust)
    a.set_xticks([]), a.set_yticks([])
gorunen = rf.cx[x_sol:x_sag, y_alt:y_ust]            # sadece pencerede gorunen RF binalari
gorunen.boundary.plot(ax=ax[0], color="yellow", linewidth=1.5)
for geom in gorunen.geometry:
    minx, miny, maxx, maxy = geom.bounds
    ax[0].add_patch(Rectangle((minx, miny), maxx - minx, maxy - miny, fill=False,
                              edgecolor="cyan", linestyle="--", linewidth=1.2))
    nokta = geom.representative_point()
    ax[0].plot(nokta.x, nokta.y, marker="*", color="magenta", markersize=12)
ax[0].set_title("1. Istem: RF binasi (sari) -> kutu (camgobegi) + nokta (pembe)")
ax[1].imshow(etiket_maskeli % 20, extent=kapsam, cmap="tab20", alpha=0.6,
             interpolation="nearest")
# % 20 -> bina numarasinin 20'ye bolumunden kalan: 20 renkli paleti tekrar tekrar kullan
ax[1].set_title("2. SAM maskeleri (her bina ayri renk)")
gorunen.boundary.plot(ax=ax[2], color="yellow", linewidth=1.5)
ax[2].contour(np.flipud(etiket > 0), levels=[0.5], colors="red", linewidths=1.5,
              extent=kapsam)
# contour: True/False dizisinin sinir cizgisi. flipud: contour satirlari asagidan
# yukari sayar, raster yukaridan asagi -> dikey cevir ki haritaya otursun.
ax[2].set_title("3. Karsilastirma: RF (sari) vs SAM (kirmizi)")
plt.tight_layout()
plt.savefig(FIG / "c1_1_sam_istemler.png", dpi=85)

# --- c1_2: skor dagilimi ---
fig, ax = plt.subplots(figsize=(8, 5))
ax.hist(skorlar_tum, bins=40, color="#4a6fa5", edgecolor="white")
ax.axvline(SKOR_MIN, color="red", linestyle="--", label=f"esik = {SKOR_MIN}")
ax.set_xlabel("SAM tahmini kalite skoru (predicted IoU)")
ax.set_ylabel("bina sayisi")
ax.set_title(f"SAM skor dagilimi: {yeni_id} kabul / {reddedilen} red")
ax.legend()
plt.tight_layout()
plt.savefig(FIG / "c1_2_sam_skorlar.png", dpi=90)

print(f"Gorseller kaydedildi: {FIG}")
plt.show()
