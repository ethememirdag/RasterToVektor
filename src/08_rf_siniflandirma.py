"""
ADIM B2 - Random Forest ile piksel siniflandirma (denetimli makine ogrenmesi)
============================================================================
Amac: A3'te esikleri BIZ seciyorduk ("NIR < 105 ise cati"). Simdi bilgisayara
ornekler (senin egitim poligonlarin) gosterip kurallari KENDISININ ogrenmesini
istiyoruz. Ciktisi A3 ile ayni bicimde bir sinif rasteri; boylece A4-A6'yi
hic degistirmeden bu sonuca da uygulayabilecegiz.

Girdi : data/raw/naip_aoi.tif, data/egitim/egitim.gpkg
Cikti : data/processed/rf/siniflandirma.tif      (0-4 sinif rasteri, A3 ile ayni kodlar)
        models/rf_model.joblib                    (egitilmis model; GitHub'a gitmez)
        outputs/figures/b2_1_egitim_test_bolme.png
        outputs/figures/b2_2_karisiklik_matrisi.png
        outputs/figures/b2_3_oznitelik_onemi.png
        outputs/figures/b2_4_kural_vs_rf.png


#############################################################################
#                       KAVRAMLAR - once bunlari oku                         #
#############################################################################

1) DENETIMLI OGRENME (supervised learning)
   Elimizde bir TABLO var. Her satir = bir piksel.
       R    G    B    NIR   NDVI   doku  ...  |  sinif
      173  171  166   78   -0.38   4.1  ...  |    2      <- cati pikseli
      111  140  126  152    0.16   9.8  ...  |    1      <- bitki pikseli
   Soldaki sutunlar = OZNITELIKLER (features), matematikte "X".
   Sagdaki sutun    = ETIKET (label), "y". Bunu sen QGIS'te verdin.
   "Ogrenme" = X'ten y'yi tahmin eden bir fonksiyon bulmak.
   Sonra bu fonksiyonu etiketsiz 7.5 milyon piksele uygulariz.

2) KARAR AGACI (decision tree)
   "20 soru" oyunu gibi calisir. Agac, veriyi en iyi ayiran soruyu kendisi bulur:
        NIR < 104 ?
         |-- evet: NDVI > 0.05 ?
         |          |-- evet -> Bitki
         |          |-- hayir: parlaklik < 115 ? -> Golge/su, degilse -> Bina
         |-- hayir: doku < 5 ? -> Yol, degilse -> ...
   Bu aslinda ic ice gecmis bir SQL CASE WHEN ifadesidir! A3'te bu agaci
   ELLE yazmistik; simdi algoritma esikleri veriden kendisi seciyor.
   Sorun: Tek bir agac egitim verisini EZBERLER (asiri ogrenme / overfitting).
   Egitim verisinde %100 basarili, yeni veride kotu olur.

3) RANDOM FOREST (rastgele orman)
   Yuzlerce agac egit, her birini biraz FARKLI yap, sonra OYLAMA yap:
     a) Her agac, egitim verisinden rastgele cekilmis bir alt kumeyle egitilir
        (bootstrap: torbadan geri koyarak cekme).
     b) Her soruda agac, tum oznitelikler yerine rastgele birkacina bakar.
   Her agac farkli hatalar yapar; cogunluk oyu bu hatalari birbirine sondurur.
   "Kalabaligin bilgeligi": 150 vasat uzman, 1 ezberci uzmandan iyidir.

4) EGITIM / TEST AYRIMI ve UZAMSAL SIZINTI (spatial leakage)  <-- TEZ ICIN KRITIK
   Modelin ne kadar iyi oldugunu, egitirken GORMEDIGI veride olcmeliyiz.
   Yanlis yol: tum pikselleri karistirip rastgele %30'unu test yapmak.
     -> Ayni catinin yan yana iki pikseli biri egitimde biri testte olur.
        Bu pikseller neredeyse ayni (uzamsal otokorelasyon, Tobler'in 1. yasasi:
        "yakin seyler birbirine daha cok benzer"). Model testi "kopya cekerek" gecer.
   Dogru yol: POLIGON bazinda ayirmak. Bir poligonun TUM pikselleri ya egitimde
   ya testte. Boylece test, modelin hic gormedigi catilarda yapilir.
   Bu script IKISINI de yapip farki sayiyla gosterecek.

5) BASARI OLCUTLERI
   Dogruluk (accuracy) = dogru tahmin / toplam. Yaniltici olabilir: test
     piksellerinin %40'i bina ise, her seye "bina" diyen aptal model %40 alir.
   Karisiklik matrisi (confusion matrix): satir = GERCEK sinif, sutun = TAHMIN.
     Kosegen = dogrular. Kosegen disi = hangi sinif hangisiyle karisiyor.
   Kesinlik (precision) : "Bina" dedigim piksellerin yuzde kaci gercekten bina?
   Duyarlilik (recall)  : Gercek bina piksellerinin yuzde kacini bulabildim?
   F1 = ikisinin dengeli ortalamasi. Makro F1 = siniflarin F1'lerinin ortalamasi
     (her sinif esit agirlikta -> kucuk siniflar da hesaba girer).

6) SINIF DENGESIZLIGI
   Bizde bina 56.000, "diger" 1.000 piksel (53x). Iki onlem aliyoruz:
     a) Her siniftan en fazla MAX_PIKSEL_SINIF piksel kullan (kalabaligi kirp).
     b) class_weight="balanced": az olan sinifin her hatasini daha "pahali" say.

7) OZNITELIK MUHENDISLIGI (feature engineering)
   07'de gordun: R ve NIR tek basina catiyi asfalttan ayiramiyor. Modele ham
   bantlarin yaninda TURETILMIS bilgiler veririz: NDVI, maviilk, ve en onemlisi
   piksel CEVRESINE bakan "doku" ve "komsuluk ortalamasi". Cunku bir pikselin
   ne oldugu, sadece rengine degil, cevresine de baglidir.


#############################################################################
#                ARAC REHBERI - bu dosyada yeni olan "kelimeler"             #
#############################################################################
(07'deki Path, print, f-string, geopandas, mask vb. burada tekrar anlatilmadi.)

---------------------------------------------------------------- PYTHON
def fonksiyon_adi(girdi1, girdi2=5):     -> kendi fonksiyonunu tanimla.
    ...                                      girdi2=5 : verilmezse 5 kabul et.
    return sonuc                         -> fonksiyonun cikti degeri.
    Neden? Ayni islemi 3 kez yazmak yerine 1 kez yazip 3 kez cagiririz.
    (SQL'deki CREATE FUNCTION gibi.)
Uc tirnakla (3 adet ") baslayan ilk satir -> "docstring": fonksiyonun aciklamasi.
                                          PyCharm'da fonksiyona Ctrl+Q ile gorunur.
import time ; t0 = time.perf_counter()  -> sure olcmek icin kronometre.
range(0, 100, 25)                       -> 0, 25, 50, 75  (baslangic, bitis haric, adim)
zip(a, b)                               -> iki listeyi eleman eleman eslestir.
sozluk.get(anahtar, varsayilan)         -> anahtar yoksa hata yerine varsayilani ver.

---------------------------------------------------------------- NUMPY
np.stack(liste_of_2d)    -> (H, W) boyutlu N diziyi (N, H, W) bir "kup"e cevir.
dizi[:, maske]           -> kup (N, H, W) + maske (H, W) -> maskenin True oldugu
                            piksellerin N degeri: (N, n_piksel). Tabloya cevirmenin yolu.
dizi.T                   -> devrik (transpose): satirlar <-> sutunlar.
                            (N, n_piksel).T -> (n_piksel, N): scikit-learn bunu ister:
                            HER SATIR BIR ORNEK, HER SUTUN BIR OZNITELIK.
dizi.reshape(N, -1)      -> boyut degistir. -1 = "gerisini sen hesapla".
np.where(kosul, a, b)    -> kosul True ise a, degilse b  (SQL: CASE WHEN ... THEN a ELSE b)
np.unique(d, return_counts=True)  -> farkli degerler ve kacar tane (SQL: GROUP BY + COUNT)
np.mean(a == b)          -> esit olanlarin orani (True=1, False=0 ortalamasi)
np.errstate(divide="ignore", invalid="ignore")
                         -> 0'a bolme uyarilarini bu blok icinde sustur.

---------------------------------------------------------------- SCIPY
ndi.uniform_filter(dizi, size=9)  -> her pikselin 9x9 komsulugunun ortalamasi
                                     (QGIS'te "Focal statistics / mean").

---------------------------------------------------------------- RASTERIO
from rasterio.features import rasterize
rasterize([(geom, deger), ...], out_shape=(H, W), transform=t, fill=0)
     -> VEKTOR -> RASTER ("Rasterize (vector to raster)"). Her poligonun icine
        dusen piksellere o poligonun degerini yazar, disarisi fill (0).
        A5'teki shapes() fonksiyonunun TERSI.
dst.write_colormap(1, {0: (r, g, b), ...})  -> raster'a renk tablosu gom
                                               (QGIS'te otomatik renkli acilir).

---------------------------------------------------------------- SCIKIT-LEARN (sklearn)
Tum sklearn modelleri AYNI 3 kelimeyle kullanilir - bunu ogrenmek tum
kutuphaneyi ogrenmek demek:
    model = RandomForestClassifier(ayarlar)   -> 1. modeli OLUSTUR (bos beyin)
    model.fit(X_egitim, y_egitim)             -> 2. EGIT (ornekleri goster)
    tahmin = model.predict(X_yeni)            -> 3. TAHMIN et
RandomForestClassifier ayarlari (hiperparametreler):
    n_estimators=150      -> agac sayisi
    min_samples_leaf=3    -> bir yaprakta en az 3 ornek olsun (ezberlemeyi azaltir)
    class_weight="balanced" -> az olan siniflara daha fazla agirlik
    n_jobs=-1             -> bilgisayarin TUM islemci cekirdeklerini kullan
    random_state=42       -> rastgeleligi sabitle -> her calistirmada ayni sonuc
model.feature_importances_ -> her oznitelik ne kadar ise yaradi (toplami 1)
train_test_split(X, y, test_size=0.3, stratify=y, random_state=42)
     -> rastgele %70 egitim / %30 test. stratify=y: her siniftan ayni oranda al.
accuracy_score(y_gercek, y_tahmin)          -> dogruluk
f1_score(y_gercek, y_tahmin, average="macro") -> makro F1
classification_report(y_gercek, y_tahmin)   -> sinif basina precision/recall/F1 tablosu
ConfusionMatrixDisplay.from_predictions(y_gercek, y_tahmin, ...) -> matrisi ciz
joblib.dump(nesne, yol) / joblib.load(yol)  -> Python nesnesini dosyaya kaydet/oku.
     Egitilmis modeli kaydederiz ki her seferinde yeniden egitmeyelim.

---------------------------------------------------------------- MATPLOTLIB
ListedColormap(["#renk0", "#renk1", ...])  -> kendi renk paletin (sinif rasteri icin)
ax.imshow(sinif, cmap=cm, vmin=0, vmax=4, interpolation="nearest")
     -> vmin/vmax: 0 hep ilk renk, 4 hep son renk olsun. "nearest": pikselleri
        yumusatma (sinif kodlari arasinda ara deger olmaz).
ax.barh(...)             -> yatay cubuk grafik
#############################################################################
"""

# =============================================================================
# 0) KUTUPHANELER
# =============================================================================
import time
from pathlib import Path

import geopandas as gpd
import joblib                                   # sklearn ile birlikte kurulu gelir
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.colors import ListedColormap, to_rgb
from matplotlib.patches import Patch
from rasterio.features import rasterize
from scipy import ndimage as ndi
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score,
                             classification_report, f1_score)
from sklearn.model_selection import train_test_split
# Parantez icinde alt alta yazmak: uzun import satirini bolmenin yolu.

# =============================================================================
# 1) DOSYA YOLLARI
# =============================================================================
ROOT = Path(__file__).resolve().parent.parent
GIRDI_RGB = ROOT / "data" / "raw" / "naip_aoi.tif"
GIRDI_EGITIM = ROOT / "data" / "egitim" / "egitim.gpkg"
GIRDI_KURAL = ROOT / "data" / "processed" / "kural" / "siniflandirma.tif"   # A3 ciktisi (karsilastirma)
CIKTI_SINIF = ROOT / "data" / "processed" / "rf" / "siniflandirma.tif"
CIKTI_MODEL = ROOT / "models" / "rf_model.joblib"
FIG = ROOT / "outputs" / "figures"
for klasor in (CIKTI_SINIF.parent, CIKTI_MODEL.parent, FIG):
    klasor.mkdir(parents=True, exist_ok=True)   # rf/ ve models/ klasorleri ilk kez olusur

# =============================================================================
# 2) PARAMETRELER
# =============================================================================
TOHUM = 42                 # "seed": tum rastgele islemler bununla tekrarlanabilir olur
TEST_ORANI = 0.3           # her sinifin poligonlarinin ~%30'u teste ayrilir
MAX_PIKSEL_SINIF = 10_000  # egitimde her siniftan en fazla bu kadar piksel (dengeleme + hiz)
                           # 10_000 = 10000; "_" sadece okunurluk icin (binlik ayirici)
AGAC_SAYISI = 150
MIN_YAPRAK = 3
DOKU_KUCUK = 9             # piksel (2.7 m)  - A3'teki doku penceresi
DOKU_BUYUK = 25            # piksel (7.5 m)  - daha genis cevre: "bu piksel ne tur bir alanda?"
KESIT = (2060, 1760, 300)  # yakin plan (satir, sutun, boyut) - A4'teki yogun yerlesim

SINIFLAR = {
    0: ("Diger", "#c2a861"),
    1: ("Bitki", "#2e8b3a"),
    2: ("Bina", "#c0392b"),
    3: ("Golge/su", "#1f3b73"),
    4: ("Yol/beton", "#8c8c8c"),
}
KODLAR = list(SINIFLAR)                       # [0, 1, 2, 3, 4]
ADLAR = [ad for ad, _ in SINIFLAR.values()]   # ["Diger", "Bitki", ...]
RENK_PALETI = ListedColormap([renk for _, renk in SINIFLAR.values()])


# =============================================================================
# 3) YARDIMCI FONKSIYONLAR
# =============================================================================
def yerel_ortalama(dizi, boyut):
    """Her pikselin boyut x boyut komsulugunun ortalamasi (Focal mean)."""
    return ndi.uniform_filter(dizi, size=boyut)


def yerel_std(dizi, boyut):
    """Her pikselin komsulugundaki standart sapma = DOKU.
    Formul: std = karekok( ort(x^2) - ort(x)^2 ). Puruzsuz asfalt -> dusuk,
    kiremit/agac -> yuksek. A3'teki ile ayni fonksiyon."""
    ort = yerel_ortalama(dizi, boyut)
    ort_kare = yerel_ortalama(dizi * dizi, boyut)
    return np.sqrt(np.maximum(ort_kare - ort * ort, 0))
    # np.maximum(..., 0): yuvarlama hatasiyla -0.0000001 cikarsa karekok patlamasin


def sinif_basina_sinirla(X, y, maks, rng):
    """Her siniftan en fazla 'maks' ornek birak (rastgele sec). Kalabalik
    siniflari kirpar; az olanlara dokunmaz. SQL'de ROW_NUMBER() OVER
    (PARTITION BY sinif ORDER BY random()) <= maks gibi."""
    secilenler = []
    for kod in np.unique(y):
        indeksler = np.flatnonzero(y == kod)        # bu sinifin satir numaralari
        if len(indeksler) > maks:
            indeksler = rng.choice(indeksler, maks, replace=False)
        secilenler.append(indeksler)
    secilenler = np.concatenate(secilenler)         # listeleri tek diziye birlestir
    return X[secilenler], y[secilenler]


def model_olustur():
    """Ayni ayarlarla model uretir. Iki deneyde (dogru/yanlis bolme) birebir
    ayni modeli kullanmak icin fonksiyon yaptik - adil karsilastirma."""
    return RandomForestClassifier(
        n_estimators=AGAC_SAYISI,
        min_samples_leaf=MIN_YAPRAK,
        class_weight="balanced",
        n_jobs=-1,
        random_state=TOHUM,
    )


# =============================================================================
# 4) GORUNTUYU OKU ve OZNITELIKLERI HESAPLA
# =============================================================================
print("=" * 60)
print("1) OZNITELIKLER")
print("=" * 60)
with rasterio.open(GIRDI_RGB) as src:
    bantlar = src.read().astype("float32")   # (4, H, W). float32: float64'un yarisi kadar bellek
    profil = src.profile.copy()
    transform = src.transform
    H, W = src.height, src.width
R, G, B, NIR = bantlar                       # 4 bandi 4 ayri degiskene "ac"
del bantlar                                  # artik gerek yok -> bellegi bosalt

parlak = (R + G + B) / 3
with np.errstate(divide="ignore", invalid="ignore"):
    ndvi = np.where(NIR + R > 0, (NIR - R) / (NIR + R), 0)
    # NDVI = (NIR - R) / (NIR + R), -1..+1. Bitki yuksek (yaprak NIR'i yansitir).
    # np.where: payda 0 ise (simsiyah piksel) 0 yaz, degilse formulu uygula.

# Sozluk: oznitelik adi -> (H, W) dizisi. Sira onemli: model sutunlari bu sirayla gorur.
oznitelikler = {
    "R": R,
    "G": G,
    "B": B,
    "NIR": NIR,
    "NDVI": ndvi,
    "parlaklik": parlak,
    "mavilik (B-R)": B - R,                                   # golet / golge
    f"doku_{DOKU_KUCUK}": yerel_std(parlak, DOKU_KUCUK),      # yuzey puruzu
    f"doku_{DOKU_BUYUK}": yerel_std(parlak, DOKU_BUYUK),      # cevrenin cesitliligi
    f"NDVI_ort_{DOKU_BUYUK}": yerel_ortalama(ndvi, DOKU_BUYUK),  # cevrede ne kadar bitki var
    f"NIR_ort_{DOKU_BUYUK}": yerel_ortalama(NIR, DOKU_BUYUK),
}
OZN_ADLARI = list(oznitelikler)                               # sutun adlari
kup = np.stack(list(oznitelikler.values())).astype("float32") # (11, H, W) "oznitelik kupu"
print(f"Oznitelik kupu: {kup.shape}  -> {len(OZN_ADLARI)} oznitelik x {H} x {W} piksel")
print(f"Bellek        : {kup.nbytes / 1e6:.0f} MB")
for ad in OZN_ADLARI:
    print(f"   - {ad}")

# =============================================================================
# 5) EGITIM POLIGONLARINI OKU ve POLIGON BAZINDA EGITIM/TEST AYIR
# =============================================================================
print("\n" + "=" * 60)
print("2) POLIGON BAZINDA EGITIM / TEST AYRIMI")
print("=" * 60)
egitim = gpd.read_file(GIRDI_EGITIM, layer="egitim").reset_index(drop=True)
egitim["poligon_id"] = np.arange(1, len(egitim) + 1)   # 1..73 (0 = poligon yok demek olacak)
egitim["bolum"] = "egitim"                              # varsayilan: herkes egitimde

rng = np.random.default_rng(TOHUM)
for kod, grup in egitim.groupby("sinif"):              # her sinifi ayri ayri bol ("katmanli")
    n_test = max(1, round(len(grup) * TEST_ORANI))     # en az 1 poligon teste gitsin
    test_satirlari = rng.choice(grup.index, n_test, replace=False)
    egitim.loc[test_satirlari, "bolum"] = "test"
# Neden sinif sinif? Tum poligonlardan rastgele secseydik, sadece 4 poligonu olan
# "golge/su" sinifindan teste hic poligon dusmeyebilirdi.

print(egitim.groupby(["sinif", "bolum"]).size().unstack().to_string())
# groupby(iki sutun).size() -> SQL: SELECT sinif, bolum, COUNT(*) GROUP BY sinif, bolum
# .unstack() -> "bolum" degerlerini sutuna cevir (pivot tablo / crosstab)

# Poligonlari rastere cevir: her piksel, icine dustugu poligonun ID'sini alir.
id_raster = rasterize(
    zip(egitim.geometry, egitim.poligon_id),   # (geometri, deger) ciftleri
    out_shape=(H, W),
    transform=transform,
    fill=0,
    dtype="int32",
)
etiketli = id_raster > 0                       # (H, W) True/False: egitim poligonu icinde mi?
idler = id_raster[etiketli]                    # etiketli her pikselin poligon ID'si (duz liste)

# ID -> sinif ve ID -> bolum "arama tablolari" (lookup). ID'ler 1'den basladigi
# icin [idler - 1] ile tablodaki satira gideriz. SQL: JOIN egitim USING (poligon_id)
y_tum = egitim.sinif.to_numpy()[idler - 1]
test_mi = (egitim.bolum.to_numpy() == "test")[idler - 1]
X_tum = kup[:, etiketli].T                     # (11, n) -> .T -> (n, 11): satir = piksel

print(f"\nEtiketli piksel: {len(y_tum):,}  "
      f"(egitim {np.sum(~test_mi):,} / test {np.sum(test_mi):,})")

X_egt, y_egt = X_tum[~test_mi], y_tum[~test_mi]
X_test, y_test = X_tum[test_mi], y_tum[test_mi]
X_egt, y_egt = sinif_basina_sinirla(X_egt, y_egt, MAX_PIKSEL_SINIF, rng)
siniflar, adetler = np.unique(y_egt, return_counts=True)
print("Dengelenmis egitim seti:",
      ", ".join(f"{SINIFLAR[k][0]}={a:,}" for k, a in zip(siniflar, adetler)))

# =============================================================================
# 6) MODELI EGIT ve TEST ET (dogru yol: poligon bazinda)
# =============================================================================
print("\n" + "=" * 60)
print("3) EGITIM ve DEGERLENDIRME")
print("=" * 60)
t0 = time.perf_counter()
model = model_olustur()                 # 1. olustur
model.fit(X_egt, y_egt)                 # 2. egit
print(f"Egitim suresi: {time.perf_counter() - t0:.1f} sn")

tahmin_test = model.predict(X_test)     # 3. tahmin (modelin HIC gormedigi poligonlar)
dogruluk = accuracy_score(y_test, tahmin_test)
makro_f1 = f1_score(y_test, tahmin_test, average="macro")
print(f"\nPOLIGON bazli test -> dogruluk {dogruluk:.1%} | makro F1 {makro_f1:.3f}")
print(classification_report(y_test, tahmin_test, labels=KODLAR,
                            target_names=ADLAR, digits=3, zero_division=0))

# --- Karsilastirma deneyi: YANLIS yol (piksel bazli rastgele bolme) ---
# Ayni model, ayni oznitelikler; tek fark: pikseller rastgele karistirilip bolunuyor.
Xp_egt, Xp_test, yp_egt, yp_test = train_test_split(
    X_tum, y_tum, test_size=TEST_ORANI, stratify=y_tum, random_state=TOHUM)
Xp_egt, yp_egt = sinif_basina_sinirla(Xp_egt, yp_egt, MAX_PIKSEL_SINIF, rng)
model_sizinti = model_olustur().fit(Xp_egt, yp_egt)     # fit() modeli geri dondurur -> zincir
tahmin_p = model_sizinti.predict(Xp_test)
print("SIZINTI DENEYI (ayni model, farkli bolme yontemi):")
print(f"  Piksel bazli (YANLIS) : dogruluk {accuracy_score(yp_test, tahmin_p):.1%} | "
      f"makro F1 {f1_score(yp_test, tahmin_p, average='macro'):.3f}   <- iyimser, yaniltici")
print(f"  Poligon bazli (DOGRU) : dogruluk {dogruluk:.1%} | makro F1 {makro_f1:.3f}   "
      f"<- gercekci")

# =============================================================================
# 7) TUM GORUNTUYU SINIFLANDIR
# =============================================================================
# Modelin son hali: TUM etiketli verilerle (egitim + test) yeniden egitiyoruz.
# Neden? Test bize "ne kadar iyi" sorusunun cevabini verdi; artik olcum bitti,
# haritayi uretirken elimizdeki her ornegi kullanmak isteriz. (Yaygin uygulama.)
print("\n" + "=" * 60)
print("4) TUM GORUNTUNUN SINIFLANDIRILMASI")
print("=" * 60)
X_son, y_son = sinif_basina_sinirla(X_tum, y_tum, MAX_PIKSEL_SINIF, rng)
model = model_olustur().fit(X_son, y_son)

# 7.5 milyon pikseli tek seferde vermek cok bellek ister -> 256 satirlik
# seritler halinde tahmin et ("chunk" / parca parca isleme).
t0 = time.perf_counter()
sinif_rf = np.zeros((H, W), dtype="uint8")
SERIT = 256
for r0 in range(0, H, SERIT):
    parca = kup[:, r0:r0 + SERIT, :]                       # (11, <=256, W)
    X_parca = parca.reshape(len(OZN_ADLARI), -1).T          # (256*W, 11)
    sinif_rf[r0:r0 + SERIT, :] = model.predict(X_parca).reshape(parca.shape[1], W)
    print(f"\r  satir {min(r0 + SERIT, H):>5}/{H}", end="")
    # "\r" = satir basina don: ayni satirin uzerine yazar -> ilerleme gostergesi
print(f"\n  Sure: {time.perf_counter() - t0:.0f} sn")

# --- Kaydet: A3 ile ayni bicim (uint8, renk tablolu) ---
p = profil.copy()
p.update(count=1, dtype="uint8", nodata=None, compress="deflate")
p.pop("photometric", None)     # kaynak "RGB" diyorsa tek bantli dosyada hata verir
with rasterio.open(CIKTI_SINIF, "w", **p) as dst:
    dst.write(sinif_rf, 1)
    dst.write_colormap(1, {k: tuple(int(c * 255) for c in to_rgb(renk))
                           for k, (_, renk) in SINIFLAR.items()})
    # to_rgb("#c0392b") -> (0.75, 0.22, 0.17); x255 -> (192, 57, 43)
joblib.dump({"model": model, "oznitelikler": OZN_ADLARI}, CIKTI_MODEL)
print(f"Kaydedildi:\n  {CIKTI_SINIF}\n  {CIKTI_MODEL}")

# --- Kural tabanli (A3) ile karsilastirma ---
with rasterio.open(GIRDI_KURAL) as src:
    sinif_kural = src.read(1)
print(f"\nA3 (kural) ile RF ayni karari veren piksel orani: {np.mean(sinif_kural == sinif_rf):.1%}")
print(f"{'sinif':<12}{'kural %':>9}{'RF %':>8}")
for k, ad in zip(KODLAR, ADLAR):
    print(f"{ad:<12}{np.mean(sinif_kural == k):>9.1%}{np.mean(sinif_rf == k):>8.1%}")

# =============================================================================
# 8) GORSELLER
# =============================================================================
with rasterio.open(GIRDI_RGB) as src:
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)
    b = src.bounds
kapsam = (b.left, b.right, b.bottom, b.top)

# --- b2_1: hangi poligon egitimde, hangisi testte ---
fig, ax = plt.subplots(figsize=(12, 11))
ax.imshow(rgb, extent=kapsam)
for bolum, cizgi in (("egitim", "-"), ("test", "--")):
    parca = egitim[egitim.bolum == bolum]
    renkler = [SINIFLAR[k][1] for k in parca.sinif]
    parca.plot(ax=ax, facecolor=renkler, edgecolor="white" if bolum == "egitim" else "yellow",
               linewidth=2, linestyle=cizgi, alpha=0.8)
    parca.centroid.plot(ax=ax, color=renkler, edgecolor="white" if bolum == "egitim" else "yellow",
                        markersize=50, marker="o" if bolum == "egitim" else "s")
lejant = [Patch(facecolor=r, label=a) for a, r in SINIFLAR.values()] + [
    plt.Line2D([], [], marker="o", color="w", markeredgecolor="k", markerfacecolor="w",
               markersize=9, label="egitim (daire, beyaz kenar)"),
    plt.Line2D([], [], marker="s", color="w", markeredgecolor="k", markerfacecolor="yellow",
               markersize=9, label="test (kare, sari kenar)")]
ax.legend(handles=lejant, loc="lower left", fontsize=10, framealpha=0.9)
ax.set_xlim(b.left, b.right)
ax.set_ylim(b.bottom, b.top)
ax.set_xticks([]), ax.set_yticks([])
ax.set_title(f"Poligon bazli bolme: {np.sum(egitim.bolum == 'egitim')} egitim / "
             f"{np.sum(egitim.bolum == 'test')} test poligonu")
plt.tight_layout()
plt.savefig(FIG / "b2_1_egitim_test_bolme.png", dpi=90)

# --- b2_2: karisiklik matrisi (yuzde, satir bazinda) ---
fig, ax = plt.subplots(figsize=(8, 7))
ConfusionMatrixDisplay.from_predictions(
    y_test, tahmin_test, labels=KODLAR, display_labels=ADLAR,
    normalize="true",          # her SATIR %100 -> kosegen = duyarlilik (recall)
    values_format=".0%", cmap="Blues", colorbar=False, ax=ax)
ax.set_xlabel("Tahmin edilen sinif")
ax.set_ylabel("Gercek sinif (test poligonlari)")
ax.set_title(f"Karisiklik matrisi - poligon bazli test\n"
             f"dogruluk {dogruluk:.1%}, makro F1 {makro_f1:.2f}")
plt.tight_layout()
plt.savefig(FIG / "b2_2_karisiklik_matrisi.png", dpi=90)

# --- b2_3: oznitelik onemi ---
onem = model.feature_importances_
sira = np.argsort(onem)                     # kucukten buyuge sirala (indeksleri doner)
fig, ax = plt.subplots(figsize=(9, 6))
ax.barh(np.array(OZN_ADLARI)[sira], onem[sira], color="#4a6fa5")
ax.set_xlabel("Onem (toplam = 1)")
ax.set_title("Random Forest: hangi oznitelik ne kadar ise yaradi?")
plt.tight_layout()
plt.savefig(FIG / "b2_3_oznitelik_onemi.png", dpi=90)

# --- b2_4: kural tabanli vs Random Forest (tum alan + yakin plan) ---
r0, c0, n = KESIT
sl = (slice(r0, r0 + n), slice(c0, c0 + n))
fig, ax = plt.subplots(2, 3, figsize=(19, 13))
for satir, kesit in enumerate([(slice(None), slice(None)), sl]):
    # slice(None) = ":" yani "hepsi". Ilk satir tum alan, ikinci satir yakin plan.
    ax[satir, 0].imshow(rgb[kesit])
    ax[satir, 1].imshow(sinif_kural[kesit], cmap=RENK_PALETI, vmin=0, vmax=4,
                        interpolation="nearest")
    ax[satir, 2].imshow(sinif_rf[kesit], cmap=RENK_PALETI, vmin=0, vmax=4,
                        interpolation="nearest")
for a, baslik in zip(ax[0], ["NAIP RGB", "A3: Kural tabanli", "B2: Random Forest"]):
    a.set_title(baslik, fontsize=14)
for a in ax.ravel():
    a.axis("off")
fig.legend(handles=[Patch(color=r, label=a) for a, r in SINIFLAR.values()],
           loc="lower center", ncol=5, fontsize=12)
plt.tight_layout(rect=(0, 0.04, 1, 1))     # alttaki lejanta yer birak
plt.savefig(FIG / "b2_4_kural_vs_rf.png", dpi=80)

print(f"\nGorseller kaydedildi: {FIG}")
plt.show()
