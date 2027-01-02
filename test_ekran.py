"""Karar kartı ve sayfa düzeni (yalnız sentetik veri):  python -m pytest -q test_ekran.py"""
import base64
import json
import re
from datetime import date

import numpy as np

import pytest

import veri as V
from hikaye import donum_noktasi, hikaye_html
from motor import Ayarlar, simule_et
from sablon import sablon_olustur
from test_veri_ve_arayuz import _ayarla, _metin, _uygulama


def _karar(at):
    return next(m.value for m in at.markdown if "class='karar'" in m.value)


def _vadeler(at):
    return re.findall(r"<li class='vade( secili)?'><span>(\d+) gün\*?</span><b>%([\d,]+)</b>", _karar(at))


@pytest.mark.parametrize("kaynak", [True, False])
def test_vade_kiyasi_surucudeki_sonuclarla_aynidir(tmp_path, kaynak):
    at = _uygulama(tmp_path)
    if not kaynak:
        _ayarla(at, kaynak=False)
    v = V.oku(sablon_olustur(True))
    satirlar = _vadeler(at)
    assert [(bool(s), int(g)) for s, g, _ in satirlar] == [(True, 90), (False, 180), (False, 365)]
    for _, g, yazi in satirlar:
        s = simule_et(v, Ayarlar(iterasyon=2000, gun=int(g), kaynak_kullan=kaynak))
        B = s.bakiye if kaynak else s.bakiye_ham
        assert yazi == f"{(B < 0).any(axis=1).mean() * 100:.1f}".replace(".", ",")


def test_secili_sure_listede_yoksa_eklenir(tmp_path):
    at = _ayarla(_uygulama(tmp_path), gun=120)
    assert [(bool(s), int(g)) for s, g, _ in _vadeler(at)] == [
        (False, 90), (True, 120), (False, 180), (False, 365)]


def test_zaman_cizgisi_tarih_sirali(tmp_path):
    at = _ayarla(_uygulama(tmp_path), gun=365)
    blok = _karar(at).split("class='olgu zaman'>")[1].split("</dl>")[0]
    aylar = "Oca Şub Mar Nis May Haz Tem Ağu Eyl Eki Kas Ara".split()
    gunler = [(int(y), aylar.index(a), int(g)) for g, a, y in re.findall(r"<dd>(\d+) (\w+) (\d{4})</dd>", blok)]
    assert gunler and gunler == sorted(gunler)


def test_grafik_kaynak_planindan_once_ve_uzun_tablo_katlanir(tmp_path):
    at = _uygulama(tmp_path)
    m = _metin(at)
    assert m.index(">Nakit bakiyesi projeksiyonu</div>") < m.index(">Kaynak planı</div>")
    n = len(simule_et(V.oku(sablon_olustur(True)), Ayarlar(iterasyon=10, gun=30)).kaynak_raporu)
    tablolar = [x.value for x in at.markdown if "aria-label='Tablo: Kaynak'" in x.value]
    assert tablolar[0].count("<tr") - 1 == min(n, 5)
    assert sum(t.count("<tr") - 1 for t in tablolar) == n
    katli = [e for e in at.expander if e.label.startswith("Diğer ")]
    assert len(katli) == (n > 5)


def test_3d_nakit_yuzeyi_katli_bolumde_cizilir(tmp_path):
    at = _uygulama(tmp_path)
    assert not at.exception
    assert [e.label for e in at.expander].count("3D görünüm: nakit yüzeyi") == 1


@pytest.mark.parametrize("kaynak", [True, False])
def test_hikaye_animasyonu_guncel_sonuclari_anlatir(tmp_path, kaynak):
    at = _ayarla(_uygulama(tmp_path), gun=365, **({} if kaynak else {"kaynak": False}))
    assert not at.exception
    assert [e.label for e in at.expander].count("Nakit hikayesi (animasyon)") == 1
    sayfa = at.get("iframe")[0].proto.srcdoc
    veri = json.loads(sayfa.split("const D=")[1].split(";\n")[0])
    assert len(veri["medyan"]) == 365 and (veri["ham"] is not None) == kaynak
    gunler = [n["g"] for n in veri["noktalar"]]
    assert gunler == sorted(gunler) and gunler[0] == 0 and gunler[-1] == 364
    son = veri["noktalar"][-1]["h"]
    assert son.split("%")[1] in _karar(at)


def test_hikaye_metinleri_kacislanir():
    n = donum_noktasi(0, "#000", "a", "<img src=x>", "</script><b>", "1 Oca 2027")
    sayfa = hikaye_html("<i>ad</i>", [date(2027, 1, 1)], [1], [1], None, 0, [n])
    assert "<img" not in sayfa and "</script><b>" not in sayfa and "<i>ad</i>" not in sayfa


def test_tukenme_egrisi_artar_ve_temerrut_olasiligiyla_biter(tmp_path):
    at = _ayarla(_uygulama(tmp_path), gun=365)
    grafik = next(g for g in (json.loads(c.proto.spec) for c in at.get("plotly_chart"))
                  if g["layout"].get("yaxis", {}).get("ticksuffix") == "%")
    s = simule_et(V.oku(sablon_olustur(True)), Ayarlar(iterasyon=2000, gun=365))
    y = grafik["data"][-1]["y"]
    y = np.frombuffer(base64.b64decode(y["bdata"]), y["dtype"]) if isinstance(y, dict) else np.array(y)
    assert (np.diff(y) >= 0).all() and y[-1] == pytest.approx((s.bakiye < 0).any(axis=1).mean() * 100)
