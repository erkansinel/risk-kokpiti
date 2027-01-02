"""365 gün testinin bulguları (yalnız sentetik veri):  python -m pytest -q test_bulgular.py"""
import io
import re
from datetime import date, timedelta

import numpy as np
import pytest
from openpyxl import load_workbook

import veri as V
from motor import (Ayarlar, donem_disina_ertelenen, satis_dususu_testleri, satis_tahmini_var, simule_et,
                   sinir_testleri)
from sablon import sablon_olustur
from test_veri_ve_arayuz import _metin, _uygulama

BAS = date(2027, 1, 1)
GUN = 30
SON = BAS + timedelta(days=GUN - 1)


def _veri(borclar=(), satislar=()):
    """Örnek dosyadan, borç ve satış sayfaları verilen satırlarla değiştirilmiş veri.

    borclar: (tutar, para, vade, arac, erteleme_gunu, kritik); satislar: (ay, para, tutar).
    """
    v = V.oku(sablon_olustur(True))
    v.parametre.update({"Analiz Tarihi": BAS, "USD/TRY Kuru": 40.0, "EUR/TRY Kuru": 50.0})
    kolonlar = ["Tutar", "Para Birimi", "Vade Tarihi", "Ödeme Aracı", "Maks. Erteleme (Gün)", "Kritik Tedarikçi"]
    t = v.tablolar["3_Tedarikci_Borclari"].iloc[[0] * len(borclar)].reset_index(drop=True)
    for i, k in enumerate(kolonlar):
        t[k] = [b[i] for b in borclar]
    s = v.tablolar["8_Satis_Tahmini"].iloc[[0] * len(satislar)].reset_index(drop=True)
    for i, k in enumerate(["Ay", "Para Birimi", "Beklenen Tahsilat"]):
        s[k] = [x[i] for x in satislar]
    v.tablolar.update({"3_Tedarikci_Borclari": t, "8_Satis_Tahmini": s})
    return v


def _borc(tutar=1000, para="TRY", vade=SON, arac="Havale/EFT", erteleme=10, kritik="Hayır"):
    return (tutar, para, vade, arac, erteleme, kritik)


def test_donem_disina_ertelenen_kurallari():
    v = _veri([
        _borc(100, "TRY"),                                   # son günde vadeli → dışarı kayar
        _borc(10, "USD", SON - timedelta(days=9), erteleme=10),   # tam ilk dönem dışı güne
        _borc(2, "EUR", erteleme=20),
        _borc(5000, vade=SON - timedelta(days=10), erteleme=10),  # son güne kayar → içeride
        _borc(5000, kritik="Evet"),
        _borc(5000, arac="Verilen Çek"),
        _borc(5000, vade=SON + timedelta(days=1)),            # zaten dönem dışı
        _borc(5000, erteleme=0),
        _borc(0),
    ])
    k = donem_disina_ertelenen(v, GUN)
    assert k["adet"] == 3 and k["tutar"] == 100 + 10 * 40 + 2 * 50
    assert (k["ilk"], k["son"]) == (SON + timedelta(days=1), SON + timedelta(days=20))


def test_vadesi_gecmis_borc_eski_vadeden_ertelenir():
    eski = BAS - timedelta(days=100)
    assert donem_disina_ertelenen(_veri([_borc(vade=eski, erteleme=100)]), GUN) is None
    assert donem_disina_ertelenen(_veri([_borc(vade=eski, erteleme=130)]), GUN)["adet"] == 1


def test_uyari_olcusu_simulasyonla_ayni_kurali_kullanir():
    """Kur sabitken, ertelemenin kapanışta yarattığı fark yalnız dönem dışına kayan tutardır."""
    v = _veri([_borc(100, "TRY"), _borc(10, "USD"), _borc(7000, kritik="Evet"), _borc(300, vade=BAS)])
    a = Ayarlar(iterasyon=200, gun=GUN, kur_artis=0, kur_oynaklik=0, kaynak_kullan=False)
    once = simule_et(v, a).bakiye_ham
    sonra = simule_et(v, Ayarlar(iterasyon=200, gun=GUN, kur_artis=0, kur_oynaklik=0, kaynak_kullan=False,
                                 borc_erteleme=True)).bakiye_ham
    assert np.allclose(sonra[:, -1] - once[:, -1], donem_disina_ertelenen(v, GUN)["tutar"])


def test_satis_dususu_tum_para_birimlerinde_ve_veriyi_degistirmeden():
    v = _veri(satislar=[(BAS, "TRY", 1000.0), (BAS, "USD", 100.0), (BAS, "EUR", 0.0)])
    once = v.tablolar["8_Satis_Tahmini"].copy()
    testler = satis_dususu_testleri(v)
    assert [o for o, _ in testler] == [10, 20, 30]
    for oran, x in testler:
        assert list(x.tablolar["8_Satis_Tahmini"]["Beklenen Tahsilat"]) == pytest.approx(
            [1000 * (1 - oran / 100), 100 * (1 - oran / 100), 0])
    assert v.tablolar["8_Satis_Tahmini"].equals(once)


def test_satis_dususu_ayni_tohumla_bakiyeyi_azaltir():
    v = V.oku(sablon_olustur(True))
    a = Ayarlar(iterasyon=500, gun=180, kaynak_kullan=False)
    seri = [simule_et(x, a).bakiye_ham for x in [v] + [x for _, x in satis_dususu_testleri(v)]]
    assert all((once - sonra).min() >= -0.01 for once, sonra in zip(seri, seri[1:]))
    assert (seri[0][:, -1] - seri[-1][:, -1]).min() > 0


def test_satis_dususu_uc_durumlari_korur():
    v = V.oku(sablon_olustur(True))
    a = Ayarlar(iterasyon=100)
    once = [ad for ad, _ in sinir_testleri(v, a)]
    satis_dususu_testleri(v)
    assert [ad for ad, _ in sinir_testleri(v, a)] == once and "Yeni satış tahsilatı hiç gelmezse" in once


@pytest.mark.parametrize("satislar,beklenen", [
    ([], False), ([(BAS, "TRY", 0.0)], False), ([(date(2026, 12, 1), "TRY", 5.0)], False),
    ([(date(2027, 3, 1), "TRY", 5.0)], False), ([(BAS, "USD", 5.0)], True)])
def test_satis_tahmini_var(satislar, beklenen):
    v = _veri(satislar=satislar)
    assert satis_tahmini_var(v, GUN) is beklenen
    satis_dususu_testleri(v)  # boş / sıfır girdide hata vermez


def _gun_slider(at):
    return next(s for s in at.slider if s.label.startswith("Projeksiyon"))


def test_arayuz_365_gun_kaydiricidan_secilebilir(tmp_path):
    at = _uygulama(tmp_path)
    s = _gun_slider(at)
    assert (s.value, s.min, s.max, s.step) == (90, 30, 365, 5)
    assert (365 - s.min) % s.step == 0 and (90 - s.min) % s.step == 0
    s.set_value(365).run()
    assert not at.exception and "365 günlük analiz" in _metin(at)


def _karar(at):
    return next(m.value for m in at.markdown if "class='karar'" in m.value)


def test_arayuz_erteleme_uyarisi_yalniz_etkinken(tmp_path):
    at = _uygulama(tmp_path)
    assert "Ertelenen borç" not in _karar(at)
    next(t for t in at.toggle if "ertelemede" in t.label).set_value(True).run()
    v = V.oku(sablon_olustur(True))
    k = donem_disina_ertelenen(v, 90)
    karar = _karar(at)
    if k:
        assert f"{k['adet']} tedarikçi ödemesi" in karar and "Borç devam ediyor" in karar
    else:
        assert "Ertelenen borç" not in karar


def test_arayuz_erteleme_uyarisi_adet_tutar_ve_yilli_tarih(tmp_path):
    def yaz(yol):
        wb = load_workbook(yol)
        ws = wb["3_Tedarikci_Borclari"]
        k = {h.value: h.column for h in ws[1]}
        bas = next(r for r in wb["0_Parametreler"].iter_rows() if r[0].value == "Analiz Tarihi")[1].value
        bas = V._tarih(bas)
        ws.delete_rows(2, ws.max_row)
        for ad, deger in {"Tedarikçi": "T", "Para Birimi": "TRY", "Tutar": 1234567,
                          "Vade Tarihi": bas + timedelta(days=85), "Ödeme Aracı": "Havale/EFT",
                          "Maks. Erteleme (Gün)": 30, "Kritik Tedarikçi": "Hayır"}.items():
            ws.cell(2, k[ad], deger)
        wb.save(yol)

    at = _uygulama(tmp_path, dosya=yaz)
    next(t for t in at.toggle if "ertelemede" in t.label).set_value(True).run()
    assert not at.exception, at.exception
    karar = _karar(at)
    assert "1 tedarikçi ödemesi" in karar and "1.234.567 ₺" in karar
    assert re.search(r"dönem sonrasına kaydı \(\d{1,2} \w{3} \d{4}\)", karar)


def _dusus_tablosu(at):
    return [m.value for m in at.markdown if "Satış tahsilatı %" in m.value and "<table>" in m.value]


def test_arayuz_satis_karsilastirmasi_yalniz_istenince(tmp_path):
    at = _uygulama(tmp_path)
    t = at.toggle(key="satis_dususu")
    assert t.value is False and not _dusus_tablosu(at)
    t.set_value(True).run()
    assert not at.exception, at.exception
    tablo = _dusus_tablosu(at)[0]
    assert "Temel durum" in tablo and all(f"%{o} düşük" in tablo for o in (10, 20, 30))


def test_arayuz_satis_yokken_karsilastirma_aciklar(tmp_path):
    def bosalt(yol):
        wb = load_workbook(yol)
        ws = wb["8_Satis_Tahmini"]
        ws.delete_rows(2, ws.max_row)
        wb.save(yol)

    at = _uygulama(tmp_path, dosya=bosalt)
    at.toggle(key="satis_dususu").set_value(True).run()
    assert not at.exception, at.exception
    assert any("satış tahmini yok" in i.value for i in at.info) and not _dusus_tablosu(at)


@pytest.mark.parametrize("gun", [90, 365])
def test_arayuz_yuzde_ekleri_ve_yilli_tarihler(tmp_path, gun):
    at = _uygulama(tmp_path)
    _gun_slider(at).set_value(gun).run()
    metin = _metin(at)
    assert not re.search(r"%[\d,]+(</b>)?'", metin.replace("%95'ini", ""))  # rakama takılan ek yok
    karar = _karar(at)
    ay = "(?:Oca|Şub|Mar|Nis|May|Haz|Tem|Ağu|Eyl|Eki|Kas|Ara)"
    assert re.search(rf"\d{{1,2}} {ay} \d{{4}}", karar)
    assert not re.search(rf"\d{{1,2}} {ay}\b(?! \d{{4}})", re.sub(r"<[^>]+>", " ", metin))
