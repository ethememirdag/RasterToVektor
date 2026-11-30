"""
16_sunum_guncelle.py  -  Sunuma Bolum D ve iyilestirme ("ayar -> sonuc") slaytlarini ekler
==========================================================================================
Girdi : ..\\Uzaktan Algilama\\RasterToVektor — Bina ve Yol Cikarimi Uc Yontem.pptx (27 slayt, DOKUNULMAZ)
Cikti : ayni klasorde "... Uc Yontem v2.pptx"
        outputs/figures/sunum/  (once/sonra gorsellerinden kesilmis paneller)
Metrikler outputs/metrikler/bina_metrikleri.csv'den OKUNUR (elle sayi yazilmaz -> tutarli).
Calistirma: .venv\\Scripts\\python.exe src\\16_sunum_guncelle.py

KAVRAMLAR
---------
* .pptx bir ZIP dosyasidir; icinde her slayt bir XML. python-pptx bu XML'i nesne olarak acar.
* Slayt duzeni (layout): Slaytin iskeleti (baslik yeri vb.). Mevcut sunumun "Title and body"
  duzenini kullaniyoruz; renk ve yazi tipi mevcut slaytlarla ayni (IBM Plex Sans, toprak kirmizisi).
* Slayt sirasi: presentation.xml icindeki <p:sldIdLst> listesi. Yeni slaytlar once sona eklenir,
  sonra bu liste yeniden siralanir (SQL: ORDER BY yeni_sira).
* EMU: PowerPoint'in uzunluk birimi. 1 inc = 914400 EMU. Inches(1) bunu bizim icin cevirir.

ARAC REHBERI (Python  ->  karsiligi)
-----------------------------------
* Presentation(yol)                 -> PowerPoint'te dosyayi acmak
* prs.slides.add_slide(duzen)       -> Giris > Yeni Slayt
* slide.shapes.add_textbox(...)     -> Ekle > Metin kutusu
* slide.shapes.add_picture(...)     -> Ekle > Resimler
* slide.shapes.add_chart(...)       -> Ekle > Grafik (yerel PowerPoint grafigi, veriyle duzenlenebilir)
* slide.shapes.add_table(...)       -> Ekle > Tablo
* PIL Image.crop                    -> Resmi kirp (QGIS karsiligi yok; Paint'te kirpmak gibi)
* pandas read_csv                   -> SELECT * FROM bina_metrikleri
"""
import copy
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

# =============================================================================
# 1) YOLLAR, RENKLER, METRIKLER
# =============================================================================
ROOT = Path(__file__).resolve().parent.parent
KLASOR = ROOT.parent / "Uzaktan Algılama"
GIRDI = KLASOR / "RasterToVektor — Bina ve Yol Çıkarımı Üç Yöntem.pptx"
CIKTI = KLASOR / "RasterToVektor — Bina ve Yol Çıkarımı Üç Yöntem v2.pptx"
FIG = ROOT / "outputs" / "figures"
KES = FIG / "sunum"
KES.mkdir(exist_ok=True)

FONT = "IBM Plex Sans"                    # mevcut sunumun yazi tipi
KIRMIZI = RGBColor(0xB5, 0x3D, 0x22)      # bolum etiketi, vurgu
MUREKKEP = RGBColor(0x17, 0x23, 0x2B)     # baslik, govde
GRI = RGBColor(0x4A, 0x55, 0x63)          # ikincil metin
KAGIT = RGBColor(0xFD, 0xFC, 0xF9)        # kart zemini
CIZGI = RGBColor(0xD3, 0xCC, 0xBC)        # kart kenari
TURKUAZ = RGBColor(0x22, 0x70, 0x7A)      # "tamam" / ikinci vurgu

M = pd.read_csv(ROOT / "outputs" / "metrikler" / "bina_metrikleri.csv").set_index("etiket")


def v(etiket, kolon, n=2):
    """CSV'den bir sayi al, Turkce ondalik virgulle yaz: 0.8593 -> '0,86'."""
    return f"{M.loc[etiket, kolon]:.{n}f}".replace(".", ",")


def ozet(etiket):
    return (f"F1 {v(etiket, 'F1')} · P {v(etiket, 'precision')} · R {v(etiket, 'recall')} · "
            f"dik açı {v(etiket, 'dik_aci_orani')}")


# =============================================================================
# 2) GORSEL HAZIRLIK: once/sonra figurlerini iki panele kes
# =============================================================================
def panelleri_kes(dosya):
    """14x7,4 inclik once/sonra figurunu sol/sag panel olarak kes; ust baslik ve alt
    aciklama seridini at, beyaz kenarlari kirp. Donus: (sol_yol, sag_yol)."""
    im = Image.open(FIG / dosya).convert("RGB")
    W, H = im.size
    yollar = []
    for i, (x0, x1) in enumerate(((0, W // 2), (W // 2, W))):
        p = im.crop((x0, int(H * 0.07), x1, int(H * 0.955)))   # suptitle ve lejant disarida
        a = np.asarray(p).min(axis=2) < 245                      # beyaz olmayan pikseller
        rr, cc = np.where(a)
        p = p.crop((cc.min(), rr.min(), cc.max() + 1, rr.max() + 1))
        yol = KES / f"{Path(dosya).stem}_{'once' if i == 0 else 'sonra'}.png"
        p.save(yol)
        yollar.append(yol)
    return yollar


# =============================================================================
# 3) SLAYT YAPI TASLARI
# =============================================================================
prs = Presentation(GIRDI)
DUZEN = prs.slides[15].slide_layout                 # slayt 16'nin duzeni ("Title and body")
eski_idler = list(prs.slides._sldIdLst)             # orijinal 27 slaytin sira elemanlari


def metin(slide, x, y, w, h, parcalar, sz=14, renk=MUREKKEP, kalin=False, hiza=PP_ALIGN.LEFT,
          dikey=MSO_ANCHOR.TOP, satir_aralik=None):
    """Metin kutusu. parcalar: str ya da paragraf listesi; her paragraf str ya da
    [(metin, {'b':True,'renk':..,'sz':..}), ...] parca listesi."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = dikey
    if isinstance(parcalar, str):
        parcalar = [parcalar]
    for i, par in enumerate(parcalar):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = hiza
        if satir_aralik:
            p.space_after = Pt(satir_aralik)
        if isinstance(par, str):
            par = [(par, {})]
        for t, o in par:
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = FONT
            f.size = Pt(o.get("sz", sz))
            f.bold = o.get("b", kalin)
            f.color.rgb = o.get("renk", renk)
    return tb


def kutu(slide, x, y, w, h, dolgu=KAGIT, kenar=CIZGI, sekil=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(sekil, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid(); s.fill.fore_color.rgb = dolgu
    if kenar is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = kenar; s.line.width = Pt(0.75)
    s.shadow.inherit = False
    return s


def etiket(slide, x, y, yazi, dolgu=GRI):
    """Slayt 16'daki 'ONCE · V1' gibi yuvarlak koseli kucuk etiket."""
    s = kutu(slide, x, y, 0.11 * len(yazi) + 0.3, 0.32, dolgu=dolgu, kenar=None,
             sekil=MSO_SHAPE.ROUNDED_RECTANGLE)
    tf = s.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = yazi
    r.font.name = FONT; r.font.size = Pt(12); r.font.bold = True; r.font.color.rgb = KAGIT
    return s


def resim(slide, yol, x, y, w_max, h_max, cerceve=True):
    """Resmi kutuya oranini bozmadan sigdir ve ortala."""
    with Image.open(yol) as im:
        oran = im.width / im.height
    w, h = (w_max, w_max / oran) if w_max / oran <= h_max else (h_max * oran, h_max)
    x0, y0 = x + (w_max - w) / 2, y + (h_max - h) / 2
    if cerceve:
        kutu(slide, x0 - 0.04, y0 - 0.04, w + 0.08, h + 0.08)
    return slide.shapes.add_picture(str(yol), Inches(x0), Inches(y0), Inches(w), Inches(h))


def vurgu_satiri(slide, y, yazi):
    """Alt bilgi cumlesi: soldaki ince kirmizi cizgi + 14 pt metin (mevcut slaytlardaki gibi)."""
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.91), Inches(y),
                                   Inches(0.91), Inches(y + 0.33))
    c.line.color.rgb = KIRMIZI; c.line.width = Pt(3)
    metin(slide, 1.09, y + 0.02, 11.4, 0.4, yazi, sz=14)


def yeni_slayt(ust, baslik, bolum, notlar):
    s = prs.slides.add_slide(DUZEN)
    for ph in list(s.placeholders):                      # govde yer tutucusunu sil, basligi tut
        if ph.placeholder_format.type != 1:              # 1 = TITLE
            ph._element.getparent().remove(ph._element)
    s._element.cSld.insert(0, copy.deepcopy(prs.slides[15]._element.cSld.bg))   # zemin rengi (slayt 16 ile ayni)
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Emu(812800), Emu(975364), Emu(10883392), Emu(416560)
    tf = t.text_frame; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    r = tf.paragraphs[0].add_run(); r.text = baslik
    r.font.name = FONT; r.font.size = Pt(28); r.font.bold = True; r.font.color.rgb = MUREKKEP
    metin(s, 0.89, 0.78, 11.9, 0.26, ust, sz=12, renk=KIRMIZI, kalin=True)
    metin(s, 0.89, 6.82, 4.0, 0.26, f"RasterToVektor · {bolum}", sz=12, renk=GRI)
    metin(s, 12.11, 6.84, 0.45, 0.23, "0", sz=12, renk=GRI)   # sayfa no: sonda yeniden yazilir
    s.notes_slide.notes_text_frame.text = notlar
    return s


LEJANT = ("yeşil = doğru bina (IoU ≥ 0,5) · kırmızı = eşleşmeyen çizim · "
          "sarı kesikli = kaçan referans bina")


def once_sonra(ust, baslik, bolum, figur, once_ad, sonra_ad, once_kod, sonra_kod,
               ayar, neden, notlar, sonuc_rengi=TURKUAZ, neden_baslik="NEDEN İŞE YARADI"):
    """Ayar / Once / Sonra / Neden duzeni (slayt 16'nin genisletilmis hali)."""
    s = yeni_slayt(ust, baslik, bolum, notlar)
    sol, sag = panelleri_kes(figur)
    for x, yol, ad, kod, renk in ((0.89, sol, once_ad, once_kod, GRI),
                                  (5.07, sag, sonra_ad, sonra_kod, KIRMIZI)):
        etiket(s, x, 1.66, ad, dolgu=renk)
        metin(s, x, 2.04, 4.0, 0.25, ozet(kod), sz=11, renk=GRI)
        resim(s, yol, x, 2.36, 3.95, 3.95)
    metin(s, 0.89, 6.42, 8.2, 0.25, LEJANT, sz=10, renk=GRI)
    # sag sutun: AYAR ve NEDEN
    kutu(s, 9.3, 1.66, 3.15, 4.75)
    metin(s, 9.5, 1.82, 2.8, 0.25, "AYAR", sz=12, renk=KIRMIZI, kalin=True)
    metin(s, 9.5, 2.1, 2.8, 1.3, ayar, sz=12)
    metin(s, 9.5, 3.42, 2.8, 0.25, neden_baslik, sz=12, renk=sonuc_rengi, kalin=True)
    metin(s, 9.5, 3.7, 2.8, 1.45, neden, sz=12)
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(9.5), Inches(5.12), Inches(12.25), Inches(5.12))
    c.line.color.rgb = CIZGI; c.line.width = Pt(0.75)
    metin(s, 9.5, 5.2, 2.8, 1.15, notlar, sz=11, renk=GRI)
    s.notes_slide.notes_text_frame.text = f"Ayar: {ayar}\n\nSonuç: {neden}\n\n{notlar}"
    return s


def bolum_ayirici(ust, baslik, alt, notlar):
    """Slayt 12'deki gibi kirmizi zeminli bolum ayirici."""
    s = prs.slides.add_slide(DUZEN)
    for ph in list(s.placeholders):
        if ph.placeholder_format.type != 1:
            ph._element.getparent().remove(ph._element)
    kaynak_bg = prs.slides[11]._element.cSld.bg            # slayt 12'nin zemini
    s._element.cSld.insert(0, copy.deepcopy(kaynak_bg))
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Inches(0.89), Inches(3.04), Inches(10.0), Inches(1.43)
    tf = t.text_frame; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.word_wrap = True
    r = tf.paragraphs[0].add_run(); r.text = baslik
    r.font.name = FONT; r.font.size = Pt(44); r.font.bold = True
    r.font.color.rgb = RGBColor(0xF6, 0xF4, 0xEE)
    metin(s, 0.89, 2.5, 11.9, 0.26, ust, sz=12, renk=RGBColor(0xFB, 0xEF, 0xEA), kalin=True)
    metin(s, 0.89, 4.69, 11.9, 0.34, alt, sz=16, renk=RGBColor(0xFB, 0xEF, 0xEA))
    s.notes_slide.notes_text_frame.text = notlar
    return s


def tablo(slide, x, y, w, satirlar, kolon_gen, sz=12, baslik_dolgu=MUREKKEP, sat_yuk=0.36):
    n_s, n_k = len(satirlar), len(satirlar[0])
    tb = slide.shapes.add_table(n_s, n_k, Inches(x), Inches(y), Inches(w),
                                Inches(sat_yuk * n_s)).table
    for j, g in enumerate(kolon_gen):
        tb.columns[j].width = Inches(g)
    for i, sat in enumerate(satirlar):
        for j, deger in enumerate(sat):
            h = tb.cell(i, j)
            h.fill.solid(); h.fill.fore_color.rgb = baslik_dolgu if i == 0 else (
                KAGIT if i % 2 else RGBColor(0xF3, 0xF0, 0xE8))
            h.margin_left = h.margin_right = Inches(0.08)
            h.margin_top = h.margin_bottom = Inches(0.03)
            tf = h.text_frame; tf.word_wrap = True
            p = tf.paragraphs[0]
            r = p.add_run(); r.text = str(deger)
            r.font.name = FONT; r.font.size = Pt(sz); r.font.bold = (i == 0)
            r.font.color.rgb = KAGIT if i == 0 else MUREKKEP
    return tb


# =============================================================================
# 4) YENI SLAYTLAR
# =============================================================================
yeni = {}

# --- A: NIR / NDVI sayilarla (slayt 6'dan sonra) ------------------------------
s = yeni_slayt("BÖLÜM A · KURAL TABANLI · A2", "Sayılarla sınıflar: NIR, NDVI ve mavilik",
               "Bölüm A",
               "Eğitim poligonlarından ölçtüğümüz değerler. Çatılar NIR'de en koyu grupta, bitki NIR eksi "
               "kırmızıda tek pozitif sınıf. NDVI değerlerimiz literatürden düşük: NAIP ham sayı veriyor ve "
               "Haziran'da çimler kuru. Bu yüzden mutlak NDVI eşiği değil, sınıflar arası fark kullanıldı.")
tablo(s, 0.89, 1.7, 7.9, [
    ["Sınıf", "NIR", "NDVI", "NIR − R", "Parlaklık", "B − R"],
    ["Diğer (kuru çim)", "138–158", "−0,15…−0,09", "−50…−31", "168–179", "−37…−29"],
    ["Bitki", "141–170", "0,05…0,25", "+14…+64", "113–144", "−10…+33"],
    ["Bina (çatı)", "59–92", "−0,46…−0,33", "−105…−89", "161–181", "−17…+2"],
    ["Gölge / su", "39–64", "−0,47…−0,14", "−71…−20", "103–131", "+24…+47"],
    ["Yol / beton", "113–131", "−0,27…−0,21", "−85…−70", "187–198", "−14…−8"],
], [1.75, 1.0, 1.4, 1.25, 1.2, 1.3], sz=12, sat_yuk=0.42)
metin(s, 0.89, 4.45, 7.9, 0.3, "Eğitim poligonlarındaki piksellerin çeyrekler arası aralığı (0–255 ölçeği; NDVI −1…+1).",
      sz=11, renk=GRI)
kutu(s, 9.2, 1.7, 3.25, 4.4)
metin(s, 9.4, 1.88, 2.9, 4.1, [
    [("NDVI = (NIR − R) / (NIR + R)", {"b": True})],
    "Oran olduğu için gölgedeki ve güneşteki aynı çim benzer değer alır.",
    [("Literatür: ", {"b": True}), ("> 0,5 sık bitki, 0–0,2 toprak/kuru çim, < 0 su/yapay yüzey.", {})],
    [("Bizde: ", {"b": True}), ("bitki 0,05–0,25. NAIP ham sayı (DN) verir ve Haziran'da çim kurudur; "
                                 "mutlak eşik değil sınıflar arası fark kullanılır.", {})],
], sz=13, satir_aralik=8)
vurgu_satiri(s, 5.3, "Çatı NIR'de koyu, bitki NIR − R'de tek pozitif sınıf: A3 kuralları bu tablodan çıktı.")
yeni["nir"] = s

# --- A: kurallarin tam listesi ve evrimi (slayt 7'den sonra) ------------------
s = yeni_slayt("BÖLÜM A · KURAL TABANLI · A3", "Kuralları biz yazdık: tam liste ve evrimi", "Bölüm A",
               "Bölüm A denetimsiz kümeleme değildir: model yok, her eşiği biz örnek noktalara bakarak yazdık. "
               "Kurallar sırayla uygulanır. Sağda kuralların ilk sürümden bugüne nasıl değiştiği var: "
               "her düzeltme başka bir yerde yeni bir hata doğurdu.")
tablo(s, 0.89, 1.7, 6.9, [
    ["Sıra", "Kural (03_kural_siniflandirma.py)", "Sınıf"],
    ["1", "NIR − R > −25", "Bitki"],
    ["2", "NIR < 105 ve (parlaklık ≤ 120 veya B − R > 15)", "Gölge / su"],
    ["3", "NIR < 105 (geri kalan)", "Bina (çatı)"],
    ["4", "parlaklık > 180 ve doku (9×9 std) < 6", "Yol / beton"],
    ["5", "hiçbiri", "Diğer"],
], [0.6, 4.6, 1.7], sz=12, sat_yuk=0.42)
metin(s, 0.89, 4.4, 6.9, 0.6, "Doku penceresi 9 piksel (2,7 m). Eşikler örnek noktaların bant değerlerinden okundu; "
      "model eğitimi yok.", sz=11, renk=GRI)
kutu(s, 8.1, 1.7, 4.35, 3.35)
metin(s, 8.3, 1.86, 4.0, 0.25, "İLK SÜRÜMDEN BUGÜNE", sz=12, renk=KIRMIZI, kalin=True)
metin(s, 8.3, 2.18, 4.0, 3.5, [
    [("1 · ", {"b": True, "renk": KIRMIZI}), ("Gölet çatı sanıldı (NIR'i düşük) → mavilik kuralı B − R > 6.", {})],
    [("2 · ", {"b": True, "renk": KIRMIZI}), ("Gölgedeki çatı yarıları “su” oldu → eşik 15'e çıkarıldı.", {})],
    [("3 · ", {"b": True, "renk": KIRMIZI}), ("Koyu asfalt çatı sanıldı → A4 şekil filtresi (uzun ve dağınık = yol).", {})],
    [("4 · ", {"b": True, "renk": KIRMIZI}), ("Örnek noktalar ilk seferde yanlış okunmuştu → yeniden örneklendi.", {})],
], sz=13, satir_aralik=9)
vurgu_satiri(s, 5.95, "Kural tabanlı ≠ denetimsiz kümeleme: eşiklerin hepsini biz yazdık, makine bir şey öğrenmedi.")
yeni["akural"] = s

# --- D: bolum ayirici ---------------------------------------------------------
yeni["ddiv"] = bolum_ayirici(
    "BÖLÜM D · ÖLÇÜM VE İYİLEŞTİRME",
    "Ölçmeden iyileştirme olmaz",
    f"Referansa karşı ayar → sonuç · Microsoft Building Footprints, {int(M.loc['referans_ms', 'tahmin_n'])} bina · "
    "F1'i düşüren ayar zincire alınmadı",
    "Bu bölümde önce bir ölçüm cetveli kurduk, sonra her yöntem için ayarları tek tek değiştirip "
    "önce/sonra ölçtük. Kural: bir ayar F1'i düşürürse sonraki adıma taşınmaz.")

# --- D: metrikleri okumak -----------------------------------------------------
s = yeni_slayt("BÖLÜM D · ÖLÇÜM", "Metrikleri okumak: balıkçı ağı benzetmesi", "Bölüm D",
               "TP ağdaki balık, FP ağa takılan ayakkabı, FN denizde kalan balık. Precision ağdakilerin ne kadarı "
               "balık, recall denizdeki balıkların ne kadarını yakaladık. F1 ikisinin harmonik ortalaması; biri "
               "düşükse F1'i aşağı çeker. IoU iki poligonun örtüşmesi; 0,5 ve üstü aynı bina sayılır.")
kartlar = [
    ("PRECISION", "TP / (TP + FP)", "Çizdiklerimin ne kadarı gerçekten bina?", "Ağdakilerin ne kadarı balık?"),
    ("RECALL", "TP / (TP + FN)", "Gerçek binaların ne kadarını buldum?", "Denizdeki balığın ne kadarını yakaladım?"),
    ("F1", "2PR / (P + R)", "Tek sayılık özet; zayıf olan tarafa hükmeder.", "100 km/s git, 20 km/s dön: ortalama 33."),
    ("IoU", "kesişim / birleşim", "≥ 0,5 ise “aynı bina” (SpaceNet standardı).", "İki tebeşir dairesinin örtüşmesi."),
]
for i, (ad, formul, anlam, ornek) in enumerate(kartlar):
    x = 0.89 + i * 2.93
    kutu(s, x, 1.7, 2.75, 2.9)
    metin(s, x + 0.18, 1.86, 2.4, 0.3, ad, sz=12, renk=KIRMIZI, kalin=True)
    metin(s, x + 0.18, 2.2, 2.4, 0.4, formul, sz=18, kalin=True)
    metin(s, x + 0.18, 2.75, 2.4, 0.9, anlam, sz=13)
    metin(s, x + 0.18, 3.75, 2.4, 0.8, ornek, sz=12, renk=GRI)
tablo(s, 0.89, 4.85, 11.55, [
    ["F1 aralığı", "< 0,5", "0,5 – 0,7", "0,7 – 0,85", "> 0,85"],
    ["Yorum (bina çıkarımı, IoU ≥ 0,5)", "zayıf: elle çizmek daha kolay", "orta: ön tarama",
     "iyi: yarı otomatik üretim", "çok iyi: kontrolle doğrudan kullanım"],
], [3.15, 2.1, 2.1, 2.1, 2.1], sz=12, sat_yuk=0.4)
vurgu_satiri(s, 5.95, f"Bizde (sonra): A {v('a_3', 'F1')} · B {v('b_4', 'F1')} · "
             f"C2 {v('c2_3', 'F1')} · C3 {v('c3_3', 'F1')}")
yeni["metrik"] = s

# --- D1: referans ve kayma ----------------------------------------------------
s = yeni_slayt("BÖLÜM D · ÖLÇÜM · D1", "Ölçüm cetveli: referans da hatalı olabilir", "Bölüm D",
               "Referans olarak Microsoft Building Footprints'i indirdik: çalışma alanında 511 bina. Yakın planda "
               "kırmızı kesikli ham referans çatılara göre hep aynı yöne kaymış. Bütün referansı kaydırıp üç "
               "yöntemin ortalama alan IoU'sunu en yüksek yapan kaymayı aradık: 1,2 m doğu, 0,9 m güney. Sadece iki "
               "sayı öğrendiğimiz için şekil değişmiyor, hiçbir yöntem kayırılmıyor.")
resim(s, FIG / "d_1_referans_kontrol.png", 0.89, 1.66, 8.1, 4.3)
kutu(s, 9.3, 1.66, 3.15, 4.3)
metin(s, 9.5, 1.82, 2.8, 4.0, [
    [("511", {"b": True, "sz": 28, "renk": KIRMIZI})],
    "referans bina (MS, 2022; quadkey bölümünden yalnızca 27 MB indirildi)",
    [("1,5 m", {"b": True, "sz": 28, "renk": KIRMIZI})],
    "sistematik kayma: referans +1,2 m doğu, −0,9 m güney kaydırıldı (yalnızca 2 sayı, şekil değişmez)",
    [("~0,6 m", {"b": True, "sz": 28, "renk": TURKUAZ})],
    "MS duvar izini, biz çatıyı çiziyoruz: saçak payı. Hata değil, tanım farkı.",
], sz=12, satir_aralik=4)
vurgu_satiri(s, 6.12, "Kayma düzeltilince tüm yöntemlerin F1'i 0,01–0,06 arttı: haksız cezayı kaldırdık.")
yeni["d1"] = s

# --- D2: baseline -------------------------------------------------------------
s = yeni_slayt("BÖLÜM D · ÖLÇÜM · D2", "Başlangıç (baseline): iyileştirmeden önce üç yöntem", "Bölüm D",
               "İyileştirmeden önceki sayılar. Bina bulmada C ve A önde, RF çok yanlış alarm veriyor (precision "
               "0,33). Sağdaki düzgünlük panelinde fark çok daha büyük: MS referansında köşelerin %99'u dik açı, "
               "bizim yöntemlerde yalnızca %16–23. Başarı ölçütümüz olan düzgün çizim için asıl iş burada.")
resim(s, FIG / "d_2_baseline_metrikler.png", 0.89, 1.66, 11.55, 4.1, cerceve=False)
vurgu_satiri(s, 5.95, "Bulmada fena değiliz (F1 0,42–0,71); düzgünlükte çok gerideyiz (dik açı 0,16–0,23, MS 0,99).")
yeni["d2"] = s

# --- D3: hata haritasi --------------------------------------------------------
s = yeni_slayt("BÖLÜM D · ÖLÇÜM · D3", "Hata haritası: neyi kaçırıyor, neyi fazla çiziyoruz?", "Bölüm D",
               "Aynı yakın planda üç yöntemin hataları. Yeşil doğru bina, kırmızı eşleşmeyen çizim, sarı kesikli "
               "kaçan referans. Kırmızıların çoğu iki evi tek poligonda birleştiren ya da avluya taşan çizimler; "
               "sarıların çoğu gölgeli, koyu çatılar.")
resim(s, FIG / "d_3_hata_haritasi.png", 0.89, 1.66, 11.55, 4.2, cerceve=False)
vurgu_satiri(s, 6.05, "Kırmızı: birleşik ya da avluya taşan poligon · Sarı: gölgeli/koyu çatı → iyileştirmenin hedefleri.")
yeni["d3"] = s

# --- C2-1 istem bolme (denendi) -----------------------------------------------
yeni["c21"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · C2-1", "Denendi, işe yaramadı: birleşik RF poligonunu bölmek", "Bölüm D",
    "c2_1b_istem_bolme_sonuc.png", "ÖNCE", "SONRA", "c2_0", "c2_1",
    "RF poligonunu mesafe dönüşümü tepeleriyle böl; her eve ayrı kutu + nokta, komşu evin merkezi negatif nokta.",
    f"F1 {v('c2_0', 'F1', 3)} → {v('c2_1', 'F1', 3)}. Yalnızca 14 poligon bölünebildi; SAM zaten çoğu evi doğru "
    "seçiyordu. İyileştirilmiş RF'de de düştü (0,801 → 0,792) → zincirden çıkarıldı.",
    "Mantıklı görünen fikir ölçülünce tutmadı. Bölmede iki havza bazen aynı evin iki kanadına düştü ve SAM'e "
    "evin yarısını negatif nokta olarak verdik. F1'i düşürdüğü için sonraki adımlara taşımadık.",
    sonuc_rengi=KIRMIZI, neden_baslik="SONUÇ: ETKİSİZ")

# --- C2-2 esik grafigi --------------------------------------------------------
s = yeni_slayt("BÖLÜM D · İYİLEŞTİRME · C2-2", "SAM skor eşiği: ağın gözlerini ayarlamak", "Bölüm D",
               "SAM her maske için 'bundan ne kadar eminim' skoru veriyor. Eşik yükseldikçe precision artıyor, "
               "recall düşüyor; F1'in tepesi 0,88'de. Eşiği alanın batı yarısında seçip doğu yarısında kontrol "
               "ettik: kesikli çizgi doğu yarısı, tepe yine aynı yerde. Yani sınav sorusuna göre ayar yapmadık.")
resim(s, FIG / "c2_2_esik_f1.png", 0.89, 1.66, 7.9, 4.3, cerceve=False)
kutu(s, 9.1, 1.66, 3.35, 4.3)
metin(s, 9.3, 1.82, 3.0, 4.0, [
    [("0,80 → 0,88", {"b": True, "sz": 26, "renk": KIRMIZI})],
    "eşik, alanın batı yarısında seçildi; doğu yarısında da en iyisi",
    [(f"{v('c2_0', 'precision')} → {v('c2_2', 'precision')}", {"b": True, "sz": 26, "renk": TURKUAZ})],
    "precision: yanlış alarmlar elendi",
    [(f"{v('c2_0', 'recall')} → {v('c2_2', 'recall')}", {"b": True, "sz": 26, "renk": GRI})],
    "recall: az sayıda gerçek ev de gitti (bedel)",
], sz=12, satir_aralik=4)
vurgu_satiri(s, 6.12, f"C2'nin asıl kazancı: F1 {v('c2_0', 'F1')} → {v('c2_2', 'F1')}, tek bir sayı değiştirerek.")
yeni["c22a"] = s

yeni["c22b"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · C2-2", "Eşik 0,88: avluya taşan maskeler elendi", "Bölüm D",
    "c2_2b_esik_sonuc.png", "EŞİK 0,80", "EŞİK 0,88", "c2_0", "c2_2",
    "SAM skor eşiği 0,80 → 0,88 (referansla kalibrasyon, batı yarısında seçim).",
    "SAM'in düşük skorlu maskeleri tam da yanlış olanlar: ağaç, araba yolu, avluya taşan çatı. Skor, "
    "modelin kendi kalite tahmini; eşik ona “emin değilsen çizme” demek.",
    "Bedeli: avluya taşan bazı GERÇEK evler de elendi (görselin üst kısmı). Recall 0,85 → 0,83.")

yeni["c23"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · C2-3", "Ortogonalleştirme: marangozun gönyesi", "Bölüm D",
    "c2_3_ortogonal.png", "DİKDÖRTGEN YA DA HİÇ", "ORTOGONAL", "c2_2", "c2_3",
    "Eski: poligon dikdörtgene benziyorsa dikdörtgen yap, yoksa bırak. Yeni: baskın duvar yönünü bul, "
    "tüm kenarları ona paralel/dik oturt.",
    f"L ve T biçimli evler de dik açılı oldu. Dik açı oranı {v('c2_2', 'dik_aci_orani')} → "
    f"{v('c2_3', 'dik_aci_orani')}, medyan köşe {M.loc['c2_2', 'kose_medyan']:.0f} → "
    f"{M.loc['c2_3', 'kose_medyan']:.0f}; F1 değişmedi.",
    "Adımlar: kenar açılarının uzunluk ağırlıklı ortalaması (4θ hilesi) → poligonu döndür → her kenarı "
    "yatay/dikey yap → küçük basamakları mitre tamponla sil → geri döndür. Kod: src/duzenle.py")

yeni["c3"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · C3", "İyileştirilmiş RF, SAM'i de taşıdı: C2 → C3", "Bölüm D",
    "c3_6_rf2_istem_etkisi.png", "C2 · ESKİ RF", "C3 · YENİ RF", "c2_3", "c3_3",
    "SAM'e istem olarak eski RF (08_) yerine iyileştirilmiş RF (rf2: 125 poligon, kenar öznitelikleri, "
    "çoğunluk filtresi, zor örnekler) binalarını ver.",
    f"F1 {v('c2_3', 'F1')} → {v('c3_3', 'F1')}. RF daha az yanlış yer gösterince SAM'e daha iyi istem gidiyor: "
    "ağaç kayboldu, üstteki üç ev kurtarıldı.",
    "Hibritte zincir: dedektif (RF) nereye bakılacağını söyler, ressam (SAM) sınırı çizer. Ortadaki iki koyu "
    "çatı ise bu kez kaçtı (yerel kayıp).")

s = yeni_slayt("BÖLÜM D · İYİLEŞTİRME · C ÖZETİ", "C3: adım adım, her adım tek ayar", "Bölüm D",
               "İyileştirilmiş RF istemleriyle C3 zinciri. İstem bölme denendi ve düşürdü, zincirden çıktı. "
               "Eşik kalibrasyonu doğruluğu, ortogonalleştirme düzgünlüğü getirdi. Son durumda binaların %86'sını "
               "buluyoruz, çizdiklerimizin %86'sı doğru, köşelerin %97'si dik açı.")
resim(s, FIG / "c3_5_adim_adim_metrik.png", 0.89, 1.66, 11.55, 4.15, cerceve=False)
vurgu_satiri(s, 6.0, f"C3 sonu: F1 {v('c3_3', 'F1')} · P {v('c3_3', 'precision')} · R {v('c3_3', 'recall')} · "
             f"dik açı {v('c3_3', 'dik_aci_orani')} · medyan köşe {M.loc['c3_3', 'kose_medyan']:.0f} (MS: 6)")
yeni["cozet"] = s

# --- A ------------------------------------------------------------------------
yeni["a1"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · A-1", "Watershed tepe mesafesi: bir evde iki tepe", "Bölüm D",
    "a7_1_watershed_mesafe.png", "15 PİKSEL", "25 PİKSEL", "a_0", "a_1",
    "Watershed'de iki ev merkezi arasındaki en az mesafe 15 px (4,5 m) → 25 px (7,5 m). 10–40 px tarandı.",
    f"L biçimli evin iki kanadı iki ayrı tepe veriyordu → ev ikiye bölünüyordu. F1 {v('a_0', 'F1')} → "
    f"{v('a_1', 'F1')}; precision {v('a_0', 'precision')} → {v('a_1', 'precision')}.",
    "Çok büyütünce (35–40 px) bitişik evler birleşmeye başladı, F1 düştü: arada bir tepe noktası var.")

yeni["a2"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · A-2", "Gölgeli çatı yarısını kendi çatısına katmak", "Bölüm D",
    "a7_2_golge_katma.png", "ÖNCE", "SONRA", "a_1", "a_2",
    "Gölge parçasını bitişik çatıya kat; üç şart: (1) binaya değiyor, (2) bitki değil (NIR − R < −5), "
    "(3) katınca bina daha az dikdörtgen olmuyor.",
    f"Kırma çatının güneş almayan yarısı “gölge” sınıfına düşüp ev yarım çiziliyordu. Recall "
    f"{v('a_1', 'recall')} → {v('a_2', 'recall')}, F1 {v('a_1', 'F1')} → {v('a_2', 'F1')}.",
    "Şart 3, yere düşen gölge şeridini dışarıda bırakıyor: şeridi katınca bina L/U olur, dikdörtgensellik düşer.")

yeni["a3"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · A-3", "A'nın sonu: dik açılı ve sade binalar", "Bölüm D",
    "a7_4_toplam_once_sonra.png", "A4 + 05 (ÖNCE)", "TÜMÜ (SONRA)", "a_0", "a_3",
    "Üç ayar birlikte: tepe mesafesi 25 px + gölge katma + ortogonalleştirme.",
    f"F1 {v('a_0', 'F1')} → {v('a_3', 'F1')}; dik açı {v('a_0', 'dik_aci_orani')} → {v('a_3', 'dik_aci_orani')}. "
    "Kural tabanlı yöntem bile düzenleştirmeyle haritacılığa uygun hale geldi.",
    "Kalan sorun: sınırlar hâlâ avlu ve ağaç kenarına taşıyor (alan IoU 0,64). Piksel sınıflandırmasının "
    "kenarı SAM kadar keskin değil.")

# --- B ------------------------------------------------------------------------
yeni["b12"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · B-1/B-2", "Çoğunluk filtresi: mahalle oylaması", "Bölüm D",
    "b4_2_cogunluk_filtresi.png", "ÖNCE", "5×5 ÇOĞUNLUK", "b_1", "b_2",
    "B-1: kenar/gradyan öznitelikleri (11 → 14). B-2: her piksel, 5×5 (1,5 m) komşuluğunda en sık görülen "
    "sınıfa döner.",
    f"Kenar öznitelikleri az katkı: F1 {v('b_0', 'F1')} → {v('b_1', 'F1')} (öznitelik önemi %1–4). "
    f"Çoğunluk filtresi en etkili ayar: → {v('b_2', 'F1')}. Çatı ortasındaki tek tük “yol” pikselleri yok oldu.",
    "Piksel tabanlı RF komşuluğu bilmez; çoğunluk filtresi bu eksikliği sonradan tamamlıyor.")

yeni["b3"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · B-3", "A'da işe yarayan, RF'de yaramadı", "Bölüm D",
    "b4_3b_golge_katma.png", "ÖNCE", "+ GÖLGE KATMA", "b_3a", "b_3b",
    "A'dan aktarılan iki ayar: tepe mesafesi 25 px ve gölgeli çatı katma.",
    f"Gölge katma F1'i {v('b_3a', 'F1')} → {v('b_3b', 'F1')} düşürdü; tepe mesafesi de düşürdü. İkisi de "
    "zincire alınmadı.",
    "RF'nin bina maskesi zaten taşkın; gölge de katılınca komşu evler birleşti. Bir yöntemde işe yarayan ayar "
    "başka yönteme otomatik aktarılamaz.", sonuc_rengi=KIRMIZI, neden_baslik="NEDEN İŞE YARAMADI")

yeni["b4"] = once_sonra(
    "BÖLÜM D · İYİLEŞTİRME · B-4", "Zor örnekler ve daha çok eğitim verisi", "Bölüm D",
    "b4_5_toplam_once_sonra.png", "B-0", "B-4 (SONRA)", "b_0", "b_4",
    "Eğitim poligonu 91 → 125; ayrıca 26 “zor örnek” (araba yolu/kaldırım = yol, gölgeli çatı = bina) "
    "QGIS'te çizildi.",
    f"En büyük etki eğitim verisinden: 91 → 125 poligon tek başına F1 {v('baseline_rf', 'F1')} → "
    f"{v('b_0', 'F1')}. Tüm ayarlar sonunda {v('b_4', 'F1')}, dik açı {v('b_4', 'dik_aci_orani')}.",
    "Model ona gösterdiğin dünyayı öğrenir: en çok karıştırdığı yerleri göstermek, öznitelik eklemekten daha etkili.")

# --- Son karsilastirma: yerel grafikler ---------------------------------------
s = yeni_slayt("BÖLÜM D · SONUÇ", "Önce ve sonra: üç yöntem, aynı cetvel", "Bölüm D",
               "Sol grafik bina bulma başarısı, sağ grafik düzgünlük. Her yöntem iyileşti ama asıl sıçrama "
               "düzgünlükte: köşelerin %16–28'i dik açıyken şimdi %95–97. En iyi sonuç C3: iyileştirilmiş RF "
               "istemleriyle SAM. B'nin önce değeri 91 poligonla eğitilmiş eski modeldir.")
yontemler = ["A · Kural", "B · RF", "C · RF+SAM (C3)"]
once_k, sonra_k = ["baseline_kural", "baseline_rf", "baseline_sam"], ["a_3", "b_4", "c3_3"]
for i, (kolon, ad) in enumerate((("F1", "F1 (bina bulma)"), ("dik_aci_orani", "Dik açı oranı (düzgünlük)"))):
    veri = CategoryChartData()
    veri.categories = yontemler
    veri.add_series("Önce", [round(M.loc[k, kolon], 2) for k in once_k])
    veri.add_series("Sonra", [round(M.loc[k, kolon], 2) for k in sonra_k])
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.89 + i * 5.85), Inches(1.66),
                            Inches(5.7), Inches(3.9), veri)
    g = gf.chart
    g.has_title = True
    g.chart_title.text_frame.text = ad
    tp = g.chart_title.text_frame.paragraphs[0].runs[0].font
    tp.size = Pt(14); tp.bold = True; tp.name = FONT; tp.color.rgb = MUREKKEP
    g.has_legend = True; g.legend.position = XL_LEGEND_POSITION.TOP; g.legend.include_in_layout = False
    g.legend.font.size = Pt(12); g.legend.font.name = FONT; g.legend.font.color.rgb = GRI
    ek = g.value_axis
    ek.maximum_scale = 1.0; ek.minimum_scale = 0; ek.has_major_gridlines = True
    ek.major_gridlines.format.line.color.rgb = RGBColor(0xE6, 0xE2, 0xD8)
    ek.tick_labels.font.size = Pt(11); ek.tick_labels.font.color.rgb = GRI; ek.tick_labels.font.name = FONT
    ek.format.line.fill.background()
    kat = g.category_axis
    kat.tick_labels.font.size = Pt(12); kat.tick_labels.font.color.rgb = MUREKKEP; kat.tick_labels.font.name = FONT
    for seri, renk in zip(g.plots[0].series, (RGBColor(0xB8, 0xB2, 0xA4), KIRMIZI)):
        seri.format.fill.solid(); seri.format.fill.fore_color.rgb = renk
    pl = g.plots[0]
    pl.gap_width = 80; pl.overlap = -10
    pl.has_data_labels = True
    dl = pl.data_labels
    dl.number_format = '0.00'; dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(11); dl.font.name = FONT; dl.font.color.rgb = MUREKKEP
vurgu_satiri(s, 5.85, f"En iyi: C3 (F1 {v('c3_3', 'F1')}, dik açı {v('c3_3', 'dik_aci_orani')}). "
             "Asıl sıçrama düzgünlükte: ortogonalleştirme üç yöntemde de işe yaradı.")
yeni["son"] = s

# =============================================================================
# 5) MEVCUT SLAYTLARDA DUZELTMELER
# =============================================================================
def metni_degistir(slide, eski, yeni_metin, renk=None):
    """Bir sekildeki metni (ilk run'in bicimini koruyarak) degistir."""
    for sh in slide.shapes:
        if sh.has_text_frame and sh.text_frame.text.strip() == eski:
            p = sh.text_frame.paragraphs[0]
            p.runs[0].text = yeni_metin
            for r in p.runs[1:]:
                r.text = ""
            if renk is not None:
                p.runs[0].font.color.rgb = renk
            return sh
    raise ValueError(f"Bulunamadi: {eski!r}")


sl = prs.slides
metni_degistir(sl[3], "C · RF + SAM", "C · Hibrit RF + SAM")
metni_degistir(sl[3], "Hazır temel model sınır çizer", "RF (ML) yeri bulur, SAM (DL) sınırı çizer")
metni_degistir(sl[18], "BÖLÜM C · DERIN ÖĞRENME · C1", "BÖLÜM C · HİBRİT: RF (ML) + SAM (DL) · C1")
metni_degistir(sl[19], "BÖLÜM C · DERIN ÖĞRENME · C2", "BÖLÜM C · HİBRİT: RF (ML) + SAM (DL) · C2")
# Yol haritasi (slayt 24): D tamamlandi
metni_degistir(sl[23], "C1–C2 TAMAM", "C1–C3 TAMAM")
metni_degistir(sl[23], "C · Derin öğrenme", "C · Hibrit RF + SAM")
metni_degistir(sl[23], "Hibrit RF + SAM ve üç yöntem karşılaştırması. C3 (U-Net, LangSAM): gelecek",
               "RF (ML) + SAM (DL); C3: iyileştirilmiş RF istemleri, F1 " + v("c3_3", "F1"))
etk = [sh for sh in sl[23].shapes if sh.has_text_frame and sh.text_frame.text == "PLANLANDI"][0]
etk.text_frame.paragraphs[0].runs[0].text = "TAMAMLANDI"
etk.fill.solid(); etk.fill.fore_color.rgb = TURKUAZ
metni_degistir(sl[23], "Microsoft Building Footprints ve OSM ile IoU, precision, recall, F1; PostGIS + SQL",
               "MS Building Footprints ile P/R/F1/IoU; A, B, C için ayar → sonuç döngüsü")
metni_degistir(sl[23], "Sıradaki adım D: vektör çıktıların referans veriye göre doğruluğunu ölçmek.",
               "Sıradaki adım E: NDVI'lı ve NDVI'sız RF ile önce/sonra doğruluk farkı.")

# =============================================================================
# 6) SIRALAMA ve SAYFA NUMARALARI
# =============================================================================
yeni_idler = {k: prs.slides._sldIdLst[27 + i] for i, k in enumerate(yeni)}   # eklenme sirasi = dict sirasi
o = eski_idler                                                               # o[0] = slayt 1
sira = (o[0:6] + [yeni_idler["nir"]] + [o[6]] + [yeni_idler["akural"]] + o[7:22]
        + [yeni_idler[k] for k in ("ddiv", "metrik", "d1", "d2", "d3", "c21", "c22a", "c22b", "c23",
                                   "c3", "cozet", "a1", "a2", "a3", "b12", "b3", "b4", "son")]
        + o[22:27])
liste = prs.slides._sldIdLst
for e in list(liste):
    liste.remove(e)
for e in sira:
    liste.append(e)

for i, slide in enumerate(prs.slides, start=1):         # sag alttaki sayfa numarasi
    for sh in slide.shapes:
        if (sh.has_text_frame and abs(sh.left - Inches(12.11)) < Inches(0.05)
                and abs(sh.top - Inches(6.84)) < Inches(0.05)):
            sh.text_frame.paragraphs[0].runs[0].text = str(i)

prs.save(CIKTI)
print(f"Kaydedildi: {CIKTI}  ({len(prs.slides)} slayt; {len(yeni)} yeni)")
