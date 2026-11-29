# Bölüm A — Uydu Görüntüsünden Bina ve Yol Vektörüne: Baştan Sona Anlatım

> Bu doküman, projeyi **hiç bilmeyen birinin** okuyup anlayabileceği şekilde yazıldı.
> Her adımda dört soruyu cevaplıyor: **Ne yaptık? Neden yaptık? Hangi araçla yaptık? Ne çıktı?**
> Kod parçaları kısaltılmış örneklerdir. Tam kodlar `src/` klasöründe.

---

## İçindekiler
0. [Temel kavramlar: raster, vektör, piksel, bant](#0-temel-kavramlar)
1. [Çalışma ortamı: Python, PyCharm, venv, Git](#1-çalışma-ortamı)
2. [A1 — Veriyi indirmek](#a1--veriyi-indirmek-01_naip_indirpy)
3. [A2 — Veriyi tanımak](#a2--veriyi-tanımak-02_veri_tanimapy)
4. [A3 — Her pikseli sınıflandırmak](#a3--her-pikseli-sınıflandırmak-03_kural_siniflandirmapy)
5. [A4 — Maskeleri temizlemek](#a4--maskeleri-temizlemek-04_maske_temizlemepy)
6. [A5 — Binaları poligona çevirmek](#a5--binaları-poligona-çevirmek-05_bina_vektorpy)
7. [A6 — Yolları çizgiye çevirmek](#a6--yolları-çizgiye-çevirmek-06_yol_vektorpy)
8. [Kütüphane rehberi](#8-kütüphane-rehberi)
9. [Sonuçlar ve sınırlar](#9-sonuçlar-ve-sınırlar)
10. [Kendini sına: 15 soru](#10-kendini-sına)

---

## 0. Temel kavramlar

### Raster nedir?
Bir fotoğrafı çok yakından büyüttüğünü düşün. Görüntü küçük renkli karelerden oluşur. Bu karelerin her birine **piksel** denir. Raster, bu piksellerden oluşan bir **sayı tablosudur.** Her hücrede bir sayı vardır.

```
Raster (5 x 5 piksel, her biri 0-255 arası parlaklık):
  120 125 200 210 205
  118 122 198 215 208
  ...
```

Bizim görüntümüzde her piksel yerde **30 cm × 30 cm**'lik bir alanı temsil ediyor. Buna **çözünürlük** denir.

### Bant nedir?
Renkli bir fotoğraf aslında üst üste konmuş birkaç sayı tablosudur:
- **R (Kırmızı) bandı:** Her pikselin ne kadar kırmızı ışık yansıttığı
- **G (Yeşil) bandı**
- **B (Mavi) bandı**
- **NIR (Yakın Kızılötesi) bandı:** İnsan gözünün **göremediği** bir ışık. Bitkiler bu ışığı çok güçlü yansıtır, çatılar ve asfalt ise az yansıtır. Bu projenin gizli kahramanı bu bant.

Görüntümüz **4 bantlı**, yani her pikselin 4 sayısı var.

### Vektör nedir?
Vektör veri, nesneleri **koordinatlarla tanımlanan geometriler** olarak saklar:
- **Nokta:** Tek bir koordinat. Örnek: bir direk.
- **Çizgi (LineString):** Ardışık koordinatlar. Örnek: yol orta hattı.
- **Poligon:** Kapalı bir halka. Örnek: bina oturumu.

Her geometrinin yanında bir **öznitelik tablosu** bulunur (alan, uzunluk, tür…). Veritabanındaki bir tabloya benzer.

### Raster → Vektör ne demek?
Görüntüdeki **piksellerden** anlamlı **nesneler** çıkarmak. Bilgisayar görüntüde bir ev görmez, yalnızca 9 milyon tane sayı görür. Bizim işimiz bu sayılardan "burada 15 × 12 m'lik bir bina var" bilgisini üretmek.

```
   RASTER (pikseller)                          VEKTÖR (geometriler)
  ┌──────────────────┐                        ┌──────────────────┐
  │░░░▓▓▓▓░░░░░░░░░░░│                        │   ┌──┐           │
  │░░░▓▓▓▓░░░░▓▓▓░░░░│    ── bu proje ──▶     │   └──┘  ┌─┐      │
  │════════════════  │                        │─────────└─┘──────│
  └──────────────────┘                        └──────────────────┘
   9 milyon sayı                               716 bina + 54 yol
```

### Koordinat sistemi (CRS) nedir?
Bir noktanın yeryüzündeki yerini söyleme yöntemi. İki tür kullandık:
- **EPSG:4326 (WGS84):** Enlem ve boylam, **derece** cinsinden. Örnek: 34,16° K, −80,89° B. GPS böyle verir.
- **EPSG:26917 (UTM Zone 17N):** Doğu ve kuzey, **metre** cinsinden. Örnek: x = 509.180 m, y = 3.780.534 m.

Görüntümüz UTM'de. Bu sayede alan ve uzunluklar doğrudan **metre** olarak hesaplanabiliyor. Derece cinsinden bir sistemde "bina alanı 0,0000012 derece²" gibi anlamsız bir değer çıkardı.

### Transform nedir?
Piksel adresi ile harita koordinatı arasındaki **çeviri formülü**:
```
x = 509179,8 + sütun × 0,3
y = 3780534,3 − satır × 0,3
```
"Satır 1000, sütun 1050'deki piksel" bilgisini "x = 509.494,8 m, y = 3.780.234,3 m" bilgisine bu formül çevirir. Bu formül olmasaydı çıkardığımız poligonlar haritada doğru yere oturmazdı.

---

## 1. Çalışma ortamı

### Python
Bir programlama dili. Bilimsel hesaplama ve CBS alanında en yaygın dil bu, çünkü bu işlerin hemen hepsi için hazır **kütüphaneler** (başkalarının yazıp paylaştığı araç kutuları) var.

### PyCharm
Python kodu yazmak için kullanılan bir **editör (IDE)**. Bize sağladıkları:
- Kodu renklendirir ve hataları altını çizerek gösterir
- **Sağ tık → Run** ile çalıştırma
- Alttaki **Terminal** penceresinde komut yazma
- **Git** entegrasyonu (Ctrl+K ile commit)

### Sanal ortam (venv)
**Problem:** Bilgisayarda tek bir Python var. A projesi bir kütüphanenin 1.0 sürümünü, B projesi 2.0 sürümünü isterse ikisi çakışır.
**Çözüm:** Her projeye kendi Python kopyasını ve kütüphane kutusunu vermek. Bizimki `RasterToVektor/.venv` klasöründe.

```
Bilgisayar
├── Python 3.13 (ana kurulum, dokunmuyoruz)
├── Python 2.7 (ArcGIS'in, dokunmuyoruz)
└── RasterToVektor/.venv   ← bu projeye özel Python + kütüphaneler
```

### pip ve requirements.txt
- **pip:** Python'un "uygulama mağazası". `pip install rasterio` komutu rasterio'yu indirip kurar.
- **requirements.txt:** Projenin ihtiyaç duyduğu kütüphanelerin listesi. Başka bir bilgisayarda `pip install -r requirements.txt` komutu hepsini tek seferde kurar.

### Git ve GitHub
- **Git:** Projenin **fotoğraf albümü**. Her **commit** projenin o anki halinin fotoğrafını çeker. İstediğin zaman eski bir fotoğrafa dönebilirsin.
- **GitHub:** Bu albümün internetteki yedeği. **Push** komutu yeni fotoğrafları oraya gönderir.
- **.gitignore:** Albüme girmeyecek dosyaların listesi. Büyük `.tif` görüntüleri GitHub'a göndermiyoruz, çünkü script tekrar çalıştırılınca yeniden üretilebiliyorlar.

### Klasör yapısı
```
RasterToVektor/
├── src/                 ← kodlar, sırayla: 01 → 06
├── data/raw/            ← indirilen ham görüntü (DEĞİŞTİRİLMEZ)
├── data/processed/      ← ara ürünler (sınıf rasterı, maskeler)
├── outputs/figures/     ← görseller (sunum için)
└── outputs/vectors/     ← nihai vektörler (binalar.gpkg, yollar.gpkg)
```
**Altın kural:** Her script bir klasörden okur, bir sonrakine yazar. Böylece 01'den 06'ya sırayla çalıştırınca bütün süreç baştan tekrarlanabilir. Bilimde buna **tekrarlanabilirlik** denir.

### İş akışı (bütün resim)

```
 01 İNDİR        02 TANI         03 SINIFLANDIR      04 TEMİZLE        05 / 06 VEKTÖRE ÇEVİR
 ─────────       ─────────       ──────────────      ──────────        ────────────────────
 İnternet   ──▶  naip_aoi.tif ─▶ siniflandirma_ ──▶  bina_etiket.tif ─▶ binalar.gpkg (poligon)
 (NAIP COG)      (4 bant)        kural.tif           yol_maske.tif  ─▶ yollar.gpkg  (çizgi)
                 + grafikler     (0-4 sınıf kodu)
```

---

## A1 — Veriyi indirmek (`01_naip_indir.py`)

### Ne yaptık?
ABD'nin ücretsiz hava fotoğrafı programı **NAIP**'ten, çalışma alanımızı kapsayan görüntünün **yalnızca bizim kutumuza denk gelen kısmını** indirdik.

### Neden bu yöntem?
EarthExplorer sitesinden indirmek tarayıcıyı çökertiyordu. Bir NAIP karosu yaklaşık 500 MB, oysa bize bunun yalnızca %5'i lazım. Microsoft Planetary Computer aynı veriyi **COG (Cloud-Optimized GeoTIFF)** formatında sunuyor. COG'da dosyanın istediğin parçasını, tamamını indirmeden okuyabilirsin. Bir kitabın sadece 47. sayfasını fotokopi çektirmek gibi.

### Adımlar
1. **Kutuyu tanımla:** Verilen 4 köşe koordinatından min/max enlem-boylam alındı.
2. **Katalogda ara:** **STAC**, uydu verileri için bir "arama motoru standardı". "Bu kutuyla kesişen NAIP görüntülerini ver" diye sorduk ve 2011–2025 arası 8 görüntü geldi.
3. **En yenisini seç:** 2025-06-01 tarihli görüntü, 30 cm çözünürlük.
4. **Kutuyu piksel penceresine çevir:** Kutumuz derece cinsindeydi, görüntü metre cinsinde. `transform_bounds` dereceyi metreye çevirdi, `from_bounds` ise metreyi piksel penceresine.
5. **Sadece o pencereyi oku ve kaydet.**

```python
search = catalog.search(collections=["naip"], bbox=BBOX)       # katalogda ara
left, bottom, right, top = transform_bounds("EPSG:4326", src.crs, *BBOX)  # derece → metre
window = from_bounds(left, bottom, right, top, src.transform)  # metre → piksel penceresi
data = src.read(window=window)                                  # yalnızca o pencereyi oku
```

### Çıktı
`data/raw/naip_aoi.tif`: 2891 × 2590 piksel, 4 bant, 26 MB, yaklaşık 870 × 780 m (67 hektar).

### Kullanılan kütüphaneler
`pystac_client` (katalog arama), `planetary_computer` (indirme izni), `rasterio` (görüntü okuma/yazma).

---

## A2 — Veriyi tanımak (`02_veri_tanima.py`)

### Ne yaptık?
Görüntünün "kimlik kartını" çıkardık, her bandın istatistiklerini hesapladık ve grafikler çizdik.

### Neden?
Bir sonraki adımda "şu değerin üstü bina, altı değil" gibi kurallar yazacağız. Bu değerleri **tahminle değil, veriye bakarak** seçmeliyiz. Doktorun tedaviden önce tahlil istemesi gibi.

### Önemli fikir: Görüntü = sayı matrisi
```python
data = src.read()          # şekli: (4, 2590, 2891) → (bant, satır, sütun)
data[0, 100, 200]          # 100. satır, 200. sütundaki pikselin KIRMIZI değeri
data[3]                    # NIR bandının tamamı (2590 × 2891'lik tablo)
```

### Bulgular
| Bulgu | Anlamı |
|---|---|
| R, G, B bantları arasındaki korelasyon 0,95'e kadar çıkıyor | Bu üç bant neredeyse aynı bilgiyi taşıyor |
| NIR'in diğerleriyle korelasyonu düşük (0,07–0,39) | NIR **yeni** bilgi getiriyor |
| Yalancı renkli görüntüde (NIR-R-G) ağaçlar kırmızı | NIR bitkiyi çok iyi ayırıyor |
| Haziranda çimler kuru | Kuru çim parlaklık olarak betona benziyor, bu bir zorluk |
| Bir ev yaklaşık 50 × 40 piksel, bir yol yaklaşık 25 piksel genişliğinde | İşlem parametrelerini bu ölçeğe göre seçeceğiz |

### Görseller
![Gerçek ve yalancı renk](figures/a2_1_rgb_ve_yalanci_renk.png)
![Histogramlar](figures/a2_3_histogramlar.png)

### Kullanılan kütüphaneler
`numpy` (istatistik), `matplotlib` (grafik), `rasterio` (okuma).

---

## A3 — Her pikseli sınıflandırmak (`03_kural_siniflandirma.py`)

### Ne yaptık?
9 milyon pikselin her birine bir **sınıf etiketi** verdik:

| Kod | Sınıf |
|---|---|
| 0 | Diğer (kuru çim, toprak) |
| 1 | Bitki (ağaç, yeşil çim) |
| 2 | Bina (çatı) |
| 3 | Gölge / su |
| 4 | Yol / beton |

### Nasıl? "Eğer… ise…" kurallarıyla
Önce görüntüde bildiğimiz yerlerden (bir çatı, bir yol, bir ağaç…) **örnek noktalar** seçip değerlerini ölçtük:

| Sınıf | NIR değeri | Parlaklık |
|---|---|---|
| Çatı | 47–94 (**düşük**) | 141–203 |
| Yol | 121–154 | 182–198 (**yüksek**) |
| Kuru çim | 119–160 | 174–194 |
| Ağaç | 120–171 | 127–204 |

**Kilit keşif:** Normal renkte (RGB) çatı, yol ve çim birbirine çok benziyor. **NIR'de çatılar keskin biçimde ayrışıyor.**

Bu tablodan kuralları yazdık:
```
1. NIR − Kırmızı > −25                     → BİTKİ
2. Değilse: NIR < 105 ise
     mavimsi veya çok karanlıksa           → GÖLGE / SU
     değilse                               → BİNA
3. Değilse: parlaklık > 180 VE pürüzsüzse  → YOL
4. Hiçbiri değilse                         → DİĞER
```

**"Pürüzsüz" ne demek?** Yol ile kuru çimin rengi neredeyse aynı. Ama yol **düz ve tekdüze**, çim ise **pürüzlü**. Her pikselin etrafındaki 9 × 9'luk alanda parlaklığın ne kadar değiştiğini (standart sapma) ölçtük. Buna **doku (texture)** denir.

```python
bitki = (NIR - R) > -25                     # her piksel için True/False
dusuk_nir = (NIR < 105) & ~bitki            # & = VE,  ~ = DEĞİL
sinif[bitki] = 1                            # koşulu sağlayan bütün piksellere 1 yaz
```
Bu satırlar 9 milyon pikselin hepsini **tek seferde** işler, döngü yok. numpy'ın gücü bu. SQL'deki `UPDATE tablo SET sinif = 1 WHERE ...` ifadesinin piksel versiyonu gibi.

### Çıktı
`data/processed/kural/siniflandirma.tif` (Bölüm B'den önce `data/processed/siniflandirma_kural.tif` idi): her pikselde 0–4 arası bir sınıf kodu.

![Sınıflandırma](figures/a3_1_siniflandirma.png)

### Ne öğrendik?
- Gölet de düşük NIR yüzünden önce "bina" çıktı. "Mavimsi" kuralını ekleyince düzeldi, ama bu kez gölgedeki çatı yamaçları "su" oldu. **Bir hatayı düzelten kural başka bir yerde yeni hata üretebiliyor.** Kural tabanlı yöntemin temel sınırı bu.
- Koyu asfalt ana yol da düşük NIR yüzünden "bina" çıktı. Bunu A4'te şekle bakarak düzelttik.

### Kullanılan kütüphaneler
`numpy` (kurallar), `scipy.ndimage` (doku hesabı), `rasterio` (yazma), `matplotlib` (harita).

---

## A4 — Maskeleri temizlemek (`04_maske_temizleme.py`)

### Ne yaptık?
A3'teki gürültülü sınıf haritasından iki temiz **maske** ürettik:
- **Bina maskesi:** Her binanın kendi numarası var (1, 2, 3, …, 730)
- **Yol maskesi:** Yol olan yerler 1, olmayan yerler 0

### Neden?
A3'ün çıktısını doğrudan vektöre çevirseydik binlerce minik, anlamsız poligon, delikli çatılar ve birbirine yapışmış evler elde ederdik.

### Araç 1: Matematiksel morfoloji
İkili (siyah/beyaz) bir görüntüde şekil işlemleri. Bir **fırça** düşün (`disk(3)` = 3 piksel yarıçaplı daire):

| İşlem | Ne yapar | Benzetme |
|---|---|---|
| **Genişletme** | Nesnenin kenarına fırça kadar ekler | Nesneyi şişirmek |
| **Aşındırma** | Nesnenin kenarından fırça kadar kemirir | Nesneyi zayıflatmak |
| **Kapama** = genişlet → aşındır | Küçük çatlak ve boşlukları **doldurur** | Duvardaki çatlağı macunlamak |
| **Açma** = aşındır → genişlet | İnce köprüleri ve kırıntıları **siler** | Zımparalamak |

```
Kapama:  ███·███  →  ███████   (çatlak kapandı)
Açma:    ████·····████          ████·····████
         █████████████    →     ·············   (ince köprü koptu)
         ████·····████          ████·····████
```

### Araç 2: Şekil filtresi
Her parçanın şeklini ölçtük:
- **Uzunluk:** Bir ev yaklaşık 15–20 m, ana yol parçası 200–300 m.
- **Solidity (doluluk):** Parçanın kendisini saran en sıkı çokgeni ne kadar doldurduğu. Dikdörtgen bir çatı yaklaşık 0,9, kıvrımlı bir yol yaklaşık 0,5.

"100 m'den uzun **ve** dağınık" parçalar bina olamaz. Bunlar asfalt yol olarak **yol maskesine taşındı.**

### Araç 3: Watershed (su havzası)
**Problem:** Birbirine çok yakın evler, aradaki dar gölge şeritleri yüzünden tek parça olmuştu.
**Çözüm:**
1. Her bina pikselinin kenara uzaklığını hesapla. Binanın ortası en yüksek değeri alır, bir "tepe" gibi.
2. Haritayı ters çevir, tepeler çukur olsun.
3. Her çukura farklı renkte su dök. İki renk buluştuğu yerde sınır çiz.

```
Mesafe haritası (iki bitişik ev):    Watershed sonucu:
1 1 1 1 1 1 1 1 1                    A A A A | B B B B
1 2 3 2 1 2 3 2 1     ── su ──▶      A A A A | B B B B
1 1 1 1 1 1 1 1 1                    A A A A | B B B B
    ↑tepe     ↑tepe                          ↑sınır, boyun noktasında
```

### Adım görseli
![Bina adımları](figures/a4_1_bina_adimlar.png)

### Çıktı
- `bina_etiket.tif`: 730 bina, medyan alan 152 m²
- `yol_maske.tif`: Birbirine bağlı yol ağı

### Kullanılan kütüphaneler
`scikit-image` (morfoloji, ölçüm, watershed), `scipy.ndimage` (mesafe dönüşümü).

---

## A5 — Binaları poligona çevirmek (`05_bina_vektor.py`)

### Ne yaptık?
Numaralı bina rasterını **gerçek koordinatlı poligonlara** çevirdik.

### Üç aşama
**1. Ham poligonlama:** `rasterio.features.shapes` aynı numaralı bitişik pikselleri bir poligonun içine alır. Poligon her pikselin kenarını takip ettiği için kenarlar merdiven gibi tırtıklı olur: ortalama **142 köşe**.

**2. Douglas–Peucker sadeleştirme:** Çizgide, düz bir hattan 0,75 m'den az sapan köşeleri siler. 142 köşe **13 köşeye** iner, ama şekil korunur.
```
Önce:  ┌┐┌┐┌┐┌┐┌┐          Sonra:  ┌────────┐
       │└┘└┘└┘└┘│     →            │        │
       └────────┘                  └────────┘
```

**3. Düzenleştirme:** Gerçek binaların köşeleri genellikle dik açılı. Her poligona oturan en küçük **döndürülmüş dikdörtgeni** bulduk. Dikdörtgen poligona yeterince benziyorsa onu kullandık, L şeklindeki binalarda sadeleştirilmiş poligonu koruduk.
- Benzerlik ölçüsü **IoU (Intersection over Union)** = kesişim alanı ÷ birleşim alanı. Değer 1 ise iki şekil birebir aynı.

### Öznitelikler
Her binaya şunları hesaplayıp yazdık: `alan_m2`, `cevre_m`, `kompaktlik` (dairesellik ölçüsü), `kose_sayisi`, `sekil` (dikdörtgen veya karmaşık).

### GeoPackage formatı
Tek dosyalık bir **SQLite veritabanı.** İçinde 3 katman (tablo) var: `binalar_ham`, `binalar_sade`, `binalar`. SQL ile sorgulanabilir:
```sql
SELECT sekil, COUNT(*), AVG(alan_m2) FROM binalar GROUP BY sekil;
```

![Vektörleştirme adımları](figures/a5_1_vektorlestirme_adimlari.png)

### Çıktı
`outputs/vectors/kural/binalar.gpkg`: **716 bina poligonu.**

### Kullanılan kütüphaneler
`rasterio.features` (raster → poligon), `shapely` (geometri işlemleri), `geopandas` (geometri tablosu, GPKG yazma), `sqlite3` (SQL sorgusu).

---

## A6 — Yolları çizgiye çevirmek (`06_yol_vektor.py`)

### Neden poligon değil çizgi?
Bina bir **alandır**. Yol ise bir **ağdır**. "Toplam kaç km yol var?", "Bu kavşaktan şuraya hangi yolla gidilir?" gibi soruların cevabı ancak **orta hat çizgisiyle** verilebilir.

### Dört aşama
**1. İskelet (skeletonize):** Yol maskesini, şekli koparmadan, kenarlarından 1 piksel kalınlığa kadar inceltir. Geriye orta hat kalır.
```
████████████████          ················
████████████████    →     ████████████████   ← orta hat
████████████████          ················
```

**2. Piksel → çizgi:** İskeletteki her komşu piksel çiftini küçük bir çizgi parçasına çevirdik: 27.527 minik parça. `line_merge` bu parçaları uç uca ekleyerek kavşaktan kavşağa uzanan **582 çizgiye** birleştirdi.

**3. Budama:** Ham çizgilerde, her evin garaj yolu ana yoldan çıkan bir "diş" olarak görünüyordu. Kural: **"Bir ucu boşta (hiçbir şeye bağlı değil) ve 30 m'den kısa olan çizgi garaj yoludur, sil."** Uç noktaların kaç çizgide geçtiğini saydık: 1 ise boşta, 3 ve üzeri ise kavşak. 3 turda 582 çizgi 55'e indi.

**4. Genişlik ölçümü:** İskelet yolun tam ortasından geçtiği için, iskelet üzerindeki "kenara uzaklık" değeri yolun **yarı genişliğidir.** Her 1 metrede ölçüp 2 ile çarptık.

![Yol adımları](figures/a6_1_iskelet_adimlari.png)

### Çıktı
`outputs/vectors/kural/yollar.gpkg`: **54 yol parçası, toplam 6,4 km.**

### Bölüm A'nın nihai haritası
![Harita](figures/a6_2_harita.png)

### Kullanılan kütüphaneler
`scikit-image` (iskelet), `shapely` (çizgi birleştirme, sadeleştirme), `geopandas`, `collections.Counter` (uç noktası sayma).

---

## 8. Kütüphane rehberi

| Kütüphane | Tek cümleyle | Hangi adımlarda | CBS'deki karşılığı |
|---|---|---|---|
| **numpy** | Sayı matrisleriyle hızlı hesap | Hepsi | Raster hesap makinesi |
| **rasterio** | Coğrafi raster okuma/yazma | A1–A6 | GDAL (aslında GDAL'ın Python yüzü) |
| **pystac-client** | Uydu verisi kataloğunda arama | A1 | EarthExplorer'ın arama kutusu |
| **matplotlib** | Grafik ve harita çizimi | Hepsi | Harita düzeni (layout) |
| **scipy.ndimage** | Görüntü filtreleri, mesafe dönüşümü | A3, A4, A6 | Odaksal istatistik, Öklid mesafesi |
| **scikit-image** | Görüntü işleme: morfoloji, iskelet, watershed | A4, A6 | — |
| **shapely** | Tek tek geometriler ve işlemleri | A5, A6 | PostGIS `ST_*` fonksiyonları |
| **geopandas** | Geometri sütunlu tablolar | A5, A6 | PostGIS tablosu, shapefile |
| **sqlite3** | Python'un yerleşik SQL veritabanı bağlantısı | A5, A6 | — |

### PostGIS bilenler için karşılıklar
| Python (shapely/geopandas) | PostGIS |
|---|---|
| `gdf.geometry.area` | `ST_Area(geom)` |
| `gdf.geometry.length` | `ST_Length(geom)` / `ST_Perimeter` |
| `gdf.dissolve(by="id")` | `ST_Union(geom) ... GROUP BY id` |
| `geom.simplify(0.75)` | `ST_SimplifyPreserveTopology(geom, 0.75)` |
| `geom.minimum_rotated_rectangle` | `ST_OrientedEnvelope(geom)` |
| `geom.buffer(0)` | `ST_MakeValid(geom)` |
| `shapely.line_merge(...)` | `ST_LineMerge(...)` |
| `line.interpolate(d)` | `ST_LineInterpolatePoint(...)` |
| `gdf[gdf.alan_m2 >= 30]` | `WHERE alan_m2 >= 30` |

---

## 9. Sonuçlar ve sınırlar

### Sonuçlar
| Ürün | Miktar |
|---|---|
| Bina poligonu | 716 adet, medyan 157 m² |
| Yol orta hattı | 54 parça, 6,4 km |

### Bilinen hatalar ve kaynakları
| Hata | Kaynağı |
|---|---|
| Gölgedeki çatı yamaçları binaya dahil olmadı | A3: gölge/su kuralı |
| Koyu asfaltlı yolların bir kısmı eksik | A3: parlaklık eşiği (> 180) |
| Bazı evler iki poligona bölündü | A4: watershed tepe mesafesi |
| Yol genişlikleri gerçekten dar ölçüldü (4,7 m ↔ gerçekte ~7 m) | A3: kenar pikselleri yol sayılmadı |
| Kısa çıkmaz sokaklar budandı | A6: budama eşiği yalnızca uzunluğa bakıyor |

**Ortak tema:** Hataların çoğu, **A3'teki elle yazılmış kurallardan** geliyor. İnsan, 9 milyon pikseli doğru ayıracak kuralları elle yazmakta zorlanıyor. Makine öğrenmesinin cevap aradığı soru tam olarak bu: **kuralları veriden öğrenmek mümkün mü?**

---

## 10. Kendini sına

Cevaplarını bu dokümanda ya da kodda bulabilirsin.

1. Görüntümüzde bir piksel yerde kaç m² alanı temsil ediyor?
2. Neden EPSG:4326 yerine EPSG:26917 kullandık?
3. `transform` olmasaydı A5'te ne olurdu?
4. COG formatının bize sağladığı avantaj neydi?
5. `data[3, 500, 700]` ifadesi neyi verir?
6. Çatıları diğer yüzeylerden ayıran en güçlü bant hangisi, ve neden?
7. Yol ile kuru çim neredeyse aynı renkte. Onları hangi özellikle ayırdık?
8. Açma ile kapama arasındaki fark nedir? Hangisi deliği doldurur?
9. Ana asfalt yol neden bina maskesinden çıkarıldı? Hangi iki ölçüye bakıldı?
10. Watershed'de `min_distance` küçülürse ne olur?
11. Douglas–Peucker'da tolerans büyütülürse binalar nasıl görünür?
12. IoU değeri 1 olan iki şekil hakkında ne söylenebilir?
13. Yolları neden poligon değil çizgi olarak çıkardık?
14. Budamada "ucu boşta" olduğunu nasıl anladık?
15. Bölüm A'daki hataların çoğunun ortak kaynağı ne?

---
*Bu anlatım, projenin `src/` klasöründeki 01–06 numaralı scriptleri anlatır. Her scriptin başında ve içinde ayrıntılı açıklamalar bulunur.*
