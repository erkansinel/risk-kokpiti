"""1000 testte bulunan hataların birim testleri:  python -m pytest -q test_duzeltmeler.py"""
import io

from openpyxl import load_workbook

import veri as V
from motor import Ayarlar, simule_et
from sablon import sablon_olustur
from test_motor import kasa, yap


def test_kurus_artigi_temerrut_sayilmaz():
    # 0,30 - 0,10 - 0,20 kayan noktada -0,000000000000000028 eder; bu bir açık değildir
    borc = [{"Tedarikçi": "T", "Belge No": str(i), "Para Birimi": "TRY", "Tutar": t, "Vade Tarihi": v,
             "Maks. Erteleme (Gün)": 0, "Kritik Tedarikçi": "Hayır"}
            for i, (t, v) in enumerate([(0.1, yap().analiz_tarihi), (0.2, yap().analiz_tarihi)])]
    v = yap(**{"1_Banka_ve_Kasa": kasa(0.3), "3_Tedarikci_Borclari": borc})
    s = simule_et(v, Ayarlar(iterasyon=10, gun=30))
    assert (s.bakiye >= 0).all()
    assert (s.bakiye_ham >= 0).all()


def test_turkce_binlik_ayracli_tutar():
    wb = load_workbook(io.BytesIO(sablon_olustur(True)))
    for hucre, deger in (("D2", "760.000"), ("D3", "₺1.250"), ("D4", "1.250.000")):
        wb["1_Banka_ve_Kasa"][hucre] = deger
    wb["0_Parametreler"]["B4"] = "51.650"  # kur: nokta ondalık kalmalı
    buf = io.BytesIO()
    wb.save(buf)
    v = V.oku(buf.getvalue())
    assert list(v.tablolar["1_Banka_ve_Kasa"]["Bakiye"][:3]) == [760000, 1250, 1250000]
    assert v.parametre["USD/TRY Kuru"] == 51.65


def test_yuzde_bir_girisi_yuzde_yuz_olmaz():
    wb = load_workbook(io.BytesIO(sablon_olustur(True)))
    ws = wb["2_Musteri_Alacaklari"]
    kolon = [c.value for c in ws[1]].index("Tahsilat İhtimali (%)") + 1
    # (girilen, hücre biçimi, beklenen %)
    durumlar = [(1, "0", 1), (1, "0%", 100), (0.01, "0%", 1), (0.85, "0", 85), ("%1", "0", 1), (85, "0", 85)]
    for satir, (deger, bicim, _) in enumerate(durumlar, start=2):
        h = ws.cell(satir, kolon, deger)
        h.number_format = bicim
    buf = io.BytesIO()
    wb.save(buf)
    okunan = V.oku(buf.getvalue()).tablolar["2_Musteri_Alacaklari"]["Tahsilat İhtimali (%)"]
    assert [round(x, 6) for x in okunan[:len(durumlar)]] == [b for _, _, b in durumlar]
