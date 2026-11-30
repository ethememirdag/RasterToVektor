"""
duzenle.py  -  Bina poligonlarini DIK ACILI ve SADE yapan ortak fonksiyonlar
============================================================================
05_'teki eski yontem: poligon dikdortgene (minimum_rotated_rectangle) yeterince
benziyorsa (IoU >= 0,80) dikdortgen yap, benzemiyorsa oldugu gibi birak.
Sorun: L, T bicimli evler "karmasik" kaliyor -> egri bugru kenarlar, dik aci yok.

Yeni yontem (ortogonallestirme), her poligon icin:
  1. BASKIN YON: Kenarlarin acilarini 90 dereceye gore katla (mod 90), kenar
     uzunluguyla agirliklandirip ortalamasini al -> binanin "ana ekseni" (teta).
  2. DONDUR: Poligonu -teta dondur -> bina artik yatay/dikey hizali.
  3. YAPIS: Her kenari yatay ya da dikey olarak siniflandir; ardisik ayni tip
     kenarlari birlestir; yatay kenarin y'si, dikey kenarin x'i = agirlikli ortalama.
     Komsu yatay-dikey cizgilerin kesisimleri yeni koseler -> sadece 90 derece.
  4. TEMIZLE: Kucuk basamaklari (< 2*d) "mitre" tamponla sil:
     buffer(+d).buffer(-2d).buffer(+d) -- eksene hizali poligonda mitre birlesim
     dik aciyi bozmaz (morfolojik kapama + acma).
  5. GERI DONDUR: +teta.
  6. GUVENLIK: Sonuc orijinale benzemiyorsa (IoU < IOU_MIN) eski sonucu kullan.

KAVRAMLAR
---------
* Baskin yon: 4*teta hilesi -- 0, 90, 180, 270 derece ayni "yon" sayilsin diye
  acilari 4 ile carpip dairesel ortalama aliyoruz, sonra 4'e boluyoruz.
* Mitre birlesim (join_style="mitre"): Tampon koseleri sivri kalir (yuvarlanmaz).
  Varsayilan "round" kose yuvarlar -> dik aci kaybolur.
* Morfolojik kapama/acma: A4'te raster uzerinde yaptik; burada ayni fikri vektorde
  buffer ile yapiyoruz.

ARAC REHBERI (Python  ->  SQL/PostGIS  ->  QGIS)
------------------------------------------------
* shapely.affinity.rotate(g, aci, origin)  -> ST_Rotate(geom, rad, origin)
                                            -> QGIS: Rotate (Processing)
* g.buffer(d, join_style="mitre")          -> ST_Buffer(geom, d, 'join=mitre')
                                            -> QGIS: Buffer (Join style: Miter)
* g.simplify(tol)                          -> ST_SimplifyPreserveTopology(geom, tol)
* g.minimum_rotated_rectangle               -> ST_OrientedEnvelope(geom)
* QGIS'te hazir benzeri: Processing > "Orthogonalize" (aci toleransli, iteratif)
"""
import numpy as np
from shapely.affinity import rotate
from shapely.geometry import Polygon, MultiPolygon

IOU_MIN = 0.70      # duzenlenmis poligon orijinalle en az bu kadar ortusmeli


def iou(a, b):
    u = a.union(b).area
    return a.intersection(b).area / u if u > 0 else 0.0


def baskin_yon(g) -> float:
    """Kenar uzunluguyla agirlikli baskin yon (derece, 0-90)."""
    p = np.asarray(g.exterior.coords)
    d = np.diff(p, axis=0)                                # kenar vektorleri
    uz = np.hypot(d[:, 0], d[:, 1])                       # kenar uzunluklari
    aci = np.arctan2(d[:, 1], d[:, 0])                    # radyan
    # 4*aci: 90 derece farkli yonler ayni noktaya duser (dik kenarlar "ayni yon")
    x = (uz * np.cos(4 * aci)).sum(); y = (uz * np.sin(4 * aci)).sum()
    return np.degrees(np.arctan2(y, x) / 4)


def _halka_yapistir(p):
    """Eksene yaklasik hizali halkayi tam eksene hizali yap. p: (n,2), kapali degil."""
    d = np.diff(np.vstack([p, p[:1]]), axis=0)
    yatay = np.abs(d[:, 0]) >= np.abs(d[:, 1])            # kenar daha cok yatay mi?
    uz = np.hypot(d[:, 0], d[:, 1])
    orta = (p + np.vstack([p[1:], p[:1]])) / 2            # kenar orta noktasi
    # Ardisik ayni tip kenarlari grupla (dairesel: son grup ilkine eklenebilir)
    bas = int(np.argmax(yatay != np.roll(yatay, 1))) if (yatay != yatay[0]).any() else None
    if bas is None:
        return None                                       # hepsi ayni tip: bozuk sekil
    sira = np.roll(np.arange(len(p)), -bas)
    gruplar = []
    for i in sira:
        if gruplar and gruplar[-1][0] == yatay[i]:
            gruplar[-1][1].append(i)
        else:
            gruplar.append([yatay[i], [i]])
    if len(gruplar) < 4 or len(gruplar) % 2:
        return None
    # Her grubun sabit koordinati: yatay -> y, dikey -> x (uzunluk agirlikli)
    deger = []
    for tip, idx in gruplar:
        w = uz[idx] + 1e-9
        deger.append(np.average(orta[idx, 1 if tip else 0], weights=w))
    koseler = []
    for k in range(len(gruplar)):
        t1, v1 = gruplar[k][0], deger[k]
        v2 = deger[(k + 1) % len(gruplar)]
        koseler.append((v2, v1) if t1 else (v1, v2))      # yatay(y=v1) x dikey(x=v2)
    return koseler


def ortogonallestir(g, tampon=0.6, sade_tol=0.75):
    """Tek poligonu dik acili hale getir. Basarisizsa None dondurur."""
    if isinstance(g, MultiPolygon):
        g = max(g.geoms, key=lambda x: x.area)
    g = g.simplify(sade_tol, preserve_topology=True)
    if g.is_empty or g.area <= 0:
        return None
    teta = baskin_yon(g)
    merkez = g.centroid
    q = rotate(g, -teta, origin=merkez)                   # eksene hizala
    p = np.asarray(q.exterior.coords)[:-1]
    k = _halka_yapistir(p)
    if k is None:
        return None
    r = Polygon(k).buffer(0)
    if r.is_empty:
        return None
    # Kucuk basamaklari sil (kapama + acma, mitre = koseler sivri kalir)
    r2 = r.buffer(tampon, join_style="mitre").buffer(-2 * tampon, join_style="mitre") \
          .buffer(tampon, join_style="mitre")
    if not r2.is_empty and r2.area > 0.5 * r.area:
        r = r2
    if isinstance(r, MultiPolygon):
        r = max(r.geoms, key=lambda x: x.area)
    r = Polygon(r.exterior).simplify(0.01)                # delikleri ve dogrusal koseleri at
    return rotate(r, teta, origin=merkez)


def duzenle_seri(geoms, yontem="ortogonal", dikd_iou=0.80):
    """GeoSeries -> (yeni geometri listesi, sekil etiketi listesi).
    yontem='dikdortgen': 05_'in eski kurali.  'ortogonal': yeni kural
    (once dikdortgen dene; olmazsa ortogonallestir; o da olmazsa sade poligon)."""
    yeni, etiket = [], []
    for g in geoms:
        sade = g.simplify(0.75, preserve_topology=True).buffer(0)
        dikd = sade.minimum_rotated_rectangle
        if iou(sade, dikd) >= dikd_iou:
            yeni.append(dikd); etiket.append("dikdortgen"); continue
        if yontem == "ortogonal":
            o = ortogonallestir(g)
            if o is not None and o.is_valid and iou(o, g) >= IOU_MIN:
                yeni.append(o); etiket.append("ortogonal"); continue
        yeni.append(sade); etiket.append("karmasik")
    return yeni, etiket
