"""
olcum.py  -  Bolum D: bina dogrulugu icin ORTAK olcum fonksiyonlari
====================================================================
Bu dosya tek basina calistirilmaz. 11_ ve sonraki scriptler buradan fonksiyon
alir (import). Boylece "olcum cetveli" her yerde AYNI olur: once/sonra
karsilastirmalari adil kalir.

KAVRAMLAR
---------
* Referans (ground truth): Dogru kabul ettigimiz bina poligonlari. Burada
  Microsoft Building Footprints (MS). Kusursuz degil, o yuzden gorselle de bakariz.
* IoU (Intersection over Union, Jaccard): iki poligonun
      kesisim alani / birlesim alani.   1 = birebir ayni, 0 = hic degmiyor.
* Nesne eslesmesi: Her tahmin binasini EN FAZLA bir referans binasiyla esleriz
  (bire bir). IoU >= 0,5 ise "dogru bulunmus bina" (TP = true positive).
    - FP (false positive): eslesmeyen tahmin  -> olmayan bina cizmisiz
    - FN (false negative): eslesmeyen referans -> var olan binayi kacirmisiz
* Precision (kesinlik) = TP / tahmin sayisi  -> "cizdiklerimin yuzde kaci dogru?"
* Recall (duyarlilik)  = TP / referans sayisi -> "gercek binalarin yuzde kacini buldum?"
* F1 = 2PR/(P+R): ikisinin harmonik ortalamasi, tek sayilik ozet.
* Alan IoU: Tek tek binalari bosver; TUM tahmin alani ile TUM referans alani
  ne kadar ortusuyor? (Piksel bazli dogruluk gibi dusun.)
* Duzgunluk (bizim basari olcutumuz "dik acili, sade"):
    - kose sayisi (medyan): sade poligon = az kose
    - dik aci orani: kose acilarinin yuzde kaci 90 +- 10 derece
    - dikdortgensellik: alan / en kucuk donmus dikdortgen alani (1 = tam dikdortgen)

ARAC REHBERI (Python  ->  SQL/PostGIS  ->  QGIS)
------------------------------------------------
* gpd.sjoin(a, b, predicate="intersects")
      -> SELECT ... FROM a JOIN b ON ST_Intersects(a.geom, b.geom)
      -> QGIS: Join attributes by location
* geom.intersection(g).area / geom.union(g).area
      -> ST_Area(ST_Intersection(a,b)) / ST_Area(ST_Union(a,b))
* union_all()  -> ST_Union(geom) (toplu)   -> QGIS: Dissolve
* minimum_rotated_rectangle -> ST_OrientedEnvelope -> QGIS: Oriented minimum bounding box
* geom.exterior.coords -> ST_DumpPoints(ST_ExteriorRing(geom)) -> QGIS: Extract vertices
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

ROOT = Path(__file__).resolve().parent.parent
REF = ROOT / "data" / "referans" / "ms_binalar.gpkg"
IOU_ESIK = 0.5   # nesne eslesmesi icin literaturdeki standart esik (SpaceNet de 0,5)


def eslestir(tahmin: gpd.GeoDataFrame, referans: gpd.GeoDataFrame, esik=IOU_ESIK):
    """Bire bir (greedy) eslesme. Donus: (tp_sayisi, eslesen_iou_listesi,
    tahmin_eslesti_mi dizisi, referans_eslesti_mi dizisi)."""
    t = tahmin.reset_index(drop=True)            # 0..n-1 sira numarasi olsun
    r = referans.reset_index(drop=True)
    # 1) Aday ciftler: kesisen her (tahmin, referans) cifti  -> SQL'deki JOIN
    ciftler = gpd.sjoin(t[["geometry"]], r[["geometry"]], predicate="intersects")
    ti = ciftler.index.to_numpy()                # tahmin sira no
    ri = ciftler["index_right"].to_numpy()       # referans sira no
    # 2) Her cift icin IoU hesapla
    tg, rg = t.geometry.values, r.geometry.values
    kesisim = np.array([tg[a].intersection(rg[b]).area for a, b in zip(ti, ri)])
    birlesim = t.area.values[ti] + r.area.values[ri] - kesisim   # |A|+|B|-|A∩B|
    iou = kesisim / np.maximum(birlesim, 1e-9)
    # 3) Greedy: en yuksek IoU'dan baslayarak, ikisi de bossa esle
    t_ok = np.zeros(len(t), bool)
    r_ok = np.zeros(len(r), bool)
    eslesen = []
    for k in np.argsort(-iou):                   # buyukten kucuge
        if iou[k] < esik:
            break                                # kalanlar zaten esigin altinda
        a, b = ti[k], ri[k]
        if not t_ok[a] and not r_ok[b]:
            t_ok[a] = r_ok[b] = True
            eslesen.append(iou[k])
    return len(eslesen), eslesen, t_ok, r_ok


def kose_acilari(geom):
    """Dis halkadaki her kosenin ic acisi (derece). MultiPolygon ise en buyuk parca."""
    if geom.geom_type == "MultiPolygon":
        geom = max(geom.geoms, key=lambda g: g.area)
    p = np.asarray(geom.exterior.coords)[:-1]    # son nokta = ilk nokta, at
    if len(p) < 3:
        return np.array([])
    onceki = np.roll(p, 1, axis=0) - p           # koseden onceki noktaya vektor
    sonraki = np.roll(p, -1, axis=0) - p         # koseden sonraki noktaya vektor
    cos = (onceki * sonraki).sum(1) / (
        np.linalg.norm(onceki, axis=1) * np.linalg.norm(sonraki, axis=1) + 1e-9)
    return np.degrees(np.arccos(np.clip(cos, -1, 1)))


def duzgunluk(gdf: gpd.GeoDataFrame) -> dict:
    """Basari olcutu 'dik acili, sade' icin uc sayi."""
    if len(gdf) == 0:
        return {"kose_medyan": np.nan, "dik_aci_orani": np.nan, "dikdortgensellik": np.nan}
    koseler = gdf.geometry.apply(lambda g: len(kose_acilari(g)))
    acilar = np.concatenate([kose_acilari(g) for g in gdf.geometry])
    dik = np.mean(np.abs(acilar - 90) <= 10) if len(acilar) else np.nan
    dikd = (gdf.area / gdf.geometry.minimum_rotated_rectangle().area).median()
    return {"kose_medyan": float(koseler.median()),
            "dik_aci_orani": float(dik),
            "dikdortgensellik": float(dikd)}


def olc(tahmin: gpd.GeoDataFrame, referans: gpd.GeoDataFrame, etiket="") -> dict:
    """Bir bina katmanini referansa gore olc; tek satirlik sozluk dondurur."""
    tp, ious, _, _ = eslestir(tahmin, referans)
    p = tp / max(len(tahmin), 1)
    r = tp / max(len(referans), 1)
    f1 = 2 * p * r / max(p + r, 1e-9)
    # Alan IoU: once herkesi tek parcada eritiyoruz (ST_Union / Dissolve)
    T, R = tahmin.union_all(), referans.union_all()
    kes = T.intersection(R).area
    alan_iou = kes / T.union(R).area
    sonuc = {"etiket": etiket, "tahmin_n": len(tahmin), "referans_n": len(referans),
             "TP": tp, "precision": p, "recall": r, "F1": f1,
             "eslesen_iou_ort": float(np.mean(ious)) if ious else np.nan,
             "alan_IoU": alan_iou,
             "alan_kapsama": kes / R.area,     # referans alaninin ne kadarini ortuyoruz
             }
    sonuc.update(duzgunluk(tahmin))
    return sonuc


def kaydet(satirlar, yol):
    """Metrikleri CSV'ye EKLER (ayni etiket varsa gunceller) -> once/sonra tarihcesi."""
    yeni = pd.DataFrame(satirlar)
    if yol.exists():
        eski = pd.read_csv(yol)
        eski = eski[~eski.etiket.isin(yeni.etiket)]
        yeni = pd.concat([eski, yeni], ignore_index=True)
    yeni.to_csv(yol, index=False, float_format="%.4f")
    return yeni


def referans_oku(kaydir=True) -> gpd.GeoDataFrame:
    """MS referansini oku: < 10 m2 kirintilari at, 11_'in buldugu kaymayi uygula.
    SQL: SELECT ST_Translate(geom, dx, dy) FROM ms_binalar WHERE ST_Area(geom) >= 10"""
    ref = gpd.read_file(REF, layer="ms_binalar")
    ref = ref[ref.area >= 10].reset_index(drop=True)
    k = REF.parent / "kayma.json"
    if kaydir and k.exists():
        d = json.loads(k.read_text())
        ref["geometry"] = ref.geometry.translate(d["dx"], d["dy"])
    return ref
