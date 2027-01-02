"""Stres testinde bulunan dört hatanın regresyon testleri:  python -m pytest -q test_stres_hatalari.py

Yalnız sentetik veri kullanır.
"""
import builtins
import io
import os
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pytest
import streamlit as st
from openpyxl import load_workbook

import veri as V
from motor import Ayarlar, donem_disina_ertelenen, simule_et
from sablon import sablon_olustur
from test_motor import BAS, kasa, yap
from test_veri_ve_arayuz import _metin, _uygulama, degistir


def _yaz(yol, sayfa, satir=2, **hucreler):
    wb = load_workbook(yol)
    ws = wb[sayfa]
    basliklar = [c.value for c in ws[1]]
    for kolon, deger in hucreler.items():
        ws.cell(satir, basliklar.index(kolon) + 1).value = deger
    wb.save(yol)


def _parametre(yol, **kurlar):
    wb = load_workbook(yol)
    for r in wb["0_Parametreler"].iter_rows():
        for para, deger in kurlar.items():
            if r[0].value == f"{para}/TRY Kuru":
                r[1].value = deger
    wb.save(yol)


def _oku(tmp_path, islem):
    yol = tmp_path / "s.xlsx"
    yol.write_bytes(sablon_olustur(True))
    islem(yol)
    return V.oku(str(yol))


def _kartlar(at):
    return next(m.value for m in at.markdown if "class='olcutler'" in m.value)


def kisa(x):
    """app.tl_kisa ile aynı gösterim."""
    if abs(x) >= 1e6:
        return f"{x/1e6:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " Mn"
    return f"{x/1e3:,.0f}".replace(",", ".") + " Bin"


def _sonuc_var(at):
    return "class='kpi-v'" in _metin(at)


# ---------------- 1) Sabit gider tarih sırası ----------------
def _gider(tmp_path, ilk, son):
    return _oku(tmp_path, lambda y: _yaz(y, "4_Sabit_Giderler", **{"Başlangıç Tarihi": ilk, "Bitiş Tarihi": son}))


def test_ters_tarihli_sabit_gider_durdurur(tmp_path):
    [b] = _gider(tmp_path, "02.01.2027", "01.01.2027").engelleyen
    assert b.sayfa == "4_Sabit_Giderler" and "2. satır: 'Bitiş Tarihi' (01.01.2027)" in b.mesaj
    assert "02.01.2027" in b.mesaj and "Süresiz" in b.duzeltme


@pytest.mark.parametrize("ilk,son", [("01.01.2027", "01.01.2027"), ("01.01.2027", "02.01.2027"),
                                     ("01.01.2027", None), (None, "01.01.2020"), (None, None)])
def test_esit_ve_acik_tarih_sinirlari_gecerli(tmp_path, ilk, son):
    assert not _gider(tmp_path, ilk, son).engelleyen


def test_arayuz_ters_tarihte_sonuc_yok(tmp_path):
    at = _uygulama(tmp_path, dosya=lambda y: _yaz(
        y, "4_Sabit_Giderler", **{"Başlangıç Tarihi": "02.01.2027", "Bitiş Tarihi": "01.01.2027"}))
    assert not at.exception and "4_Sabit_Giderler" in at.error[0].value and "2. satır" in at.error[0].value
    assert not _sonuc_var(at)


# ---------------- 2) Olağandışı kur ----------------
@pytest.mark.parametrize("usd,eur,supheli", [
    (4625, 50, True), (46.25, 5180, True), (1000, 1100, True), (999.9, 990, False),
    (0.099, 0.2, True), (0.1, 0.2, False), (46.25, 462.5, True), (46.25, 462.4, False),
    (4.625, 51.8, True), (46.25, 51.8, False), (4625, None, True), (None, 0.05, True),
])
def test_kur_esikleri(usd, eur, supheli):
    v = yap({"USD/TRY Kuru": usd, "EUR/TRY Kuru": eur})
    assert bool(v.kur_uyarilari) is supheli and bool(v.kur_onay_anahtari) is supheli


def test_okuyucu_olagandisi_kuru_bildirir_ve_duzeltmez():
    v = degistir("0_Parametreler", "USD/TRY Kuru", 4625)
    assert v.parametre["USD/TRY Kuru"] == 4625 and not v.engelleyen
    assert any(b.seviye == "uyari" and "Olağandışı kur: USD/TRY Kuru = 4625" in b.mesaj for b in v.bulgular)


def test_motor_dogrudan_cagrida_onay_ister():
    v = yap({"USD/TRY Kuru": 4625}, **{"1_Banka_ve_Kasa": kasa(1, "USD")})
    for onay in ((), (("USD/TRY Kuru", 4624.0), ("EUR/TRY Kuru", 45.0))):
        with pytest.raises(ValueError, match="açık onay"):
            simule_et(v, Ayarlar(iterasyon=10, gun=30, kur_onayi=onay))
    s = simule_et(v, Ayarlar(iterasyon=10, gun=30, kur_onayi=v.kur_onay_anahtari))
    assert s.baslangic_nakdi == 4625


@pytest.mark.parametrize("usd", [0, None])
def test_sifir_ve_eksik_kur_blokaji_korunur(usd):
    v = degistir("0_Parametreler", "USD/TRY Kuru", usd)
    assert any("USD/TRY Kuru boş" in b.mesaj for b in v.engelleyen)


def test_arayuz_kur_onayi_dosya_ve_kura_ozeldir(tmp_path):
    at = _uygulama(tmp_path, dosya=lambda y: _parametre(y, USD=4625))
    yol = tmp_path / "sentetik.xlsx"
    ilk_dosya = yol.read_bytes()

    def bekliyor():
        assert not at.exception, at.exception
        assert not _sonuc_var(at) and "kur onayı verilmedi" in at.error[0].value
        assert not at.checkbox[0].value

    def onayla():
        at.checkbox[0].check().run()
        assert not at.exception and not at.error and _sonuc_var(at)

    bekliyor()
    assert "USD/TRY = 4625" in at.checkbox[0].label
    onayla()
    at.slider[1].set_value(120).run()          # ayar değişimi onayı düşürmez
    assert _sonuc_var(at)
    _parametre(yol, USD=4626)                  # kur değişti
    at.run()
    bekliyor()
    yol.write_bytes(ilk_dosya)                 # eski dosyaya dönmek eski onayı geri getirmez
    at.run()
    bekliyor()
    onayla()
    _yaz(yol, "1_Banka_ve_Kasa", **{"Hesap": "Başka"})   # aynı kur, farklı dosya
    at.run()
    bekliyor()


def test_arayuz_olagan_kurda_onay_istenmez(tmp_path):
    at = _uygulama(tmp_path)
    assert not at.checkbox and _sonuc_var(at)


# ---------------- 3) Maks. erteleme ----------------
def _erteleme(deger):
    return degistir("3_Tedarikci_Borclari", "Maks. Erteleme (Gün)", deger)


@pytest.mark.parametrize("deger", [7.9, 20280331, 100000, 3651, -1, "7,9", "1.000", "%7", "7 gün", True,
                                   datetime(2028, 3, 31)])
def test_gecersiz_erteleme_satir_hatasi(deger):
    [b] = _erteleme(deger).engelleyen
    assert b.sayfa == "3_Tedarikci_Borclari" and "2. satır: 'Maks. Erteleme (Gün)'" in b.mesaj
    assert "3650" in b.duzeltme


@pytest.mark.parametrize("deger,beklenen", [(0, 0), (7, 7), (7.0, 7), ("7", 7), ("7,0", 7), (3650, 3650),
                                            (None, 0)])
def test_gecerli_erteleme(deger, beklenen):
    v = _erteleme(deger)
    assert not v.engelleyen and v.tablolar["3_Tedarikci_Borclari"]["Maks. Erteleme (Gün)"].iloc[0] == beklenen


def _borclu(erteleme, vade=BAS):
    return yap(**{"3_Tedarikci_Borclari": [{
        "Tedarikçi": "T", "Para Birimi": "TRY", "Tutar": 100, "Vade Tarihi": vade, "Ödeme Aracı": "Havale/EFT",
        "Maks. Erteleme (Gün)": erteleme, "Kritik Tedarikçi": "Hayır"}]})


@pytest.mark.parametrize("erteleme", [7.9, 20280331, 100000, 10**30, -1, float("nan"), float("inf"), None, "7", True])
def test_elle_verilen_gecersiz_erteleme_acik_hata(erteleme):
    v = _borclu(1)
    v.tablolar["3_Tedarikci_Borclari"]["Maks. Erteleme (Gün)"] = np.array([erteleme], dtype=object)
    for cagri in (lambda: donem_disina_ertelenen(v, 30),
                  lambda: simule_et(v, Ayarlar(iterasyon=5, gun=30, borc_erteleme=True)),
                  lambda: simule_et(v, Ayarlar(iterasyon=5, gun=30))):
        with pytest.raises(ValueError, match="Maks. Erteleme"):
            cagri()


def test_ertelenen_tarih_date_max_siniri(tmp_path):
    v = _borclu(1, vade=date.max)
    with pytest.raises(ValueError, match="31.12.9999"):
        donem_disina_ertelenen(v, 30)
    assert donem_disina_ertelenen(_borclu(0, vade=date.max), 30) is None
    [b] = _oku(tmp_path, lambda y: _yaz(y, "3_Tedarikci_Borclari", **{
        "Vade Tarihi": "31.12.9999", "Maks. Erteleme (Gün)": 1})).engelleyen
    assert "2. satır" in b.mesaj and "31.12.9999" in b.mesaj


# ---------------- 4) Açılış nakdi ve koşullu kredi ----------------
def _limitli(*limitler):
    return yap(**{"1_Banka_ve_Kasa": kasa(1000),
                  "9_Diger_Cikislar": [{"Açıklama": "x", "Para Birimi": "TRY", "Tutar": 5000, "Tarih": BAS}],
                  "6_Kredi_Limitleri": [{
                      "Banka": f"B{i}", "Limit Türü": "Rotatif Kredi", "Toplam Limit (TRY)": toplam,
                      "Kesilme İhtimali (%)": kesilme, "Kullanılsın": aktif}
                      for i, (toplam, kesilme, aktif) in enumerate(limitler)]})


def test_olasi_limit_kesin_kesilen_ve_pasif_haric():
    s = simule_et(_limitli((100, 0, "Evet"), (200, 99.6, "Evet"), (400, 100, "Evet"), (800, 0, "Hayır")),
                  Ayarlar(iterasyon=200, gun=30))
    assert s.limit_olasi == 300 and s.limit_kapasitesi == 700 and s.baslangic_nakdi == 1000
    r = s.kaynak_raporu.set_index("Kaynak")
    kesik = r.loc["B2 · Rotatif Kredi"]
    assert kesik["Kapasite"] == 0 and "kullanılamaz" in kesik["Koşul"] and kesik["Kullanılma Olasılığı"] == 0
    assert "%99,6 kesilme" in r.loc["B1 · Rotatif Kredi", "Koşul"]
    assert len(r) == 3


def _arayuz_limit(tmp_path, kesilme=None):
    def yaz(yol):
        if kesilme is not None:
            ws = load_workbook(yol)["6_Kredi_Limitleri"]
            for i in [r for r in range(2, ws.max_row + 1) if ws.cell(r, 1).value]:
                _yaz(yol, "6_Kredi_Limitleri", i, **{"Kesilme İhtimali (%)": kesilme})

    return _uygulama(tmp_path, dosya=yaz)


def test_arayuz_ana_tutar_yalniz_nakit_kredi_kosullu(tmp_path):
    at = _arayuz_limit(tmp_path)
    v = V.oku(sablon_olustur(True))
    s = simule_et(v, Ayarlar(iterasyon=2000, gun=90))
    kartlar = _kartlar(at)
    assert f"Açılış nakdi</div><div class='kpi-v'>{kisa(s.baslangic_nakdi)}<small>" in kartlar
    assert "Koşullu ek kredi: en fazla " + kisa(s.limit_olasi).replace(" Mn", "&nbsp;Mn") in kartlar
    assert "garanti değildir" in kartlar and "Başlangıç likiditesi" not in kartlar
    at.toggle[0].set_value(False).run()
    kartlar = _kartlar(at)
    assert "ek kredi" not in kartlar and f"class='kpi-v'>{kisa(s.baslangic_nakdi)}<small>" in kartlar
    plan = _metin(at)
    assert "Kredi Limiti" not in plan


def test_arayuz_tum_limitler_kesikse_kredi_yazilmaz(tmp_path):
    at = _arayuz_limit(tmp_path, kesilme=100)
    assert not at.exception and "ek kredi" not in _kartlar(at) and "kullanılamaz" in _metin(at)


# ---------------- Aynı dosya zamanı: anahtarlar içerikten ----------------
def _zamani_koruyarak(yol, islem):
    once = os.stat(yol)
    islem(yol)
    os.utime(yol, ns=(once.st_atime_ns, once.st_mtime_ns))
    assert os.stat(yol).st_mtime_ns == once.st_mtime_ns


def test_ayni_mtime_kur_degisince_yeni_deger_ve_yeni_onay(tmp_path):
    at = _uygulama(tmp_path, dosya=lambda y: _parametre(y, USD=4625))
    yol = tmp_path / "sentetik.xlsx"
    at.checkbox[0].check().run()
    assert _sonuc_var(at)
    _zamani_koruyarak(yol, lambda y: _parametre(y, USD=4626))
    at.run()
    assert not at.exception and "USD/TRY = 4626" in at.checkbox[0].label
    assert not at.checkbox[0].value and not _sonuc_var(at)


def test_ayni_mtime_veri_degisince_sonuc_yenilenir(tmp_path):
    at = _uygulama(tmp_path)
    once = _kartlar(at)
    _zamani_koruyarak(tmp_path / "sentetik.xlsx", lambda y: _yaz(y, "1_Banka_ve_Kasa", Bakiye=987654321))
    at.run()
    assert not at.exception and _kartlar(at) != once


def test_varsayilan_dosya_her_calismada_bir_kez_okunur(tmp_path, monkeypatch):
    at = _uygulama(tmp_path)
    yol = str(tmp_path / "sentetik.xlsx")
    okumalar, asil_oku, asil_open = [], Path.read_bytes, builtins.open

    def say_open(dosya, *a, **k):
        if str(dosya) == yol:
            okumalar.append(1)
        return asil_open(dosya, *a, **k)

    def say_oku(self):
        if str(self) == yol:
            okumalar.append(1)
            with asil_open(self, "rb") as f:
                return f.read()
        return asil_oku(self)

    st.cache_data.clear()                         # önbellek boşken de tek okuma
    monkeypatch.setattr(builtins, "open", say_open)
    monkeypatch.setattr(Path, "read_bytes", say_oku)
    at.run()
    assert not at.exception and _sonuc_var(at) and len(okumalar) == 1


@pytest.mark.parametrize("hata", [PermissionError(13, "Dosya kilitli"), FileNotFoundError(2, "Dosya yok")])
def test_kilitli_veya_kaybolan_dosya_anlasilir_hata(tmp_path, monkeypatch, hata):
    at = _uygulama(tmp_path, dosya=lambda y: _parametre(y, USD=4625))
    at.checkbox[0].check().run()
    yol, asil = str(tmp_path / "sentetik.xlsx"), Path.read_bytes

    def oku(self):
        if str(self) == yol:
            raise hata
        return asil(self)

    with monkeypatch.context() as m:
        m.setattr(Path, "read_bytes", oku)
        at.run()
    assert not at.exception and not _sonuc_var(at)
    mesaj = at.error[0].value
    assert "Excel dosyası açılamadı" in mesaj and "Çözüm" in mesaj and "Beklenmeyen" not in mesaj
    at.run()                                      # dosya geri geldi: onay yeniden istenir
    assert not at.checkbox[0].value and not _sonuc_var(at)


@pytest.mark.parametrize("risk,yazi", [(99.999, "99,999"), (99.9999999999999, "99,9999999999999"), (99.6, "99,6"),
                                       (0.07 * 100, "7"), (100, "100"), (0, "0")])
def test_kesilme_riski_yuzden_kucukse_100_yazilmaz(risk, yazi):
    s = simule_et(_limitli((100, risk, "Evet")), Ayarlar(iterasyon=20, gun=30))
    assert f"%{yazi} kesilme riski" in s.kaynak_raporu["Koşul"].iloc[0]
