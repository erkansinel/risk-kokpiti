"""Görünüm testleri (yalnız sentetik veri):  python -m pytest -q test_arayuz_gorsel.py

Piksel düzeyinde yerleşimi değil, ekranın içeriğini, grafik ayarlarını ve stil kurallarını denetler.
"""
import json
import re

import pytest

from motor import risk_duzeyi
from stil import C, CSS, eksen_yazisi
from test_veri_ve_arayuz import _metin, _uygulama


@pytest.mark.parametrize("deger,etiket", [(0, "Düşük"), (9.9, "Düşük"), (10, "Orta"), (49.9, "Orta"),
                                          (50, "Yüksek"), (100, "Yüksek")])
def test_risk_etiketi_esikleri(deger, etiket):
    assert risk_duzeyi(deger) == etiket


@pytest.mark.parametrize("deger,yazi", [
    (0, "0 ₺"), (1e7, "10 Mn ₺"), (1e8, "100 Mn ₺"), (2.5e6, "2,5 Mn ₺"), (1.25e6, "1,25 Mn ₺"),
    (-1e9, "-1.000 Mn ₺"), (5e5, "500 Bin ₺"), (250, "250 ₺")])
def test_eksen_etiketi_sifirlari_yutmaz(deger, yazi):
    assert eksen_yazisi(deger) == yazi


def test_karar_karti_alarm_risk_tarih_tutar_ve_uyarilari_ayri_gosterir(tmp_path):
    at = _uygulama(tmp_path)
    assert not at.exception, at.exception
    m = _metin(at)
    karar = next(x.value for x in at.markdown if "class='karar'" in x.value)
    assert re.search(r"class='seviye'>[■▲●] (Kırmızı alarm|Sarı alarm|Yeşil alan)</span>", karar)
    assert re.search(r"class='rozet'>Temerrüt riski: (Düşük|Orta|Yüksek) \(%", karar)
    assert re.search(r"<dd>\d{1,2} \w{3} \d{4}</dd>", karar)  # tarih yıllı
    assert re.search(r"<dd>[\d.]+ ₺</dd>", karar)
    assert "Örnek veri" in karar and "Eksik satış tahmini" in karar
    assert "class='varsayim'" in m and "Bu sonucun kaynağı" in m
    assert m.index("class='karar'") < m.index("Bu sonucun kaynağı") < m.index("class='olcutler'")


def test_sirket_verisinde_ornek_rozeti_yok(tmp_path):
    at = _uygulama(tmp_path, "0_Parametreler", "Şirket Unvanı", "Sentetik A.Ş.")
    assert "Örnek veri" not in next(x.value for x in at.markdown if "class='karar'" in x.value)


def test_grafiklerde_medyan_baskin_ve_lejant_altta(tmp_path):
    at = _uygulama(tmp_path)
    grafikler = [json.loads(g.proto.spec) for g in at.get("plotly_chart")]
    yuzeyler = [g for g in grafikler if g["data"][0]["type"] == "surface"]
    grafikler = [g for g in grafikler if g not in yuzeyler]
    assert len(grafikler) == 4 and len(yuzeyler) == 1
    assert "0 ₺" in yuzeyler[0]["layout"]["scene"]["zaxis"]["ticktext"]
    projeksiyon = grafikler[0]
    cizgiler = {t["name"]: t["line"] for t in projeksiyon["data"] if t.get("name")}
    medyan = cizgiler["Medyan (kaynaklarla)"]
    assert medyan["color"] == C["blue"] and "dash" not in medyan
    assert all(c.get("width", 0) < medyan["width"] for ad, c in cizgiler.items() if not ad.startswith("Medyan"))
    assert cizgiler["Kaynaksız medyan"]["dash"] == "dash"
    assert projeksiyon["layout"]["legend"]["y"] < 0
    for g in [g for g in grafikler if g["layout"]["yaxis"].get("ticksuffix") != "%"]:  # olasılık grafiği para ekseni değil
        assert g["layout"]["yaxis"]["ticktext"] and "0 ₺" in g["layout"]["yaxis"]["ticktext"]


def test_stil_dar_ekran_dokunma_odak_ve_kontrast():
    for parca in ("@media (max-width: 900px)", "@media (max-width: 640px)", "min-height: 44px", ":focus-visible",
                  "tabular-nums", "overflow-x: auto", "overflow-wrap: anywhere"):
        assert parca in CSS

    def parlaklik(renk):
        kanal = [int(renk[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in kanal]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    for yazi in ("text", "muted", "blue", "green", "red", "amber", "slate"):
        for zemin in ("card", "bg"):
            oran = (parlaklik(C[zemin]) + 0.05) / (parlaklik(C[yazi]) + 0.05)
            assert oran >= 4.5, (yazi, zemin, round(oran, 2))
