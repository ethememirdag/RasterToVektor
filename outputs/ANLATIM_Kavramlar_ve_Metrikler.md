# Kavramlar, algoritmalar ve metrikler — hayattan örneklerle

> Bu doküman Bölüm A–B–C–D'de kullanılan her algoritmayı **günlük hayattan bir benzetmeyle**, sonra **bu çalışmadaki gerçek sayılarla** anlatır. Her bölümün sonunda "jüri sorarsa" kutusu var.
> Sayıların kaynağı: `outputs/metrikler/bina_metrikleri.csv` ve `data/egitim/egitim.gpkg` (125 eğitim poligonu).

---

## 1. Görüntüyü oluşturan sayılar: bantlar ve indeksler

### 1.1 Bant nedir?
Kamera her piksel için **dört ayrı ölçüm** yapar: Kırmızı (R), Yeşil (G), Mavi (B) ve Yakın Kızılötesi (NIR). Her biri 0–255 arası bir sayı (8 bit). Bir "bant" = görüntünün tek bir renkte çekilmiş siyah-beyaz fotoğrafı.

**Hayattan örnek:** Aynı odayı dört farklı gözlükle fotoğraflamak. Kırmızı gözlükle kırmızı eşyalar parlak, diğerleri koyu çıkar. NIR gözlüğü insan gözünün göremediği bir "renk"tir.

### 1.2 NIR (yakın kızılötesi) neden "gizli kahraman"?
Yeşil yaprağın içindeki hücreler NIR ışığını **ayna gibi geri yansıtır** (bitki kendini ısınmaktan korur). Beton, asfalt ve çatı NIR'i bu kadar yansıtmaz. Yani gözle aynı görünen "yeşil boyalı çatı" ile "çim" NIR'de bambaşkadır.

**Hayattan örnek:** Gece görüş kamerasında canlılar parlak görünür; NIR'de de canlı bitki parlak görünür.

**Bu çalışmadaki değerler (eğitim poligonlarının çeyrekler arası aralığı, 0–255):**

| Sınıf | NIR | R (kırmızı) | NIR − R | Parlaklık | B − R (mavilik) |
|---|---|---|---|---|---|
| Diğer (kuru çim/toprak) | 138–158 | 183–192 | −50 … −31 | 168–179 | −37 … −29 |
| Bitki | 141–170 | 90–140 | **+14 … +64** | 113–144 | −10 … +33 |
| Bina (çatı) | **59–92** | 161–187 | −105 … −89 | 161–181 | −17 … +2 |
| Gölge/su | 39–64 | 79–116 | −71 … −20 | **103–131** | **+24 … +47** |
| Yol/beton | 113–131 | 194–202 | −85 … −70 | **187–198** | −14 … −8 |

**Nasıl okunur?**
- Çatıların NIR'i en düşük grupta (59–92) → A3'teki `NIR < 105 → çatı veya gölge` kuralı buradan geliyor.
- Bitkinin NIR − R'si **pozitif**, diğer her şeyinki negatif → `NIR − R > −25 → bitki` kuralı.
- Gölge ve su hem karanlık (parlaklık ~100–130) hem mavimsi (B − R pozitif) → `B − R > 15 → gölge/su`.
- Yol en parlak sınıf (187–198) ve pürüzsüz → `parlaklık > 180 ve doku < 6 → yol`.

### 1.3 NDVI (Normalize Fark Bitki İndeksi)
**Formül:** `NDVI = (NIR − R) / (NIR + R)` → her zaman −1 ile +1 arasında.

**Hayattan örnek:** "Sınıfın ne kadarı ders çalışıyor?" sorusunu kişi sayısıyla değil **oranla** sormak. 40 kişilik sınıfta 20 kişi ile 10 kişilik sınıfta 5 kişi aynı orandır. NDVI de parlaklıktan bağımsız bir **oran** verir: güneşte ya da gölgede kalan aynı çim benzer NDVI'ya sahip olur.

**Genel literatür aralıkları (yansıma/reflektans verisinde):**

| NDVI | Anlamı |
|---|---|
| < 0 | Su, kar, bulut, yapay yüzey |
| 0 – 0,2 | Çıplak toprak, kuru çim, beton |
| 0,2 – 0,5 | Seyrek/stresli bitki, çayır |
| > 0,5 | Sık, sağlıklı bitki (orman, sulanan çim) |

**Bu çalışmada:** Bitki 0,05–0,25, Diğer −0,15 … −0,09, Bina −0,46 … −0,33, tüm alan ortalaması −0,12.
→ Değerler literatürden **düşük**. İki nedeni var:
1. NAIP ham sayı (DN) verir, atmosferi düzeltilmiş yansıma değil; NIR bandı R'ye göre daha "kısık" kalibre edilmiş.
2. Görüntü Haziran: çimler kuru (A2'de görmüştük).

**Yorum kuralı:** NDVI'yı **mutlak eşikle** ("0,3'ten büyükse bitki") değil, **bu görüntüdeki sınıflar arası farkla** kullan. Bizde bitki ile bina arasında ~0,4–0,6 NDVI farkı var: ayırmak için fazlasıyla yeterli. RF'nin öznitelik önemi listesinde NDVI ve NDVI_ort_25 ilk dörtte.

> **Jüri sorarsa — "NDVI'nız neden negatif?"** "NAIP DN verisi; NIR kazancı kırmızıdan düşük. Bu yüzden mutlak değerleri değil, sınıflar arası farkı kullandık. Bitki 0,05–0,25 ile bina −0,46 … −0,33 tamamen ayrık."

### 1.4 Doku (yerel standart sapma)
Bir pikselin etrafındaki 9×9 pencerede (2,7 m) parlaklığın ne kadar oynadığı. Asfalt pürüzsüz (düşük), ağaç tepesi pürüzlü (yüksek).
**Hayattan örnek:** Gözün kapalıyken masaya ve halıya dokunmak. Renk aynı olsa bile parmak farkı anlar.

### 1.5 Gradyan/kenar (Sobel) — B-1'de eklendi
Komşu pikseller arasındaki parlaklık farkı. Çatı kenarı = büyük sıçrama.
**Hayattan örnek:** Merdiven basamağı. Düz zeminde ayağın bir şey hissetmez, basamak kenarında birden yükseklik değişir.
**Bu çalışmada:** RF öznitelik önemi sadece %0,6–3,8 (en alttakiler); F1'e katkısı +0,02. → Piksel tabanlı RF için kenar bilgisi zayıf; kenarı asıl SAM kullanıyor.

---

## 2. Doğruluğu ölçen sayılar (Bölüm D)

### 2.1 Karışıklık tablosu: TP, FP, FN
Bina avına çıktık; çizdiğimiz her poligon için üç ihtimal:

| | Gerçekte bina VAR | Gerçekte bina YOK |
|---|---|---|
| **Biz çizdik** | **TP** (doğru bulduk) | **FP** (olmayanı çizdik — yanlış alarm) |
| **Biz çizmedik** | **FN** (kaçırdık) | (TN — boş arazi, bina sayımında anlamsız) |

**Hayattan örnek — balıkçı:** Ağı attın. Ağdaki balıklar TP, ağa takılan eski ayakkabılar FP, denizde kalan balıklar FN.

### 2.2 Precision (kesinlik) ve Recall (duyarlılık)
- **Precision = TP / (TP + FP)** → "Ağa gelenlerin yüzde kaçı balık?" Çizdiklerimin ne kadarı doğru.
- **Recall = TP / (TP + FN)** → "Denizdeki balıkların yüzde kaçını yakaladım?" Gerçek binaların ne kadarını buldum.

**Takas (trade-off):** Ağın gözlerini sıklaştırırsan daha çok balık (recall ↑) ama daha çok çöp (precision ↓) gelir. SAM skor eşiği tam bu düğme:

| SAM eşiği (C3) | Precision | Recall | F1 |
|---|---|---|---|
| 0,80 | 0,73 | 0,89 | 0,80 |
| 0,88 (seçilen) | 0,87 | 0,86 | **0,86** |
| 0,91 | 0,92 | 0,74 | 0,82 |

### 2.3 F1 skoru
**F1 = 2 · P · R / (P + R)** — precision ile recall'ın *harmonik* ortalaması.
**Neden harmonik?** Biri çok düşükse F1'i aşağı çeker. P = 1,0, R = 0,1 → aritmetik ortalama 0,55 (yanıltıcı derecede iyi), F1 = 0,18 (gerçekçi).
**Hayattan örnek:** Gidiş 100 km/s, dönüş 20 km/s giden arabanın ortalama hızı 60 değil, 33 km/s'dir (harmonik ortalama). Yavaş kısım ortalamaya hükmeder.

**Bina çıkarımında F1 nasıl yorumlanır? (IoU ≥ 0,5 eşleşmesiyle)**

| F1 | Yorum |
|---|---|
| < 0,5 | Zayıf: haritayı elle düzeltmek baştan çizmekten zor |
| 0,5 – 0,7 | Orta: ön tarama için kullanılabilir |
| 0,7 – 0,85 | İyi: yarı otomatik üretimde kullanılabilir (literatürde 0,3–0,5 m görüntüde tipik) |
| > 0,85 | Çok iyi: elle kontrolle doğrudan üretim verisi |

**Bu çalışmada (sonra):** A 0,74 · B 0,60 · C2 0,82 · **C3 0,86**.

### 2.4 Doğruluk (accuracy) ve makro F1 — B2'deki sayılar
- **Accuracy** = doğru sınıflanan piksel / tüm pikseller. Sınıflar dengesizse yanıltır: alanın %90'ı çimse "her şey çim" diyen model %90 alır.
- **Makro F1** = her sınıfın F1'inin düz ortalaması → küçük sınıflara (gölge/su) eşit söz hakkı.
- **Ders (slayt 16):** v1 %92,7 doğruluk ama kötü harita, v2 %91,4 ama iyi harita. Doğruluk, test kümesi kadar akıllıdır.

### 2.5 IoU (Kesişim / Birleşim, Jaccard)
**IoU = kesişim alanı / birleşim alanı.** 1 = birebir aynı, 0 = hiç değmiyor.
**Hayattan örnek:** İki kişinin halıya çizdiği tebeşir dairesi. Üst üste binen kısım ÷ toplam kaplanan alan.
- **IoU ≥ 0,5** "doğru bina" eşiği (SpaceNet yarışmasının standardı). 0,5 sezgisel olarak şu demek: aynı boydaki iki kare, kenar uzunluğunun üçte biri kadar kaymış olsa bile "aynı bina" sayılır (IoU = (1−k)/(1+k), k = 1/3 → 0,5).
- **Eşleşen IoU ortalaması** (bizde ~0,73–0,74): doğru bulunan binaların sınırı ne kadar iyi oturuyor.
- **Alan IoU** (bizde 0,64–0,66): tüm bina alanları üst üste konunca. Tek tek bina sayısını değil, **toplam alanı** ölçer.

**Yorum: F1 yüksek ama alan IoU orta (0,86 / 0,66) ise?** Binaları buluyoruz ama sınırlar referanstan geniş. Nedeni ölçtük: MS referansı duvar izini (footprint) çiziyor, biz çatıyı çiziyoruz. Çatı saçağı her yönden ~0,6 m dışarı taşıyor. Poligonları 0,6 m içeri çekince alan IoU 0,64'ten 0,68'e çıkıyor. Biz çatıyı istediğimiz için bunu **uygulamadık**: bu hata değil, tanım farkı.

### 2.6 Düzgünlük metrikleri (kendi başarı ölçütümüz)
| Metrik | Ne ölçer | İdeal | MS referansı | Önce → Sonra (C3) |
|---|---|---|---|---|
| **Dik açı oranı** | Köşelerin yüzde kaçı 90° ± 10° | 1,0 | 0,99 | 0,28 → **0,97** |
| **Dikdörtgensellik** (medyan) | Alan ÷ en küçük döndürülmüş dikdörtgen | 1,0 (dikdörtgen), L-ev ~0,8 | — | 0,75 → 0,99 |
| **Köşe sayısı (medyan)** | Sadelik | 4 (dikdörtgen) – 8 (L) | 6 | 9 → **6** |

---

## 3. Algoritmalar — hayattan örneklerle

### Bölüm A — Kural tabanlı (kuralları BİZ yazdık; bu denetimsiz kümeleme DEĞİLDİR)
| Algoritma | Hayattan örnek | Bu çalışmada |
|---|---|---|
| **Eşik kuralları (karar zinciri)** | Manav: "yeşil ve sertse → elma; sarı ve uzunsa → muz" | 7 eşik; NIR − R > −25 bitki, NIR < 105 çatı/gölge, B − R > 15 su/gölge... |
| **Kapama (closing)** | Duvardaki çatlağa macun çekip zımparalamak: önce şişir, sonra kemir | Çatıdaki ince çatlakları kapatır (r = 2 px) |
| **Açma (opening)** | Hamurdan ince ipliksi parçaları koparmak: önce kemir, sonra şişir | Binaları birbirine bağlayan ince köprüleri keser (r = 3 px) |
| **Şekil filtresi** | "100 m uzunluğunda bir ev olmaz" sağduyusu | Koyu asfalt şeridi çatı sanılmıştı → elendi |
| **Mesafe dönüşümü** | Havuzda her noktanın en yakın kenara uzaklığı: ortası en derin | Her ev ortasında bir "tepe" verir |
| **Watershed (havza)** | Yağmur suyu: her tepeden akan su kendi havzasını doldurur, havzaların buluştuğu sırt = sınır | Yapışık evleri ayırır. Tepe mesafesi 15 → 25 px: L-evin iki tepesi artık tek ev (F1 0,69 → 0,72) |
| **Gölgeli çatı katma (A-2)** | Yarısı gölgede kalan masayı "iki masa" değil "tek masa" saymak | 3 şart: binaya değiyor + bitki değil + şekli bozmuyor (F1 0,72 → 0,74) |
| **Douglas-Peucker** | Kıvrımlı bir yolu birkaç düz çubukla taklit etmek: 0,75 m'den az sapan köşe silinir | Piksel merdiveni → sade poligon |
| **Ortogonalleştirme (A-3, yeni)** | Marangozun gönyesi: baskın duvar yönünü bul, diğer duvarları ona dik oturt | Dik açı oranı 0,21 → 0,95 |

**Kuralların evrimi (sunumda anlatılacak):**
1. İlk sürüm: gölet çatı sanıldı (NIR'i düşük) → mavilik kuralı **B − R > 6** eklendi.
2. Gölgedeki çatı yarıları "su" olmaya başladı → eşik **15**'e çıkarıldı (bir hatayı düzelten kural başka yerde hata üretiyor).
3. Koyu asfalt çatı sanıldı → A4 **şekil filtresi** (uzun ve dağınık = yol).
4. Eşikleri belirlediğimiz örnek noktalar ilk seferde yanlış okunmuştu → yeniden örneklendi.

### Bölüm B — Random Forest (kuralları VERİ yazdı)
| Kavram | Hayattan örnek | Bu çalışmada |
|---|---|---|
| **Karar ağacı** | "20 soru" oyunu: her soru olasılıkları ikiye böler | (örnek) "NIR < 98 mi? NDVI > 0,02 mi?" |
| **Rastgele orman** | Tek bir doktor yerine 150 doktorlu konsey; her biri hastanın farklı tahlillerine bakar, sonunda oylama | 150 ağaç, her biri piksellerin ve özniteliklerin rastgele bir alt kümesini görür |
| **Öznitelik önemi** | Konseyde hangi tahlilin kararı en çok etkilediği | R, parlaklık, NDVI, NDVI_ort_25 en önemliler |
| **Poligon bazlı test / uzamsal sızıntı** | Sınav sorularını önceden görmüş öğrencinin yüksek notu: komşu pikseller birbirinin kopyası | Pikselleri rastgele bölmek şişirilmiş skor verir; poligon bazlı bölme dürüst |
| **class_weight="balanced"** | Sınıfta az konuşan öğrenciye de söz hakkı vermek | Az örnekli sınıflar ihmal edilmez |
| **Çoğunluk filtresi (B-2)** | Mahalle oylaması: her ev komşularının çoğunluğu neyse ona döner | F1 0,56 → 0,60 (en etkili tek ayar) |
| **Zor örnekler (B-4)** | Öğretmenin sınavda en çok yanlış yapılan soruları tekrar çalıştırması | Araba yolu/kaldırım ve gölgeli çatı poligonları: F1 0,596 → 0,605 |
| **Eğitim verisini artırmak** | Daha çok örnek gören çırak | 91 → 125 poligon: F1 0,42 → 0,53 (tüm ayarlardan büyük etki!) |

**Ders:** A'da işe yarayan iki ayar (tepe mesafesi 25 px, gölge katma) RF'de F1'i **düşürdü**. RF'nin bina maskesi zaten taşkın; gölgeyi de katınca komşu evler birleşti. Bir yöntemde işe yarayan ayar başka yönteme otomatik aktarılamaz.

### Bölüm C — Hibrit: RF (makine öğrenmesi) + SAM (derin öğrenme)
| Kavram | Hayattan örnek | Bu çalışmada |
|---|---|---|
| **Temel model (SAM)** | Milyonlarca fotoğrafta "nesne sınırı" görmüş usta bir resim restoratörü; bina nedir bilmez ama kenarı kusursuz çizer | ViT-B, ~94 milyon ağırlık, CPU'da ~8 dk |
| **İstem (prompt)** | Ustaya parmakla göstermek: "şunu kes" | RF binasının kutusu + içindeki nokta |
| **Negatif nokta** | "Şunu kes, ama yanındakini DEĞİL" | Komşu evin merkezi (istem bölmede) |
| **Skor eşiği** | Ustanın "bundan eminim" demesi; emin olmadıklarını reddetmek | 0,80 → **0,88**: F1 0,80 → 0,86 (C3) |
| **Hibrit mantık** | Dedektif (RF) nerede olduğunu söyler, ressam (SAM) sınırını çizer | RF'yi iyileştirince C de iyileşti: C2 0,82 → C3 0,86 |
| **İstem bölme (denendi)** | İki evi tek kutuda gösterince ustanın kararsız kalması; ayrı ayrı göstermek | Teoride mantıklı ama F1'i biraz düşürdü (0,80 → 0,79) → zincirden çıkarıldı |

### Bölüm D — Ölçüm cetveli
| Kavram | Hayattan örnek | Bu çalışmada |
|---|---|---|
| **Referans (ground truth)** | Terzinin mezurası | Microsoft Building Footprints, 511 bina |
| **Referans kayması** | Sıfır noktası kaymış cetvel: her ölçüm aynı miktar yanlış | MS poligonları NAIP'e göre ~1,2 m batıya, ~0,9 m kuzeye kaymış → referansı +1,2 m doğu, −0,9 m güney kaydırarak tek seferde düzelttik (şekle dokunmaz, kimseyi kayırmaz) |
| **Açgözlü (greedy) eşleştirme** | Dans eşleştirmesi: en uyumlu çift önce piste çıkar, herkes en fazla bir partnerle | Her tahmin en fazla bir referansla (IoU ≥ 0,5) |
| **Eşik kalibrasyonu + batı/doğu kontrolü** | Deneme sınavında ayarlanan çalışma planını gerçek sınavda sınamak | Eşik batı yarısında seçildi (0,88), doğu yarısında da en iyi → aşırı uyum yok |
| **Saçak etkisi** | Şemsiyenin gölgesi sapından geniştir | Çatı, duvar izinden ~0,6 m taşar: alan IoU'yu düşürür ama hata değil |

---

## 4. Yorumlama rehberi — sayılara bakınca ne demeli?

1. **Precision düşük, recall yüksek** (ör. baseline RF: P 0,33, R 0,58): Çok yanlış alarm. Ya sınıflandırıcı fazla "bina" diyor (çim, araba yolu) ya da birleşik poligonlar referansla IoU 0,5'i tutturamıyor. → Çözüm: daha fazla negatif örnek, çoğunluk filtresi, eşik yükseltme.
2. **Precision yüksek, recall düşük** (ör. SAM eşik 0,93: P 0,94, R 0,36): Çok seçici. Sadece "kolay" binaları alıyor. → Eşiği düşür.
3. **F1 yüksek, alan IoU orta:** Binaları buluyorsun, sınırlar referanstan farklı. Tanım farkı mı (çatı/duvar), kayma mı, yoksa taşma mı? Görselle kontrol et.
4. **Dik açı oranı düşük, F1 yüksek:** Doğru yerde ama "patatese benzeyen" binalar. Haritacılık için kullanılmaz → düzenleştirme şart.
5. **Bir ayar F1'i 0,01'den az değiştiriyorsa:** Gürültü seviyesinde. "Etkisiz" de, "iyileştirdi" deme.
6. **Referansa göre ayar yaptıysan** (eşik, tepe mesafesi): Mutlaka ayrı bir bölgede kontrol et (batı/doğu), yoksa "sınav sorusuna göre çalışmış" olursun.

---

## 5. Kendini sına (cevapları kendin yaz, sonra konuşalım)
1. NDVI'nın bizde neden literatürden düşük çıktığını iki nedenle açıkla.
2. Bir model "her şey bina" derse precision ve recall ne olur? F1?
3. IoU = 0,5 eşiği neden 0,9 değil? 0,9 seçseydik hangi yöntem en çok cezalanırdı?
4. Çoğunluk filtresi neden RF'de çok, A'da (A4 morfolojisi varken) neden gereksiz?
5. RF eğitim poligonlarını artırmak (+34) neden kenar öznitelikleri eklemekten çok daha etkili oldu?
6. SAM eşiğini 0,88 yerine tüm alanda seçseydik sonuç değişir miydi? Bunu neden ayrıca kontrol ettik?
7. MS referansındaki 1,5 m kaymayı düzeltmeseydik hangi yöntem daha çok haksızlığa uğrardı? (İpucu: `baseline_*_hamref` satırları.)
