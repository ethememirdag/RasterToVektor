"""
bina_isleme.py  -  Siniflandirma rasterinden bina poligonuna ORTAK adimlar
=========================================================================
14_ (kural) ve 15_ (RF) ayni adimlari kullansin diye buraya alindi. Adimlar 04_'in
(A4) bina kismi + yeni iki ayar (golge katma, ortogonal duzenleme).
Kavramlar ve arac rehberi icin bkz. 14_kural_iyilestirme.py basligi.

ARAC REHBERI (kisa)
* morphology.closing/opening -> ST_Buffer(+r)/ST_Buffer(-r) zinciri; SAGA Morphological filter
* watershed                  -> SAGA Watershed segmentation
* shapes                     -> ST_DumpAsPolygons; QGIS Polygonize
* dissolve                   -> ST_Union ... GROUP BY; QGIS Dissolve
"""
import geopandas as gpd
import numpy as np
from rasterio.features import shapes
from scipy import ndimage as ndi
from shapely.geometry import shape
from shapely.ops import unary_union
from skimage import feature, measure, morphology, segmentation

import duzenle

PIKSEL_ALAN = 0.09
BINA_KAPAMA_R, BINA_ACMA_R = 2, 3          # 04_ ile ayni
BINA_DELIK_MAX_M2, BINA_MIN_M2 = 20, 30
SERIT_UZUNLUK_M, SERIT_SOLIDITY = 100, 0.6
GOLGE_NIR_R_MAX = -5      # golge parcasinin ortalama NIR-R'si bundan kucukse "bitki degil"
GOLGE_DIKD_TOLERANS = 0.03  # katinca dikdortgensellik en fazla bu kadar dusebilir
GOLGE_ALAN_ORAN_MAX = 1.0   # golge parcasi binanin kendisinden buyuk olamaz
# =============================================================================
# 2) A4 bina maskesi (degismedi) - adim 1-4
# =============================================================================
def a4_maske(bina, sekil_filtresi=True):
    """04_ adim 1-4: kapama, delik doldurma, acma, (kural icin) sekil filtresi."""
    bina = morphology.closing(bina, morphology.disk(BINA_KAPAMA_R))
    bina = morphology.remove_small_holes(bina, max_size=int(BINA_DELIK_MAX_M2 / PIKSEL_ALAN))
    bina = morphology.opening(bina, morphology.disk(BINA_ACMA_R))
    et = measure.label(bina, connectivity=1)
    for p in measure.regionprops(et):            # sekil filtresi: uzun-daginik = asfalt
        if sekil_filtresi and p.axis_major_length * 0.3 > SERIT_UZUNLUK_M and p.solidity < SERIT_SOLIDITY:
            bina[et == p.label] = False
    return bina


def watershed_bol(bina, mesafe_px):
    mesafe = ndi.distance_transform_edt(bina)
    tepe = feature.peak_local_max(mesafe, min_distance=mesafe_px, threshold_abs=4,
                                  labels=measure.label(bina))
    isaret = np.zeros(bina.shape, "int32")
    isaret[tuple(tepe.T)] = np.arange(1, len(tepe) + 1)
    et = segmentation.watershed(-mesafe, isaret, mask=bina)
    et = morphology.remove_small_objects(et, max_size=int(BINA_MIN_M2 / PIKSEL_ALAN))
    return segmentation.relabel_sequential(et)[0]


def golge_kat(bina, sinif, nir_eksi_r):
    """Binaya degen, bitki olmayan ve sekli bozmayan golge parcalarini binaya kat."""
    golge = (sinif == 3) & ~bina
    golge = morphology.opening(golge, morphology.disk(1))       # tek piksel gurultuyu at
    g_et = measure.label(golge, connectivity=1)
    b_et = measure.label(bina, connectivity=1)
    yeni = bina.copy()
    katilan = 0
    for p in measure.regionprops(g_et):
        r0, c0, r1, c1 = p.bbox
        pay = 40                                                  # 12 m pencere: komsu bina icin
        sl = (slice(max(r0 - pay, 0), r1 + pay), slice(max(c0 - pay, 0), c1 + pay))
        s = g_et[sl] == p.label
        komsu = np.unique(b_et[sl][ndi.binary_dilation(s) & (b_et[sl] > 0)])
        if len(komsu) == 0:
            continue                                              # sart 1: binaya degmiyor
        if nir_eksi_r[sl][s].mean() >= GOLGE_NIR_R_MAX:
            continue                                              # sart 2: golgedeki bitki
        b = np.isin(b_et[sl], komsu)
        if s.sum() > GOLGE_ALAN_ORAN_MAX * b.sum():
            continue
        once, sonra = dikdortgensellik(b), dikdortgensellik(b | s)
        if sonra >= once - GOLGE_DIKD_TOLERANS:                   # sart 3: sekli bozmuyor
            yeni[sl] |= s
            katilan += 1
    yeni = morphology.closing(yeni, morphology.disk(1))           # ek yerindeki catlagi kapat
    print(f"  golge parcasi katildi: {katilan}")
    return yeni


def dikdortgensellik(m):
    """Maske alani / en kucuk donmus dikdortgen alani (vektor uzerinden, kesin)."""
    pol = [shape(g) for g, v in shapes(m.astype("uint8"), mask=m) if v == 1]
    if not pol:
        return 0
    u = unary_union(pol)
    return u.area / max(u.minimum_rotated_rectangle.area, 1e-9)


def poligon(etiket, kural, transform, crs, aoi):
    kayit = [{"id": int(v), "geometry": shape(g)}
             for g, v in shapes(etiket.astype("int32"), mask=etiket > 0, connectivity=4,
                                transform=transform)]
    ham = gpd.GeoDataFrame(kayit, crs=crs).dissolve(by="id", as_index=False)
    ham = ham[ham.area >= BINA_MIN_M2]
    geom, sekil = duzenle.duzenle_seri(ham.geometry, kural)
    g = gpd.GeoDataFrame({"sekil": sekil}, geometry=geom, crs=crs)
    g = gpd.clip(g[g.area >= BINA_MIN_M2], aoi).reset_index(drop=True)
    g["bina_id"] = np.arange(1, len(g) + 1)
    return g


