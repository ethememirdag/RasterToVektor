"""
ADIM B1 - Egitim verisinin kontrolu
===================================
Amac: QGIS'te cizdigin egitim poligonlarini (data/egitim/egitim.gpkg) makine
ogrenmesine vermeden ONCE denetlemek.

Neden gerekli?
  Makine ogrenmesinde bir kural vardir: "Garbage in, garbage out"
  (cop girerse cop cikar). Model, ona gosterdigin ornekler kadar iyidir.
  Yanlis etiketli bir poligon, bir sinifin hic olmamasi ya da bir sinifin
  digerlerinden 50 kat az olmasi modeli sessizce bozar - hata mesaji almazsin,
  sadece kotu sonuc alirsin. O yuzden once veriyi "muayene" ediyoruz.

Bu script 5 soruya cevap verir:
  1. Dosya okunuyor mu, koordinat sistemi goruntuyle ayni mi?
  2. Bos / gecersiz / alan disi kayit var mi?
  3. Her sinifta kac poligon ve kac piksel var? Siniflar dengeli mi?
  4. Poligon kenarindaki "karisik" pikseller ne kadar veri kaybettiriyor?
  5. Siniflar spektral olarak (renk/NIR) birbirinden ayrisiyor mu?

Cikti:
  Ekrana tablolar
  outputs/figures/b1_1_egitim_haritasi.png    (poligonlar goruntu uzerinde)
  outputs/figures/b1_2_sinif_istatistik.png   (piksel sayilari + spektral ayrisma)


#############################################################################
#                 ARAC REHBERI - bu dosyada kullanilan "kelimeler"           #
#############################################################################
Her araci once burada ogren, sonra kodda nerede kullanildigini gor.
Soldaki ornegi PyCharm'daki "Python Console"a (alt menu) yazip deneyebilirsin.

---------------------------------------------------------------- PYTHON TEMEL
import x                 -> x kutuphanesini yukle. Kullanirken x.fonksiyon() yazilir.
import x as y            -> takma adla yukle: "import numpy as np" -> np.mean()
from x import y          -> x'in icinden SADECE y'yi al, dogrudan y() diye kullan.

degisken = deger         -> atama. SQL'deki gibi "=" esitlik testi DEGIL; Karşılaştırma operatörü "==" dir.
BUYUK_HARF = 0.3         -> Python'da sabit (degismeyecek parametre) gelenegi.
                            Teknik farki yok; okuyana "bunu ayarlayabilirsin" der.

liste  = [1, 2, 3]       -> sirali koleksiyon. liste[0] -> 1 (sayma 0'dan baslar!)
sozluk = {2: "Bina"}     -> anahtar -> deger eslemesi. sozluk[2] -> "Bina"
                            SQL karsiligi: iki sutunlu bir arama (lookup) tablosu.
demet  = ("Bina", "#c0392b") -> degistirilemeyen kucuk liste. ad, renk = demet  (acma)

for k, v in sozluk.items():   -> sozlugun her satirini dolas. Girinti (4 bosluk)
    print(k, v)                  dongunun govdesini belirler; SQL'deki BEGIN/END yok.

if kosul:  ... elif: ... else: ...   -> kosullu calistirma (SQL: CASE WHEN)

print(x)                 -> ekrana yaz. Hata ayiklamanin 1 numarali araci.
f"{x}"                   -> f-string: metnin icine degisken gomer.
f"{x:.1f}"               -> 1 ondalik basamak:   3.14159 -> "3.1"
f"{x:,}"                 -> binlik ayirici:      12345   -> "12,345"
f"{x:>8}"                -> 8 karakterlik alana saga yasla (tablo hizalama)
f"{x:.0%}"               -> yuzde:               0.25    -> "25%"

raise SystemExit("mesaj")  -> scripti KONTROLLU durdur ve mesaji goster.
                              (Cokmesinden iyidir: kullaniciya ne yapacagini soyler.)

---------------------------------------------------------------- PATHLIB (dosya yolu)
from pathlib import Path
Path(__file__)           -> bu script dosyasinin kendi yolu
.resolve()               -> goreli yolu tam yola cevir (C:\\Users\\...)
.parent                  -> bir ust klasor. .parent.parent -> iki ust klasor
ROOT / "data" / "x.tif"  -> "/" ile klasor birlestirme. Windows'ta da "/" yazilir,
                            Path kendisi "\\" a cevirir. Elle "C:\\..." yazmaktan
                            iyidir: proje baska bilgisayara tasininca da calisir.
yol.exists()             -> dosya var mi? True / False
yol.name                 -> sadece dosya adi: "egitim.gpkg"
klasor.mkdir(parents=True, exist_ok=True)
                         -> klasoru olustur; ust klasorler yoksa onlari da (parents),
                            zaten varsa hata verme (exist_ok).

---------------------------------------------------------------- GEOPANDAS (vektor)
GeoDataFrame = icinde "geometry" sutunu olan bir tablo. Bir PostGIS tablosu gibi dusun.
gpd.read_file(yol, layer="ad")  -> GPKG/SHP/GeoJSON oku   (SQL: SELECT * FROM ad)
gdf.head()               -> ilk 5 satir                  (SQL: ... LIMIT 5)
len(gdf)                 -> satir sayisi                 (SQL: COUNT(*))
gdf.crs                  -> koordinat sistemi (EPSG kodu)
gdf.to_crs(baska_crs)    -> yeniden projeksiyon          (PostGIS: ST_Transform)
gdf["sinif"]  /  gdf.sinif   -> bir sutun (iki yazim da ayni)
gdf["yeni"] = ...        -> yeni sutun ekle              (SQL: ALTER TABLE ADD + UPDATE)
gdf[gdf.sinif == 2]      -> filtre                        (SQL: WHERE sinif = 2)
gdf[~kosul]              -> "~" = NOT. Kosulu saglamayanlar.
kosul1 | kosul2          -> OR ;  kosul1 & kosul2 -> AND  (parantez kullan!)
gdf.sinif.isna()         -> bos mu?                      (SQL: IS NULL)
gdf.sinif.isin([0, 1])   -> listede mi?                  (SQL: IN (0, 1))
gdf.area / gdf.length    -> alan / cevre (CRS birimiyle; bizde metre)  (ST_Area)
gdf.is_valid             -> geometri gecerli mi?          (ST_IsValid)
gdf.within(kutu)         -> tamamen kutunun icinde mi?    (ST_Within)
gdf.buffer(d)            -> tampon. d < 0 ise poligonu ICERI dogru kucultur. (ST_Buffer)
gdf.centroid             -> agirlik merkezi noktasi       (ST_Centroid)
gdf.plot(ax=ax, ...)     -> haritaya ciz
gdf.groupby("sinif").agg(yeni_ad=("sutun", "islem"))
                         -> SQL: SELECT sinif, islem(sutun) AS yeni_ad ... GROUP BY sinif
                            islem: "count", "sum", "mean", "median", "min", "max"

---------------------------------------------------------------- RASTERIO (raster)
with rasterio.open(yol) as src:   -> dosyayi ac; "with" blogu bitince OTOMATIK kapatir.
    src.crs / src.bounds          -> koordinat sistemi / kapsam (sol, alt, sag, ust)
    src.read([1, 2, 3])           -> 1-2-3. bantlari numpy dizisi olarak oku
from rasterio.mask import mask
mask(src, geometriler, crop=True, filled=False)
                         -> "Clip raster by mask layer". Poligonlarin icindeki
                            pikselleri dondurur. crop=True: poligonlarin kapsamina kirp.
                            filled=False: disaridaki pikselleri silmek yerine "maskeli"
                            isaretle (asagida .compressed() ile atacagiz).

---------------------------------------------------------------- NUMPY (dizi)
Raster = sayilardan olusan bir dizi (array). (bant, satir, sutun) bicimindedir.
dizi.shape               -> boyutlar: (4, 2590, 2891)
dizi.astype(float)       -> veri tipini degistir. uint8 (0-255) ile cikarma yaparsan
                            5 - 10 = 251 olur (tasma)! Hesaptan once float'a cevir.
dizi.compressed()        -> maskeli dizide sadece GECERLI degerleri duz liste yap.
np.stack([a, b])         -> ayni uzunluktaki dizileri ust uste koy (satir satir).
dizi.mean() / np.median(dizi) / np.percentile(dizi, 95)  -> istatistik
rng = np.random.default_rng(42) ; rng.choice(n, k, replace=False)
                         -> rastgele k tane sec. 42 = "tohum" (seed): her calistirmada
                            AYNI rastgele secim -> sonuc tekrarlanabilir (tez icin onemli).

---------------------------------------------------------------- MATPLOTLIB (gorsel)
fig, ax = plt.subplots(1, 3, figsize=(18, 6))
                         -> 1 satir x 3 sutun grafik alani. fig = tuval, ax = grafikler.
                            ax[0], ax[1], ax[2] ile tek tek erisirsin. figsize = inc.
ax.imshow(rgb, extent=(sol, sag, alt, ust))
                         -> goruntuyu ciz; extent ile harita koordinatina oturt
                            (boylece vektorler ayni koordinatta ustune biner).
ax.bar(x, y, color=...) / ax.boxplot(...) / ax.scatter(x, y, ...)  -> grafik turleri
ax.set_title / ax.set_xlabel / ax.set_ylabel / ax.legend  -> baslik, eksen, lejant
plt.tight_layout()       -> grafiklerin ust uste binmesini onle
plt.savefig(yol, dpi=90) -> PNG kaydet. dpi = cozunurluk
plt.show()               -> pencerede goster (en sonda; pencere kapanana kadar bekler)
#############################################################################
"""

# =============================================================================
# 0) KUTUPHANELER
# =============================================================================
from pathlib import Path                 # dosya yollari

import geopandas as gpd                  # vektor veri (poligonlarimiz)
import matplotlib.pyplot as plt          # grafik
import numpy as np                       # sayisal diziler
import rasterio                          # raster veri (NAIP goruntusu)
from matplotlib.patches import Patch     # lejanta elle renk kutusu eklemek icin
from rasterio.mask import mask           # "raster'i poligonla kes" fonksiyonu
from shapely.geometry import box         # 4 koordinattan dikdortgen poligon yapar

# =============================================================================
# 1) DOSYA YOLLARI
# =============================================================================
# __file__ = "C:/.../RasterToVektor/src/07_egitim_kontrol.py"
#   .parent        -> ".../RasterToVektor/src"
#   .parent.parent -> ".../RasterToVektor"   <- proje kok klasoru
ROOT = Path(__file__).resolve().parent.parent

GIRDI_EGITIM = ROOT / "data" / "egitim" / "egitim.gpkg"   # senin cizdigin poligonlar
GIRDI_RGB = ROOT / "data" / "raw" / "naip_aoi.tif"        # A1'de indirdigimiz goruntu
FIG = ROOT / "outputs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)   # klasor yoksa olustur, varsa dokunma

# NOT - senin ilk denemendeki iki hata (cok normal hatalar!):
#   gpd.read_file(yol, layer="egitim")
#     a) "yol" diye bir degisken tanimlanmamisti; yolu GIRDI'ye koymustun.
#        -> Python "NameError: name 'yol' is not defined" der.
#     b) Okunan tablo bir degiskene atanmamisti. Sonra "egitim.head()" denince
#        Python "egitim" diye bir sey bilmiyordu.
#        -> Dogrusu:  egitim = gpd.read_file(GIRDI_EGITIM, layer="egitim")
#   SQL'de "SELECT ..." sonucu ekrana gelir ve biter; Python'da sonucu bir
#   isme baglamazsan (atama) bir sonraki satirda kullanamazsin.

# =============================================================================
# 2) PARAMETRELER
# =============================================================================
PIKSEL_M = 0.3                       # NAIP piksel boyu (metre)
PIKSEL_ALAN = PIKSEL_M * PIKSEL_M    # 0.09 m2 -> alan / 0.09 = yaklasik piksel sayisi
KENAR_TAMPON_M = -PIKSEL_M           # -0.3 m: poligonu 1 piksel iceri kucult (bolum 6)
MIN_POLIGON = 10                     # bir sinifta bundan az poligon varsa uyar
MIN_PIKSEL = 2000                    # bir sinifta bundan az piksel varsa uyar
DENGESIZLIK_MAX = 10                 # en kalabalik / en az sinif orani bunu asarsa uyar

# Sinif kodlari A3 ile AYNI olmali (QGIS'te "sinif" alanina girdigin sayilar).
# Sozluk: kod -> (ad, renk). Yol rengi A3'te acik gri (#e8e8e8) idi; beyaz grafik
# zemininde gorunmedigi icin burada koyu gri kullaniyoruz.
SINIFLAR = {
    0: ("Diger (araba)", "#c2a861"),
    1: ("Bitki", "#2e8b3a"),
    2: ("Bina (cati)", "#c0392b"),
    3: ("su", "#1f3b73"),
    4: ("Yol / beton", "#8c8c8c"),
}
BANT_ADLARI = ["R", "G", "B", "NIR"]   # NAIP bant sirasi (A2'de gormustuk)

# =============================================================================
# 3) OKU ve KIMLIK KARTI
# =============================================================================
if not GIRDI_EGITIM.exists():
    # Dosya yoksa anlamsiz bir hata yerine ne yapilacagini soyleyip dur.
    raise SystemExit(f"HATA: {GIRDI_EGITIM} bulunamadi. QGIS'te kaydettigin yeri kontrol et.")

egitim = gpd.read_file(GIRDI_EGITIM, layer="egitim")   # <- sonucu "egitim" ismine bagla
print("=" * 60)
print("1) KIMLIK KARTI")
print("=" * 60)
print(f"Dosya      : {GIRDI_EGITIM.name}")
print(f"Kayit      : {len(egitim)} poligon")
print(f"Sutunlar   : {list(egitim.columns)}")       # list(...) -> okunakli liste
print(f"CRS        : {egitim.crs}")
print(f"Geometri   : {list(egitim.geom_type.unique())}")  # unique = SQL DISTINCT
print("\nIlk 5 satir:")
print(egitim.head())

# Goruntunun CRS'ini ve kapsamini al. Sadece bilgi okuyoruz, pikselleri degil;
# bu yuzden "with" blogu kisa ve hizli.
with rasterio.open(GIRDI_RGB) as src:
    raster_crs = src.crs
    sinir = src.bounds               # BoundingBox(left, bottom, right, top)
    rgb = src.read([1, 2, 3]).transpose(1, 2, 0)
    # transpose: rasterio (bant, satir, sutun) verir; matplotlib (satir, sutun, bant)
    # ister. (1, 2, 0) = "eski 1. eksen basa, 2. ikinci, 0. (bant) sona".

# =============================================================================
# 4) KALITE KONTROLLERI
# =============================================================================
# Her kontrol bir True/False SUTUNU uretir (her satir icin bir cevap).
# .sum() True'lari sayar (True = 1, False = 0).
print("\n" + "=" * 60)
print("2) KALITE KONTROLLERI")
print("=" * 60)

# 4a) CRS ayni mi? Farkliysa poligonlar goruntunun yanlis yerine duser.
if egitim.crs != raster_crs:
    print(f"UYARI: CRS farkli ({egitim.crs} vs {raster_crs}) -> donusturuluyor")
    egitim = egitim.to_crs(raster_crs)
else:
    print(f"[OK] CRS goruntuyle ayni ({raster_crs})")

raster_kutu = box(*sinir)
# box(sol, alt, sag, ust) ister. "*sinir" = demetin 4 elemanini ayri ayri ver
# ("acma" operatoru). box(sinir.left, sinir.bottom, sinir.right, sinir.top) ile ayni.

kontroller = {
    # ad                       : her satir icin "sorunlu mu?" (True = sorunlu)
    "sinif bos (NULL)":          egitim.sinif.isna(),
    "sinif kodu 0-4 disinda":    ~egitim.sinif.isin(list(SINIFLAR)),
    "gecersiz geometri":         ~egitim.is_valid,
    "goruntu kapsami disinda":   ~egitim.within(raster_kutu),
}
# list(SINIFLAR) -> sozlugun anahtarlari: [0, 1, 2, 3, 4]

sorunlu = np.zeros(len(egitim), dtype=bool)    # baslangicta hic sorun yok
for ad, kosul in kontroller.items():
    adet = kosul.sum()
    durum = "[OK]" if adet == 0 else "[!!]"     # tek satirlik if (ternary)
    print(f"{durum} {ad:<26}: {adet}")           # :<26 -> 26 karaktere sola yasla
    sorunlu = sorunlu | kosul.to_numpy()         # herhangi birinde sorunluysa isaretle

if sorunlu.any():
    print(f"-> {sorunlu.sum()} sorunlu poligon cikarildi. QGIS'te duzeltmeyi unutma.")
    egitim = egitim[~sorunlu].copy()
    # .copy(): filtrelenmis tabloyu bagimsiz kopya yap; sonra sutun eklerken
    # pandas'in "SettingWithCopyWarning" uyarisini onler.

egitim["sinif"] = egitim.sinif.astype(int)       # emin olmak icin tam sayi yap

# =============================================================================
# 5) SINIF OZETI ve DENGE
# =============================================================================
print("\n" + "=" * 60)
print("3) SINIF OZETI")
print("=" * 60)

egitim["alan_m2"] = egitim.area                              # her poligonun alani
egitim["piksel"] = (egitim.alan_m2 / PIKSEL_ALAN).round().astype(int)
# Modeli egiten sey POLIGON degil PIKSEL'dir: her piksel bir ornek (satir) olacak.
# 200 m2'lik bir cati = ~2200 ornek. Bu yuzden piksel sayisina bakiyoruz.

ozet = egitim.groupby("sinif").agg(
    poligon=("alan_m2", "count"),
    toplam_m2=("alan_m2", "sum"),
    medyan_m2=("alan_m2", "median"),
    piksel=("piksel", "sum"),
)
# SQL karsiligi:
#   SELECT sinif, COUNT(alan_m2) AS poligon, SUM(alan_m2) AS toplam_m2,
#          MEDIAN(alan_m2) AS medyan_m2, SUM(piksel) AS piksel
#   FROM egitim GROUP BY sinif
ozet["pay"] = ozet.piksel / ozet.piksel.sum()                # piksel payi (0-1)
ozet.insert(0, "ad", [SINIFLAR[k][0] for k in ozet.index])
# insert(0, ...) -> 0. siraya (en basa) "ad" sutunu ekle.
# [ ... for k in ozet.index ] -> "liste uretici" (list comprehension):
#   ozet.index'teki her k icin SINIFLAR[k][0]'i (adi) al ve liste yap.
#   SQL'deki "JOIN siniflar ON ..." ile ad getirmek gibi.

print(ozet.to_string(formatters={
    "toplam_m2": "{:.0f}".format,
    "medyan_m2": "{:.1f}".format,
    "pay": "{:.1%}".format,
}))

# --- Uyarilar: model icin riskli durumlari otomatik yakala ---
print()
eksik = set(SINIFLAR) - set(ozet.index)          # kume farki: hic poligonu olmayan siniflar
for kod in sorted(eksik):
    print(f"[!!] {kod} ({SINIFLAR[kod][0]}): HIC poligon yok -> model bu sinifi asla tahmin edemez")

for kod, satir in ozet.iterrows():               # tabloyu satir satir dolas
    if satir.poligon < MIN_POLIGON:
        print(f"[!!] {kod} ({satir.ad}): sadece {satir.poligon} poligon "
              f"(oneri >= {MIN_POLIGON}). Test icin ayirinca egitime cok az kalir.")
    if satir.piksel < MIN_PIKSEL:
        print(f"[!!] {kod} ({satir.ad}): sadece {satir.piksel:,} piksel "
              f"(oneri >= {MIN_PIKSEL:,}).")

oran = ozet.piksel.max() / ozet.piksel.min()
print(f"\nDenge orani (en kalabalik / en az): {oran:.0f}x", end="  ")
print("[!!] dengesiz" if oran > DENGESIZLIK_MAX else "[OK]")
# Neden onemli? Model "dogrulugu" en kolay, kalabalik sinifi tahmin ederek artirir.
# Binalar 50 kat fazlaysa, emin olmadigi her pikseli "bina" demeye egilimli olur.
# B2'de bunu "class_weight" ile ya da her siniftan esit piksel secerek dengeleyecegiz.

# =============================================================================
# 6) KENAR ETKISI: negatif tampon (buffer)
# =============================================================================
# Elle cizilen bir poligonun kenari tam piksel sinirina oturmaz. Kenardaki pikseller
# yarisi cati yarisi cim olan "karisik" piksellerdir ve modele yanlis bilgi verir.
# Poligonu 1 piksel iceri kucultursek (buffer(-0.3)) sadece "saf" pikseller kalir.
# Bedeli: veri kaybi. Kucuk poligonlarda bu kayip cok buyuk olur. Hangisi daha
# onemli? Bunu olcerek karar veriyoruz.
print("\n" + "=" * 60)
print(f"4) KENAR ETKISI (buffer {KENAR_TAMPON_M} m = 1 piksel iceri)")
print("=" * 60)

ic = egitim.geometry.buffer(KENAR_TAMPON_M)
egitim["ic_piksel"] = (ic.area / PIKSEL_ALAN).round().astype(int)

kenar = egitim.groupby("sinif")[["piksel", "ic_piksel"]].sum()
kenar["kayip"] = 1 - kenar.ic_piksel / kenar.piksel
print(kenar.to_string(formatters={"kayip": "{:.0%}".format}))
print("-> Kayip %20'yi asan sinifta poligonlar cok kucuk/ince; tampon uygulamak "
      "o sinifi zayiflatir.")

# =============================================================================
# 7) SPEKTRAL IMZA: her sinifin piksel degerleri
# =============================================================================
# Asil soru: "Model bu siniflari ayirabilir mi?" Eger iki sinifin piksel degerleri
# ust uste biniyorsa, hicbir model onlari iyi ayiramaz - daha fazla bilgi (oznitelik)
# gerekir. A3'te esikleri elle seciyorduk; burada her sinifin gercek degerlerine bakiyoruz.
print("\n" + "=" * 60)
print("5) SPEKTRAL IMZA (sinif ortalamalari, 0-255)")
print("=" * 60)

spektral = {}    # kod -> (4, n_piksel) boyutlu dizi; grafikte tekrar kullanacagiz
with rasterio.open(GIRDI_RGB) as src:
    for kod in ozet.index:
        geomlar = egitim.loc[egitim.sinif == kod, "geometry"]
        # .loc[satir_kosulu, "sutun"] -> SQL: SELECT geometry WHERE sinif = kod
        kesit, _ = mask(src, geomlar, crop=True, filled=False)
        # mask() iki sey dondurur: (piksel dizisi, yeni transform). Transform'a
        # ihtiyacimiz yok; "_" Python'da "bunu kullanmayacagim" demektir.
        # kesit: (4, satir, sutun) MASKELI dizi - poligon disindakiler maskeli.
        spektral[kod] = np.stack([kesit[b].compressed() for b in range(4)]).astype(float)
        # Her bant icin maskeli pikselleri at (.compressed) -> 4 duz liste ->
        # np.stack ile (4, n) tabloya cevir. float: cikarma yaparken tasma olmasin.

baslik = f"{'sinif':<26}{'n_piksel':>9}" + "".join(f"{b:>7}" for b in BANT_ADLARI) + f"{'NIR-R':>7}"
print(baslik)
for kod, p in spektral.items():
    r, g, b, nir = p.mean(axis=1)          # axis=1 -> her SATIRIN (bandin) ortalamasi
    print(f"{SINIFLAR[kod][0]:<26}{p.shape[1]:>9,}"
          f"{r:>7.0f}{g:>7.0f}{b:>7.0f}{nir:>7.0f}{nir - r:>7.0f}")
print("-> Iki sinifin satirlari birbirine benziyorsa model onlari karistiracaktir.")
print("   (A3'teki bitki kurali NIR-R > -25 idi; tabloda bitkinin NIR-R degerine bak.)")

# =============================================================================
# 8) GORSEL 1: egitim poligonlari goruntu uzerinde
# =============================================================================
kapsam = (sinir.left, sinir.right, sinir.bottom, sinir.top)   # imshow extent sirasi!

fig, ax = plt.subplots(figsize=(13, 12))
ax.imshow(rgb, extent=kapsam)
lejant = []
for kod, (ad, renk) in SINIFLAR.items():
    parca = egitim[egitim.sinif == kod]
    if parca.empty:              # bu siniftan poligon yoksa atla
        continue
    parca.plot(ax=ax, facecolor=renk, edgecolor="white", linewidth=1.2, alpha=0.75)
    # Kucuk poligonlar tum alan haritasinda gorunmez; merkezlerine bir nokta koyuyoruz.
    parca.centroid.plot(ax=ax, color=renk, edgecolor="white", markersize=45, linewidth=0.8)
    lejant.append(Patch(facecolor=renk, edgecolor="white",
                        label=f"{kod}: {ad}  ({len(parca)} poligon)"))
ax.legend(handles=lejant, loc="lower left", fontsize=11, framealpha=0.9)
ax.set_xlim(sinir.left, sinir.right)
ax.set_ylim(sinir.bottom, sinir.top)
ax.ticklabel_format(useOffset=False, style="plain")
ax.set_xlabel("Dogu (m, UTM 17N)")
ax.set_ylabel("Kuzey (m)")
ax.set_title(f"Egitim verisi: {len(egitim)} poligon, {egitim.piksel.sum():,} piksel")
plt.tight_layout()
plt.savefig(FIG / "b1_1_egitim_haritasi.png", dpi=90)

# =============================================================================
# 9) GORSEL 2: piksel sayilari + spektral ayrisma
# =============================================================================
kodlar = list(spektral)                         # [0, 1, 2, 3, 4]
renkler = [SINIFLAR[k][1] for k in kodlar]
adlar = [SINIFLAR[k][0] for k in kodlar]

fig, ax = plt.subplots(1, 3, figsize=(20, 6.5))

# (a) Sinif basina piksel sayisi -> dengeyi gosterir
ax[0].bar(adlar, ozet.loc[kodlar, "piksel"], color=renkler, edgecolor="black")
ax[0].set_title("a) Egitim pikseli sayisi (sinif dengesi)")
ax[0].set_ylabel("piksel")
ax[0].tick_params(axis="x", rotation=30)

# (b) NIR dagilimi -> kutu grafigi (boxplot): kutu = %25-%75, cizgi = medyan
kutu = ax[1].boxplot([spektral[k][3] for k in kodlar], patch_artist=True,
                     showfliers=False)     # showfliers=False: asiri degerleri cizme
for parca, renk in zip(kutu["boxes"], renkler):   # zip: iki listeyi eleman eleman eslestir
    parca.set_facecolor(renk)
ax[1].set_xticks(range(1, len(kodlar) + 1), adlar, rotation=30)
ax[1].set_title("b) NIR degeri dagilimi")
ax[1].set_ylabel("NIR (0-255)")

# (c) Oznitelik uzayi: her nokta bir piksel. x = Kirmizi, y = NIR.
# Renkli bulutlar ayri duruyorsa siniflar ayrilabilir; ust uste biniyorsa zor.
# Random Forest tam olarak bu uzayda siniflar arasina sinir cizecek (B2).
rng = np.random.default_rng(42)
for kod, renk, ad in zip(kodlar, renkler, adlar):
    p = spektral[kod]
    n = min(1500, p.shape[1])                         # her siniftan en fazla 1500 piksel
    sec = rng.choice(p.shape[1], n, replace=False)    # rastgele secilecek sutun numaralari
    ax[2].scatter(p[0, sec], p[3, sec], s=4, alpha=0.4, color=renk, label=ad)
ax[2].set_xlabel("Kirmizi (R)")
ax[2].set_ylabel("Yakin kizilotesi (NIR)")
ax[2].set_title("c) Oznitelik uzayi: R - NIR")
ax[2].legend(markerscale=4, fontsize=9)

plt.tight_layout()
plt.savefig(FIG / "b1_2_sinif_istatistik.png", dpi=90)

print(f"\nGorseller kaydedildi: {FIG}")
plt.show()
