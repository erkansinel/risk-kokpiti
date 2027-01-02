"""Likidite Kokpiti — Monte Carlo nakit akışı stres testi.

Çalıştırma:  streamlit run app.py
"""
import base64
import hashlib
import html
import io
import os
from dataclasses import astuple, replace
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import veri as V
from motor import AKIS_KATEGORILERI, KAT_AKSIYON, KAT_KUR, KAT_LIMIT, KAT_LIMIT_FAIZ, Ayarlar, alarm_seviyesi, donem_disina_ertelenen, eksik_satis_aylari, hata_payi, risk_duzeyi, satis_dususu_testleri, satis_tahmini_var, segment_korelasyonu, simule_et, sinir_testleri
from sablon import ORNEK_UNVAN, sablon_olustur
from stil import C, CSS, FONT, KATEGORI_RENK, eksen_yazisi
from hikaye import donum_noktasi, hikaye_html

st.set_page_config(page_title="Likidite Kokpiti", page_icon=":material/monitoring:", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(CSS, unsafe_allow_html=True)

VARSAYILAN_YOL = r"C:\Programlarim\montecarlo\montecarlo_veri\Likidite_Sablonu.xlsx"
AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
PLOT_CFG = {"displayModeBar": False, "responsive": True}
# ornek_baslat.bat ayarlar: varsayılan Excel'e bakılmaz, dosya yüklenemez
ORNEK_MODU = os.environ.get("KOKPIT_ORNEK") == "1"
KIYAS_VADELERI = (90, 180, 365)  # karar kartında yan yana gösterilen projeksiyon süreleri (gün)


# ============================================================
# Yardımcılar
# ============================================================
def tl(x):
    return f"{x:,.0f}".replace(",", ".")


def tl_kisa(x):
    a = abs(x)
    if a >= 1e6:
        return f"{x/1e6:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " Mn"
    if a >= 1e3:
        return f"{x/1e3:,.0f}".replace(",", ".") + " Bin"
    return tl(x)


def yuzde(x, ondalik=0):
    return f"%{x:.{ondalik}f}".replace(".", ",")


@st.cache_data(show_spinner=False)
def sablon_bayt(ornek):
    return sablon_olustur(ornek)


@st.cache_data(show_spinner=False)
def veriyi_oku(kaynak, anahtar):
    return V.oku(kaynak)


@st.cache_data(show_spinner=False, max_entries=20)
def simulasyon(anahtar, _veri, ayar_tuple):
    return simule_et(_veri, Ayarlar(*ayar_tuple))


def olcut(sn, kaynakli):
    """Temerrüt olasılığı (%) ve kötü senaryoda kapanmayan açık (TRY)."""
    m = sn.bakiye if kaynakli else sn.bakiye_ham
    return float((m < 0).any(axis=1).mean() * 100), float(np.percentile(np.maximum(-m.min(axis=1), 0), 95))


# Sınır testlerinde yalnız iki sayı saklanır; tam senaryo matrisleri bellekte tutulmaz
@st.cache_data(show_spinner=False, max_entries=120)
def sinir_olcutu(anahtar, _veri, ayar_tuple):
    sn = simule_et(_veri, Ayarlar(*ayar_tuple))
    return olcut(sn, Ayarlar(*ayar_tuple).kaynak_kullan and sn.aksiyonsuz_kaynak_var)


# Satış düşüşü karşılaştırması yalnız istenince hesaplanır; senaryo matrisleri saklanmaz
@st.cache_data(show_spinner=False, max_entries=60)
def dusus_olcutu(anahtar, _veri, ayar_tuple):
    a = Ayarlar(*ayar_tuple)
    sn = simule_et(_veri, a)
    kaynakli = a.kaynak_kullan and sn.aksiyonsuz_kaynak_var
    return (*olcut(sn, kaynakli), float(np.median((sn.bakiye if kaynakli else sn.bakiye_ham)[:, -1])))


def ilk_gun(maske):
    i = np.flatnonzero(maske)
    return int(i[0]) if i.size else None


# Logo uygulama klasöründeki dosyadan okunur; dosya değiştirilmez, beyaz kenar yalnız ekranda kırpılır
LOGO_YOLU = Path(__file__).with_name("Decisora Logo2jpg.jpg")
LOGO_ALT = "Decisora Danışmanlık A.Ş."


@st.cache_data(show_spinner=False)
def logo_uri(yol, degisim):
    """Kenar boşluğu kırpılmış, oranı korunmuş PNG (data URI). Okunamazsa None."""
    try:
        from PIL import Image, ImageChops
        with Image.open(yol) as dosya:
            im = dosya.convert("RGB")
        fark = ImageChops.difference(im, Image.new("RGB", im.size, "white")).convert("L")
        im.paste((255, 255, 255), mask=fark.point(lambda x: 255 if x <= 6 else 0))  # kırık beyaz zemin düz beyaz
        kutu = fark.point(lambda x: 255 if x > 18 else 0).getbbox()
        if kutu:
            pay = round(im.height * 0.02)
            im = im.crop((max(kutu[0] - pay, 0), max(kutu[1] - pay, 0),
                          min(kutu[2] + pay, im.width), min(kutu[3] + pay, im.height)))
        im.thumbnail((720, 288), Image.LANCZOS)
        tampon_ = io.BytesIO()
        im.save(tampon_, "PNG")
        return "data:image/png;base64," + base64.b64encode(tampon_.getvalue()).decode("ascii")
    except Exception:  # logo süstür: eksik veya bozuk dosya uygulamayı durdurmaz
        return None


def logo_html():
    uri = logo_uri(str(LOGO_YOLU), LOGO_YOLU.stat().st_mtime) if LOGO_YOLU.is_file() else None
    return (f"<img class='logo' src='{uri}' alt='{LOGO_ALT} logosu'>" if uri
            else f"<div class='logo-yazi'>{LOGO_ALT}</div>")


def ornegi_ac():
    st.session_state.ornek = True


def ornekten_cik():
    st.session_state.ornek = False


# ============================================================
# Üst kontrol şeridi
# ============================================================
if "tohum" not in st.session_state:
    st.session_state.tohum = 42

ust = st.container(key="ust")
with ust:
    c1, c3, c4 = st.columns([2.4, 0.9, 1.1], gap="small", vertical_alignment="center")
with c1:
    st.markdown(f"<div class='marka'>{logo_html()}<div class='ad-urun'>Likidite Kokpiti<span>nakit akışı stres "
                "testi</span></div></div>", unsafe_allow_html=True)
with c3:
    with st.popover("Varsayımlar", width="stretch", type="primary"):
        st.markdown("Bir ayarı değiştirince sonuç aynı veriyle yeniden hesaplanır.")
        iterasyon = st.slider("Senaryo sayısı", 500, 10000, 2000, 500,
                              help="Çok senaryo, rastgeleliğin payını küçültür; varsayımları doğrulamaz.")
        gun = st.slider("Projeksiyon (gün)", 30, 365, 90, 5,
                        help="Uzun dönem daha çok ödeme ve tahsilat içerir. Satış tahmini bu dönemi "
                             "kapsamıyorsa sonraki aylarda yeni satış sıfır sayılır.")
        kaynak_kullan = st.toggle("Limit ve yönetim aksiyonlarını kullan", True,
                                  help="Açıkken bakiye tamponun altına düşünce model kaynakları sırayla kullanır.")
        borc_erteleme = st.toggle("Tedarikçi ödemelerini maks. ertelemede yap (iyimser)", False,
                                  help="Kapalıyken borçlar sözleşme vadesinde ödenir (stres varsayımı). "
                                       "Kritik tedarikçi ve verilen çek hiçbir zaman ertelenmez.")
        rho_m = st.slider("Piyasa korelasyonu", 0.0, 0.8, 0.30, 0.05,
                          help="Müşterilerin krizde birlikte gecikme / ödememe eğilimi. 0 = bağımsız.")
        rho_s = st.slider("Segment içi ek korelasyon", 0.0, 0.5, 0.20, 0.05,
                          help="Aynı segmentteki müşterilerin ek ortak riski.")
        rho_s_uygulanan = segment_korelasyonu(rho_m, rho_s)
        if rho_s_uygulanan < rho_s - 1e-9:
            st.warning(f"Piyasa + segment korelasyonu en fazla 0,95 olabilir. Modelde segment için "
                       f"{rho_s_uygulanan:.2f} uygulanıyor.".replace("0.", "0,"))
        kur_artis = st.slider("Yıllık beklenen kur artışı (%)", 0, 100, 25, 5,
                              help="Döviz ödemelerinin, tahsilatlarının ve mevduatın TL karşılığını değiştirir.") / 100
        kur_vol = st.slider("Yıllık kur oynaklığı (%)", 0, 60, 15, 5,
                            help="Yüksekse kur senaryoları birbirinden daha çok ayrışır.") / 100
with c4:
    if st.button("Yeniden simüle et", width="stretch", type="tertiary",
                 help="Aynı dosya ve ayarlarla yeni bir rastgele senaryo seti çeker. Rakamlar hata payı kadar "
                      "oynayabilir; bu, verinin veya riskin değiştiği anlamına gelmez."):
        st.session_state.tohum = int(np.random.randint(0, 1_000_000))


# ============================================================
# Veri
# ============================================================
def dosya_degisimini_izle(icerik):
    """Dosya içeriği her değiştiğinde sayaç artar; kur onayı kutusu bu sayaca bağlı olduğu için boş gelir.
    Eski dosyaya geri dönmek eski onayı geri getirmez."""
    imza = None if icerik is None else hashlib.md5(icerik).hexdigest()
    if st.session_state.get("dosya_imzasi", "") != imza:
        st.session_state.dosya_imzasi = imza
        st.session_state.dosya_surumu = st.session_state.get("dosya_surumu", 0) + 1


def dur(baslik, cozum):
    st.error(f"**Sonuç üretilmedi.** {baslik}\n\n**Çözüm:** {cozum}")
    st.stop()


# Örnek veri hata durumunda kendiliğinden yüklenmez: kullanıcı düğmeyle, dosya yükleyerek veya örnek modunda seçer.
ornek_secildi = ORNEK_MODU or bool(st.session_state.get("ornek"))
varsayilan_var = os.path.exists(VARSAYILAN_YOL)
kaynak_var = ornek_secildi or varsayilan_var or st.session_state.get("dosya") is not None
with ust:
    with st.expander("Excel dosyası: şablon indir, yükle veya örneği dene", expanded=not kaynak_var):
        a1, a2, a3 = st.columns(3, gap="medium")
        with a1:
            st.markdown("**1. Boş şablonu indirin**  \nExcel'de doldurup kaydedin.")
            st.download_button("Boş şablonu indir", sablon_bayt(False), "Likidite_Sablonu.xlsx", width="stretch",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        with a2:
            st.markdown("**2. Doldurduğunuz dosyayı yükleyin**  \nKaldırmak için dosya adının yanındaki × işareti.")
            yuklenen = st.file_uploader("Şirket Excel'i (.xlsx)", type=["xlsx"], disabled=ORNEK_MODU,
                                        key="dosya", on_change=ornekten_cik, label_visibility="collapsed")
        with a3:
            st.markdown("**3. Önce denemek isterseniz**  \nUydurma verili, etiketli örnek.")
            if st.session_state.get("ornek") and not ORNEK_MODU:
                st.button("Örnekten çık", on_click=ornekten_cik, width="stretch")
            else:
                st.button("Sentetik örneği aç", on_click=ornegi_ac, width="stretch", disabled=ORNEK_MODU)
            st.download_button("Örnek dosyayı indir", sablon_bayt(True), "Likidite_Sablonu_ORNEK.xlsx",
                               width="stretch",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

if ORNEK_MODU:
    st.warning("**SENTETİK ÖRNEK MODU · ÖRNEK VERİ: bu sonuçlar şirketinize ait değildir.** Şirket Excel'iniz "
               "açılmaz ve dosya yüklenemez. Gerçek veri için bu pencereyi kapatıp **baslat.bat** ile açın.")
    kaynak, anahtar, ad = sablon_bayt(True), "ornek-modu", "Sentetik örnek"
elif st.session_state.get("ornek"):
    st.warning("**SENTETİK ÖRNEK · ÖRNEK VERİ: bu sonuçlar şirketinize ait değildir.** Kendi verinize dönmek için "
               "**Excel dosyası** bölümünden **Örnekten çık** düğmesine basın ya da dosyanızı yükleyin.")
    kaynak, anahtar, ad = sablon_bayt(True), "ornek-modu", "Sentetik örnek"
elif yuklenen is not None:
    ham = yuklenen.getvalue()
    kaynak, anahtar, ad = ham, hashlib.md5(ham).hexdigest(), f"Yüklenen dosya ({yuklenen.name})"
elif os.path.exists(VARSAYILAN_YOL):
    # içerik aşağıda bir kez okunur; anahtar dosya zamanından değil içerikten türetilir
    kaynak, anahtar, ad = None, None, f"Varsayılan dosya ({VARSAYILAN_YOL})"
else:
    dosya_degisimini_izle(None)
    dur(f"Varsayılan Excel bulunamadı: `{VARSAYILAN_YOL}`. Uygulama bu dosyayı kendisi oluşturmaz.",
        "Yukarıdaki üç adımı izleyin: boş şablonu indirip doldurun ve yükleyin. Yalnızca denemek için "
        "**Sentetik örneği aç** düğmesine basın. Dosyayı varsayılan yola koyarsanız sayfayı yenileyin (F5).")

try:
    if kaynak is None:  # varsayılan dosya: önbellek, simülasyon ve kur onayı bu tek okumadan beslenir
        try:
            kaynak = Path(VARSAYILAN_YOL).read_bytes()
        except OSError as e:  # kilitli veya bu arada silinmiş / taşınmış
            dosya_degisimini_izle(None)
            raise V.SablonHatasi(f"Excel dosyası açılamadı: {e}")
        anahtar = hashlib.md5(kaynak).hexdigest()
    dosya_degisimini_izle(kaynak)
    v = veriyi_oku(kaynak, anahtar)
except Exception as e:  # şema eksik, dosya kilitli/bozuk, beklenmeyen sayfa düzeni
    neden = str(e) if isinstance(e, V.SablonHatasi) else f"Beklenmeyen dosya düzeni ({type(e).__name__}: {e})"
    dur(f"{ad} okunamadı. {neden}",
        "Dosyanın .xlsx olduğunu, başka programda kilitli olmadığını ve sayfa/sütun adlarının **boş şablon** "
        "ile aynı olduğunu kontrol edin; düzeltip sayfayı yenileyin ya da yeniden yükleyin.")

if v.engelleyen:
    st.error("**Sonuç üretilmedi.** Aşağıdaki hatalar giderilmeden hesap yapılırsa sonuç yanıltıcı olur. "
             "Hatalı satırlar atlanarak hesap yapılmaz, çünkü atlamak (ör. bir ödemeyi) sonucu olduğundan iyi "
             "gösterebilir. Excel'i düzeltip kaydedin ve yeniden yükleyin (varsayılan dosyada sayfayı yenilemeniz "
             "yeterli).\n\n"
             + "\n".join(f"- **{b.sayfa}**: {b.mesaj.rstrip('.')}. *Düzeltme:* {b.duzeltme}" for b in v.engelleyen))
    st.stop()

# Olağandışı kur: değer düzeltilmez; bu dosya ve bu kur değerleri için açık onay olmadan sonuç gösterilmez.
# Kurlar dosyanın içindedir: dosya veya kur değişince sayaç artar ve kutu yeniden boş gelir.
if v.kur_uyarilari:
    degerler = " · ".join(f"{a.removesuffix(' Kuru')} = {V.kur_yazisi(x)}" for a, x in v.kur_onay_anahtari)
    st.warning("**Olağandışı döviz kuru.** Ondalık ayracı hatası olabilir (ör. 46,25 yerine 4625). Değer "
               "değiştirilmedi.\n\n" + "\n".join(f"- {m}" for m in v.kur_uyarilari))
    if not st.checkbox(f"{degerler} doğru; bu dosya için bu değerlerle hesapla",
                       key=f"kur_onayi|{st.session_state.dosya_surumu}"):
        dur(f"{ad} için kur onayı verilmedi.",
            "Kur yanlışsa Excel'de 0_Parametreler sayfasında düzeltip kaydedin ve sayfayı yenileyin ya da yeniden "
            "yükleyin. Değer doğruysa yukarıdaki kutuyu işaretleyin.")

ayar = Ayarlar(iterasyon=iterasyon, gun=gun, tohum=st.session_state.tohum, borc_erteleme=borc_erteleme,
               rho_piyasa=rho_m, rho_segment=rho_s, kur_artis=kur_artis, kur_oynaklik=kur_vol,
               kaynak_kullan=kaynak_kullan, kur_onayi=v.kur_onay_anahtari)
with st.spinner(f"Hesaplanıyor: {ad} · {gun} gün · {tl(iterasyon)} senaryo"):
    s = simulasyon(anahtar, v, astuple(ayar))

bas = v.analiz_tarihi
tampon = s.tampon


def tarih_str(i):
    if i is None or pd.isna(i):
        return "—"
    t = bas + timedelta(days=int(i))
    return f"{t.day} {AYLAR[t.month - 1]} {t.year}"


# Uygulama düzeyinde ek veri kontrolü: satış tahmini projeksiyonun her ayını kapsıyor mu?
bulgular = list(v.bulgular)
eksik_aylar = ", ".join(f"{AYLAR[t.month - 1]} {t.year}" for t in eksik_satis_aylari(v, gun))
eksik_satis_notu = (f"Satış tahmini şu aylar için girilmemiş: {eksik_aylar}. Bu aylarda yeni satış tahsilatı "
                    "sıfır kabul ediliyor.") if eksik_aylar else ""
if eksik_satis_notu:
    bulgular.append(V.Bulgu("uyari", "8_Satis_Tahmini", eksik_satis_notu))

# ============================================================
# Metrikler
# ============================================================
kaynakli = kaynak_kullan and s.aksiyonsuz_kaynak_var
B = s.bakiye if kaynakli else s.bakiye_ham
p5, p25, p50, p75, p95 = np.percentile(B, [5, 25, 50, 75, 95], axis=0)
h5, h50 = np.percentile(s.bakiye_ham, [5, 50], axis=0)

temerrut = float((B < 0).any(axis=1).mean() * 100)
temerrut_ham = float((s.bakiye_ham < 0).any(axis=1).mean() * 100)
ihtiyac_p95 = float(np.percentile(s.finansman_ihtiyaci, 95))
ihtiyac_p50 = float(np.median(s.finansman_ihtiyaci))
ilk_ihtiyac = ilk_gun(h5 < tampon)          # kötü senaryoda tampon delinmeye başlıyor
ilk_risk = ilk_gun(p5 < 0)                  # gösterilen seride %5 alt sınır eksiye
ilk_kriz = ilk_gun(p50 < 0)                 # gösterilen seride medyan eksiye
kapanis = float(p50[-1])
acik_kredi = float(np.median(s.acik_kredi))
faiz = float(s.faiz_maliyeti.mean())
kalan_acik = float(np.percentile(np.maximum(-B.min(axis=1), 0), 95))

# ============================================================
# Başlık
# ============================================================
uyari_say = sum(b.seviye == "uyari" for b in bulgular)
# Sonucu değiştirebilecek notlar: uyarılar ve hiç okunamayan sayfa / kolonlar
onemli = [b for b in bulgular if b.seviye == "uyari" or b.mesaj.startswith("Sayfa yok") or "kolonu yok" in b.mesaj]
durum = f"{len(onemli)} veri notu var" if onemli else "Veri kontrolleri temiz"
st.markdown(
    f"<div class='ad-sirket'>{html.escape(str(v.parametre['Şirket Unvanı']))}</div>"
    f"<div class='kapsam'>{bas:%d.%m.%Y} itibarıyla {gun} günlük analiz · {tl(iterasyon)} senaryo · "
    f"minimum nakit tamponu {tl(tampon)} ₺"
    + (" (girilmemiş veya sıfır)" if tampon == 0 else "") + f" · {durum}</div>", unsafe_allow_html=True)


def ondalik(x):
    return f"{x:.2f}".replace(".", ",")


ornek_verisi = ornek_secildi or v.parametre["Şirket Unvanı"] == ORNEK_UNVAN


# Boş dosyada "açık görünmüyor" demek yanıltıcı olur; hiç kayıt yoksa sonuç ekranı gösterilmez
if not any(len(df) for df in v.tablolar.values()):
    st.info("**Bu dosyada hesaplanacak kayıt yok.** Banka/kasa, alacak, borç ve diğer sayfaları doldurup Excel'i "
            "kaydedin; ardından yeniden yükleyin. Boş dosya likiditenin güvenli olduğu anlamına gelmez.")
    st.stop()

risk_etiket = f"{risk_duzeyi(temerrut)} risk"
rapor = s.kaynak_raporu
if not kaynak_kullan:  # kaynaklar kapalıyken kredi limiti gösterilmez
    rapor = rapor[rapor["Grup"] != "Kredi Limiti"]
kullanilan = rapor[rapor["Kullanılma Olasılığı"] >= 20].sort_values("İlk Kullanım Günü")
sira_html = "".join(
    f"<li><b>{r['Kaynak']}</b> — {tl_kisa(r['Medyan Kullanım'])} ₺, ~{tarih_str(r['İlk Kullanım Günü'])} "
    f"(senaryoların {yuzde(r['Kullanılma Olasılığı'])} kadarında gerekiyor)</li>"
    for _, r in kullanilan.head(4).iterrows())

seviye = alarm_seviyesi(kaynakli, temerrut, ihtiyac_p95, ilk_ihtiyac, ilk_risk, ilk_kriz)

def kaynak_ve_notlar():
    """Sonucun veri kaynağı, seçili varsayımlar ve sonucu etkileyebilecek veri notları."""
    secimler = [f"kaynaklar {'açık' if kaynak_kullan else 'kapalı'}",
                f"tedarikçi ertelemesi {'açık' if borc_erteleme else 'kapalı'}",
                f"korelasyon {ondalik(rho_m)} / {ondalik(rho_s_uygulanan)}",
                f"kur artışı {yuzde(kur_artis * 100)}", f"oynaklık {yuzde(kur_vol * 100)}",
                f"senaryo seti {st.session_state.tohum}"]
    st.markdown(
        f"<div class='damga'><b>Bu sonucun kaynağı:</b> {html.escape(ad)} · ekran {datetime.now():%H:%M:%S}"
        "<ul class='varsayim' aria-label='Varsayımlar'>" + "".join(f"<li>{x}</li>" for x in secimler)
        + "</ul></div>", unsafe_allow_html=True)
    if v.parametre["Şirket Unvanı"] == ORNEK_UNVAN and not ornek_secildi:
        st.warning("**ÖRNEK VERİ: bu sonuçlar şirketinize ait değildir.**")
    if onemli:
        st.warning("**Veri notları sonucu etkileyebilir (hesap durdurulmadı):**\n\n"
                   + "\n".join(f"- **{b.sayfa}**: {b.mesaj}" for b in onemli[:8])
                   + (f"\n- … ve {len(onemli) - 8} not daha (sayfanın altındaki Veri kontrolleri)."
                      if len(onemli) > 8 else ""))


# ============================================================
# Karar: en önemli sonuç tek cümlede
# ============================================================
if seviye == "kirmizi":
    etiket, renk = "■ Kırmızı alarm", C["red"]
    if kaynakli:
        baslik = "Mevcut kaynaklar yetersiz: yeni finansman veya yapısal önlem gerekiyor."
        metin = (f"Tüm limitler ve yönetim aksiyonları kullanılsa bile senaryoların <b>{yuzde(temerrut)}</b> kadarında nakit "
                 f"eksiye düşüyor{f'; medyan senaryoda <b>{tarih_str(ilk_kriz)}</b> tarihinde' if ilk_kriz is not None else ''}. "
                 f"Kötü senaryoda kapatılamayan açık <b>{tl(kalan_acik)} ₺</b>. Borç yapılandırması veya maliyet "
                 f"önlemi de değerlendirilmeli.")
    else:
        baslik = f"Acil finansman gerekli: medyan senaryoda nakit {tarih_str(ilk_kriz)} tarihinde eksiye düşüyor."
        metin = f"Kaynak kullanılmadan, kötü senaryoda gereken ek kaynak <b>{tl(ihtiyac_p95)} ₺</b>."
elif seviye == "sari":
    etiket, renk = "▲ Sarı alarm", C["amber"]
    if kaynakli:
        baslik = "Kaynak planı devreye alınmalı."
        metin = (("Kaynak kullanılmazsa kötü senaryoda nakit tamponun altına iniyor; "
                  if ilk_ihtiyac is not None else
                  "Kaynak kullanılmazsa bazı senaryolarda, farklı günlerde, nakit tamponun altına iniyor; ")
                 + f"kötü senaryoda gereken ek kaynak <b>{tl(ihtiyac_p95)} ₺</b>. Aşağıdaki kaynak planı uygulanırsa "
                 f"temerrüt olasılığı kaynaksız <b>{yuzde(temerrut_ham, 1)}</b>, kaynaklarla <b>{yuzde(temerrut, 1)}</b>.")
    else:
        baslik = "İzleme ve nakit tamponu gerekli."
        metin = ((f"Medyan pozitif, ancak kötü senaryolarda nakit <b>{tarih_str(ilk_risk)}</b> tarihinde eksiye düşüyor. "
                  if ilk_risk is not None else
                  f"Medyan pozitif, ancak senaryoların <b>{yuzde(temerrut)}</b> kadarında nakit farklı günlerde eksiye düşüyor. ")
                 + f"Kötü senaryoda gereken ek kaynak <b>{tl(ihtiyac_p95)} ₺</b>.")
else:
    etiket, renk = "● Yeşil alan", C["green"]
    baslik = "Bu varsayımlarla açık görünmüyor."
    metin = (("Girilen veriler ve aşağıdaki varsayımlar altında, kötü senaryoda da nakit tamponu korunuyor. "
              if kaynakli else
              "Girilen veriler ve aşağıdaki varsayımlar altında bakiye eksiye düşmüyor (günlük %5 çizgisi). ")
             + f"Dönem sonu medyan beklentisi <b>{tl(kapanis)} ₺</b>. Bu bir güvence değildir.")
# Tek zaman çizgisi: kartta geçen bütün kritik günler, hangi seriye ait olduğu yazılarak tarih sırasıyla
ek = " (kaynaklarla)" if kaynakli else ""
adimlar = [(ilk_ihtiyac, "Kötü senaryo: " + ("tampon altı" if tampon > 0 else "nakit eksi")
            + (" (kaynak kullanılmazsa)" if kaynakli else ""))] if kaynakli or tampon > 0 else []
adimlar += [(ilk_risk, f"Kötü senaryo: nakit eksi{ek}"), (ilk_kriz, f"Medyan senaryo: nakit eksi{ek}")]
adimlar = sorted(((g, ad_) for g, ad_ in adimlar if g is not None), key=lambda x: x[0])
if adimlar:
    zaman = "".join(f"<div><dt>{ad_}</dt><dd>{tarih_str(g)}</dd></div>" for g, ad_ in adimlar)
else:
    zaman = ("<div><dt>Kritik tarih</dt><dd>"
             + ("Senaryoya göre değişiyor" if temerrut > 0 or ihtiyac_p95 > 0 else "Dönem içinde yok")
             + "</dd></div>")
if kaynakli and seviye == "kirmizi":
    tutar_basligi, tutar_degeri = "Kaynaklar sonrası kalan açık (kötü senaryo)", kalan_acik
else:
    tutar_basligi, tutar_degeri = "Gereken ek kaynak (kaynak kullanılmadan, kötü senaryo)", ihtiyac_p95

kayan = donem_disina_ertelenen(v, gun) if borc_erteleme else None
erteleme_notu = ""
if kayan:
    aralik = " – ".join(dict.fromkeys(tarih_str((kayan[k] - bas).days) for k in ("ilk", "son")))
    erteleme_notu = (
        f"<p class='karar-notu'><b>Ertelenen borç dönem dışında kaldı:</b> {tl(kayan['adet'])} tedarikçi ödemesi, "
        f"<b>{tl(kayan['tutar'])} ₺</b> (analiz günü kuruyla), dönem sonrasına kaydı ({aralik}). Borç devam ediyor; "
        "bu ekrandaki sonuçlar bu ödemeyi içermez.</p>")

# Aynı veri ve ayarlarla farklı sürelerde temerrüt: kısa ufuk uzun vadedeki riski gizlemesin
vade_html, eksik_vade, vade_degerleri = [], False, {}
with st.spinner("Vade karşılaştırması hesaplanıyor…"):
    for g in sorted({*KIYAS_VADELERI, gun}):
        t_vade = temerrut if g == gun else sinir_olcutu(f"{anahtar}|vade-{g}", v, astuple(replace(ayar, gun=g)))[0]
        vade_degerleri[g] = t_vade
        yildiz = "*" if eksik_satis_aylari(v, g) else ""
        eksik_vade = eksik_vade or bool(yildiz)
        secili = " secili" if g == gun else ""
        vade_html.append(f"<li class='vade{secili}'><span>{g} gün{yildiz}</span><b>{yuzde(t_vade, 1)}</b>"
                         f"<span>{risk_duzeyi(t_vade)}</span></li>")
vade_blogu = (f"<div class='vade-baslik'>Süreye göre temerrüt olasılığı{' (kaynaklarla)' if kaynakli else ''}</div>"
              f"<ul class='vadeler'>{''.join(vade_html)}</ul>"
              + ("<div class='vade-baslik'>* Bazı aylarda satış tahmini yok; o aylarda yeni satış sıfır sayılır.</div>"
                 if eksik_vade else ""))

rozetler = (f"<span class='seviye'>{etiket}</span><span class='rozet'>Temerrüt riski: {risk_duzeyi(temerrut)} "
            f"({yuzde(temerrut, 1)})</span>"
            + ("<span class='rozet'>Örnek veri · şirketinize ait değil</span>" if ornek_verisi else "")
            + (f"<span class='rozet'>{len(onemli)} veri notu aşağıda</span>" if onemli else ""))
st.markdown(f"<section class='karar' style='--tc:{renk}' aria-label='Nakit kararı'><div class='rozetler'>{rozetler}</div>"
            f"<h2>{baslik}</h2><div class='ozet'><dl class='olgu zaman'>{zaman}</dl>"
            f"<dl class='olgu'><div><dt>{tutar_basligi}</dt><dd>{tl(tutar_degeri)} ₺</dd></div></dl></div><p>{metin}</p>"
            + vade_blogu
            + (f"<p class='karar-notu'><b>Eksik satış tahmini:</b> {eksik_satis_notu}</p>" if eksik_satis_notu else "")
            + erteleme_notu + "</section>", unsafe_allow_html=True)
kaynak_ve_notlar()


# ============================================================
# Dört ölçüt
# ============================================================
def kpi(baslik, deger, birim, not_):
    return (f"<div class='kpi'><div class='kpi-t'>{baslik}</div><div class='kpi-v'>{deger}<small>{birim}</small></div>"
            f"<div class='kpi-n'>{not_.replace(' Mn', '&nbsp;Mn').replace(' Bin', '&nbsp;Bin')}</div></div>")


net = kapanis - s.baslangic_nakdi
# Kredi nakit değildir: ana tutara eklenmez; yalnız kaynaklar açıkken koşullu üst sınır olarak yazılır
acilis_notu = "Bloke tutarlar düşülmüş nakit"
if kaynak_kullan and s.limit_olasi > 0:
    acilis_notu += (f"<br>Koşullu ek kredi: en fazla {tl_kisa(s.limit_olasi)} ₺. Banka limiti kesebilir; "
                    "garanti değildir.")
if ihtiyac_p95 > 0:
    ihtiyac_kpi = kpi("Finansman ihtiyacı (kötü senaryo)", tl_kisa(ihtiyac_p95), "TRY",
                      (f"Kötü senaryoda ilk açık: {tarih_str(ilk_ihtiyac)}" if ilk_ihtiyac is not None
                       else "Açık günü senaryoya göre değişiyor")
                      + (f" · medyan senaryoda {tl_kisa(ihtiyac_p50)}" if ihtiyac_p50 > 0
                         else " · senaryoların en az yarısında ek kaynak gerekmiyor"))
else:
    ihtiyac_kpi = kpi("Finansman ihtiyacı", "0", "TRY", "Tampon kötü senaryoda bile korunuyor")
st.markdown("<div class='olcutler'>"
    + kpi("Temerrüt olasılığı" + (" (kaynaklarla)" if kaynakli else ""), yuzde(temerrut, 1), "",
          (f"Kaynaksız {yuzde(temerrut_ham)} · " if kaynakli else "") + risk_etiket)
    + ihtiyac_kpi
    + kpi("Dönem sonu nakit (medyan)", tl_kisa(kapanis), "TRY",
          f"{'Artış +' if net >= 0 else 'Azalış '}{tl_kisa(net)} net"
          + (f" · {tl_kisa(acik_kredi)} açık kredi" if acik_kredi > 0 else ""))
    + kpi("Açılış nakdi", tl_kisa(s.baslangic_nakdi), "TRY", acilis_notu)
    + "</div>", unsafe_allow_html=True)


def bolum(baslik, alt=""):
    st.markdown(f"<div class='bolum' role='heading' aria-level='2'>{baslik}</div>"
                + (f"<div class='bolum-alt'>{alt}</div>" if alt else ""), unsafe_allow_html=True)


def tablo(basliklar, satirlar, sayisal=(), temel_ilk=False):
    sinif = lambda i: " class='sayi'" if i in sayisal else ""
    bas_ = "".join(f"<th scope='col'{sinif(i)}>{b}</th>" for i, b in enumerate(basliklar))
    govde = "".join(
        f"<tr{' class=\'temel\'' if temel_ilk and n == 0 else ''}>"
        + "".join(f"<td{sinif(i)}>{h}</td>" for i, h in enumerate(satir)) + "</tr>"
        for n, satir in enumerate(satirlar))
    st.markdown(f"<div class='tablo' tabindex='0' role='region' aria-label='Tablo: {basliklar[0]}'><table><thead><tr>{bas_}</tr></thead><tbody>{govde}</tbody></table></div>",
                unsafe_allow_html=True)


# ============================================================
# Grafik yardımcıları
# ============================================================
def ortak_layout(fig, yukseklik, **kw):
    fig.update_layout(
        height=yukseklik, font=dict(family=FONT, size=14, color=C["text"]),
        paper_bgcolor=C["card"], plot_bgcolor=C["card"],
        margin=dict(t=10, b=10, l=10, r=10), separators=",.",
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=C["slate"], font=dict(family=FONT, size=16, color=C["text"])),
        **kw)
    fig.update_xaxes(showgrid=False, zeroline=False, showline=True, linecolor="#C7C7CC",
                     tickfont=dict(color=C["muted"], size=13))
    fig.update_yaxes(showgrid=True, gridcolor="#EDEDF0", zeroline=False, tickfont=dict(color=C["muted"], size=13))
    return fig


def lejant():
    """Grafiğin altında: dar ekranda satırlara bölünür, üstteki risk tarihiyle çakışmaz."""
    return dict(orientation="h", yanchor="top", y=-0.14, xanchor="left", x=0,
                font=dict(size=13, color=C["text"]), bgcolor="rgba(0,0,0,0)")


def para_ekseni(fig, en_az, en_cok):
    """Y ekseni etiketleri Türkçe (Mn / Bin); sıfır her zaman işaretlidir."""
    en_az, en_cok = min(float(en_az), 0.0), max(float(en_cok), 0.0)
    ham = (en_cok - en_az) / 4 or 1.0
    taban = 10 ** np.floor(np.log10(ham))
    adim = next(k * taban for k in (1, 2, 2.5, 5, 10) if k * taban >= ham)
    degerler = np.arange(np.floor(en_az / adim), np.ceil(en_cok / adim) + 1) * adim
    fig.update_yaxes(tickmode="array", tickvals=degerler.tolist(), ticktext=[eksen_yazisi(d) for d in degerler])


x = s.tarihler

# ============================================================
# Projeksiyon
# ============================================================
bolum("Nakit bakiyesi projeksiyonu",
      ("Kaynaklar kullanılarak. " if kaynakli else "Kaynak kullanılmadan. ")
      + "Gölgeli alanlar senaryoların %25–75 ve %5–95 aralığıdır (her gün için ayrı yüzdelik).")
fig = go.Figure()
fig.add_trace(go.Scatter(x=x, y=p95, line=dict(width=0), hoverinfo="skip", showlegend=False))
fig.add_trace(go.Scatter(x=x, y=p5, line=dict(width=0), fill="tonexty", fillcolor="rgba(0,102,204,0.08)",
                         hoverinfo="skip", name="%5–95 aralığı"))
fig.add_trace(go.Scatter(x=x, y=p75, line=dict(width=0), hoverinfo="skip", showlegend=False))
fig.add_trace(go.Scatter(x=x, y=p25, line=dict(width=0), fill="tonexty", fillcolor="rgba(0,102,204,0.18)",
                         hoverinfo="skip", name="%25–75 aralığı"))
fig.add_trace(go.Scatter(x=x, y=p5, name="Kötü senaryo (%5)", line=dict(color=C["red"], width=1.5, dash="dot"),
                         hovertemplate="%{y:,.0f} ₺"))
if kaynakli:
    fig.add_trace(go.Scatter(x=x, y=h50, name="Kaynaksız medyan",
                             line=dict(color=C["slate"], width=1.8, dash="dash"), hovertemplate="%{y:,.0f} ₺"))
fig.add_trace(go.Scatter(x=x, y=p50, name="Medyan" + (" (kaynaklarla)" if kaynakli else ""),
                         line=dict(color=C["blue"], width=3.5), hovertemplate="<b>%{y:,.0f} ₺</b>"))
fig.add_hline(y=0, line_color=C["text"], line_width=1.5, annotation_text="Sıfır", annotation_bgcolor="rgba(255,255,255,0.85)",
              annotation_position="bottom right", annotation_font=dict(size=13, color=C["text"]))
if tampon > 0:
    fig.add_hline(y=tampon, line_dash="longdash", line_color=C["amber"], line_width=1.5,
                  annotation_text=f"Tampon {tl_kisa(tampon)} ₺", annotation_position="top left",
                  annotation_bgcolor="rgba(255,255,255,0.85)",
                  annotation_font=dict(size=13, color=C["amber"]))
# Kötü senaryonun eksiye düştüğü dönemler (ardışık gün blokları)
negatif = np.r_[False, p5 < 0, False]
sinirlar = np.flatnonzero(np.diff(negatif.astype(int)))
for b0, b1 in zip(sinirlar[::2], sinirlar[1::2]):
    fig.add_vrect(x0=x[b0], x1=x[b1 - 1], line_width=0, layer="below", fillcolor="rgba(179,38,30,0.06)")
if ilk_risk is not None:  # yazı çizim alanının üstünde durur; tarih sağdaysa sola doğru yazılır
    fig.add_vline(x=x[ilk_risk], line_color=C["red"], line_width=1, line_dash="dot")
    fig.add_annotation(x=x[ilk_risk], y=1, yref="paper", yanchor="bottom", showarrow=False,
                       xanchor="left" if ilk_risk < gun / 2 else "right",
                       text=f"{tarih_str(ilk_risk)}: kötü senaryoda eksi", font=dict(color=C["red"], size=13))
dip = int(np.argmin(p5))
if p5[dip] < p5[0]:  # kötü senaryonun dibi: eksen ölçeğinden okumaya gerek kalmasın
    fig.add_annotation(x=x[dip], y=p5[dip], text=f"En düşük {tl_kisa(p5[dip])} ₺ · {tarih_str(dip)}",
                       showarrow=True, arrowcolor=C["red"], arrowwidth=1, ax=-90 if dip > gun / 2 else 90, ay=-28,
                       bgcolor="rgba(255,255,255,0.92)", font=dict(size=13, color=C["red"]))
ortak_layout(fig, 440, hovermode="x unified", legend=lejant())
fig.update_xaxes(tickformat="%d.%m.%y", hoverformat="%d.%m.%Y", nticks=6)
para_ekseni(fig, min(p5.min(), h50.min() if kaynakli else 0), max(p95.max(), tampon))
fig.update_layout(margin=dict(t=36, b=10, l=10, r=10))
st.plotly_chart(fig, width="stretch", config=PLOT_CFG)

bolum("Nakit ne zaman tükenir?",
      "Her tarih için, o güne kadar en az bir gün eksi bakiye görmüş senaryoların payı. Süre kartındaki 90 ve 180 "
      "günlük değerler o süreyle ayrı hesaplandığından küçük fark gösterebilir.")
tukenme = go.Figure()
if kaynakli:
    tukenme.add_trace(go.Scatter(x=x, y=np.logical_or.accumulate(s.bakiye_ham < 0, axis=1).mean(axis=0) * 100,
                                 name="Kaynak kullanılmadan", line=dict(color=C["slate"], width=1.8, dash="dash"),
                                 hovertemplate="%{y:.1f}%"))
birikimli = np.logical_or.accumulate(B < 0, axis=1).mean(axis=0) * 100
tukenme.add_trace(go.Scatter(x=x, y=birikimli, name="Kaynaklarla" if kaynakli else "Eksiye düşmüş senaryolar",
                             line=dict(color=C["red"], width=3), hovertemplate="<b>%{y:.1f}%</b>"))
ortak_layout(tukenme, 300, hovermode="x unified", legend=lejant())
tukenme.update_xaxes(tickformat="%d.%m.%y", hoverformat="%d.%m.%Y", nticks=6)
tukenme.update_yaxes(rangemode="tozero", ticksuffix="%")
st.plotly_chart(tukenme, width="stretch", config=PLOT_CFG, key="tukenme")

with st.expander("Nakit hikayesi (animasyon)"):
    noktalar = [donum_noktasi(
        0, C["blue"], "Başlangıç", f"Açılışta {tl_kisa(s.baslangic_nakdi)} ₺ nakit var",
        (f"Ayrıca en fazla {tl_kisa(s.limit_olasi)} ₺ koşullu kredi görünüyor. Bu nakit değildir; banka limiti "
         "kesebilir.") if kaynak_kullan and s.limit_olasi > 0 else "Bloke tutarlar düşülmüştür.", tarih_str(0))]
    if tampon > 0 and ilk_ihtiyac is not None:
        noktalar.append(donum_noktasi(
            ilk_ihtiyac, C["amber"], "İlk uyarı", "Kötü senaryo tamponun altına iniyor",
            ("Kaynak kullanılmazsa nakit " if kaynakli else "Nakit ") + f"{tl_kisa(tampon)} ₺ tamponun altına düşüyor.",
            tarih_str(ilk_ihtiyac)))
    ilk_kaynak = rapor[(rapor["Kullanılma Olasılığı"] >= 5) & rapor["İlk Kullanım Günü"].notna()]
    if kaynakli and len(ilk_kaynak):
        r = ilk_kaynak.sort_values("İlk Kullanım Günü").iloc[0]
        g_ = int(r["İlk Kullanım Günü"])
        noktalar.append(donum_noktasi(
            g_, C["amber"], "Kaynak devrede", "Kaynak kullanımı başlıyor",
            f"{r['Kaynak']}, {tl_kisa(r['Medyan Kullanım'])} ₺. Senaryoların {yuzde(r['Kullanılma Olasılığı'])} "
            "kadarında gerekiyor; tarih bu senaryoların medyanıdır.", tarih_str(g_)))
    for g_ in (90, 180):
        if g_ < gun:
            noktalar.append(donum_noktasi(
                g_ - 1, C["amber"], f"{g_}. gün", f"İlk {g_} günde risk {yuzde(vade_degerleri[g_], 1)}",
                "Bu süre içinde en az bir gün eksi bakiye görme olasılığı.", tarih_str(g_ - 1)))
    if ilk_risk is not None:
        noktalar.append(donum_noktasi(
            ilk_risk, C["red"], "Kırılma", "Kötü senaryoda nakit eksiye düşüyor",
            ("Kaynak planı uygulansa bile " if kaynakli else "Kaynak kullanılmadan ")
            + "günlük %5 çizgisi sıfırın altına iniyor.", tarih_str(ilk_risk)))
    if ilk_kriz is not None:
        noktalar.append(donum_noktasi(
            ilk_kriz, C["red"], "Medyan eksi", "Medyan senaryoda nakit eksiye düşüyor",
            "Senaryoların yarısında bu tarihte bakiye sıfırın altında.", tarih_str(ilk_kriz)))
    noktalar.append(donum_noktasi(
        gun - 1, C["red"] if temerrut >= 5 else C["blue"], "Dönem sonu",
        f"{gun} günde temerrüt olasılığı {yuzde(temerrut, 1)}",
        (f"Kaynak kullanılmazsa {yuzde(temerrut_ham, 1)}. " if kaynakli else "")
        + f"Kötü senaryoda {'kalan açık' if kaynakli else 'en derin açık'} {tl_kisa(kalan_acik)} ₺. "
        f"Medyan dönem sonu nakit {tl_kisa(kapanis)} ₺.", tarih_str(gun - 1)))
    sayfa = hikaye_html(
        f"{v.parametre['Şirket Unvanı']} · {gun} gün · {tl(iterasyon)} senaryo · kaynaklar "
        f"{'açık' if kaynakli else 'kapalı'}" + (" · örnek veri, şirketinize ait değil" if ornek_verisi else ""),
        x, p50, p5, h5 if kaynakli else None, tampon, noktalar)
    if hasattr(st, "iframe"):
        st.iframe(sayfa, height=700)
    else:  # eski Streamlit sürümleri
        st.components.v1.html(sayfa, height=700, scrolling=True)

with st.expander("3D görünüm: nakit yüzeyi"):
    st.markdown("Tarih, senaryo yüzdeliği (1 en kötü, 99 en iyi; her gün için ayrı hesaplanır) ve nakit bakiyesi "
                + ("(kaynaklarla)." if kaynakli else "(kaynak kullanılmadan).")
                + " Yüzeyin kırmızı bölümü sıfır düzleminin altındadır. Döndürmek için sürükleyin; "
                "kesin tutarlar için yukarıdaki grafiği kullanın.")
    yuzdelikler = np.arange(1, 100, 2)
    yuzey = np.percentile(B, yuzdelikler, axis=0)
    alt, ust = min(float(yuzey.min()), -1.0), max(float(yuzey.max()), 1.0)
    sifir = -alt / (ust - alt)  # renk sınırı tam sıfırda: altı kırmızı, üstü mavi
    uc = go.Figure(go.Surface(
        x=x, y=yuzdelikler, z=yuzey, cmin=alt, cmax=ust, showscale=False,
        colorscale=[[0, "#7A1712"], [sifir, "#E0756B"], [sifir, "#A9CBEF"], [1, "#0B4A8F"]],
        hovertemplate="%{x|%d.%m.%Y}<br>Yüzdelik %{y}<br><b>%{z:,.0f} ₺</b><extra></extra>"))
    uc.add_trace(go.Surface(x=[x[0], x[-1]], y=[1, 99], z=[[0, 0], [0, 0]], opacity=0.3, showscale=False,
                            colorscale=[[0, C["red"]], [1, C["red"]]], hoverinfo="skip"))
    adim = 10 ** np.floor(np.log10((ust - alt) / 4))
    adim *= next(k for k in (1, 2, 2.5, 5, 10) if k * adim >= (ust - alt) / 4)
    degerler = np.arange(np.floor(alt / adim), np.ceil(ust / adim) + 1) * adim
    uc.update_layout(
        height=560, font=dict(family=FONT, size=13, color=C["text"]), paper_bgcolor=C["card"],
        margin=dict(t=0, b=0, l=0, r=0), separators=",.",
        scene=dict(
            xaxis=dict(title="Tarih", tickformat="%m.%y", nticks=6),
            yaxis=dict(title="Senaryo", tickvals=[5, 50, 95], ticktext=["Kötü %5", "Medyan", "İyi %95"]),
            zaxis=dict(title="Nakit", tickvals=degerler.tolist(), ticktext=[eksen_yazisi(d) for d in degerler]),
            aspectmode="manual", aspectratio=dict(x=1.5, y=1, z=0.75),
            camera=dict(eye=dict(x=-1.35, y=-1.75, z=0.75))))
    st.plotly_chart(uc, width="stretch", config=PLOT_CFG, key="nakit_yuzeyi")

# ============================================================
# Kaynak planı
# ============================================================
bolum("Kaynak planı", "Model kaynakları bu sırayla kullanır: önce en ucuz limit, sonra öncelik sırasına göre aksiyonlar. "
      "<b>Kullanıldığında</b> sütunları yalnız o kaynağın kullanıldığı senaryoların medyanıdır; tüm senaryolardan "
      "beklenen tutar değildir. Kullanılma olasılığı düşükse tutar yüksek görünse de kaynak çoğu senaryoda hiç "
      "kullanılmaz. Yönetim aksiyonu kullanılınca net tutarın tamamı gelir."
      + ("" if kaynakli or not len(rapor) else " Kaynak kullanımı Varsayımlar menüsünden kapatılmış.")
      + (" Kullanılma olasılığı en yüksek 5 kaynak açıkta; diğerleri tablonun altındadır." if len(rapor) > 5 else ""))
if not len(rapor):
    st.markdown("Excel'de kredi limiti veya yönetim aksiyonu tanımlanmamış (6_Kredi_Limitleri, 7_Yonetim_Aksiyonlari)."
                if not len(s.kaynak_raporu) else "Kaynak kullanımı kapalı; kredi limitleri gösterilmiyor.")
else:
    satirlar = {}
    for i, r in rapor.iterrows():
        olas = r["Kullanılma Olasılığı"] if kaynakli else 0
        kullanildi = kaynakli and pd.notna(r["İlk Kullanım Günü"])
        satirlar[i] = (
            f"<b>{html.escape(str(r['Kaynak']))}</b><span class='alt'>{html.escape(str(r['Grup']))} · "
            f"{html.escape(str(r['Koşul']))}</span>",
            f"{tl_kisa(r['Kapasite'])} ₺",
            yuzde(olas),
            f"{tl_kisa(r['Medyan Kullanım'])} ₺" if kullanildi else "—",
            tarih_str(r["İlk Kullanım Günü"]) if kullanildi else "—")
    basliklar_ = ["Kaynak", "Kapasite", "Kullanılma olasılığı", "Kullanıldığında medyan tutar",
                  "Kullanıldığında medyan ilk gün"]
    # iki tabloda da modelin kullanım sırası korunur
    one = set(rapor["Kullanılma Olasılığı"].sort_values(ascending=False, kind="stable").head(5).index)
    tablo(basliklar_, [x for i, x in satirlar.items() if i in one], sayisal=(1, 2, 3, 4))
    if len(satirlar) > len(one):
        with st.expander(f"Diğer {len(satirlar) - len(one)} kaynak"):
            tablo(basliklar_, [x for i, x in satirlar.items() if i not in one], sayisal=(1, 2, 3, 4))

# ============================================================
# Belirsizlikler ve sınır testi
# ============================================================
T = v.tablolar
banka, alacak = T["1_Banka_ve_Kasa"], T["2_Musteri_Alacaklari"]


def tl_karsiligi(df, kolon):
    return float(sum(r[kolon] * v.kur(r["Para Birimi"]) for _, r in df.iterrows()))


doviz_mevduat = banka[(banka["Para Birimi"] != "TRY") & (banka["Bakiye"] > banka["Bloke Tutar"])]
doviz_akis = any((df["Para Birimi"] != "TRY").any() for df in T.values() if "Para Birimi" in df.columns)
gecmis = alacak[(alacak["Vade Tarihi"] < bas) & (alacak["Tahsilat İhtimali (%)"] > 0)] if len(alacak) else alacak

kritik = []
if len(doviz_mevduat):
    kritik.append("**Döviz bozdurma (onaylanmamış):** TL yetmediğinde döviz mevduatı o günün kuruyla, masraf ve "
                  "kur makası olmadan bozdurulmuş sayılır.")
if doviz_akis:
    kritik.append("**Kur (doğrulanamaz):** artış ve oynaklık sizin seçtiğiniz varsayımdır; kur şoku piyasa krizinden "
                  "bağımsızdır, döviz tahsilatı alındığı gün TL'ye çevrilmiş sayılır.")
if len(gecmis):
    kritik.append(f"**Vadesi geçmiş alacak:** {len(gecmis)} kalem ({tl_kisa(tl_karsiligi(gecmis, 'Tutar'))} ₺) girilen "
                  "ihtimal ve gecikmeyle, en erken ertesi gün tahsil edilebilir sayılır.")
if kaynak_kullan:
    lim = T["6_Kredi_Limitleri"]
    if len(lim):
        f = lim[lim["Limit Türü"].isin(["Faktoring", "Çek İskonto"]) & (lim["Kullanılsın"] == "Evet")
                & (lim["Kesilme İhtimali (%)"] < 100)]
        bos = float((f["Toplam Limit (TRY)"] - f["Kullanılan (TRY)"]).clip(lower=0).sum())
        if bos > 0:
            kritik.append(f"**Faktoring / çek iskonto:** {tl_kisa(bos)} ₺ limit, eldeki alacak tutarıyla "
                          "sınırlanmadan kullanılabilir sayılır.")
    akt = T["7_Yonetim_Aksiyonlari"]
    if len(akt) and (akt["Kullanılsın"] == "Evet").any():
        kritik.append("**Yönetim aksiyonları:** girdiğiniz ihtimalle, krizden bağımsız gerçekleşir; ihtiyaç doğunca "
                      "tutarın tamamı aynı gün gelir.")
if borc_erteleme:
    kritik.append("**Tedarikçi ertelemesi açık (iyimser):** ertelenebilir borçların tamamında azami süre "
                  "kabul edilmiş sayılır.")
if kritik:
    bolum("Kritik belirsizlikler", "Sonuç bu varsayımlara bağlı.")
    st.markdown("<dl class='belirsizlik'>" + "".join(
        "<div><dt>{}</dt><dd>{}</dd></div>".format(bas_k, m[:1].upper() + m[1:])
        for bas_k, m in (k.replace("**", "").split(": ", 1) for k in kritik))
        + "</dl>", unsafe_allow_html=True)

testler = sinir_testleri(v, ayar)
if testler:
    olcumler = [("Ekrandaki temel sonuç", olcut(s, kaynakli))] + [
        (ad, sinir_olcutu(f"{anahtar}|{ad}", veri_x, astuple(ayar))) for ad, veri_x in testler]
    bolum("Bir varsayım hiç tutmazsa ne olur?",
          "Uç durum testidir, tahmin değildir. Her satır yalnız tek bir varsayımı değiştirir; etkiler toplanmaz. "
          "Döviz masrafı ve kur makası için elde veri olmadığından etkisi hesaplanmadı.")
    st.markdown(
        f"Üstteki **finansman ihtiyacı ({tl_kisa(ihtiyac_p95)} ₺)** ile aşağıdaki **kalan açık "
        f"({tl_kisa(kalan_acik)} ₺)** farklı sorulardır. İhtiyaç, hiç kaynak kullanmadan nakdi "
        f"{tl_kisa(tampon)} ₺ tamponun üzerinde tutmak için gereken paradır. Kalan açık, "
        + ("limit ve aksiyonlar kullanıldıktan sonra " if kaynakli else "kaynak kullanılmadığında ")
        + "bakiyenin sıfırın altında kalan en derin kısmıdır. İkisi de senaryoların %95'ini kapsayan değerdir.")
    tablo(["Durum", "Temerrüt olasılığı", "Kalan açık (sıfıra göre, kötü senaryo)"],
          [(ad, yuzde(t, 1), f"{tl_kisa(acik)} ₺") for ad, (t, acik) in olcumler], sayisal=(1, 2), temel_ilk=True)


# ============================================================
# Satış düşüşü karşılaştırması (isteğe bağlı)
# ============================================================
bolum("Satış tahsilatı düşerse")
if st.toggle("%10, %20 ve %30 düşüşü karşılaştır", False, key="satis_dususu",
             help="Yalnız açıkken hesaplanır. Tüm aylarda ve para birimlerinde yeni satış tahsilatı aynı oranda "
                  "azaltılır; diğer veriler, ayarlar ve senaryo seti aynı kalır."):
    if not satis_tahmini_var(v, gun):
        st.info("Bu projeksiyon döneminde sıfırdan büyük satış tahmini yok; düşürülecek tahsilat bulunmuyor.")
    else:
        satirlar = [("Temel durum", (temerrut, kalan_acik, kapanis))] + [
            (f"Satış tahsilatı {yuzde(oran)} düşük",
             dusus_olcutu(f"{anahtar}|satis-{oran}", veri_x, astuple(ayar)))
            for oran, veri_x in satis_dususu_testleri(v)]
        tablo(["Durum", "Temerrüt olasılığı", "Kalan açık (kötü senaryo)", "Dönem sonu nakit (medyan)"],
              [(ad, yuzde(t, 1), f"{tl_kisa(acik)} ₺", f"{tl_kisa(son)} ₺") for ad, (t, acik, son) in satirlar],
              sayisal=(1, 2, 3), temel_ilk=True)
        if eksik_satis_notu:
            st.caption("Satış tahmini girilmemiş aylar zaten sıfır sayılır; düşüş yalnız girilen tutarlara uygulanır.")

# ============================================================
# Ayrıntılar
# ============================================================
bolum("Ayrıntılar")
t_risk, t_kopru, t_hafta, t_tablo = st.tabs(["Risk ayrıntıları", "Nakit köprüsü", "Haftalık akış", "Haftalık tablo"])
with t_risk:
    satirlar = [("Simülasyon hata payı (%95)", f"± {hata_payi(temerrut, iterasyon):.1f} puan".replace(".", ",")),
                ("Temerrüt: en az bir gün eksi bakiye", yuzde(temerrut, 1)),
                ("Kaynaksız temerrüt olasılığı", yuzde(temerrut_ham)),
                ("Kötü senaryoda kapanmayan açık", f"{tl_kisa(kalan_acik)} ₺")]
    if kaynakli:
        satirlar += [("Ortalama limit faizi maliyeti", f"{tl_kisa(faiz)} ₺"),
                     ("Dönem sonu açık kredi (medyan)", f"{tl_kisa(acik_kredi)} ₺")]
    st.markdown("<div class='ayrinti'>" + "".join(f"<span>{a}</span><span>{b}</span>" for a, b in satirlar)
                + "</div>", unsafe_allow_html=True)

with t_kopru:
    st.markdown("Başlangıçtan dönem sonuna, senaryo ortalaması. İşaretli tutarlar giriş (+) ve çıkıştır (−).")
    etiket, deger = ["Başlangıç"], [s.baslangic_nakdi]
    for k in AKIS_KATEGORILERI + [KAT_KUR]:
        tutar = float(s.kategori[k].sum())
        if abs(tutar) >= 1:
            etiket.append(k)
            deger.append(tutar)
    if kaynakli:
        for k, ad in [(KAT_LIMIT, "Limit (net)"), (KAT_AKSIYON, "Aksiyonlar"), (KAT_LIMIT_FAIZ, "Limit faizi")]:
            tutar = float(s.kategori[k].sum())
            if abs(tutar) >= 1:
                etiket.append(ad)
                deger.append(tutar)
    son = float(B[:, -1].mean())
    st.markdown(f"Köprünün sonu **ortalamadır: {tl_kisa(son)} ₺**. Üstteki dönem sonu nakit **medyandır: "
                f"{tl_kisa(kapanis)} ₺**. Senaryoların dağılımı simetrik olmadığında ikisi farklı çıkar.")
    etiket.append("Dönem Sonu")
    deger.append(son)
    yazi = [tl_kisa(deger[0])] + [("+" if d >= 0 else "−") + tl_kisa(abs(d)) for d in deger[1:-1]] + [tl_kisa(deger[-1])]
    kopru = go.Figure(go.Waterfall(
        x=etiket, y=deger, measure=["absolute"] + ["relative"] * (len(deger) - 2) + ["total"],
        text=yazi, textposition="outside", textfont=dict(size=13, color=C["text"]),
        connector=dict(line=dict(color="#C7C7CC", width=1)),
        increasing=dict(marker=dict(color=C["blue"])), decreasing=dict(marker=dict(color="#98989D")),
        totals=dict(marker=dict(color=C["text"])),
        hovertemplate="%{x}: <b>%{y:,.0f} ₺</b><extra></extra>"))
    ortak_layout(kopru, 440, showlegend=False)
    kopru.update_xaxes(tickangle=-35)
    para_ekseni(kopru, min(0, min(np.cumsum(deger[:-1]))), max(np.cumsum(deger[:-1]).max(), son))
    kopru.update_layout(uniformtext=dict(minsize=11, mode="hide"))
    kopru.update_yaxes(range=[min(0, min(np.cumsum(deger[:-1]))) * 1.15,
                              max(np.cumsum(deger[:-1]).max(), son) * 1.18])
    st.plotly_chart(kopru, width="stretch", config=PLOT_CFG)

hafta = np.arange(gun) // 7
hafta_bas = [x[i * 7] for i in range(hafta.max() + 1)]
haftalik = {k: np.bincount(hafta, weights=s.kategori[k], minlength=len(hafta_bas)) for k in AKIS_KATEGORILERI}
haftalik = {k: h for k, h in haftalik.items() if np.abs(h).sum() >= 1}
net_hafta = sum(haftalik.values(), np.zeros(len(hafta_bas)))
with t_hafta:
    st.markdown("Kategori bazında senaryo ortalaması. Çizgi haftalık net akıştır.")
    hf = go.Figure()
    for k, h in haftalik.items():
        hf.add_trace(go.Bar(x=hafta_bas, y=h, name=k, marker=dict(color=KATEGORI_RENK[k], line=dict(color=C["card"], width=1)),
                            hovertemplate=k + ": %{y:,.0f} ₺<extra></extra>"))
    hf.add_trace(go.Scatter(x=hafta_bas, y=net_hafta, name="Net", mode="lines+markers",
                            line=dict(color=C["text"], width=2), marker=dict(size=8),
                            hovertemplate="<b>Net: %{y:,.0f} ₺</b><extra></extra>"))
    ortak_layout(hf, 480, barmode="relative", bargap=0.3, hovermode="x unified", legend=lejant())
    hf.update_xaxes(tickformat="%d.%m.%y", hoverformat="Hafta: %d.%m.%Y", nticks=6)
    yigin = np.array(list(haftalik.values()) or [net_hafta])
    para_ekseni(hf, np.minimum(yigin, 0).sum(axis=0).min(), np.maximum(yigin, 0).sum(axis=0).max())
    hf.update_layout(margin=dict(t=20, b=10, l=10, r=10))
    st.plotly_chart(hf, width="stretch", config=PLOT_CFG)
with t_tablo:
    st.markdown("Haftalık ortalama akışlar, TRY. Eksi değer çıkıştır.")
    tablo(["Hafta başı", "Net"] + list(haftalik),
          [[f"{t:%d.%m.%Y}", tl(net_hafta[i])] + [tl(haftalik[k][i]) for k in haftalik]
           for i, t in enumerate(hafta_bas)], sayisal=tuple(range(1, len(haftalik) + 2)))

with st.expander("Bu sonuçlar hangi varsayımlara dayanıyor?"):
    st.markdown(f"""
**Seçili ayarlar:** kur artışı yıllık {yuzde(kur_artis * 100)}, kur oynaklığı {yuzde(kur_vol * 100)},
piyasa korelasyonu {f"{rho_m:.2f}".replace(".", ",")}, segment korelasyonu {f"{rho_s_uygulanan:.2f}".replace(".", ",")},
tedarikçi ertelemesi {"açık" if borc_erteleme else "kapalı"}, limit ve aksiyonlar {"açık" if kaynak_kullan else "kapalı"}.

**Sonucu olduğundan iyi gösterebilecek sabit kurallar:**
- Döviz masrafsız ve kur makası olmadan bozdurulur. Döviz tahsilatı alındığı gün TL'ye çevrilmiş sayılır.
- Vadesi geçmiş alacak, girilen ihtimal ve gecikmeyle en erken ertesi gün tahsil edilir.
- Faktoring limiti alacak tutarıyla sınırlanmaz.
- Yönetim aksiyonları ve kur şoku, piyasa krizinden bağımsızdır.

**Eksik veya hatalı veri:** hatalı satır atlanarak sonuç üretilmez, çünkü atlamak sonucu olduğundan iyi
gösterebilir. Negatif veya okunamayan nakit tamponu sıfır sayılmaz; sonuç durur. Boş bırakılan tampon 0 kabul edilir.
Analiz tarihinden önceki aylara ait satış tahmini hesaba katılmaz ve veri notu olarak yazılır.

**Nasıl okunmalı:** yönetim aksiyonu ihtiyaç doğduğunda tutarın tamamıyla kullanılır. Temerrüt, en az bir gün
bakiyenin eksiye düşmesidir. Hata payı yalnızca simülasyon sayısından gelir; girilen varsayımların belirsizliğini içermez.
""")



# ============================================================
# Veri kontrolleri
# ============================================================
ikon = {"uyari": "Uyarı", "bilgi": "Bilgi"}
with st.expander(f"Veri kontrolleri — {uyari_say} uyarı · "
                 f"{sum(b.seviye == 'bilgi' for b in bulgular)} bilgi"):
    if not bulgular:
        st.markdown("Tüm sayfalar sorunsuz okundu.")
    sira = {"uyari": 0, "bilgi": 1}
    for b in sorted(bulgular, key=lambda b: sira[b.seviye]):
        st.markdown(f"{ikon[b.seviye]}: **{b.sayfa}** — {b.mesaj}")
    ozet = " · ".join(f"{ad.split('_', 1)[1].replace('_', ' ')}: {len(df)}" for ad, df in v.tablolar.items())
    st.caption(f"Okunan satırlar — {ozet}")
