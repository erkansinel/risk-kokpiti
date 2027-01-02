"""Veri okuyucu ve arayüz testleri:  python -m pytest -q"""
import gc
import io
import os
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pytest

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

import veri as V
from motor import Ayarlar, simule_et, sinir_testleri
from sablon import sablon_olustur
from sema import SAYFALAR


def hatali_dosya():
    wb = load_workbook(io.BytesIO(sablon_olustur(True)))
    ws = wb["2_Musteri_Alacaklari"]
    satirlar = [
        ["Hatalı Müşteri", "İnşaat", "X1", "TRY", "yüz bin", "15.12.2026", "Havale/EFT", 80, 0, 0],
        ["GBP Müşteri", "İhracat", "X2", "GBP", 1000, "15.12.2026", "Havale/EFT", 80, 0, 0],
        ["Metin Tutar", "Kamu", "X3", "try", "1.250.000,50", "20.12.2026", "havale/eft", 0.9, None, None],
    ]
    for i, satir in enumerate(satirlar, start=12):
        for j, deger in enumerate(satir, start=1):
            ws.cell(row=i, column=j, value=deger)
    wb["0_Parametreler"]["B4"] = None  # USD kuru silindi
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_ornek_dosya_temiz_okunur():
    v = V.oku(sablon_olustur(True))
    assert not v.hatali
    assert len(v.tablolar["2_Musteri_Alacaklari"]) == 10


def test_bos_sablon_okunur():
    v = V.oku(sablon_olustur(False))
    assert not v.hatali
    assert all(len(df) == 0 for df in v.tablolar.values())


def test_hatali_satirlar_raporlanir_ve_atlanir():
    v = V.oku(hatali_dosya())
    mesajlar = " ".join(b.mesaj for b in v.bulgular)
    assert "12. satır: 'Tutar' sayı olarak okunamadı" in mesajlar
    assert "13. satır: para birimi 'GBP' desteklenmiyor" in mesajlar
    assert "USD/TRY Kuru boş" in mesajlar
    al = v.tablolar["2_Musteri_Alacaklari"]
    son = al.iloc[-1]
    assert son["Müşteri"] == "Metin Tutar" and son["Tutar"] == 1250000.5
    assert son["Para Birimi"] == "TRY" and son["Ödeme Aracı"] == "Havale/EFT"
    assert son["Tahsilat İhtimali (%)"] == 90          # 0,9 → %90


def test_eski_sablon_taninir():
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.title = "1_Banka_ve_Kasa"
    wb.create_sheet("2_Musteri_Alacaklari")
    buf = io.BytesIO()
    wb.save(buf)
    try:
        V.oku(buf.getvalue())
        assert False
    except V.SablonHatasi as e:
        assert "eski şablon" in str(e)


def _calistir(**ayar):
    with tempfile.TemporaryDirectory() as d:
        return _ayarla(_uygulama(Path(d)), **ayar)


def _ayarla(at, **ayar):
    for ad, deger in ayar.items():
        if ad == "gun":
            at.slider[1].set_value(deger)
        elif ad == "iterasyon":
            at.slider[0].set_value(deger)
        elif ad == "kaynak":
            at.toggle[0].set_value(deger)
        elif ad == "erteleme":
            at.toggle[1].set_value(deger)
    at.run()
    assert not at.exception, at.exception
    return at


def test_arayuz_varsayilan():
    _calistir()


def test_arayuz_kaynaksiz_ve_ertelemeli():
    _calistir(kaynak=False, erteleme=True)


def test_arayuz_uzun_projeksiyon_cok_senaryo():
    _calistir(gun=365, iterasyon=10000)


def degistir(sayfa, kolon, deger):
    """Örnek dosyanın 2. satırındaki (parametrelerde ilgili anahtardaki) tek hücreyi değiştirir."""
    wb = load_workbook(io.BytesIO(sablon_olustur(True)))
    ws = wb[sayfa]
    if sayfa == "0_Parametreler":
        hucre = next(r for r in ws.iter_rows() if r[0].value == kolon)[1]
    else:
        hucre = ws.cell(2, [c.value for c in ws[1]].index(kolon) + 1)
    hucre.value = deger  # ws.cell(..., None) hücreyi boşaltmaz
    if isinstance(deger, int):
        hucre.number_format = "General"  # biçimlenmemiş sayı
    buf = io.BytesIO()
    wb.save(buf)
    return V.oku(buf.getvalue())


@pytest.mark.parametrize("sayfa,kolon,deger", [
    ("2_Musteri_Alacaklari", "Tahsilat İhtimali (%)", -50),
    ("2_Musteri_Alacaklari", "Tutar", "inf"),
    ("6_Kredi_Limitleri", "Yıllık Faiz (%)", -40),
    ("7_Yonetim_Aksiyonlari", "Kayıp / İskonto (%)", -50),
    ("4_Sabit_Giderler", "Artış Oranı (%)", -200),
    ("0_Parametreler", "Minimum Nakit Tamponu (TRY)", -1),
])
def test_anlamsiz_degerler_hata_verir(sayfa, kolon, deger):
    v = degistir(sayfa, kolon, deger)
    assert any(b.seviye == "hata" and b.sayfa == sayfa for b in v.bulgular)


def test_negatif_kur_kalem_varsa_durdurur():
    v = degistir("0_Parametreler", "USD/TRY Kuru", -40)
    assert v.engelleyen and all("USD/TRY" in b.mesaj and b.duzeltme for b in v.engelleyen)


def test_anlasilmayan_evet_hayir_uyarir():
    v = degistir("3_Tedarikci_Borclari", "Kritik Tedarikçi", "Evt")
    assert any(b.seviye == "uyari" and "'Evt' anlaşılamadı" in b.mesaj for b in v.bulgular)


def test_gecmis_ay_satis_tahmini_uyarir():
    v = degistir("8_Satis_Tahmini", "Ay", "01.01.2020")
    assert any("önceki aylara ait" in b.mesaj for b in v.bulgular)


def test_arayuz_acik_gunu_degisken_senaryoda_cokmez(tmp_path):
    """Açık her senaryoda farklı günde oluşunca günlük %5 çizgisi eksiye inmez."""
    wb = load_workbook(io.BytesIO(sablon_olustur(False)))
    p = wb["0_Parametreler"]
    for r in p.iter_rows():
        if r[0].value == "Analiz Tarihi":
            r[1].value = "18.11.2026"
        if r[0].value == "Şirket Unvanı":
            r[1].value = "Sentetik"

    def ekle(sayfa, satir, **degerler):
        ws = wb[sayfa]
        basliklar = [c.value for c in ws[1]]
        for k, deger in degerler.items():
            ws.cell(satir, basliklar.index(k) + 1, deger)

    # her hafta bir tahsilat ve 5 gün sonra aynı tutarda ödeme: gecikme nadiren 5 günü aşar
    ekle("1_Banka_ve_Kasa", 2, **{"Hesap": "K", "Para Birimi": "TRY", "Bakiye": 0})
    bas = date(2026, 11, 18)
    for i in range(12):
        gun = bas + timedelta(days=7 * i + 1)
        ekle("2_Musteri_Alacaklari", i + 2, **{"Müşteri": f"M{i}", "Segment": f"S{i}", "Para Birimi": "TRY",
             "Tutar": 100, "Vade Tarihi": f"{gun:%d.%m.%Y}", "Tahsilat İhtimali (%)": 100,
             "Gecikme Belirsizliği (± Gün)": 3})
        ekle("3_Tedarikci_Borclari", i + 2, **{"Tedarikçi": f"T{i}", "Para Birimi": "TRY", "Tutar": 100,
             "Vade Tarihi": f"{gun + timedelta(days=5):%d.%m.%Y}"})
    wb.save(tmp_path / "Likidite_Sablonu.xlsx")
    for ad in ("app.py", "motor.py", "veri.py", "sema.py", "sablon.py", "stil.py"):
        shutil.copy(Path(__file__).parent / ad, tmp_path / ad)
    # varsayılan Excel yolu kuruluma göre değişebilir; test kendi sentetik dosyasını okutur
    uyg = (tmp_path / "app.py").read_text(encoding="utf-8")
    uyg = uyg.replace("os.path.exists(VARSAYILAN_YOL):", "os.path.exists(VARSAYILAN_YOL := SENTETIK):")
    uyg = uyg.replace("import veri as V\n", f"import veri as V\nSENTETIK = {str(tmp_path / 'Likidite_Sablonu.xlsx')!r}\n")
    (tmp_path / "app.py").write_text(uyg, encoding="utf-8")
    at = AppTest.from_file(str(tmp_path / "app.py"), default_timeout=90).run()
    assert not at.exception
    assert any("değişiyor" in m.value for m in at.markdown)


@pytest.mark.parametrize("sayfa,kolon,deger", [
    ("3_Tedarikci_Borclari", "Tutar", "yüz bin"),
    ("3_Tedarikci_Borclari", "Vade Tarihi", None),
    ("4_Sabit_Giderler", "Ödeme Günü", 0),
    ("4_Sabit_Giderler", "Bitiş Tarihi", 45000),
    ("5_Finansman_Odemeleri", "Anapara", -5),
    ("9_Diger_Cikislar", "Para Birimi", "GBP"),
    ("0_Parametreler", "Analiz Tarihi", "abc"),
    ("0_Parametreler", "Analiz Tarihi", None),
    ("0_Parametreler", "Analiz Tarihi", 45000),
    ("0_Parametreler", "EUR/TRY Kuru", None),
])
def test_odeme_ve_tarih_hatasi_sonucu_durdurur(sayfa, kolon, deger):
    v = degistir(sayfa, kolon, deger)
    assert v.engelleyen and all(b.duzeltme for b in v.engelleyen)
    with pytest.raises(ValueError, match="hesap yapılmaz"):
        simule_et(v, Ayarlar(iterasyon=10, gun=30))


def test_gecerli_dosya_durdurmaz():
    v = V.oku(sablon_olustur(True))
    assert not v.engelleyen
    assert simule_et(v, Ayarlar(iterasyon=10, gun=30)).bakiye.shape == (10, 30)


@pytest.mark.parametrize("sayfa,kolon,deger", [
    ("1_Banka_ve_Kasa", "Bakiye", "çok"),
    ("1_Banka_ve_Kasa", "Para Birimi", "GBP"),
    ("2_Musteri_Alacaklari", "Tutar", "yüz bin"),
    ("2_Musteri_Alacaklari", "Vade Tarihi", None),
    ("6_Kredi_Limitleri", "Toplam Limit (TRY)", -1),
    ("7_Yonetim_Aksiyonlari", "En Erken Tarih", "yakında"),
    ("8_Satis_Tahmini", "Beklenen Tahsilat", None),
    ("0_Parametreler", "Minimum Nakit Tamponu (TRY)", -1),
    ("0_Parametreler", "Minimum Nakit Tamponu (TRY)", "abc"),
])
def test_her_sayfadaki_hata_durdurur_ve_yonlendirir(sayfa, kolon, deger):
    v = degistir(sayfa, kolon, deger)
    b = v.engelleyen[0]
    assert b.sayfa == sayfa and kolon.lower() in b.mesaj.lower() and b.duzeltme
    assert sayfa == "0_Parametreler" or "2. satır" in b.mesaj
    with pytest.raises(ValueError, match="hesap yapılmaz"):
        simule_et(v, Ayarlar(iterasyon=10, gun=30))


def test_bos_istege_bagli_alan_ve_bos_satir_hata_degildir():
    wb = load_workbook(io.BytesIO(sablon_olustur(True)))
    for s in SAYFALAR:
        ws = wb[s.ad]
        basliklar = [c.value for c in ws[1]]
        for k in s.kolonlar:
            if not k.zorunlu:
                ws.cell(2, basliklar.index(k.ad) + 1).value = None
        ws.insert_rows(3)  # tamamen boş satır
        ws.cell(40, 1).value = "   "
    next(r for r in wb["0_Parametreler"].iter_rows() if r[0].value == "Minimum Nakit Tamponu (TRY)")[1].value = None
    buf = io.BytesIO()
    wb.save(buf)
    v = V.oku(buf.getvalue())
    assert not v.engelleyen, v.engelleyen


def test_kullanilmayan_dovizin_bozuk_kuru_durdurmaz():
    wb = load_workbook(io.BytesIO(sablon_olustur(False)))
    next(r for r in wb["0_Parametreler"].iter_rows() if r[0].value == "USD/TRY Kuru")[1].value = "abc"
    buf = io.BytesIO()
    wb.save(buf)
    v = V.oku(buf.getvalue())
    assert not v.engelleyen and any("USD/TRY" in b.mesaj for b in v.bulgular)


@pytest.mark.parametrize("metin", ["05.11.2026", "5/11/2026", "05-11-2026", "2026-11-05", "2026-11-05 00:00:00"])
def test_metin_tarihler_dogru_okunur(metin):
    assert degistir("0_Parametreler", "Analiz Tarihi", metin).analiz_tarihi == date(2026, 11, 5)


def _uygulama(tmp_path, sayfa=None, kolon=None, deger=None, dosya=None):
    """Uygulamayı sentetik bir varsayılan dosyayla çalıştırır."""
    wb = load_workbook(io.BytesIO(sablon_olustur(True)))
    if sayfa == "0_Parametreler":
        next(r for r in wb[sayfa].iter_rows() if r[0].value == kolon)[1].value = deger
    elif sayfa:
        wb[sayfa].cell(2, [c.value for c in wb[sayfa][1]].index(kolon) + 1, deger)
    yol = tmp_path / "sentetik.xlsx"
    wb.save(yol)
    if dosya is not None:  # dosya(yol): varsayılan dosyayı siler/bozar
        dosya(yol)
    for ad in ("app.py", "motor.py", "veri.py", "sema.py", "sablon.py", "stil.py"):
        shutil.copy(Path(__file__).parent / ad, tmp_path / ad)
    uyg = (tmp_path / "app.py").read_text(encoding="utf-8")
    uyg = uyg.replace("os.path.exists(VARSAYILAN_YOL):", "os.path.exists(VARSAYILAN_YOL := SENTETIK):")
    uyg = uyg.replace("import veri as V\n", f"import veri as V\nSENTETIK = {str(yol)!r}\n")
    (tmp_path / "app.py").write_text(uyg, encoding="utf-8")
    return AppTest.from_file(str(tmp_path / "app.py"), default_timeout=90).run()


@pytest.mark.parametrize("sayfa,kolon,deger,beklenen", [
    ("3_Tedarikci_Borclari", "Tutar", "yüz bin", "2. satır: 'Tutar'"),
    ("0_Parametreler", "Analiz Tarihi", "abc", "'Analiz Tarihi' okunamadı"),
])
def test_arayuz_hatali_veride_sonuc_gostermez(tmp_path, sayfa, kolon, deger, beklenen):
    at = _uygulama(tmp_path, sayfa, kolon, deger)
    assert not at.exception
    mesaj = at.error[0].value
    assert "Sonuç üretilmedi" in mesaj and beklenen in mesaj and "Düzeltme" in mesaj
    assert not any("class='kpi-v'" in m.value for m in at.markdown)


def test_arayuz_gecerli_veride_sonuc_gosterir(tmp_path):
    at = _uygulama(tmp_path)
    assert not at.exception and not at.error
    assert any("class='kpi-v'" in m.value for m in at.markdown)


def _sutun_sil(yol):
    wb = load_workbook(yol)
    wb["2_Musteri_Alacaklari"].delete_cols(5)
    wb.save(yol)


def _sayfa_sil(yol):
    wb = load_workbook(yol)
    del wb["1_Banka_ve_Kasa"]
    wb.save(yol)


def _tek_sutunlu_parametre(yol):
    wb = load_workbook(yol)
    wb["0_Parametreler"].delete_cols(2, 5)
    wb.save(yol)


@pytest.mark.parametrize("boz,beklenen", [
    (lambda yol: yol.unlink(), "bulunamadı"),
    (lambda yol: yol.write_bytes(b"excel degil"), "açılamadı"),
    (_sutun_sil, "zorunlu kolon"),
    (_sayfa_sil, "sayfası bulunamadı"),
    (_tek_sutunlu_parametre, "okunamadı"),
])
def test_arayuz_varsayilan_dosya_sorununda_ornek_veri_gostermez(tmp_path, boz, beklenen):
    at = _uygulama(tmp_path, dosya=boz)
    assert not at.exception, at.exception
    mesaj = at.error[0].value
    assert "Sonuç üretilmedi" in mesaj and beklenen in mesaj and "Çözüm" in mesaj
    assert not any("class='kpi-v'" in m.value for m in at.markdown)


def test_arayuz_ornek_dosya_etiketlenir(tmp_path):
    at = _uygulama(tmp_path)
    assert any("ÖRNEK VERİ" in w.value for w in at.warning)


def test_arayuz_sirket_dosyasi_ornek_diye_etiketlenmez(tmp_path):
    at = _uygulama(tmp_path, "0_Parametreler", "Şirket Unvanı", "Sentetik A.Ş.")
    assert not at.exception and not any("ÖRNEK VERİ" in w.value for w in at.warning)



@pytest.mark.parametrize("boz", [
    lambda yol: None,                                 # geçerli dosya
    lambda yol: yol.write_bytes(b"excel degil"),      # bozuk dosya
    lambda yol: _sayfa_sil(yol),                      # zorunlu sayfa yok
    lambda yol: _sutun_sil(yol),                      # zorunlu kolon yok
])
def test_okuma_sonrasi_excel_dosyasi_acik_kalmaz(tmp_path, boz):
    """Açık tutamaç Windows'ta WinError 32 verir. gc kapalı: kapanış çöp toplayıcıya bırakılmamalı."""
    yol = tmp_path / "sentetik.xlsx"
    yol.write_bytes(sablon_olustur(True))
    boz(yol)
    gc.collect()
    gc.disable()
    try:
        try:
            V.oku(str(yol))
        except V.SablonHatasi as e:
            hata = e  # traceback canlıyken de dosya kapalı olmalı
        assert not _acik_mi(yol)
        yol.unlink()  # Windows'ta açık dosya silinemez
    finally:
        gc.enable()


def _acik_mi(yol):
    """Linux'ta açık dosya tutamaçlarına bakar; Windows'ta sonraki unlink aynı işi görür."""
    fd = Path("/proc/self/fd")
    if not fd.exists():
        return False
    hedefler = []
    for f in fd.iterdir():
        try:
            hedefler.append(os.readlink(f))
        except OSError:
            pass
    return str(yol.resolve()) in hedefler


def test_sinir_testleri_temel_veriyi_degistirmez():
    v = V.oku(sablon_olustur(True))
    once = {ad: df.copy() for ad, df in v.tablolar.items()}
    a = Ayarlar(iterasyon=500)
    temel = simule_et(v, a)
    testler = dict(sinir_testleri(v, a))
    assert "Yönetim aksiyonları hiç gerçekleşmezse" in testler
    assert "Döviz mevduatı kullanılamazsa" in testler
    assert "Faktoring / çek iskonto limiti kullanılamazsa" in testler
    for x in testler.values():  # kaynak / giriş azalınca temerrüt azalamaz
        assert (simule_et(x, a).bakiye.min(axis=1) < 0).mean() >= (temel.bakiye.min(axis=1) < 0).mean() - 0.01
    for ad, df in v.tablolar.items():
        assert df.equals(once[ad])
    kaynaksiz = dict(sinir_testleri(v, Ayarlar(kaynak_kullan=False)))
    assert not any("aksiyon" in ad or "Faktoring" in ad for ad in kaynaksiz)


def test_sinir_testi_veride_karsiligi_yoksa_gosterilmez():
    assert sinir_testleri(V.oku(sablon_olustur(False)), Ayarlar()) == []


def test_arayuz_varsayimlar_ve_sinir_testi_gorunur(tmp_path):
    at = _uygulama(tmp_path)
    assert not at.exception, at.exception
    assert any("class='belirsizlik'" in m.value and "onaylanmamış" in m.value for m in at.markdown)
    sinir = next(m.value for m in at.markdown if "Ekrandaki temel sonuç" in m.value)
    assert sinir.count("<tr") > 2


def test_arayuz_eksik_sayfa_ekranda_gorunur(tmp_path):
    def sil(yol):
        wb = load_workbook(yol)
        del wb["3_Tedarikci_Borclari"]
        wb.save(yol)

    at = _uygulama(tmp_path, dosya=sil)
    assert not at.exception, at.exception
    assert any("3_Tedarikci_Borclari" in w.value and "Sayfa yok" in w.value for w in at.warning)
    assert not any("Veri kontrolleri temiz" in m.value for m in at.markdown)


def test_ornek_modu_sirket_excelini_acmaz(tmp_path, monkeypatch):
    monkeypatch.setenv("KOKPIT_ORNEK", "1")
    # varsayılan dosya bozuk: açılsaydı "Sonuç üretilmedi" görülürdü
    at = _uygulama(tmp_path, dosya=lambda yol: yol.write_bytes(b"excel degil"))
    assert not at.exception, at.exception
    assert any("SENTETİK ÖRNEK MODU" in w.value and "ÖRNEK VERİ" in w.value for w in at.warning)
    assert not any("Sonuç üretilmedi" in e.value for e in at.error)
    assert any("class='kpi-v'" in m.value for m in at.markdown)


def _bat(ad):
    return (Path(__file__).parent / ad).read_text(encoding="ascii")


def test_baslaticilar_paket_kurmaz_silmez_ag_disinda_kalir():
    for ad in ("baslat.bat", "ornek_baslat.bat", "dogrula.bat"):
        komutlar = [s.strip().lower() for s in _bat(ad).splitlines()]
        komutlar = [s for s in komutlar if s and not s.startswith(("echo", "rem"))]
        for yasak in ("pip", "del ", "rmdir", "rd ", "erase", "setx", "reg ", "userprofile", "appdata", "mkdir"):
            assert not any(yasak in s for s in komutlar), (ad, yasak)
    assert "--server.address 127.0.0.1" in _bat("baslat.bat")
    assert 'set "KOKPIT_ORNEK=1"' in _bat("ornek_baslat.bat")


def _metin(at):
    return "\n".join(m.value for m in at.markdown)


def test_arayuz_karar_olcutlerden_once_ve_kaynak_plani_eksiksiz(tmp_path):
    at = _uygulama(tmp_path)
    m = _metin(at)
    sira = [m.index(x) for x in ("class='karar'", "class='olcutler'", ">Nakit bakiyesi projeksiyonu</div>",
                                 ">Kaynak planı</div>", ">Kritik belirsizlikler</div>")]
    assert sira == sorted(sira)
    assert m.count("class='kpi-v'") == 4 and "alarm" in m and "risk" in m
    v = V.oku(sablon_olustur(True))
    for r in simule_et(v, Ayarlar(iterasyon=500)).kaynak_raporu["Kaynak"]:
        assert r in m


def test_arayuz_bos_sablonda_sonuc_yok(tmp_path):
    at = _uygulama(tmp_path, dosya=lambda yol: yol.write_bytes(sablon_olustur(False)))
    assert not at.exception
    assert "hesaplanacak kayıt yok" in at.info[0].value
    assert "class='kpi-v'" not in _metin(at) and "class='karar'" not in _metin(at)


def test_arayuz_unvan_html_olarak_islenmez(tmp_path):
    at = _uygulama(tmp_path, "0_Parametreler", "Şirket Unvanı", "<b>Sentetik</b>")
    assert "&lt;b&gt;Sentetik" in _metin(at)


def test_stil_uzaktan_varlik_yuklemez():
    from stil import CSS
    assert "http" not in CSS and "@import" not in CSS


def test_arayuz_kosullu_medyan_acikca_etiketlenir(tmp_path):
    m = _metin(_uygulama(tmp_path))
    assert "Kullanıldığında medyan tutar" in m and "tüm senaryolardan beklenen tutar değildir" in m
    assert "farklı sorulardır" in m and "ortalamadır" in m and "medyandır" in m


def test_arayuz_sonucun_kaynagi_ve_varsayimlari_yazar(tmp_path):
    at = _uygulama(tmp_path)
    assert "Varsayılan dosya" in _metin(at) and "kaynaklar açık" in _metin(at)
    _ayarla(at, kaynak=False)
    assert "kaynaklar kapalı" in _metin(at) and "kaynaklar açık" not in _metin(at)


def _dugme(at, etiket):
    return next(b for b in at.button if b.label == etiket)


def test_arayuz_eksik_varsayilanda_ornek_yalniz_secilince_acilir(tmp_path):
    at = _uygulama(tmp_path, dosya=lambda yol: yol.unlink())
    assert "bulunamadı" in at.error[0].value and "class='kpi-v'" not in _metin(at)
    _dugme(at, "Sentetik örneği aç").click().run()
    assert not at.exception and not at.error
    assert any("ÖRNEK VERİ" in w.value for w in at.warning) and "class='kpi-v'" in _metin(at)
    _dugme(at, "Örnekten çık").click().run()
    assert "bulunamadı" in at.error[0].value and "class='kpi-v'" not in _metin(at)
    assert not (tmp_path / "sentetik.xlsx").exists()  # uygulama varsayılan dosyayı oluşturmaz


def test_arayuz_logo_yoksa_cokmez(tmp_path):
    at = _uygulama(tmp_path)
    assert not at.exception and "class='logo-yazi'>Decisora" in _metin(at)


def test_arayuz_logo_alternatif_metinle_gosterilir_ve_degismez(tmp_path):
    from PIL import Image, ImageDraw
    logo = tmp_path / "Decisora Logo2jpg.jpg"
    im = Image.new("RGB", (800, 450), "white")
    ImageDraw.Draw(im).rectangle((100, 150, 700, 300), fill=(60, 80, 110))
    im.save(logo)
    once = logo.read_bytes()
    at = _uygulama(tmp_path)
    assert "alt='Decisora Danışmanlık A.Ş. logosu'" in _metin(at)
    assert logo.read_bytes() == once


def test_arayuz_bozuk_logo_cokertmez(tmp_path):
    (tmp_path / "Decisora Logo2jpg.jpg").write_bytes(b"resim degil")
    at = _uygulama(tmp_path)
    assert not at.exception and "class='logo-yazi'" in _metin(at)
