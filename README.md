# RasterToVektor — NAIP Görüntüsünden Bina ve Yol Çıkarımı

Yüksek lisans tez çalışması: Python ile yüksek çözünürlüklü hava görüntüsünden (NAIP) binaları **poligon**, yolları **çizgi** olarak otomatik çıkarmak. Sonuç klasik yöntemler, makine öğrenmesi (ML) ve derin öğrenme (DL) ile karşılaştırılacak.

**Veri:** NAIP `M_3408049_SE_17_030_20250601`, 2025-06-01, 0.3 m, 4 bant (R, G, B, NIR), EPSG:26917 (NAD83 / UTM 17N)
**Alan:** 34.1587–34.1657 K, 80.8910–80.9004 B (Güney Karolina), yaklaşık 870 × 780 m, 2891 × 2590 piksel

## Klasör yapısı

```
RasterToVektor/
├── README.md            ← bu dosya: projenin özeti ve yol haritası
├── requirements.txt     ← gerekli kütüphaneler
├── .gitignore           ← GitHub'a gönderilmeyecek dosyalar
├── src/                 ← Python scriptleri, numaralı ve çalışma sırasıyla
│   └── 01_naip_indir.py
├── data/
│   ├── raw/             ← ham veri (indirilen görüntü). Elle DEĞİŞTİRİLMEZ
│   └── processed/       ← ara ürünler (maskeler, sınıflandırma rasterları)
├── outputs/
│   ├── figures/         ← tez ve sunum görselleri (PNG)
│   └── vectors/         ← nihai vektör çıktılar (GeoPackage)
└── notebooks/           ← denemeler / keşif (Jupyter)
```

**Kurallar:** Ham veri hiç değiştirilmez. Her adım bir script olur ve girdisini bir klasörden okuyup çıktısını sonraki klasöre yazar. Büyük veri GitHub'a gitmez. `01_naip_indir.py` çalıştırılınca veri yeniden üretilir.

## Kurulum (PyCharm)
1. PyCharm → **Open** → bu klasörü seç
2. Settings → Project → **Python Interpreter** → Add Interpreter → **Virtualenv** → Base: Python 3.13 → konum: `.venv`
3. PyCharm terminalinde: `python -m pip install -r requirements.txt`. Bölüm C için `requirements.txt` içindeki PyTorch notuna bak.
4. `src/01_naip_indir.py` → sağ tık → **Run**

---

## Yol haritası

### Bölüm A — Raster → Vektör (önce çalışan bir sonuç)
| # | Script | Ne yapılır | Neden |
|---|---|---|---|
| A1 | `01_naip_indir.py` ✅ | STAC araması yapılır, COG'dan sadece AOI penceresi okunur | Büyük karonun tamamı indirilmez. Bugün sektör standardı bu |
| A2 | `02_veri_tanima.py` ✅ | Bant istatistikleri, histogramlar, RGB/NIR görselleri | Eşik değerlerini tahmin ederek değil, veriye bakarak seçmek için |
| A3 | `03_kural_siniflandirma.py` ✅ | Parlaklık, renk ve doku eşikleriyle bina / yol / bitki / diğer maskesi | En basit, tamamen açıklanabilir temel yöntem (baseline) |
| A4 | `04_maske_temizleme.py` ✅ | Morfoloji: açma/kapama, küçük nesne silme, delik doldurma | Gürültülü maske binlerce anlamsız minik poligon üretir |
| A5 | `05_bina_vektor.py` ✅ | `rasterio.features.shapes` → poligon, ardından alan filtresi, sadeleştirme, dikdörtgenleştirme | Bina bir **alandır** |
| A6 | `06_yol_vektor.py` ✅ | `skeletonize` → orta hat → `LineString` | Yol bir **ağdır**. Poligon değil, orta hat çizgisi gerekir |
| A7 | → `outputs/vectors/` ✅ | `binalar.gpkg`, `yollar.gpkg` | **İlk somut vektör çıktı** |

> Bölüm B'den itibaren 04–06 scriptleri bir **yöntem parametresi** alır: `kural`, `rf` veya `sam`
> (PyCharm: Run → Edit Configurations → Script parameters). Her yöntem kendi alt klasörüne yazar:
> `data/processed/<yontem>/`, `outputs/vectors/<yontem>/`. Ayrıntılı anlatım: `outputs/ANLATIM_Bolum_B.md`

### Bölüm B — Makine Öğrenmesi (ML)
| # | Script | Ne yapılır | Neden |
|---|---|---|---|
| B1 | `07_egitim_kontrol.py` ✅ | QGIS'te çizilen 91 eğitim poligonunun kontrolü (`data/egitim/egitim.gpkg`) | Çöp girerse çöp çıkar: dengesizlik ve eksik sınıf modeli sessizce bozar |
| B2 | `08_rf_siniflandirma.py` ✅ | 11 öznitelik, **Random Forest**, poligon bazlı test (doğruluk %91,4, makro F1 0,92) | Eşikleri model kendisi öğrenir; poligon bazlı test uzamsal sızıntıyı önler |
| B3 | `04`–`06` `rf` + `09_yontem_karsilastirma.py` ✅ | RF sonucu aynı hattan vektöre çevrilir, yöntemler karşılaştırılır | Sadece sınıflandırıcı değişir, böylece adil bir karşılaştırma olur |

### Bölüm C — Derin Öğrenme (DL)
| # | Script | Ne yapılır | Neden |
|---|---|---|---|
| C1 | `10_sam_bina.py` ✅ + `05` `sam` | **Hibrit RF + SAM:** RF binaları SAM'e istem olur, SAM keskin sınır çizer (CPU, ~5 dk) | Eğitim yapmadan bir temel modelin (foundation model) gücünü kullanmak için |
| C2 | `09_yontem_karsilastirma.py` ✅ | Kural, RF ve RF+SAM karşılaştırması | Tezin ana katkısı bu karşılaştırma |
| C3 | — | (İleri) U-Net ince ayarı / LangSAM metin istemi | GPU gerektirir; gelecek çalışma |

### Bölüm D — Doğruluk değerlendirmesi
- Referans veri: Microsoft Building Footprints ve OpenStreetMap yolları
- Metrikler: IoU, Precision, Recall, F1 (binalar); completeness / correctness (yollar)
- **PostGIS + SQL:** `ST_Intersection`, `ST_Area`, `ST_Buffer` ile metrik hesabı

### Bölüm E — NDVI ve spektral indeksler
- NDVI = (NIR − R) / (NIR + R): NIR bandının bitkiyi neden bu kadar iyi ayırdığı
- NDVI'yı A3 ve B3'e öznitelik olarak ekleyip **önce/sonra** doğruluk farkını ölçmek. Sunumda güçlü bir anlatım noktası olur.
