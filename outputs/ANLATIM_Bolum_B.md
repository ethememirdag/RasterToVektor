# Bölüm B ve C — Makine Öğrenmesi ve Derin Öğrenme ile Bina ve Yol Çıkarımı: Detaylı Anlatım

> Bu doküman Bölüm A'nın devamı. Bölüm A'yı (kural tabanlı yöntem) okuduğunu varsayar.
> Her adımda şu soruları cevaplar: **Ne yaptık? Neden? Nasıl (hangi araçla)? Ne çıktı? Ne öğrendik?**
> Bölüm A'dan farklı olarak burada **kavramlar** daha derin anlatılıyor, **yaşanan hatalar ve
> kararlar** da yazılı. Çünkü asıl öğrenme oralarda oldu.
> Kod parçaları kısaltılmıştır. Tam ve satır satır açıklamalı kodlar `src/07` – `src/10` dosyalarında.
> Her script, en başta **KAVRAMLAR** ve **ARAÇ REHBERİ** bölümleriyle başlar.

---

## İçindekiler
0. [Neden makine öğrenmesine geçtik?](#0-neden-makine-öğrenmesine-geçtik)
1. [Temel kavramlar — Makine öğrenmesi](#1-temel-kavramlar--makine-öğrenmesi)
2. [Temel kavramlar — Derin öğrenme](#2-temel-kavramlar--derin-öğrenme)
3. [Proje yapısındaki değişiklikler (refactoring)](#3-proje-yapısındaki-değişiklikler-refactoring)
4. [B1 — Eğitim verisinin kontrolü](#b1--eğitim-verisinin-kontrolü-07_egitim_kontrolpy)
5. [B2 — Random Forest ile sınıflandırma](#b2--random-forest-ile-sınıflandırma-08_rf_siniflandirmapy)
6. [B3 — RF sonucunu vektöre çevirmek ve karşılaştırmak](#b3--rf-sonucunu-vektöre-çevirmek-ve-karşılaştırmak)
7. [C1 — SAM ile bina sınırları](#c1--sam-ile-bina-sınırları-10_sam_binapy)
8. [Üç yöntemin karşılaştırması](#8-üç-yöntemin-karşılaştırması)
9. [Kütüphane rehberi ve PostGIS karşılıkları](#9-kütüphane-rehberi-ve-postgis-karşılıkları)
10. [Bu bölümde öğrenilen Python kalıpları](#10-bu-bölümde-öğrenilen-python-kalıpları)
11. [Karşılaşılan hatalar ve uyarılar](#11-karşılaşılan-hatalar-ve-uyarılar)
12. [Sonuçlar, sınırlar ve gelecek çalışma](#12-sonuçlar-sınırlar-ve-gelecek-çalışma)
13. [Sunum için önerilen akış](#13-sunum-için-önerilen-akış)
14. [Kendini sına: 30 soru](#14-kendini-sına-30-soru)

---

## 0. Neden makine öğrenmesine geçtik?

Bölüm A'nın sonunda çalışan bir sonuç vardı: **716 bina, 6,4 km yol.** Ama bilinen hataları da vardı:

| Hata | Kaynağı |
|---|---|
| Gölgede kalan çatı yarıları "gölge/su" oldu | Kural: "düşük NIR + karanlık → gölge" |
| Koyu asfalt yollar bulunamadı | Kural: "parlaklık > 180 → yol" |
| Yol genişlikleri olduğundan dar çıktı (4,7 m; gerçekte ~7 m) | Aynı parlaklık kuralı yol kenarlarını kesti |
| Bir hatayı düzelten kural başka yerde yeni hata üretti | Gölet için eklenen "mavilik" kuralı, gölgedeki çatıları da su yaptı |

Ortak nokta şu: **Eşikleri biz seçtik.** 5 sınıf ve 5 öznitelik için bile doğru eşik kombinasyonunu elle bulmak çok zor. Öznitelik sayısı 11'e çıkınca bu iş imkânsız hale gelir.

**Makine öğrenmesinin vaadi:** Bilgisayara örnekler gösterirsin, eşikleri o bulur.

---

## 1. Temel kavramlar — Makine öğrenmesi

### 1.1 Denetimli öğrenme = bir tablodan öğrenmek
Makine öğrenmesini SQL bilen biri için en iyi anlatan şey bir **tablo**:

| R | G | B | NIR | NDVI | doku | … | **sınıf** |
|---|---|---|---|---|---|---|---|
| 173 | 171 | 166 | 78 | −0,38 | 4,1 | … | **2 (bina)** |
| 111 | 140 | 126 | 152 | 0,16 | 9,8 | … | **1 (bitki)** |
| 197 | 192 | 185 | 117 | −0,25 | 2,3 | … | **4 (yol)** |

- **Her satır bir piksel**, yani bir **örnek** (sample).
- Soldaki sütunlar **öznitelikler** (features). Matematikte **X** diye yazılır.
- Sağdaki sütun **etiket** (label). Matematikte **y** diye yazılır. Bunu QGIS'te çizdiğin poligonlarla **sen** verdin.
- **Öğrenmek**, X'ten y'yi tahmin eden bir fonksiyon bulmak demek.
- Sonra bu fonksiyonu, etiketi olmayan **7,5 milyon piksele** uygularız.

"Denetimli" (supervised) denmesinin sebebi, doğru cevapları (y) bizim vermemiz. Bir öğretmen öğrenciyi denetler gibi.

### 1.2 Karar ağacı = iç içe `CASE WHEN`
Karar ağacı "20 soru" oyunu gibi çalışır. Her adımda veriyi **en iyi ayıran** soruyu kendisi seçer:

```
NIR < 104 ?
 ├─ evet: NDVI > 0.05 ?
 │         ├─ evet  → Bitki
 │         └─ hayır: parlaklık < 115 ? → Gölge,  değilse → Bina
 └─ hayır: doku < 5 ? → Yol,  değilse → ...
```

SQL karşılığı:
```sql
CASE WHEN nir < 104 THEN
          CASE WHEN ndvi > 0.05 THEN 'bitki'
               WHEN parlaklik < 115 THEN 'golge'
               ELSE 'bina' END
     WHEN doku < 5 THEN 'yol' ...
END
```
**Bölüm A'daki A3 aslında elle yazılmış bir karar ağacıydı.** Fark şu: Burada eşikleri (104, 0.05, 115…) algoritma veriden kendisi seçiyor.

**Tek ağacın sorunu: ezberlemek (overfitting).** Ağaç yeterince derinleşirse eğitim verisindeki her pikseli doğru bilir. Ama bu, öğrendiği anlamına gelmez, sadece ezberlemiştir. Yeni bir çatıda başarısız olur. Sınava soruları ezberleyerek girip, farklı bir soru gelince takılan öğrenci gibi.

### 1.3 Random Forest = oylayan ağaçlar ormanı
Çözüm: **150 tane ağaç** eğit, her birini **biraz farklı** yap, sonra **oylama** yap.
1. **Bootstrap:** Her ağaç, eğitim verisinden **rastgele çekilmiş** (geri koyarak) bir alt kümeyle eğitilir. Her ağaç verinin farklı bir "versiyonunu" görür.
2. **Rastgele öznitelik:** Her soruda ağaç, 11 özniteliğin hepsine değil, rastgele seçilen birkaçına bakar. Böylece bütün ağaçlar aynı soruyu sormaz.
3. **Oylama:** Bir piksel için 150 ağaç oy verir. Çoğunluk kazanır.

Her ağaç farklı hatalar yapar. Çoğunluk oyu bu hataları birbirine söndürür. Buna "kalabalığın bilgeliği" denir.

**Neden Random Forest seçtik?**
- Az veriyle iyi çalışır (bizde ~145 bin piksel var; derin öğrenme milyonlar ister)
- Hızlı: eğitim 3 saniye, tüm görüntü 26 saniye
- Hangi özniteliğin işe yaradığını söyler (öznitelik önemi)
- Uzaktan algılamada yıllardır standart bir yöntem; literatürde karşılaştırma yapmak kolay

### 1.4 Eğitim/test ayrımı ve uzamsal sızıntı ⭐ (tez için kritik)
Bir modelin ne kadar iyi olduğunu, eğitirken **hiç görmediği** veride ölçmeliyiz. Buna **test verisi** denir.

**Yanlış yol:** Bütün pikselleri karıştırıp rastgele %30'unu teste ayırmak.

Neden yanlış? Aynı çatının **yan yana iki pikseli** biri eğitimde, biri testte olur. Bu iki piksel neredeyse aynıdır. Model testi "kopya çekerek" geçer. Buna **uzamsal otokorelasyon** denir. Tobler'in coğrafyanın birinci yasası da bunu söyler: *yakın şeyler birbirine daha çok benzer.* Sonuç olarak test skoru **olduğundan iyi** görünür.

**Doğru yol:** **Poligon bazlı** ayırmak. Bir poligonun **tüm pikselleri** ya eğitimde ya testte olur. Böylece test, modelin hiç görmediği çatılarda yapılır.

Bunu sadece söylemedik, **ölçtük** (aynı model, aynı veri, sadece bölme yöntemi farklı):

| Bölme yöntemi | Doğruluk | Makro F1 |
|---|---|---|
| Piksel bazlı (yanlış) | %95,1 | 0,957 |
| **Poligon bazlı (doğru)** | **%91,4** | **0,920** |

Fark yaklaşık 4 puan. Literatürde piksel bazlı bölme kullanan çalışmaların sonuçları bu yüzden **iyimser** kabul edilir.

### 1.5 Başarı ölçütleri
**Doğruluk (accuracy)** = doğru tahmin / toplam. Tek başına yanıltıcı olabilir: Test piksellerinin %40'ı bina ise, her şeye "bina" diyen aptal bir model bile %40 alır.

**Karışıklık matrisi (confusion matrix):** Satırlar **gerçek** sınıf, sütunlar **tahmin**. Köşegen doğru tahminleri, köşegen dışı ise **hangi sınıfın hangisiyle karıştığını** gösterir.

Bir "bina" sınıfı için:

| Ölçüt | Soru | Formül |
|---|---|---|
| **Kesinlik (precision)** | "Bina" dediklerimin yüzde kaçı gerçekten bina? | doğru bina / bina dediklerim |
| **Duyarlılık (recall)** | Gerçek binaların yüzde kaçını bulabildim? | doğru bina / gerçek binalar |
| **F1** | İkisinin dengeli ortalaması | 2·P·R / (P + R) |
| **Makro F1** | Sınıfların F1 değerlerinin basit ortalaması | Her sınıf eşit ağırlıkta, küçük sınıflar da hesaba girer |

Akılda kalması için: **Precision = yanlış alarm vermemek. Recall = hiçbirini kaçırmamak.** İkisi genelde birbirine ters gider. Her şeye "bina" dersen recall %100 olur, precision düşer.

### 1.6 Sınıf dengesizliği
İlk veride bina pikselleri "Diğer" sınıfından **53 kat** fazlaydı. Model, doğruluğunu en kolay yoldan, yani kalabalık sınıfı tahmin ederek artırır. İki önlem aldık:
1. **Kırpma:** Her sınıftan en fazla 10.000 piksel kullanıldı.
2. **`class_weight="balanced"`:** Az örneği olan sınıfta yapılan her hata modele daha "pahalı" sayıldı.

### 1.7 Öznitelik mühendisliği (feature engineering)
Model ancak ona verdiğin bilgi kadar akıllı olabilir. B1'de gördük: R ve NIR tek başına **çatıyı asfalttan ayıramıyor** (grafikte iki sınıf iç içe). Çözüm olarak ham bantlara ek olarak **türetilmiş** bilgiler verdik. En önemlileri, pikselin **çevresine** bakan öznitelikler:

> Bir pikselin ne olduğu sadece rengine değil, **komşularına** da bağlıdır.

---

## 2. Temel kavramlar — Derin öğrenme

### 2.1 Yapay nöron = ağırlıklı toplam
```
çıktı = aktivasyon( w1·x1 + w2·x2 + … + b )
```
SQL karşılığı `SUM(deger * agirlik)` ve ardından basit bir "eğme" (ör. negatifse 0 yap). Binlerce nöron **katman katman** dizilir; bir katmanın çıktısı bir sonrakinin girdisidir. **"Derin" = çok katmanlı** demek.

**Eğitim**, milyonlarca w değerini tahmin hatası azalacak şekilde adım adım ayarlamaktır. Ayarlanmış bu sayılar bir **dosyada** saklanır. Bizim indirdiğimiz `sam_vit_b_01ec64.pth` dosyası 94 milyon sayı içeriyor.

### 2.2 RF'den temel farkı: öznitelikleri kim tasarlıyor?
| | Random Forest (B) | Derin öğrenme (C) |
|---|---|---|
| Öznitelikler | **Biz tasarladık:** NDVI, doku_9, NDVI_ort_25… | **Model kendisi öğrenir** |
| Örnek | "9×9 pencerede std" filtresini biz yazdık | Binlerce filtreyi veriden öğrenir |
| Veri ihtiyacı | Binler | Milyonlar |
| Donanım | Laptop CPU, saniyeler | Eğitim için güçlü GPU, günler |

**Evrişimli ağ (CNN)** da `uniform_filter` gibi pencere filtreleri kullanır, ama filtre değerlerini veriden öğrenir. İlk katmanlar kenar ve köşeleri, orta katmanlar doku ve desenleri, son katmanlar "çatı", "araba" gibi kavramları yakalar.

### 2.3 Temel model (foundation model) ve sıfır örnekle öğrenme (zero-shot) ⭐
Biz model **eğitmedik**. Meta, SAM'i **11 milyon görüntü ve 1,1 milyar maske** ile aylarca GPU kümelerinde eğitti. Biz o eğitimin sonucunu (ağırlıkları) indirip **sadece kullandık**. Buna **çıkarım (inference)** denir.

| İş | Senin bilgisayarında |
|---|---|
| SAM'i sıfırdan eğitmek | İmkânsız (aylar, GPU kümesi) |
| SAM'i kullanmak (çıkarım) | **~5 dakika, sadece CPU** |

CBS benzetmesi: CBS yazılımı yazmak yerine QGIS'i indirip kullanmak. SAM bizim bölgemizi hiç görmedi ama "nesne sınırı" kavramını o kadar genel öğrendi ki burada da çalışıyor. Bu yüzden ona **sıfır örnekle (zero-shot)** çalışan model denir.

### 2.4 SAM nasıl çalışır? Üç parça
```
                ┌─────────────────────┐
 Görüntü ─────▶ │ 1. GÖRÜNTÜ KODLAYICI │ ──▶ görüntü özeti (embedding)
 (1024×1024)    │   ViT-B, AĞIR       │          │
                │   ~12 sn / parça     │          ▼
                └─────────────────────┘   ┌──────────────────┐
                                          │ 3. MASKE ÇÖZÜCÜ   │ ──▶ maske + skor
 İstem ───────▶ ┌─────────────────────┐   │   HAFİF, ~0,1 sn │
 (nokta, kutu)  │ 2. İSTEM KODLAYICI  │ ─▶│                  │
                └─────────────────────┘   └──────────────────┘
```
- **ViT (Vision Transformer):** Görüntüyü 16×16 piksellik karelere böler. Her karenin diğer tüm karelerle ilişkisine bakar. Buna **dikkat (attention)** mekanizması denir; ChatGPT gibi dil modellerinin de temelinde aynı fikir var.
- **Hızın sırrı:** Ağır kodlama işi görüntü **başına bir kez** yapılır, sonra yüzlerce bina için hafif çözücü çalışır.

### 2.5 SAM sınıf bilmez → hibrit yöntem
SAM "bu bir bina" demez, sadece "bu bir nesne ve sınırı burası" der. Kendi başına çalıştırılırsa çatıları da, arabaları da, ağaçları da, havuzları da keser. Bu yüzden **hibrit** bir yöntem kurduk:

```
Random Forest  →  "Burada bir bina var"      (konum + kaba kutu)
SAM            →  "Sınırı tam olarak bu"      (keskin maske)
```

---

## 3. Proje yapısındaki değişiklikler (refactoring)

### Sorun
A4–A6 scriptleri sabit dosya yolları kullanıyordu (`data/processed/siniflandirma_kural.tif`). RF sonucunu da aynı adımlardan geçirmek gerekiyordu. Ama **scriptleri kopyalamak istemedik**, çünkü kopyalanan kod zamanla iki farklı versiyona ayrılır.

### Çözüm: Yöntem parametresi
```python
import sys
YONTEM = sys.argv[1] if len(sys.argv) > 1 else "rf"     # "kural", "rf" veya "sam"
GIRDI = ROOT / "data" / "processed" / YONTEM / "siniflandirma.tif"
CIKTI = ROOT / "outputs" / "vectors" / YONTEM / "binalar.gpkg"
```
- `sys.argv`, script çalıştırılırken yazılan kelimelerin listesi. `python 05_bina_vektor.py kural` → `sys.argv = ["05_bina_vektor.py", "kural"]`.
- PyCharm'da parametre vermek için: **Run → Edit Configurations → Script parameters**.

### Yeni klasör yapısı
```
data/processed/  kural/  rf/  sam/          ← her yöntemin ara ürünleri
outputs/vectors/ kural/  rf/  sam/          ← her yöntemin nihai vektörleri
models/                                      ← rf_model.joblib, sam_vit_b_01ec64.pth (GitHub'a gitmez)
data/egitim/egitim.gpkg                      ← elle çizilen etiketler (GitHub'a gider)
```

### Refactoring'in testi
Kural yöntemini yeni yapıyla yeniden çalıştırdık: **716 bina, 54 yol, 6,43 km.** Bölüm A ile birebir aynı. Refactoring'in tanımı da bu: **davranış değişmeden yapı değişir.**

---

## B1 — Eğitim verisinin kontrolü (`07_egitim_kontrol.py`)

### Ne yaptık?
QGIS'te çizdiğin eğitim poligonlarını modele vermeden önce **muayene ettik.**

### Neden?
Makine öğrenmesinin altın kuralı: **Garbage in, garbage out** (çöp girerse çöp çıkar). Yanlış etiketli bir poligon, eksik bir sınıf ya da 50 kat dengesiz bir veri modeli **sessizce** bozar. Hata mesajı almazsın, sadece kötü sonuç alırsın.

### Nasıl? Beş soru
| # | Soru | Araç |
|---|---|---|
| 1 | Dosya okunuyor mu, CRS görüntüyle aynı mı? | `gpd.read_file`, `.crs` |
| 2 | Boş, geçersiz ya da alan dışı kayıt var mı? | `.isna()`, `.isin()`, `.is_valid`, `.within()` |
| 3 | Her sınıfta kaç poligon/piksel var, dengeli mi? | `.groupby().agg()` = SQL `GROUP BY` |
| 4 | Kenardaki karışık pikseller ne kadar veri kaybettirir? | `.buffer(-0.3)` (negatif tampon) |
| 5 | Sınıflar spektral olarak ayrışıyor mu? | `rasterio.mask.mask` |

```python
ozet = egitim.groupby("sinif").agg(
    poligon=("alan_m2", "count"),      # COUNT(alan_m2) AS poligon
    toplam_m2=("alan_m2", "sum"),      # SUM(alan_m2)   AS toplam_m2
    piksel=("piksel", "sum"),
)
```

### Bulgular (ilk versiyon, 73 poligon)
| Sınıf | Poligon | Piksel | Durum |
|---|---|---|---|
| 0 Diğer | 9 | 1.059 | ⚠️ Çok az; kenar tamponu verinin %39'unu siliyor |
| 1 Bitki | 17 | 21.213 | İyi |
| 2 Bina | 25 | 56.186 | İyi |
| 3 Gölge/su | 4 | 5.156 | ⚠️ Hepsi gölette, **hiç gölge örneği yok** |
| 4 Yol | 18 | 48.215 | İyi |

**Kenar etkisi, geometriyle:** Bir piksellik kenar şeridinin alanı yaklaşık **çevre × 0,3 m** kadardır. Küçük poligonlarda çevrenin alana oranı büyüktür:
```
3×3 m kare   = 9 m²   →  1 piksel küçültünce 2,4×2,4 = 5,8 m²   →  %36 kayıp
14×14 m kare = 196 m² →  1 piksel küçültünce 13,4×13,4 = 180 m² →  %8 kayıp
```

**En önemli grafik: öznitelik uzayı.** Sağ paneldeki R–NIR grafiğinde bina (kırmızı) ve yol (gri) noktaları **aynı çapraz bant üzerinde iç içe** duruyor. Yani sadece R ve NIR'e bakarak çatıyı asfalttan ayıramazsın. Bölüm A'daki sorunun kök nedeni de buydu.

*İlk versiyon (73 poligon): R–NIR grafiğinde bina ile yol iç içe:*
![Sınıf istatistikleri v1](figures/b1_2_sinif_istatistik_v1.png)

*Son versiyon (91 poligon, gölge ve çim örnekleri eklendi):*
![Eğitim verisi](figures/b1_1_egitim_haritasi.png)
![Sınıf istatistikleri](figures/b1_2_sinif_istatistik.png)

### Kullanılan kütüphaneler
`geopandas` (okuma, filtre, groupby, buffer), `rasterio.mask` (poligonla piksel kesme), `shapely.box`, `numpy`, `matplotlib`.

---

## B2 — Random Forest ile sınıflandırma (`08_rf_siniflandirma.py`)

### Adım 1 — 11 öznitelik ("öznitelik küpü")
| Öznitelik | Ne ölçüyor | Neden? |
|---|---|---|
| R, G, B, NIR | Ham bantlar | Temel renk bilgisi |
| NDVI = (NIR−R)/(NIR+R) | Bitki canlılığı | Bitki yaprağı NIR'i çok yansıtır |
| parlaklık = (R+G+B)/3 | Genel aydınlık | Gölge / beton ayrımı |
| mavilik = B − R | Mavimsi ton | Gölet ve gölge |
| doku_9 | 9×9 pencerede parlaklık std | Pürüzsüz asfalt / pürüzlü çatı |
| doku_25 | 25×25 pencerede std | Çevrenin çeşitliliği |
| NDVI_ort_25 | 25×25 pencerede ortalama NDVI | "Bu piksel yeşil bir alanın içinde mi?" |
| NIR_ort_25 | 25×25 pencerede ortalama NIR | Çevrenin genel NIR seviyesi |

```python
kup = np.stack(list(oznitelikler.values()))     # (11, 2590, 2891) → 329 MB
```
Her piksel için 11 sayı. Bu yapı, 11 bantlı bir raster gibi düşünülebilir.

### Adım 2 — Poligonları rastere çevirmek
```python
id_raster = rasterize(zip(egitim.geometry, egitim.poligon_id),
                      out_shape=(H, W), transform=transform, fill=0)
```
`rasterize`, A5'teki `shapes()` fonksiyonunun **tersi**: vektör → raster. Her piksel, içine düştüğü poligonun ID'sini alır. Böylece her pikselin **hangi poligondan** geldiğini biliriz. Poligon bazlı bölme için bu bilgi şart.

### Adım 3 — Tabloya çevirmek
```python
X_tum = kup[:, etiketli].T      # (11, n) → .T → (n, 11)
```
scikit-learn'ün kuralı: **her satır bir örnek, her sütun bir öznitelik.** `.T` (transpose), satırlarla sütunları yer değiştirir.

### Adım 4 — Poligon bazlı ayrım (her sınıftan ~%30 poligon teste)
Bölme **sınıf sınıf** yapıldı ("katmanlı" ayrım). Neden? Bütün poligonlardan rastgele seçseydik, 4 poligonu olan bir sınıftan teste hiç poligon düşmeyebilirdi.

### Adım 5 — Eğit: scikit-learn'ün 3 kelimesi
```python
model = RandomForestClassifier(n_estimators=150, min_samples_leaf=3,
                               class_weight="balanced", n_jobs=-1, random_state=42)
model.fit(X_egitim, y_egitim)        # eğit
tahmin = model.predict(X_test)       # tahmin et
```
**scikit-learn'deki bütün modeller bu üç adımla kullanılır** (oluştur, `fit`, `predict`). Bunu öğrenmek kütüphanenin tamamını öğrenmek demek; SVM veya Gradient Boosting'e geçmek için sadece ilk satır değişir.

`random_state=42` rastgeleliği sabitler. Her çalıştırmada aynı sonuç çıkar, yani sonuç **tekrarlanabilir** olur. Tez için bu önemli.

### Adım 6 — İlk sonuç (v1): "Yüksek skor, kötü harita" ⭐
| | v1 |
|---|---|
| Doğruluk | %92,7 |
| Makro F1 | 0,894 |

Skorlar iyi görünüyordu. **Ama haritada evlerin arasındaki kuru çimler "bina" olmuştu, gölgeler de "bina"ydı.**

![v1: kural vs RF](figures/b2_4_kural_vs_rf_v1.png)

**Neden test bunu yakalamadı?** Çünkü test seti, sadece senin çizdiğin poligon türleri kadar kapsamlıydı. Diğer sınıfında 9 küçük poligon vardı, gölge örneği hiç yoktu. Model gölgeyi hiç görmediği için onu en yakın bildiği sınıfa (bina) atadı. Test setinde de gölge olmadığı için bu hata skora yansımadı.

> **Makine öğrenmesinin belki de en önemli dersi:** Model, ona gösterdiğin dünyayı öğrenir.
> Göstermediğin şeyi bilmez, üstelik **bilmediğini de söylemez.**
> Skor tek başına yetmez; **haritaya mutlaka gözle bakmak** gerekir.

### Adım 7 — Veri iyileştirme (v2): 15 gölge + 3 büyük çim poligonu eklendi
| Sınıf | v1 poligon | v2 poligon |
|---|---|---|
| 0 Diğer | 9 | 12 |
| 3 Gölge/su | 4 | 19 |
| **Toplam** | **73** | **91** |

| | v1 | v2 |
|---|---|---|
| Doğruluk | %92,7 | %91,4 |
| Makro F1 | 0,894 | **0,920** |
| Diğer sınıfı F1 | 0,695 | **0,987** |
| Dengesizlik oranı | 53× | 6× |

**Doğruluk biraz düştü, ama bu iyi bir haber.** Test seti artık gölgeleri de içeriyor, yani daha zor ve daha gerçekçi. Asıl önemli olan makro F1 (bütün sınıfların ortalaması) yükseldi ve **harita belirgin şekilde düzeldi**: çimler "Diğer", gölgeler "Gölge" oldu.

![v2: kural vs RF](figures/b2_4_kural_vs_rf.png)

### Adım 8 — Karışıklık matrisini okumak (v2)
![Karışıklık matrisi](figures/b2_2_karisiklik_matrisi.png)

- **Yol → Bina %15:** En büyük karışıklık bu. Gerçek yol piksellerinin %15'i "bina" olarak tahmin edilmiş. Beton araba yolları ve kaldırımlar çatıya benziyor.
- **Bina → Gölge %5:** Gölgedeki çatı yarıları. Bölüm A'nın sorunu küçülmüş ama tamamen geçmemiş.
- **Diğer %98, Bitki %99:** Bu sınıflar neredeyse kusursuz.

### Adım 9 — Öznitelik önemi
![Öznitelik önemi](figures/b2_3_oznitelik_onemi.png)

v2'de ilk sıralarda parlaklık, NDVI_ort_25, NDVI, R ve NIR var. **Çevreye bakan bir öznitelik (NDVI_ort_25) en üstlerde.** Bu, öznitelik mühendisliğinin işe yaradığını gösteriyor.

**Dikkat, ince bir nokta:** v1'de sıralama farklıydı (NIR ve doku_9 en üstteydi). Neden? Öznitelikler birbiriyle **ilişkili** (parlaklık zaten R+G+B'den hesaplanıyor, NDVI de NIR ve R'den). İlişkili özniteliklerde Random Forest önemi aralarında "paylaştırır" ve bu paylaşım veriye göre değişebilir. **Sonuç:** Öznitelik önemi "hangi öznitelik grubu işe yarıyor" sorusuna iyi bir ipucudur, ama tek tek sıralamayı kesin bir gerçek gibi yorumlamamak gerekir.

### Adım 10 — Bütün görüntüyü sınıflandırmak
- Test bittikten sonra model, **bütün etiketli veriyle** yeniden eğitildi. Ölçüm tamamlandı; haritayı üretirken elimizdeki her örneği kullanmak isteriz.
- 7,5 milyon piksel **256 satırlık şeritler** halinde tahmin edildi (26 saniye). Tek seferde vermek ~600 MB ek bellek isterdi.
- Çıktı A3 ile **aynı biçimde** (uint8, 0–4 kodlu, renk tablolu). Böylece A4–A6 hiç değişmeden kullanılabildi.
- Model `joblib` ile `models/rf_model.joblib` dosyasına kaydedildi.

### Kullanılan kütüphaneler
`scikit-learn` (model, ölçütler, ayrım), `rasterio.features.rasterize`, `scipy.ndimage` (odak filtreleri), `joblib`, `numpy`, `geopandas`, `matplotlib`.

---

## B3 — RF sonucunu vektöre çevirmek ve karşılaştırmak

### Beklenmedik bir sorun: Bir yöntemin düzeltmesi, öbüründe hata üretti ⭐
RF çıktısını A4–A6'dan ilk geçirdiğimizde **ev sıraları yola dönüştü** (yol maskesinde kırmızı bloklar, haritada evlerin etrafında yanlış yol halkaları).

**Sebep:** A4'teki **şekil filtresi** ("uzun ve dağınık bina parçası = asfalt yoldur") kural yöntemindeki özel bir hatayı düzeltmek için yazılmıştı. RF asfaltı zaten "yol" olarak buluyordu. Ama RF'nin **bitişik ev sıraları** da "uzun ve dağınık" göründüğü için filtre onları yola aktardı.

| | Filtre açık (yanlış) | Filtre kapalı (doğru) |
|---|---|---|
| Bina | 731 | **894** |
| Yol | 10,9 km, 223 parça | **7,5 km, 72 parça** |

**Çözüm:** `SEKIL_FILTRESI_ACIK = YONTEM == "kural"`. Filtre artık sadece kural yönteminde çalışıyor.
> **Ders:** Bir yönteme göre ayarlanmış bir düzeltme, başka bir yöntemde zarar verebilir.
> Her yeni girdide ara ürünlere (maskelere) gözle bakmak bu yüzden şart.

![RF yol ve bina maskeleri](figures/a4_2_sonuc_rf.png)
![RF vektör harita](figures/a6_2_harita_rf.png)

### Karşılaştırma (`09_yontem_karsilastirma.py`)
İki ölçek kullandık:
- **Alan bazlı IoU:** İki haritanın bina alanlarının kesişimi / birleşimi (`gpd.overlay`)
- **Nesne bazlı eşleşme:** Bir binanın diğer yöntemde kesiştiği bir bina var mı? (`gpd.sjoin`, SQL'deki `JOIN ... ON ST_Intersects`)

Sonuç: Kural binalarının **%98'i** RF'de de var, ama RF binalarının sadece **%73'ü** kuralda var. **RF daha fazla şey "bina" diyor.** Bunların bir kısmı kuralın kaçırdığı gerçek binalar (gölgedeki çatı yarıları), bir kısmı RF'nin yanlış alarmları (otoyol, ağaç kenarı).

![Uyum: kural vs RF](figures/b3_2_bina_uyumu_kural_rf.png)

---

## C1 — SAM ile bina sınırları (`10_sam_bina.py`)

### Ne yaptık?
RF'nin bulduğu her binanın **kutusunu ve içindeki bir noktayı** SAM'e "istem" olarak verdik. SAM her biri için **keskin bir maske** çizdi.

### Kurulum
| Ne | Boyut | Not |
|---|---|---|
| PyTorch (CPU sürümü) + torchvision | ~250 MB | Derin öğrenme altyapısı |
| `segment-anything` | Küçük | Meta'nın resmi kodu |
| `sam_vit_b_01ec64.pth` | 358 MB | Eğitilmiş ağırlıklar, `models/` klasöründe |

Ekran kartı (GeForce 940MX, 2 GB) güncel PyTorch için çok eski olduğundan işlemci (CPU) kullanıldı.

### Adımlar
1. **İstem hazırlama:** Her RF binası için:
   - **Kutu:** `geom.bounds` → `~transform` ile piksel koordinatına çevrildi, her yönden 4 piksel pay eklendi.
   - **Nokta:** `representative_point()`. `centroid` L-şeklindeki bir binada binanın **dışına** düşebilir; bu fonksiyon ise içeride olmayı garanti eder (PostGIS'teki `ST_PointOnSurface`).
   - Dikkat: Haritada y **yukarı** artar, rasterde satır **aşağı** artar. Kutunun üst kenarı `maxy`'den gelir.
2. **Parçalama:** Görüntü 1024×1024 piksellik 16 parçaya bölündü. Parçalar 256 piksel (77 m) üst üste biniyor ki kenarda kesilen bina komşu parçada tam bulunsun.
3. **Kodlama:** Her parça için `set_image()` → ~12 sn (ağır kısım).
4. **Maske isteme:** Her bina için `predict()` → ~0,1 sn (hafif kısım).
5. **Kalite filtresi:** SAM'in kendi tahmini kalite skoru 0,80'in altındaysa maske reddedildi.
6. **Kayıt:** `data/processed/sam/bina_etiket.tif`. A4'ün çıktısıyla aynı biçimde olduğu için doğrudan 05'e girdi (`05_bina_vektor.py sam`). A4'teki morfolojik temizlik atlandı, çünkü SAM maskeleri zaten temiz.

**Toplam süre: ~5 dakika** (16 parça × ~12 sn kodlama + 894 bina × ~0,1 sn).

### İstem tasarımı (prompt engineering): ikinci deneme ⭐
İlk çalıştırmada **232 bina reddedildi**, bir kısmı gerçek evlerdi.

**Sebep:** RF iki bitişik evi **tek poligonda** birleştirmişti. Kutu iki evi kapsıyordu ve SAM "hangisini kastettin?" diye kararsız kaldı. Skor düşük çıktı.

**Çözüm:** İlk deneme başarısızsa SAM'e **sadece noktayla** soruyoruz. Nokta tek bir evin üstünde olduğu için SAM o evi keser. `multimask_output=True` ile 3 aday maske alıp, 1000 m²'den küçük olanlar arasından en yüksek skorluyu seçiyoruz.

| | 1. çalıştırma | İkinci deneme eklendikten sonra |
|---|---|---|
| Kabul | 662 | **730** (662 + 68) |
| Red | 232 | 164 |

> **Ders:** Aynı modele **farklı soru sormak** farklı sonuç veriyor. Model değişmedi; sadece istemi değiştirdik.

![SAM istemleri](figures/c1_1_sam_istemler.png)
![SAM skorları](figures/c1_2_sam_skorlar.png)

### Beklenmedik bonus
RF'nin otoyol ve ağaç kenarında bulduğu **sahte binaların çoğu reddedildi.** SAM sınıf bilmiyor, ama orada "belirgin, tek bir nesne" bulamadığı için düşük skor verdi. Yani SAM sadece sınırları iyileştirmedi, **bir ölçüde filtre de oldu.**

### Kullanılan kütüphaneler
`torch` (altyapı), `segment_anything` (`sam_model_registry`, `SamPredictor`), `rasterio`, `geopandas`, `numpy`, `collections.defaultdict`, `matplotlib`.

---

## 8. Üç yöntemin karşılaştırması

| | Kural (A) | Random Forest (B) | **RF + SAM (C)** |
|---|---|---|---|
| Bina sayısı | 716 | 894 | 687 |
| Toplam bina alanı | 10,7 ha | 18,3 ha | 14,8 ha |
| Medyan bina alanı | 157 m² | 198 m² | 215 m² |
| Dikdörtgen bina oranı | %15 | %5 | **%22** |
| Yol uzunluğu | 6,4 km | 7,5 km | (RF'den) |
| Medyan yol genişliği | 4,7 m | **8,3 m** | (RF'den) |
| Hazırlık | Eşikleri elle ayarlamak | 91 poligon çizmek | + 600 MB kurulum |
| Çalışma süresi | Saniyeler | ~30 sn | + ~5 dk |
| Açıklanabilirlik | ⭐⭐⭐ Her kural okunabilir | ⭐⭐ Öznitelik önemi | ⭐ Kara kutu |

![Üç yöntem yan yana](figures/b3_1_vektor_karsilastirma.png)
![Uyum: RF vs SAM](figures/b3_2_bina_uyumu_rf_sam.png)

### Yorum
- **Kural (A):** Hızlı ve şeffaf. Ama gölgedeki çatı yarılarını ve koyu asfaltı kaçırıyor; binalar "eksik".
- **RF (B):** Daha fazla bina buluyor, gölgeli çatıları ve koyu yolları yakalıyor. Ama çatıların etrafına bir "hale" ekliyor, otoyol ve ağaç kenarında yanlış alarm veriyor, binalar "yamuk" (%5 dikdörtgen).
- **RF + SAM (C):** Sınırlar çatı kenarına oturuyor (%22 dikdörtgen), RF'nin yanlış alarmlarının çoğu elendi. Ama RF'nin bulamadığı binayı bulamıyor ve birleşik RF poligonlarında iki evden biri kaybolabiliyor.

> ⚠️ **Bu tablo bir doğruluk ölçümü değil.** Hangi yöntemin gerçekten daha doğru olduğunu ancak
> bir **referans veriyle** (ör. Microsoft Building Footprints) ölçebiliriz. Bölüm D'nin konusu bu.

---

## 9. Kütüphane rehberi ve PostGIS karşılıkları

### Yeni kütüphaneler
| Kütüphane | Ne için | En önemli fonksiyonlar |
|---|---|---|
| **scikit-learn** | Klasik makine öğrenmesi | `RandomForestClassifier`, `.fit`, `.predict`, `train_test_split`, `accuracy_score`, `f1_score`, `classification_report`, `ConfusionMatrixDisplay` |
| **joblib** | Python nesnesini dosyaya kaydetmek | `dump`, `load` |
| **pandas** | Tablo işlemleri (GeoPandas'ın temeli) | `DataFrame`, `groupby`, `unstack`, `to_string` |
| **PyTorch (torch)** | Derin öğrenme altyapısı | `tensor`, `cuda.is_available`, `get_num_threads` |
| **segment_anything** | SAM modeli | `sam_model_registry`, `SamPredictor`, `set_image`, `predict` |

### PostGIS / QGIS karşılıkları
| Python | PostGIS | QGIS |
|---|---|---|
| `gdf.groupby("sinif").agg(...)` | `SELECT ... GROUP BY sinif` | Statistics by categories |
| `gdf.buffer(-0.3)` | `ST_Buffer(geom, -0.3)` | Buffer (negatif) |
| `gdf.within(kutu)` | `ST_Within` | Select by location |
| `geom.representative_point()` | `ST_PointOnSurface` | Point on surface |
| `rasterio.mask.mask(...)` | `ST_Clip` | Clip raster by mask layer |
| `rasterize(...)` | `ST_AsRaster` | Rasterize (vector to raster) |
| `ndi.uniform_filter(x, 25)` | `ST_MapAlgebra` (odak) | r.neighbors / Focal statistics |
| `gpd.overlay(a, b, "intersection")` | `ST_Intersection` | Intersection |
| `gpd.overlay(a, b, "difference")` | `ST_Difference` | Difference |
| `gpd.sjoin(a, b, predicate="intersects")` | `JOIN ... ON ST_Intersects(...)` | Join attributes by location |

---

## 10. Bu bölümde öğrenilen Python kalıpları

| Kalıp | Örnek | Anlamı |
|---|---|---|
| Fonksiyon | `def yerel_std(dizi, boyut): ... return sonuc` | Bir kez yaz, çok kez çağır (SQL: `CREATE FUNCTION`) |
| Varsayılan parametre | `def harita_ciz(ax, yontem, pencere=None)` | Verilmezse `None` kabul et |
| Liste üretici | `[SINIFLAR[k][0] for k in kodlar]` | Her eleman için bir işlem yap, liste döndür |
| Sözlük üretici | `{k: ad for k, ad in d.items() if kosul}` | Filtreli sözlük (SQL: `SELECT ... WHERE`) |
| Çoklu dönüş | `return a, b` → `x, y = f()` | Fonksiyon iki değer birden döndürür |
| Tek satırlık if | `durum = "[OK]" if adet == 0 else "[!!]"` | SQL: `CASE WHEN ... THEN ... ELSE ... END` |
| `for … else` | Döngü `break` olmadan biterse `else` çalışır | "Hiçbir parçaya sığmadı" durumu |
| `defaultdict(list)` | `d[anahtar].append(x)` | Anahtar yoksa otomatik boş liste |
| `zip(a, b)` | `for renk, ad in zip(renkler, adlar)` | İki listeyi eleman eleman eşleştir |
| `enumerate(l, start=1)` | `for i, x in enumerate(l, start=1)` | Sıra numarasıyla dolaş |
| `sys.argv` | `YONTEM = sys.argv[1]` | Komut satırı parametresi |
| Mantıksal işlemler | `~kosul`, `a & b`, `a \| b` | NOT, AND, OR (parantez kullan!) |
| f-string biçimleri | `f"{x:.1%}"`, `f"{x:,}"`, `f"{x:<26}"` | Yüzde, binlik ayırıcı, hizalama |
| Boyut değiştirme | `.T`, `.reshape(N, -1)`, `np.stack` | Raster küpü ↔ tablo |

---

## 11. Karşılaşılan hatalar ve uyarılar

| Ne oldu | Sebep | Çözüm / ders |
|---|---|---|
| `NameError: name 'yol' is not defined` | Tanımlanmamış değişken kullanıldı | Önce tanımla, sonra kullan |
| `egitim.head()` çalışmadı | `read_file` sonucu bir isme atanmamıştı | `egitim = gpd.read_file(...)`. SQL'de sonuç ekrana gelir ve biter; Python'da sonucu bir isme bağlamazsan kaybolur |
| `uint8` ile `78 − 173 = 161` | 0–255 aralığında negatif sayı olmaz, sonuç başa sarar | Hesaptan önce `.astype(float)`. **Sessiz hata:** mesaj vermez |
| `UserWarning: keep_geom_type ... dropped geometries` | Sadece kenardan değen binaların kesişimi çizgi/nokta olur | Bu bir **uyarı**, hata değil. `keep_geom_type=True` ile bilerek istediğimizi söyledik |
| v1 RF: yüksek skor, kötü harita | Eğitim verisinde gölge ve yeterli çim örneği yoktu | Veriyi iyileştir, haritaya gözle bak |
| RF'de ev sıraları yol oldu | Kural yöntemi için yazılmış şekil filtresi | Düzeltmeyi yönteme bağlı yap |
| SAM gerçek evleri reddetti | Birleşik RF poligonunun kutusu iki evi kapsıyordu | İkinci deneme: sadece noktayla sor |

**Genel kural:** **Error** script'i durdurur. **Warning** ise "bunu senin yerine yaptım, haberin olsun" der. Uyarıları görmezden gelme, mutlaka oku. Bazen önemsizdir (alanı 0 olan çizgiler atıldı), bazen çok önemlidir.

---

## 12. Sonuçlar, sınırlar ve gelecek çalışma

### Sonuçlar
1. **Makine öğrenmesi (RF)**, kural tabanlı yöntemin kaçırdığı gölgeli çatıları ve koyu asfaltı buldu. Yol genişliği tahmini gerçeğe yaklaştı (4,7 → 8,3 m).
2. **Poligon bazlı test**, piksel bazlı teste göre yaklaşık 4 puan daha **gerçekçi** skor verdi (uzamsal sızıntı).
3. **Eğitim verisinin kalitesi**, model seçiminden daha belirleyici oldu. 18 poligon eklemek haritayı kökten değiştirdi.
4. **Hibrit RF + SAM**, eğitim yapmadan ve sadece CPU ile en düzgün bina sınırlarını verdi (%22 dikdörtgen).

### Sınırlar
- Doğruluk **referans veriyle** henüz ölçülmedi (Bölüm D).
- Eğitim ve test aynı görüntüden. Model başka bir şehirde/tarihte test edilmedi (**genellenebilirlik**).
- SAM, RF'nin hiç bulamadığı binayı bulamaz (istem RF'den geliyor).
- Birleşik RF poligonlarında iki evden biri kaybolabiliyor.
- Yollar için derin öğrenme kullanılmadı.

### Gelecek çalışma
- **Bölüm D:** Microsoft Building Footprints ile precision/recall/IoU, PostGIS'te SQL ile hesap
- **Metinle istem (LangSAM / segment-geospatial):** "building" yazarak, RF'siz bina bulma
- **İnce ayar (fine-tuning):** Bir U-Net'i Microsoft verisiyle eğitmek (GPU gerektirir)
- **Bölüm E:** NDVI'nın etkisini ölçmek (NDVI'lı ve NDVI'sız RF karşılaştırması)

---

## 13. Sunum için önerilen akış

| Slayt | İçerik | Görsel |
|---|---|---|
| 1 | Sorun: Kural tabanlı yöntemin sınırları | `a3_2_yakin_plan.png` |
| 2 | Eğitim verisi: 91 poligon, 5 sınıf | `b1_1_egitim_haritasi.png` |
| 3 | Neden ML? Bina ve yol R–NIR uzayında iç içe | `b1_2_sinif_istatistik.png` (sağ panel) |
| 4 | Random Forest: kavram (iç içe CASE WHEN → oylama) | Şema |
| 5 | Uzamsal sızıntı: %95,1 vs %91,4 | Tablo + `b2_1_egitim_test_bolme.png` |
| 6 | "Yüksek skor, kötü harita": v1 → v2 | `b2_4_kural_vs_rf_v1.png` ↔ `b2_4_kural_vs_rf.png` |
| 7 | Karışıklık matrisi + öznitelik önemi | `b2_2`, `b2_3` |
| 8 | Derin öğrenme: temel model, SAM'in 3 parçası | Şema (Bölüm 2.4) |
| 9 | Hibrit yöntem: istem → maske | `c1_1_sam_istemler.png` |
| 10 | Üç yöntem yan yana | `b3_1_vektor_karsilastirma.png` |
| 11 | Karşılaştırma tablosu + sınırlar | Bölüm 8'deki tablo |

---

## 14. Kendini sına: 30 soru

> Cevapları yazmadan önce ilgili bölüme bakma. Takıldığın sorunun yanında hangi bölüme bakacağın yazıyor.

### Seviye 1 — Kavramlar
1. Denetimli öğrenmede X ve y neyi temsil ediyor? Hangisini sen verdin? *(1.1)*
2. Karar ağacını neden iç içe SQL `CASE WHEN` ifadesine benzettik? *(1.2)*
3. Tek bir karar ağacı neden "ezberler"? Random Forest bunu hangi iki rastgelelikle önler? *(1.2–1.3)*
4. Piksel bazlı bölme neden daha yüksek skor verdi? Tobler'in yasasıyla açıkla. *(1.4)*
5. Precision ve recall farkını "bina" sınıfı üzerinden kendi cümlenle anlat. *(1.5)*
6. Doğruluk neden tek başına yanıltıcı olabilir? Makro F1 bunu nasıl düzeltir? *(1.5)*
7. Bir yapay nöronun yaptığı hesap SQL'de nasıl yazılır? *(2.1)*
8. RF ile derin öğrenme arasındaki en temel fark nedir? (İpucu: öznitelikleri kim tasarlıyor?) *(2.2)*
9. "Model eğitmek" ile "çıkarım (inference)" arasındaki fark nedir? Hangisini yaptık, neden? *(2.3)*
10. SAM neden kendi başına bina haritası üretemez? *(2.5)*

### Seviye 2 — Kodu okumak
11. `ROOT = Path(__file__).resolve().parent.parent` satırı neyi gösterir?
12. `egitim[~kosul]` ifadesindeki `~` ne yapar? SQL karşılığı nedir?
13. `kontroller` sözlüğündeki her değer neden tek bir True/False değil de bir sütun? `.sum()` neyi sayar?
14. `groupby("sinif").agg(poligon=("alan_m2", "count"))` ifadesini SQL olarak yaz.
15. Piksel değerlerini neden `.astype(float)` ile çevirdik? Çevirmeseydik `78 − 173` sonucu ne olurdu?
16. `mask(src, geomlar, crop=True, filled=False)` ne döndürür? Ardından neden `.compressed()` kullandık?
17. `rasterize()` ne yapar? A5'teki `shapes()` ile ilişkisi nedir?
18. `X_tum = kup[:, etiketli].T` satırındaki `.T` neden gerekli?
19. `model.fit()` ve `model.predict()` sırasıyla ne yapar?
20. Bütün görüntüyü neden 256 satırlık şeritler halinde tahmin ettik?
21. `YONTEM = sys.argv[1] if len(sys.argv) > 1 else "rf"` satırını açıkla. PyCharm'da `kural` parametresini nereden verirsin?
22. SAM'de `set_image()` neden yavaş, `predict()` neden hızlı?
23. `centroid` yerine neden `representative_point()` kullandık?
24. `for ... else` yapısında `else` bloğu ne zaman çalışır?

### Seviye 3 — Yorum ve tasarım (tezde/jüride sorulabilir)
25. Karışıklık matrisinde "Yol → Bina %15" ne anlama geliyor? Sence sebebi ne?
26. v1'de test skoru %92,7 iken harita neden kötüydü? Bundan ne öğrendik?
27. v2'de doğruluk düştüğü halde neden "model iyileşti" diyoruz?
28. A4'teki şekil filtresi RF'de neden zarar verdi? Bu durumdan genel bir ders çıkar.
29. SAM'de "ikinci deneme" neden gerekti? Bu bir "istem tasarımı" örneği olarak nasıl anlatılır?
30. Üç yöntemden hangisini önerirsin? Cevabın neden "referans veriyle ölçmeden kesin söyleyemem" olmalı?
