"""Beş güvenilirlik görevinin regresyon testleri:  python -m pytest -q test_guvenilirlik.py

Yalnız sentetik veri kullanır.
"""
import io
from datetime import date

import numpy as np
import pytest
from openpyxl import load_workbook

import veri as V
from motor import Ayarlar, aylik_odeme_gunleri, eksik_satis_aylari, simule_et
from sablon import sablon_olustur
from test_motor import BAS, kasa, yap
from test_veri_ve_arayuz import _metin, _uygulama, degistir

N, TOHUM = 20000, 42


def _piyasa():
    """Motorun ilk çektiği rastgele dizi piyasa şokudur: (en kötü %20, en iyi %20) maskeleri."""
    z = np.random.default_rng(TOHUM).standard_normal(N)
    return z < np.quantile(z, 0.2), z > np.quantile(z, 0.8)


def _sim(v, **ayar):
    return simule_et(v, Ayarlar(**({"iterasyon": N, "tohum": TOHUM, "gun": 60, "rho_piyasa": 0.5,
                                    "rho_segment": 0, "kaynak_kullan": False} | ayar)))


def _alacak(ihtimal, gecikme=0, belirsizlik=0):
    return yap(**{"2_Musteri_Alacaklari": [{
        "Müşteri": "M", "Segment": "G", "Para Birimi": "TRY", "Tutar": 100, "Vade Tarihi": date(2026, 11, 23),
        "Tahsilat İhtimali (%)": ihtimal, "Ortalama Gecikme (Gün)": gecikme,
        "Gecikme Belirsizliği (± Gün)": belirsizlik}]})


def _kredi(ihtimal):
    return yap(**{"5_Finansman_Odemeleri": [{
        "Kurum": "B", "Tür": "Spot Kredi", "Para Birimi": "TRY", "Ödeme Tarihi": date(2026, 11, 23),
        "Anapara": 100, "Faiz": 0, "Yenilenebilir": "Evet", "Yenilenme İhtimali (%)": ihtimal}]})


# ---------------- 1) Piyasa şokunun yönü ----------------
@pytest.mark.parametrize("kur_veri,iyi_olay", [
    (_alacak, lambda s: s.bakiye_ham[:, -1] > 0),    # tahsil edildi
    (_kredi, lambda s: s.bakiye_ham[:, -1] == 0),    # yenilendi: anapara ödenmedi
])
def test_kotu_piyasada_tahsilat_ve_yenileme_azalir(kur_veri, iyi_olay):
    kotu, iyi = _piyasa()
    olay = iyi_olay(_sim(kur_veri(60)))
    assert olay.mean() == pytest.approx(0.60, abs=0.015)       # marjinal olasılık korunur
    assert olay[kotu].mean() < 0.35 < 0.80 < olay[iyi].mean()
    assert not iyi_olay(_sim(kur_veri(0), iterasyon=500)).any()
    assert iyi_olay(_sim(kur_veri(100), iterasyon=500)).all()


def test_kotu_piyasada_limit_kesilmesi_artar():
    def v(kesilme):
        return yap(**{
            "9_Diger_Cikislar": [{"Açıklama": "x", "Para Birimi": "TRY", "Tutar": 100, "Tarih": BAS}],
            "6_Kredi_Limitleri": [{"Banka": "B", "Limit Türü": "Rotatif Kredi", "Toplam Limit (TRY)": 100,
                                   "Kesilme İhtimali (%)": kesilme}]})

    kotu, iyi = _piyasa()
    kesildi = _sim(v(30), kaynak_kullan=True).acik_kredi == 0
    assert kesildi.mean() == pytest.approx(0.30, abs=0.015)
    assert kesildi[iyi].mean() < 0.15 < 0.50 < kesildi[kotu].mean()
    assert not (_sim(v(0), iterasyon=500, kaynak_kullan=True).acik_kredi == 0).any()
    assert (_sim(v(100), iterasyon=500, kaynak_kullan=True).acik_kredi == 0).all()


def test_kotu_piyasada_satis_duser_gecikme_artar():
    kotu, iyi = _piyasa()
    satis = yap(**{"8_Satis_Tahmini": [
        {"Ay": date(2026, 12, 1), "Para Birimi": "TRY", "Beklenen Tahsilat": 1000, "Belirsizlik (± %)": 20}]})
    son = _sim(satis).bakiye_ham[:, -1]
    assert son[kotu].mean() < 900 < 1100 < son[iyi].mean()
    gun = (_sim(_alacak(100, gecikme=20, belirsizlik=5)).bakiye_ham > 0).argmax(axis=1)
    assert gun[kotu].mean() > gun[iyi].mean() + 5


# ---------------- 2) Türkçe eşleştirme ----------------
def _tedarikci(**hucreler):
    """Örnek dosyada tedarikçi sayfasının yalnız 2. satırını bırakır ve verilen hücreleri yazar."""
    wb = load_workbook(io.BytesIO(sablon_olustur(True)))
    ws = wb["3_Tedarikci_Borclari"]
    ws.delete_rows(3, ws.max_row)
    basliklar = [c.value for c in ws[1]]
    for kolon, deger in ({"Vade Tarihi": "25.11.2026", "Maks. Erteleme (Gün)": 30,
                          "Kritik Tedarikçi": "Hayır"} | hucreler).items():
        ws.cell(2, basliklar.index(kolon) + 1, deger)
    buf = io.BytesIO()
    wb.save(buf)
    return V.oku(buf.getvalue())


def _ertelendi_mi(v):
    ayri = yap(**{"1_Banka_ve_Kasa": kasa(10**7)})
    ayri.tablolar["3_Tedarikci_Borclari"] = v.tablolar["3_Tedarikci_Borclari"]
    s = simule_et(ayri, Ayarlar(iterasyon=5, gun=60, borc_erteleme=True, kaynak_kullan=False, kur_oynaklik=0))
    return bool(np.allclose(s.bakiye_ham[:, 10], 10**7))  # vade 7. günde; ertelendiyse henüz ödenmedi


@pytest.mark.parametrize("arac", ["VERİLEN ÇEK", "VERILEN CEK", "  verilen   çek ", "Verilen\u00a0Çek",
                                  "verilençek", "ÇEK", "Keşide edilen çek"])
def test_cek_yazimlari_ertelenmez(arac):
    v = _tedarikci(**{"Ödeme Aracı": arac})
    assert v.tablolar["3_Tedarikci_Borclari"]["Ödeme Aracı"].iloc[0] == "Verilen Çek"
    assert not _ertelendi_mi(v)


@pytest.mark.parametrize("kritik", ["EVET", " Evet ", "E V E T", "Evt", "kritik"])
def test_kritik_odeme_ertelenmez(kritik):
    assert not _ertelendi_mi(_tedarikci(**{"Kritik Tedarikçi": kritik}))


def test_normal_odeme_hala_ertelenir_ve_turkce_listeler_eslesir():
    v = _tedarikci(**{"Ödeme Aracı": "HAVALE / EFT", "Kritik Tedarikçi": "HAYIR", "Para Birimi": " try "})
    assert _ertelendi_mi(v) and not any("3_Tedarikci" in b.sayfa for b in v.bulgular)
    assert degistir("6_Kredi_Limitleri", "Limit Türü", "ÇEK İSKONTO").tablolar[
        "6_Kredi_Limitleri"]["Limit Türü"].iloc[0] == "Çek İskonto"


# ---------------- 3) Ödeme günü ve bloke tutar ----------------
@pytest.mark.parametrize("gun", [0, 32, 45, 1.5, "15,5", -3, True])
def test_gecersiz_odeme_gunu_durdurur(gun):
    v = degistir("4_Sabit_Giderler", "Ödeme Günü", gun)
    assert any("2. satır: 'Ödeme Günü'" in b.mesaj for b in v.engelleyen)


@pytest.mark.parametrize("gun", [1, 31, "15", 28.0])
def test_gecerli_odeme_gunu(gun):
    assert not degistir("4_Sabit_Giderler", "Ödeme Günü", gun).engelleyen


def test_31_kisa_ayda_son_gune_gider():
    assert aylik_odeme_gunleri(date(2027, 2, 1), 31, 28) == [27]
    assert aylik_odeme_gunleri(date(2028, 2, 1), 31, 29) == [28]
    assert aylik_odeme_gunleri(date(2027, 4, 1), 31, 30) == [29]


def test_bloke_bakiyeyi_asarsa_satir_hatasi():
    v = degistir("1_Banka_ve_Kasa", "Bloke Tutar", 85_001)  # örnek 2. satır bakiyesi 85.000
    [b] = v.engelleyen
    assert b.sayfa == "1_Banka_ve_Kasa" and "2. satır: 'Bloke Tutar'" in b.mesaj and b.duzeltme
    with pytest.raises(ValueError, match="Bloke Tutar"):
        simule_et(v, Ayarlar(iterasyon=10, gun=30))
    assert not degistir("1_Banka_ve_Kasa", "Bloke Tutar", 85_000).engelleyen


# ---------------- 4) Belirsiz tutar ve mükerrer belge ----------------
@pytest.mark.parametrize("metin", ["760,000", "1,250,000", "₺760,000", " -760,000 ", "+1,250"])
def test_belirsiz_tutar_sessizce_olceklenmez(metin):
    v = degistir("1_Banka_ve_Kasa", "Bakiye", metin)
    [b] = v.engelleyen
    assert "2. satır: 'Bakiye'" in b.mesaj and "belirsiz" in b.mesaj and "760.000" in b.duzeltme


@pytest.mark.parametrize("metin,beklenen", [
    ("760.000", 760_000), ("1.250.000,50", 1_250_000.5), ("1,250,000.50", 1_250_000.5), ("760,00", 760),
    ("760000", 760_000), ("1.250,000", 1250), ("0,500", 0.5),
])
def test_acik_tutar_bicimleri_bozulmaz(metin, beklenen):
    v = degistir("1_Banka_ve_Kasa", "Bakiye", metin)
    assert not v.engelleyen and v.tablolar["1_Banka_ve_Kasa"]["Bakiye"].iloc[0] == beklenen


def test_belirsiz_tampon_durdurur_kur_ve_yuzde_ondalik_kalir():
    v = degistir("0_Parametreler", "Minimum Nakit Tamponu (TRY)", "500,000")
    assert any("belirsiz" in b.mesaj for b in v.engelleyen)
    v = degistir("0_Parametreler", "USD/TRY Kuru", "41,500")
    assert not v.engelleyen and v.parametre["USD/TRY Kuru"] == 41.5
    v = degistir("2_Musteri_Alacaklari", "Tahsilat İhtimali (%)", "%85,000")
    assert not v.engelleyen and v.tablolar["2_Musteri_Alacaklari"]["Tahsilat İhtimali (%)"].iloc[0] == 85


@pytest.mark.parametrize("sayfa,taraf", [("2_Musteri_Alacaklari", "Müşteri"), ("3_Tedarikci_Borclari", "Tedarikçi")])
def test_mukerrer_belge_satir_numarasiyla_uyarir(sayfa, taraf):
    def oku(ikinci_ad, ikinci_no, ilk_no="İRS-1"):
        wb = load_workbook(io.BytesIO(sablon_olustur(True)))
        ws = wb[sayfa]
        basliklar = [c.value for c in ws[1]]
        for satir, ad, no in ((2, "Işık İnşaat", ilk_no), (3, ikinci_ad, ikinci_no)):
            ws.cell(satir, basliklar.index(taraf) + 1, ad)
            ws.cell(satir, basliklar.index("Belge No") + 1).value = no
        buf = io.BytesIO()
        wb.save(buf)
        v = V.oku(buf.getvalue())
        return v, [b for b in v.bulgular if "tekrarlanıyor" in b.mesaj]

    v, [b] = oku("IŞIK  İNŞAAT", "irs-1 ")
    assert b.sayfa == sayfa and b.seviye == "uyari" and b.mesaj.startswith("2, 3. satırlarda")
    assert len(v.tablolar[sayfa]) == len(V.oku(sablon_olustur(True)).tablolar[sayfa])  # silme yok
    assert not v.engelleyen
    assert oku("Işık İnşaat", 123, ilk_no="123")[1]   # sayı ve metin belge no aynı
    assert not oku("Başka Firma", "İRS-1")[1]
    assert not oku("Işık İnşaat", "İRS-2")[1]
    assert not oku("Işık İnşaat", None, ilk_no=None)[1]


# ---------------- 5) Eksik satış ayları ----------------
def _satisli(*aylar):
    return yap(**{"8_Satis_Tahmini": [{"Ay": date(y, m, 1), "Para Birimi": "TRY", "Beklenen Tahsilat": 0}
                                      for y, m in aylar]})


def test_eksik_satis_aylari_bas_ara_son():
    # 18.11.2026 + 120 gün → 17.03.2027
    assert eksik_satis_aylari(_satisli((2026, 12), (2027, 2)), 120) == [
        date(2026, 11, 1), date(2027, 1, 1), date(2027, 3, 1)]
    tam = _satisli((2026, 11), (2026, 12), (2027, 1), (2027, 2), (2027, 3))
    assert eksik_satis_aylari(tam, 120) == []
    assert len(eksik_satis_aylari(_satisli(), 120)) == 5
    assert eksik_satis_aylari(_satisli((2026, 11)), 13) == []           # 30.11'de biter
    assert eksik_satis_aylari(_satisli((2026, 11)), 14) == [date(2026, 12, 1)]


def _karar(tmp_path, aylar):
    def yaz(yol):
        wb = load_workbook(yol)
        ws = wb["8_Satis_Tahmini"]
        ws.delete_rows(2, ws.max_row)
        for i, ay in enumerate(aylar, start=2):
            for j, deger in enumerate([ay, "TRY", 100000, 20], start=1):
                ws.cell(i, j, deger)
        wb.save(yol)

    at = _uygulama(tmp_path, dosya=yaz)
    assert not at.exception, at.exception
    return at, next(m.value for m in at.markdown if "class='karar'" in m.value)


def test_arayuz_eksik_aylar_kararin_yaninda(tmp_path):
    # analiz 18.11.2026, 90 gün → 15.02.2027
    at, karar = _karar(tmp_path, ["01.12.2026"])
    assert "Kas 2026, Oca 2027, Şub 2027" in karar and "sıfır kabul ediliyor" in karar
    assert any("Kas 2026, Oca 2027, Şub 2027" in w.value for w in at.warning)


def test_arayuz_tam_kapsamada_eksik_ay_uyarisi_yok(tmp_path):
    at, karar = _karar(tmp_path, ["01.11.2026", "01.12.2026", "01.01.2027", "01.02.2027"])
    assert "Eksik satış" not in karar and "girilmemiş" not in _metin(at)
    assert not any("Satış tahmini" in w.value for w in at.warning)


@pytest.mark.parametrize("bloke", [500.001, 500.005, 500.0000001])
def test_bloke_bakiyeyi_kurus_altinda_bile_asamaz(bloke):
    def oku(deger):
        wb = load_workbook(io.BytesIO(sablon_olustur(True)))
        wb["1_Banka_ve_Kasa"]["D2"], wb["1_Banka_ve_Kasa"]["E2"] = 500, deger
        buf = io.BytesIO()
        wb.save(buf)
        return V.oku(buf.getvalue())

    assert any("2. satır: 'Bloke Tutar'" in b.mesaj for b in oku(bloke).engelleyen)
    assert not oku(500).engelleyen


@pytest.mark.parametrize("metin,beklenen", [("+760.000", 760_000), ("+1.250.000", 1_250_000),
                                           ("+760.000,50", 760_000.5), ("₺+760.000", 760_000)])
def test_arti_isaretli_turkce_binlik(metin, beklenen):
    assert degistir("1_Banka_ve_Kasa", "Bakiye", metin).tablolar["1_Banka_ve_Kasa"]["Bakiye"].iloc[0] == beklenen


def test_arti_isaretli_sayisal_hucre_ve_kur_degismez():
    assert degistir("1_Banka_ve_Kasa", "Bakiye", 760.0).tablolar["1_Banka_ve_Kasa"]["Bakiye"].iloc[0] == 760
    assert degistir("0_Parametreler", "USD/TRY Kuru", "+41.500").parametre["USD/TRY Kuru"] == 41.5
    v = degistir("2_Musteri_Alacaklari", "Tahsilat İhtimali (%)", "+85.000")
    assert v.tablolar["2_Musteri_Alacaklari"]["Tahsilat İhtimali (%)"].iloc[0] == 85
