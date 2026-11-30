# Sunum Altlığı — Hava Görüntüsünden Bina ve Yol Vektörü: Üç Yöntem

> **Bu dosya ne için?** Sunumu hazırlarken yanında açık duracak bir **yol haritası**.
> Her adım için şunları bulacaksın:
> **Ne yapıldı** · **Hangi görsel** · **Görsel nasıl okunur** · **Ne anladık** · **Püf noktası** · **Söylenecek cümle**
>
> Görseller `outputs/figures/` klasöründe. Dosya adının ilk harfi bölümü gösteriyor:
> `a…` = Bölüm A (kural tabanlı), `b…` = Bölüm B (makine öğrenmesi), `c…` = Bölüm C (derin öğrenme).
> Teknik ayrıntılar için: `ANLATIM_Bolum_A.md` ve `ANLATIM_Bolum_B.md`.

---

## Sunumun ana hikâyesi (tek paragraf)

> Aynı hava görüntüsünden binaları poligon, yolları çizgi olarak çıkarmayı **üç farklı yolla** denedik.
> **Önce kuralları biz yazdık** (kural tabanlı). Kuralların sınırına gelince **kuralları bilgisayara
> öğrettik** (Random Forest). Sınırları daha da keskinleştirmek için **milyonlarca görüntüyle önceden
> eğitilmiş bir yapay zekâ modelini** (SAM) kullandık. Her adımda neyi düzelttiğimizi ve hangi yeni
> sorunun ortaya çıktığını gösteriyoruz. Çalışmanın en önemli dersi şu oldu: **Model, ona
> gösterdiğin dünyayı öğrenir.**

**Akış şeması (bir slaytta gösterilebilir):**
```
NAIP görüntüsü (0,3 m, 4 bant)
        │
        ├─ A: Kural tabanlı sınıflandırma ──┐
        ├─ B: Random Forest ────────────────┼─▶ Temizleme (morfoloji) ─▶ Vektörleştirme ─▶ binalar.gpkg
        └─ C: RF + SAM (derin öğrenme) ─────┘                                        └─▶ yollar.gpkg
                                                          ▼
                                            Üç yöntemin karşılaştırması
```

---

## AÇILIŞ

### Slayt 1 — Amaç ve problem
- **Amaç:** Hava görüntüsünden binaları **poligon**, yolları **çizgi** olarak otomatik çıkarmak (raster → vektör).
- **Neden önemli?** Elle sayısallaştırma pahalı ve yavaş. Belediyeler, kadastro ve afet yönetimi güncel bina ve yol verisine ihtiyaç duyuyor.
- **Kısıt:** Bütün işlemler Python ile, açık kaynak araçlarla ve **sıradan bir dizüstü bilgisayarda** (GPU olmadan) yapıldı.

### Slayt 2 — Çalışma alanı ve veri
| | |
|---|---|
| Veri | NAIP (ABD Ulusal Tarım Görüntüleme Programı) |
| Tarih | 1 Haziran 2025 |
| Çözünürlük | 0,3 m (bir piksel = 30 × 30 cm) |
| Bantlar | 4: Kırmızı, Yeşil, Mavi, **Yakın Kızılötesi (NIR)** |
| Alan | Güney Karolina, banliyö yerleşimi, ~870 × 780 m (67 ha), 2891 × 2590 piksel |
| Koordinat sistemi | EPSG:26917 (UTM 17N, metre) |

**Görsel:** `a2_1_rgb_ve_yalanci_renk.png` (sol panel yeterli)

---

## BÖLÜM A — KURAL TABANLI YÖNTEM

### Adım A1 — Veriyi indirmek
**Ne yapıldı:** Microsoft Planetary Computer kataloğunda (STAC) arama yapıldı. Büyük NAIP karosunun tamamı yerine **yalnızca çalışma alanımıza denk gelen pencere** okundu.

**Görsel:** Ayrı bir görseli yok. Slaytta akışı yazıyla göstermek yeterli.

**Püf noktası:** Görüntü **COG (Cloud-Optimized GeoTIFF)** formatında. COG'da dosyanın tamamını indirmeden istediğin parçasını okuyabilirsin. ~500 MB'lık karonun sadece %5'i (26 MB) indirildi. Bugün sektör standardı bu.

**Söylenecek cümle:** *"Veriyi bir kitabın tamamını değil, sadece ihtiyacımız olan sayfasını fotokopi çeker gibi indirdik."*

---

### Adım A2 — Veriyi tanımak
**Ne yapıldı:** Her bandın istatistikleri, histogramları ve bantlar arası korelasyon hesaplandı. Gerçek renk ve yalancı renk görüntüler üretildi.

**Görseller ve nasıl okunur:**

| Görsel | Ne gösteriyor | Nasıl okunur |
|---|---|---|
| `a2_1_rgb_ve_yalanci_renk.png` | Solda gerçek renk, sağda yalancı renk (NIR-R-G) | Sağda **kırmızı** görünen her şey canlı bitki. Çatılar ve yollar camgöbeği/gri. Bitki ile yapay yüzey bir anda ayrışıyor. |
| `a2_2_bantlar.png` | 4 bandın gri tonlu hali | R, G, B birbirine çok benziyor. **NIR'de çatılar koyu, bitkiler açık:** tamamen farklı bir resim. |
| `a2_3_histogramlar.png` | Her bandın değer dağılımı | Tepeler görüntüde bol bulunan yüzeyleri gösterir. NIR'in (mor) **iki ayrı tepesi** var: solda (~60) çatı ve gölge, sağda (~155) bitki ve çim. |
| `a2_4_yakin_plan.png` | 90 × 90 m yakın plan, iki renk sisteminde | Ölçek hissi: bir ev ~50 × 40 piksel, yol ~25 piksel genişliğinde. |

**Ne anladık:**
- R, G ve B arasındaki korelasyon 0,95'e kadar çıkıyor. Üçü neredeyse **aynı bilgiyi** taşıyor.
- NIR'in diğer bantlarla korelasyonu düşük (0,07–0,39). NIR **yeni bilgi** getiriyor.
- Haziranda çimler kuru, parlaklık olarak betona çok benziyor. Bu ileride önemli bir zorluk olacak.

**Püf noktası:** Eşik değerlerini **tahminle değil, veriye bakarak** seçmek için bu adım şart. Doktorun tedaviden önce tahlil istemesi gibi.

**Söylenecek cümle:** *"Bu projenin gizli kahramanı gözle göremediğimiz yakın kızılötesi bant. Çatıları bitkiden en iyi o ayırıyor."*

---

### Adım A3 — Kural tabanlı sınıflandırma
**Ne yapıldı:** 7,5 milyon pikselin her birine "eğer… ise…" kurallarıyla 5 sınıftan biri atandı: Diğer (kuru çim/toprak), Bitki, Bina, Gölge/su, Yol.
```
NIR − Kırmızı > −25                      → Bitki
değilse NIR < 105:  karanlık/mavimsi ise → Gölge/su,  değilse → Bina
değilse parlak VE pürüzsüz ise          → Yol
hiçbiri değilse                          → Diğer
```

**Görseller ve nasıl okunur:**

| Görsel | Nasıl okunur |
|---|---|
| `a3_1_siniflandirma.png` | Tüm alanın sınıf haritası. Kırmızı = bina, yeşil = bitki, gri/beyaz = yol, bej = diğer, lacivert = gölge/su. |
| `a3_2_yakin_plan.png` ⭐ | Sol: gerçek görüntü. Sağ: sınıflandırma. **Hataları göstermek için en iyi görsel:** Çatıların gölgedeki yarısı **lacivert** (gölge/su) olmuş. Kuru çimlerin içinde **beyaz** (yol) benekler var. |

**Ne anladık:**
- "Pürüzsüz" ölçüsü olarak **doku** (9×9 pencerede parlaklığın standart sapması) kullanıldı. Yol düz ve tekdüze, çim pürüzlü.
- Gölet önce "bina" çıktı (NIR'i düşük). Buna bir "mavilik" kuralı ekledik. Bu sefer de gölgedeki çatı yarıları "su" oldu.

**Püf noktası:** **Bir hatayı düzelten kural, başka bir yerde yeni hata üretiyor.** Kural tabanlı yöntemin temel sınırı bu. Sunumun ilerleyen bölümlerinin motivasyonu da bu cümle.

**Söylenecek cümle:** *"İnsan, 7,5 milyon pikseli doğru ayıracak kuralları elle yazmakta zorlanıyor."*

---

### Adım A4 — Maskeleri temizlemek
**Ne yapıldı:** Gürültülü sınıf haritasından iki temiz maske üretildi: her binanın kendi numarası olan bir **bina maskesi** ve bir **yol maskesi**. Kullanılan araçlar: matematiksel morfoloji (kapama, açma), şekil filtresi ve watershed.

**Görseller ve nasıl okunur:**

| Görsel | Nasıl okunur |
|---|---|
| `a4_1_bina_adimlar.png` ⭐ | 6 panel, soldan sağa, yukarıdan aşağı: **girdi → ham çatı sınıfı** (kırık, benekli) → **kapama** (çatlaklar doldu) → **açma** (ince köprüler koptu) → **şekil filtresi** → **watershed** (her bina farklı renk = ayrı nesne). Temizliğin adım adım hikâyesi. |
| `a4_2_sonuc.png` | Sol: binaların sınırları. Sağ: yol maskesi (turuncu). |

**Ne anladık:**
- **Kapama** = önce şişir, sonra kemir → çatlakları macunlar. **Açma** = önce kemir, sonra şişir → ince köprüleri koparır.
- **Watershed:** Her binanın ortası bir "tepe" kabul edilir. Tepelerden su döker gibi bölgeler büyütülür ve buluştukları yerde sınır çizilir. Böylece yapışık evler ayrılır.
- **Şekil filtresi:** "100 m'den uzun ve dağınık" parça bina olamaz. Bu, koyu asfaltın "bina" sanılmasını düzeltti.
- Sonuç: **730 bina**, medyan 152 m².

**Püf noktası:** **Temizlik, vektör kalitesinin büyük kısmını belirliyor.** Temizlenmemiş bir maske binlerce 1–2 piksellik anlamsız poligon üretir.

---

### Adım A5 — Binaları poligona çevirmek (raster → vektör)
**Ne yapıldı:** Numaralı bina rasterı gerçek koordinatlı poligonlara çevrildi. Üç aşama: ham poligonlama → Douglas–Peucker sadeleştirme → dikdörtgenleştirme.

**Görseller ve nasıl okunur:**

| Görsel | Nasıl okunur |
|---|---|
| `a5_1_vektorlestirme_adimlari.png` ⭐ | Aynı bölgede 3 aşama. **Sarı:** piksel kenarını takip eden tırtıklı "merdiven" poligonlar (ort. 166 köşe). **Camgöbeği:** sadeleştirilmiş (14 köşe). **Kırmızı:** düzenleştirilmiş, nihai hal (12 köşe). Başlıklardaki köşe sayılarına dikkat çek. |
| `a5_2_binalar.png` | Tüm alanda nihai binalar. Kırmızı = dikdörtgene çevrilenler, sarı = karmaşık şekilliler (L-bina vb.). |

**Ne anladık:**
- Gerçek binalar genellikle dik açılı. Her poligona oturan **en küçük döndürülmüş dikdörtgen** ile poligonun benzerliği **IoU** (kesişim ÷ birleşim) ile ölçüldü. Yeterince benziyorsa dikdörtgen kullanıldı.
- Sonuç: **716 bina poligonu** (%15'i dikdörtgen). GeoPackage'a yazıldı; bu format aslında bir SQLite veritabanı, yani SQL ile sorgulanabilir.

**Püf noktası:** `a5_1`'in ortasındaki ev **iki poligona bölünmüş** (watershed iki tepe bulmuş). Dürüst bir hata örneği olarak gösterilebilir.

---

### Adım A6 — Yolları çizgiye çevirmek
**Ne yapıldı:** Yol maskesi 1 piksel kalınlığa kadar inceltildi (**iskelet**). Pikseller çizgiye çevrildi, garaj yolu "dişleri" budandı, her yol parçasının genişliği ölçüldü.

**Görseller ve nasıl okunur:**

| Görsel | Nasıl okunur |
|---|---|
| `a6_1_iskelet_adimlari.png` ⭐ | 4 panel: **yol maskesi** → **iskelet** (kırmızı ince çizgi) → **ham çizgiler** (turuncu; evlere giden kısa "dişler" var) → **budanmış nihai yol** (kırmızı; sadece ana yol kaldı). |
| `a6_2_harita.png` ⭐ | Bölüm A'nın **nihai ürünü:** binalar (kırmızı poligon) + yollar (sarı çizgi). |

**Ne anladık:**
- Bina bir **alan**, yol ise bir **ağ**. "Kaç km yol var?" sorusunu ancak orta hat çizgisi cevaplayabilir.
- Budama kuralı: "Bir ucu boşta ve 30 m'den kısa olan çizgi garaj yoludur." 582 çizgi 3 turda 55'e indi.
- İskelet yolun ortasından geçtiği için oradaki "kenara uzaklık" değeri yolun **yarı genişliği** oluyor.
- Sonuç: **54 yol parçası, 6,4 km**, medyan genişlik 4,7 m.

**Bölüm A'nın bilinen hataları (bir sonraki bölüme köprü):**
| Hata | Kaynağı |
|---|---|
| Gölgedeki çatı yarıları eksik | A3: gölge kuralı |
| Koyu asfalt yollar eksik | A3: parlaklık > 180 kuralı |
| Yol genişliği dar (4,7 m, gerçekte ~7 m) | A3: kenar pikselleri yol sayılmadı |

**Söylenecek cümle:** *"Hataların neredeyse hepsi elle yazdığımız kurallardan geliyor. Bu kuralları veriden öğrenmek mümkün mü?"*

---

## BÖLÜM B — MAKİNE ÖĞRENMESİ (RANDOM FOREST)

### Adım B1 — Eğitim verisi
**Ne yapıldı:** QGIS'te 5 sınıf için **91 eğitim poligonu** çizildi (`data/egitim/egitim.gpkg`). Modele vermeden önce bir script ile kontrol edildi: boş kayıt, geçersiz geometri, sınıf dengesi, kenar etkisi, spektral ayrışma.

**Görseller ve nasıl okunur:**

| Görsel | Nasıl okunur |
|---|---|
| `b1_1_egitim_haritasi.png` | Eğitim poligonlarının dağılımı. Küçük poligonlar görünsün diye merkezlerine renkli nokta konuldu. Bütün alana yayılmış olmaları önemli. |
| `b1_2_sinif_istatistik.png` ⭐ | **3 panel.** (a) Her sınıftaki piksel sayısı (denge). (b) NIR kutu grafiği: bina ve gölge düşük, bitki yüksek. (c) **En önemli panel:** her nokta bir piksel, x = Kırmızı, y = NIR. **Kırmızı (bina) ve gri (yol) noktalar aynı çapraz bandın üzerinde, iç içe.** |

**Ne anladık:**
- Sadece Kırmızı ve NIR'e bakarak **çatıyı asfalttan ayırmak mümkün değil.** Bölüm A'nın kök sorunu bu.
- Bu yüzden modele ek bilgiler verilmeli, özellikle pikselin **çevresine** bakan öznitelikler.
- Küçük poligonlar kenar etkisiyle çok veri kaybediyor: 3×3 m'lik bir poligon, 1 piksel içeri küçültülünce %36'sını kaybediyor.

**Püf noktası:** **"Garbage in, garbage out."** Eğitim verisindeki bir eksiklik hata mesajı vermez, model sessizce kötüleşir.

---

### Adım B2 — Random Forest ve doğru test
**Ne yapıldı:** Her piksel için **11 öznitelik** hesaplandı: 4 bant, NDVI, parlaklık, mavilik, iki ölçekte doku, çevredeki ortalama NDVI ve NIR. Ardından **Random Forest** (150 karar ağacı, çoğunluk oyu) eğitildi.

**Kavram slaydı önerisi:**
```
Karar ağacı = iç içe "CASE WHEN" (Bölüm A'daki kurallar gibi, ama eşikleri model seçiyor)
Random Forest = 150 farklı ağaç + oylama → tek ağacın "ezberleme" hatasını azaltır
```

**Görsel:** `b2_1_egitim_test_bolme.png`
**Nasıl okunur:** Daire işaretli ve beyaz kenarlı poligonlar **eğitimde**, kare işaretli ve sarı kenarlı poligonlar **testte** (63 eğitim / 28 test). Test poligonları modelin **hiç görmediği** binalar.

**Ne anladık: uzamsal sızıntı ⭐ (tezin en güçlü metodolojik noktası)**

| Test yöntemi | Doğruluk | Makro F1 |
|---|---|---|
| Pikselleri karıştırıp rastgele ayırmak (yanlış) | %95,1 | 0,957 |
| **Poligon bazlı ayırmak (doğru)** | **%91,4** | **0,920** |

Pikseller rastgele ayrılırsa aynı çatının yan yana iki pikseli biri eğitimde, biri testte olur. Model testi "kopya çekerek" geçer. Bu, **Tobler'in coğrafyanın birinci yasasıdır:** yakın şeyler birbirine benzer.

**Söylenecek cümle:** *"Aynı model, aynı veri; sadece test yöntemini değiştirince 4 puan fark çıktı. Piksel bazlı test edilen çalışmaların sonuçları olduğundan iyimser."*

---

### Adım B3 — "Yüksek skor, kötü harita" ⭐ (sunumun en akılda kalıcı slaytı)
**Ne yapıldı:** İlk model (v1, 73 poligon) %92,7 doğruluk verdi. Ama haritada **kuru çimler ve gölgeler "bina"** olmuştu. Eğitim verisine 15 gölge ve 3 büyük çim poligonu eklenip model yeniden eğitildi (v2).

**Görseller (yan yana koy):**

| Görsel | Nasıl okunur |
|---|---|
| `b2_4_kural_vs_rf_v1.png` | **ÖNCE.** Sağ alt panel (RF yakın plan): evlerin arası **kırmızı** (bina), gölgeler de kırmızı. |
| `b2_4_kural_vs_rf.png` | **SONRA.** Aynı yer: çimler **bej** (Diğer), gölgeler **lacivert**. Harita belirgin şekilde düzelmiş. |

Her iki görselde de 3 sütun var: **gerçek görüntü | kural tabanlı (A) | Random Forest (B)**. Üst satır tüm alanı, alt satır yakın planı gösteriyor.

| | v1 | v2 |
|---|---|---|
| Poligon sayısı | 73 | 91 |
| Doğruluk | %92,7 | %91,4 |
| Makro F1 | 0,894 | **0,920** |
| Sınıf dengesizliği | 53 kat | 6 kat |

**Ne anladık:**
- v1'de test skoru yüksekti, çünkü **test seti de gölge içermiyordu.** Model gölgeyi hiç görmediği için bilmiyordu, test de bunu ölçemedi.
- v2'de doğruluk **düştü**, ama model **iyileşti**. Test artık daha zor ve daha gerçekçi.

**Püf noktası:** **Model, ona gösterdiğin dünyayı öğrenir. Göstermediğin şeyi bilmez, üstelik bilmediğini de söylemez.** Skor tek başına yetmez; **haritaya mutlaka gözle bakmak** gerekir.

---

### Adım B4 — Modelin karnesi
**Görseller ve nasıl okunur:**

| Görsel | Nasıl okunur |
|---|---|
| `b2_2_karisiklik_matrisi.png` | Satır = **gerçek** sınıf, sütun = modelin **tahmini**. Köşegen = doğru tahmin oranı. **En büyük hata: Yol → Bina %15** (beton araba yolları ve kaldırımlar çatıya benziyor). Bina → Gölge %5 (gölgedeki çatı yarıları; sorun küçülmüş ama tamamen geçmemiş). |
| `b2_3_oznitelik_onemi.png` | Model hangi bilgiyi ne kadar kullandı. İlk sıralarda parlaklık, **çevredeki ortalama NDVI** ve NDVI var. |

**Ne anladık:**
- **Precision** = "Bina dediklerimin kaçı gerçekten bina?" (yanlış alarm vermemek). **Recall** = "Gerçek binaların kaçını buldum?" (hiçbirini kaçırmamak).
- **Çevreye bakan bir öznitelik** (NDVI_ort_25) en önemlilerden biri: *bir pikselin ne olduğu sadece rengine değil, komşularına da bağlı.*

**Püf noktası:** Öznitelik önemi sıralaması v1 ile v2 arasında **değişti**, çünkü öznitelikler birbiriyle ilişkili (parlaklık zaten R+G+B'den hesaplanıyor). Bu sıralamayı kesin bir gerçek gibi değil, bir **ipucu** gibi sunmak gerekir.

---

### Adım B5 — RF sonucunu vektöre çevirmek
**Ne yapıldı:** RF sınıf haritası Bölüm A'daki **aynı** temizleme ve vektörleştirme adımlarından geçirildi. Sadece sınıflandırıcı değiştiği için karşılaştırma adil. Scriptlere bir "yöntem" parametresi eklendi (`kural` / `rf` / `sam`).

**Görseller ve nasıl okunur:**

| Görsel | Nasıl okunur |
|---|---|
| `a4_2_sonuc_rf.png` | RF'den gelen bina sınırları (sol) ve yol maskesi (sağ). Yol ağı Bölüm A'ya göre çok daha **sürekli**; koyu asfalt yollar da var. |
| `a6_2_harita_rf.png` | RF ile üretilen nihai harita: 894 bina, 7,5 km yol. |

**Ne anladık:**
- Yol uzunluğu 6,4 → 7,5 km, medyan yol genişliği **4,7 → 8,3 m** (gerçeğe daha yakın).
- **Beklenmedik sorun:** Bölüm A'daki şekil filtresi ("uzun ve dağınık = yol") RF'de **bitişik ev sıralarını yola çevirdi** (731 bina, 10,9 km sahte yol). Filtre kapatılınca düzeldi (894 bina, 7,5 km).

**Püf noktası:** **Bir yönteme göre ayarlanmış bir düzeltme, başka bir yöntemde zarar verebilir.** Her yeni girdide ara ürünlere gözle bakmak bu yüzden şart.

---

## BÖLÜM C — DERİN ÖĞRENME (SAM)

### Adım C1 — Kavram: Temel model ve hibrit yöntem
**Ne yapıldı:** Meta'nın **Segment Anything Model (SAM)** modeli kullanıldı. **Model eğitilmedi**, hazır ağırlıkları indirip sadece kullanıldı (çıkarım).

**Kavram slaydı önerisi:**

| | Random Forest | Derin öğrenme (SAM) |
|---|---|---|
| Öznitelikler | **Biz tasarladık** (NDVI, doku…) | **Model kendisi öğrendi** |
| Eğitim | 91 poligon, 3 saniye | Meta: 11 milyon görüntü, 1,1 milyar maske, aylarca GPU |
| Bizim yaptığımız | Eğittik | **Sadece kullandık** (~5 dk, CPU) |

- **SAM'in sınırı:** Sınıf bilmiyor. "Bu bina" demez, sadece "bu bir nesne, sınırı burası" der.
- **Çözüm, hibrit yöntem:**
```
Random Forest  →  "Burada bir bina var"   (konum + kutu)
SAM            →  "Sınırı tam olarak bu"   (keskin maske)
```

**Söylenecek cümle:** *"CBS yazılımı yazmak yerine QGIS'i indirip kullanmak gibi: başkasının milyonlarca görüntüyle eğittiği modeli kendi dizüstü bilgisayarımızda 5 dakikada kullandık."*

---

### Adım C2 — RF + SAM sonucu
**Ne yapıldı:** RF'nin bulduğu 894 binanın her biri için bir **kutu** ve binanın içinde bir **nokta** SAM'e "istem" (prompt) olarak verildi. Görüntü 16 parçada işlendi.

**Görseller ve nasıl okunur:**

| Görsel | Nasıl okunur |
|---|---|
| `c1_1_sam_istemler.png` ⭐ | **3 panel.** (1) İstem: sarı = RF binası, kesikli camgöbeği = kutu, pembe yıldız = nokta. (2) SAM'in maskeleri: her bina ayrı renk, kenarları keskin. (3) Karşılaştırma: sarı (RF) yamuk ve taşkın, **kırmızı (SAM) çatı kenarına oturuyor.** |
| `c1_2_sam_skorlar.png` | SAM'in her maske için verdiği kendi kalite skorunun dağılımı. Kırmızı kesikli çizgi (0,80) eşik; solundakiler reddedildi. |
| `a5_2_binalar_sam.png` | RF + SAM ile nihai binalar: 687 bina, **%22'si dikdörtgen** (RF'de %5). |

**Ne anladık:**
- **İstem tasarımı (prompt engineering):** İlk denemede 232 bina reddedildi ve bazıları gerçek evdi. Sebep: RF iki bitişik evi tek poligonda birleştirmişti ve kutu iki evi kapsıyordu. Kutu yerine **sadece noktayla** sorulunca 68 ev kurtarıldı. *Aynı modele farklı soru sormak farklı sonuç veriyor.*
- **Beklenmedik bonus:** RF'nin otoyol ve ağaç kenarında bulduğu sahte binaların çoğu SAM tarafından reddedildi. SAM orada belirgin bir nesne bulamadı.

**Püf noktası:** SAM, RF'nin **hiç bulamadığı** bir binayı bulamaz, çünkü istem RF'den geliyor. Hibrit yöntemin kalitesi zincirin ilk halkasına bağlı.

---

## KARŞILAŞTIRMA VE KAPANIŞ

### Slayt — Üç yöntem yan yana ⭐ (tezin ana görseli)
**Görsel:** `b3_1_vektor_karsilastirma.png`
**Nasıl okunur:** 3 sütun = 3 yöntem (Kural | RF | RF+SAM). Üst satır tüm alanı gösteriyor; camgöbeği kutular yakın plan alanları. **Yakın plan 1** (yoğun yerleşim): sınırların kalitesi. Kural eksik, RF taşkın ve yamuk, SAM düzgün. **Yakın plan 2** (otoyol): RF otoyol kenarını bina sanmış, SAM bunların çoğunu elemiş.

| | Kural (A) | RF (B) | RF + SAM (C) |
|---|---|---|---|
| Bina sayısı | 716 | 894 | 687 |
| Toplam bina alanı | 10,7 ha | 18,3 ha | 14,8 ha |
| Dikdörtgen bina | %15 | %5 | **%22** |
| Yol | 6,4 km | 7,5 km | (RF'den) |
| Medyan yol genişliği | 4,7 m | **8,3 m** | (RF'den) |
| Hazırlık | Eşikleri elle ayarlamak | 91 poligon çizmek | + 600 MB kurulum |
| Süre | Saniyeler | ~30 sn | + ~5 dk |
| Açıklanabilirlik | Yüksek | Orta | Düşük (kara kutu) |

### Slayt — Yöntemler nerede ayrışıyor?
**Görseller:** `b3_2_bina_uyumu_kural_rf.png`, `b3_2_bina_uyumu_rf_sam.png`
**Nasıl okunur:** **Mor** = iki yöntem de bina dedi. **Mavi** = sadece ilk yöntem bina dedi. **Turuncu** = sadece ikinci yöntem bina dedi.
- Kural ↔ RF: Turuncu "hale" çok belirgin. RF çatıların etrafına fazladan alan ekliyor. Kural binalarının %98'i RF'de de var, ama RF binalarının sadece %73'ü kuralda.
- RF ↔ SAM: SAM bu haleyi kırpıyor.

**Püf noktası:** ⚠️ **Bu karşılaştırma bir doğruluk ölçümü değil.** Yöntemlerin birbirine göre durumunu gösteriyor. "Hangisi daha doğru?" sorusunu ancak bir **referans veriyle** cevaplayabiliriz (ör. Microsoft Building Footprints). Bunu sunumda kendin söylersen jüriden gelecek bir soruyu önceden cevaplamış olursun.

### Slayt — Sonuçlar
1. **Makine öğrenmesi**, kuralların kaçırdığı gölgeli çatıları ve koyu asfaltı buldu. Yol genişliği gerçeğe yaklaştı.
2. **Poligon bazlı test**, uzamsal sızıntıyı önleyerek daha **gerçekçi** bir başarı ölçüsü verdi (~4 puan fark).
3. **Eğitim verisinin kalitesi** model seçiminden daha belirleyici çıktı. 18 poligon eklemek haritayı kökten değiştirdi.
4. **Hibrit RF + SAM**, eğitim yapmadan ve GPU olmadan en düzgün bina sınırlarını verdi.

### Slayt — Sınırlar ve gelecek çalışma
**Sınırlar:**
- Doğruluk henüz referans veriyle ölçülmedi.
- Eğitim ve test aynı görüntüden. Başka bir şehirde veya tarihte denenmedi (genellenebilirlik).
- SAM, RF'nin bulamadığı binayı bulamaz. Birleşik RF poligonlarında iki evden biri kaybolabiliyor.
- Yollar için derin öğrenme kullanılmadı.

**Gelecek çalışma:**
- Microsoft Building Footprints ile precision, recall ve IoU (PostGIS'te SQL ile)
- Metinle istem ("building" yazarak) çalışan SAM türevleri (LangSAM)
- GPU ile bir U-Net modelinin ince ayarı
- NDVI'nın katkısını ölçmek (NDVI'lı ve NDVI'sız RF karşılaştırması)

---

## Jüriden gelebilecek sorular ve kısa cevaplar

| Soru | Kısa cevap |
|---|---|
| "Doğruluğunuz ne?" | RF için poligon bazlı testte %91,4 doğruluk, 0,92 makro F1. Vektör düzeyinde referans veriyle ölçüm henüz yapılmadı; bir sonraki adım bu. |
| "Neden piksel bazlı değil, poligon bazlı test?" | Uzamsal otokorelasyon. Piksel bazlı test aynı çatının komşu piksellerini hem eğitimde hem testte kullanır. Bunun skoru ~4 puan şişirdiğini ölçtük. |
| "Neden derin öğrenme modelini kendiniz eğitmediniz?" | GPU yok ve milyonlarca etiketli örnek gerekir. Bunun yerine önceden eğitilmiş bir temel model kullandık (zero-shot). Bu da günümüzde geçerli bir yaklaşım. |
| "SAM tek başına neden yetmez?" | Sınıf bilmiyor. Çatıyı, arabayı, ağacı aynı şekilde keser. "Nerede bina var" bilgisini RF'den verdik. |
| "Neden Random Forest?" | Az veriyle çalışıyor, hızlı, öznitelik önemini gösteriyor ve uzaktan algılamada standart bir karşılaştırma yöntemi. |
| "Test skoru düştü ama 'iyileşti' diyorsunuz?" | v2'nin test seti gölgeleri de içeriyor, yani daha zor. Makro F1 arttı ve harita gözle belirgin şekilde düzeldi. |
| "Sonuçlarınız başka bölgede çalışır mı?" | Denenmedi; bu bir sınırlılık. Kural eşikleri büyük olasılıkla çalışmaz. RF yeni eğitim örnekleri ister. SAM genel bir model olduğu için en taşınabilir olanı. |
| "Neden QGIS değil de Python?" | Tekrarlanabilirlik: Her adım bir script, her parametre yazılı. Bütün süreç tek komutla yeniden üretilebilir ve GitHub'da sürüm kontrolü altında. |

---

## Görsel envanteri (hepsi tek tabloda)

⭐ = sunumda mutlaka kullan · ○ = yedek / ek slayt

| Dosya | Adım | Tek cümlelik mesaj | |
|---|---|---|---|
| `a2_1_rgb_ve_yalanci_renk.png` | A2 | Yalancı renkte bitki kırmızı; NIR bitkiyi bir anda ayırıyor | ⭐ |
| `a2_2_bantlar.png` | A2 | R, G, B birbirine benzer; NIR farklı bir resim çiziyor | ○ |
| `a2_3_histogramlar.png` | A2 | NIR'in iki tepesi: çatı/gölge ve bitki | ○ |
| `a2_4_yakin_plan.png` | A2 | Ölçek: ev ~50×40 piksel | ○ |
| `a3_1_siniflandirma.png` | A3 | Kural tabanlı sınıf haritası | ○ |
| `a3_2_yakin_plan.png` | A3 | Kuralların hataları: gölgeli çatı "su", çimde "yol" benekleri | ⭐ |
| `a4_1_bina_adimlar.png` | A4 | Temizliğin 6 adımı: benekli maskeden ayrı ayrı binalara | ⭐ |
| `a4_2_sonuc.png` | A4 | Kural yöntemiyle bina sınırları ve yol maskesi | ○ |
| `a5_1_vektorlestirme_adimlari.png` | A5 | 166 köşeli merdivenden 12 köşeli binaya | ⭐ |
| `a5_2_binalar.png` | A5 | Kural yöntemiyle 716 bina | ○ |
| `a6_1_iskelet_adimlari.png` | A6 | Yol maskesinden budanmış orta hatta | ⭐ |
| `a6_2_harita.png` | A6 | Bölüm A'nın nihai haritası | ⭐ |
| `b1_1_egitim_haritasi.png` | B1 | 91 eğitim poligonu | ⭐ |
| `b1_2_sinif_istatistik.png` | B1 | Bina ve yol R–NIR uzayında iç içe: ML'e neden ihtiyaç var | ⭐ |
| `b1_2_sinif_istatistik_v1.png` | B1 | İlk veri: "Diğer" sınıfı çok küçük | ○ |
| `b2_1_egitim_test_bolme.png` | B2 | Poligon bazlı eğitim/test ayrımı | ⭐ |
| `b2_2_karisiklik_matrisi.png` | B4 | En büyük karışıklık: yol → bina %15 | ⭐ |
| `b2_3_oznitelik_onemi.png` | B4 | Çevreye bakan öznitelikler önemli | ○ |
| `b2_4_kural_vs_rf_v1.png` | B3 | **Önce:** yüksek skor, kötü harita | ⭐ |
| `b2_4_kural_vs_rf.png` | B3 | **Sonra:** veri düzelince harita düzeldi | ⭐ |
| `a4_2_sonuc_rf.png` | B5 | RF ile daha sürekli yol ağı | ○ |
| `a6_2_harita_rf.png` | B5 | RF nihai haritası | ○ |
| `c1_1_sam_istemler.png` | C2 | İstem → maske; SAM sınırları çatıya oturuyor | ⭐ |
| `c1_2_sam_skorlar.png` | C2 | SAM'in kendi kalite skoru ve eşik | ○ |
| `a5_2_binalar_sam.png` | C2 | RF + SAM ile 687 bina, %22 dikdörtgen | ○ |
| `b3_1_vektor_karsilastirma.png` | Karşılaştırma | **Tezin ana görseli:** üç yöntem yan yana | ⭐ |
| `b3_2_bina_uyumu_kural_rf.png` | Karşılaştırma | RF'nin çatı etrafındaki "halesi" | ⭐ |
| `b3_2_bina_uyumu_rf_sam.png` | Karşılaştırma | SAM haleyi kırpıyor | ○ |

Sunumda kullanılmayacak, yalnızca çalışma sırasında üretilmiş dosyalar: `*_v1.png` (yukarıda işaretlenenler hariç), `a*_rf.png` / `a*_sam.png` (ara adım görselleri), `onizleme_v1.png`.

---

## Önerilen slayt sırası (özet)

| # | Slayt | Görsel |
|---|---|---|
| 1 | Amaç ve problem | — |
| 2 | Veri ve çalışma alanı | `a2_1` |
| 3 | Genel akış şeması | Bu dosyanın başındaki şema |
| 4 | A: Kural tabanlı sınıflandırma ve hataları | `a3_2` |
| 5 | A: Temizleme | `a4_1` |
| 6 | A: Raster → vektör (bina) | `a5_1` |
| 7 | A: Raster → vektör (yol) | `a6_1` |
| 8 | A: Sonuç ve sınırlar | `a6_2` + hata tablosu |
| 9 | B: Neden ML? Eğitim verisi | `b1_1` + `b1_2` (c paneli) |
| 10 | B: Random Forest kavramı + uzamsal sızıntı | `b2_1` + tablo |
| 11 | B: Yüksek skor, kötü harita (önce/sonra) | `b2_4_v1` ↔ `b2_4` |
| 12 | B: Modelin karnesi | `b2_2` |
| 13 | C: Derin öğrenme kavramı, temel model, hibrit | Kavram tablosu |
| 14 | C: RF + SAM | `c1_1` |
| 15 | Üç yöntem yan yana | `b3_1` + karşılaştırma tablosu |
| 16 | Yöntemler nerede ayrışıyor? | `b3_2_bina_uyumu_kural_rf` |
| 17 | Sonuçlar | — |
| 18 | Sınırlar ve gelecek çalışma | — |
