# RasterToVektor — Claude için proje notu

Yüksek lisans tezi: NAIP hava görüntüsünden (0,3 m, R-G-B-NIR, EPSG:26917) binaları poligon, yolları çizgi olarak çıkarmak. Üç yöntem karşılaştırılıyor: kural tabanlı (A), Random Forest (B), RF istemli SAM (C).

## Kullanıcı ve çalışma tarzı
- Kullanıcı CBS uzmanı, SQL/PostGIS'i iyi biliyor, Python'da orta seviyenin biraz altında. **Türkçe yaz.**
- Kod istendiğinde: tam çalışan, bol yorumlu kod ver. Dosyanın başında **KAVRAMLAR** ve **ARAÇ REHBERİ** (kullanılan her araç + SQL/PostGIS/QGIS karşılığı) olsun, satırların yanında ne/neden açıklaması olsun. Ardından anlama soruları sor. Boşluk doldurma alıştırması verme.
- Her adımda sunumda kullanılabilecek görsel üret (`outputs/figures/`, önek: a_/b_/c_ = bölüm).
- Kullanıcı commit/push işlemlerini PyCharm'dan yapar.
- Token tasarrufu önemli: gereksiz dosya ve görsel okuma yapma; özet ve durum için önce aşağıdaki dokümanlara bak.

## Çalıştırma
- Python: `.venv\Scripts\python.exe` (3.13). Kurulum: `requirements.txt` (PyTorch CPU notu içinde).
- Scriptler `src/` içinde, numara sırasıyla çalışır. `04`, `05`, `06` bir yöntem parametresi alır: `kural` | `rf` | `sam` (varsayılan `rf`). `sam` için 04 atlanır (`10_sam_bina.py` → `05 sam`).
- Çıktılar yönteme göre ayrılır: `data/processed/<yontem>/`, `outputs/vectors/<yontem>/`. Modeller `models/` altında (gitignore).
- Eğitim etiketleri: `data/egitim/egitim.gpkg` (katman `egitim`, alan `sinif` 0–4: Diğer, Bitki, Bina, Gölge/su, Yol).

## Durum (2026-11-30)
- Tamamlandı: A1–A6, B1–B3 (`07`, `08`, `09`), C1 (`10`, SAM ViT-B, CPU ~5 dk).
- Dokümanlar: `outputs/ANLATIM_Bolum_A.md`, `outputs/ANLATIM_Bolum_B.md` (sonunda 30 soruluk test; kullanıcı henüz cevaplamadı), `outputs/SUNUM_ALTLIGI.md` (adım → görsel → ne anlatıyor).
- Sıradaki (isteğe bağlı): **Bölüm D** — Microsoft Building Footprints ile precision/recall/IoU (tercihen PostGIS SQL ile), **Bölüm E** — NDVI etkisi (NDVI'lı ve NDVI'sız RF).
