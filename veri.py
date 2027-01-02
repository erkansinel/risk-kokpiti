"""Excel şablonunu okur, şemaya göre temizler ve kontrol eder.

Her "hata" bulgusu sayfa / satır / alan ve düzeltme yönergesiyle raporlanır ve sonuç üretimini durdurur.
"uyari" ve "bilgi" bulguları durdurmaz. İsteğe bağlı boş alanlar ve tamamen boş satırlar hata değildir.
"""
import io
import numbers
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime

import numpy as np
import pandas as pd

from sema import (KUR_ALT, KUR_KAT, KUR_UST, MAKS_ERTELEME_GUN, PARA_BIRIMLERI, PARAMETRE_SAYFASI, PARAMETRELER,
                  SAYFALAR)


def _sadelestir(metin):
    """Eşleştirme anahtarı: büyük/küçük harf, Türkçe İ/ı ve aksan farkları ile boşluklar yok sayılır.
    "VERİLEN  ÇEK", "Verilen Çek" ve "verilen cek" aynı anahtarı verir."""
    s = str(metin).replace("İ", "i").replace("I", "i").replace("ı", "i").casefold()
    s = unicodedata.normalize("NFKD", s)
    return re.sub(r"[\s\u200b\ufeff]+", "", "".join(c for c in s if not unicodedata.combining(c)))


EVET = {_sadelestir(x) for x in ("evet", "e", "yes", "y", "1", "true", "doğru", "x")}
HAYIR = {_sadelestir(x) for x in ("hayır", "h", "no", "n", "0", "false", "yanlış")}


@dataclass
class Bulgu:
    seviye: str   # "hata" | "uyari" | "bilgi"
    sayfa: str
    mesaj: str
    duzeltme: str = ""          # kullanıcının ne yapması gerektiği


@dataclass
class Veri:
    parametre: dict
    tablolar: dict              # sayfa adı -> temiz DataFrame
    bulgular: list = field(default_factory=list)

    @property
    def analiz_tarihi(self) -> date:
        return self.parametre["Analiz Tarihi"]

    def kur(self, para):
        return 1.0 if para == "TRY" else self.parametre.get(f"{para}/TRY Kuru")

    def _pozitif_kurlar(self):
        kurlar = ((ad, self.parametre.get(ad)) for ad in ("USD/TRY Kuru", "EUR/TRY Kuru"))
        return [(ad, float(x)) for ad, x in kurlar if isinstance(x, numbers.Real) and x > 0]

    @property
    def kur_uyarilari(self):
        """Pozitif ama olağandışı kurların açıklamaları. Değerler düzeltilmez; açık onay istenir."""
        kurlar = self._pozitif_kurlar()
        sonuc = [f"{ad} = {kur_yazisi(x)}: {kur_yazisi(KUR_UST)} ve üzeri" for ad, x in kurlar if x >= KUR_UST]
        sonuc += [f"{ad} = {kur_yazisi(x)}: {kur_yazisi(KUR_ALT)} altında" for ad, x in kurlar if x < KUR_ALT]
        if len(kurlar) == 2:
            az, cok = sorted(x for _, x in kurlar)
            if cok / az >= KUR_KAT:
                sonuc.append(" ile ".join(f"{ad} = {kur_yazisi(x)}" for ad, x in kurlar)
                             + f": aralarında en az {kur_yazisi(KUR_KAT)} kat fark var")
        return sonuc

    @property
    def kur_onay_anahtari(self):
        """Motora verilecek onay: onaylanan kur adları ve değerleri. Olağandışı kur yoksa boş."""
        return tuple(self._pozitif_kurlar()) if self.kur_uyarilari else ()

    @property
    def hatali(self):
        return bool(self.engelleyen)

    @property
    def engelleyen(self):
        """Giderilmeden sonuç üretilemeyecek bulgular."""
        return [b for b in self.bulgular if b.seviye == "hata"]


def kur_yazisi(x):
    return f"{x:.10g}".replace(".", ",")


def erteleme_gecerli_mi(x) -> bool:
    """0 ile MAKS_ERTELEME_GUN arasında gerçek tam gün (sayı). Boş, kesirli, metin ve mantıksal değer geçersiz."""
    return (isinstance(x, numbers.Real) and not isinstance(x, (bool, np.bool_))
            and 0 <= x <= MAKS_ERTELEME_GUN and x == int(x))


class SablonHatasi(Exception):
    pass


def _bos(v):
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def _tarih(v):
    if _bos(v):
        return None
    if isinstance(v, datetime):  # pd.Timestamp dahil
        return v.date()
    if isinstance(v, date):
        return v
    if not isinstance(v, str):  # biçimlenmemiş sayı (ör. 45000) tarih sayılmaz
        return "HATA"
    s = v.strip()
    iso = re.fullmatch(r"(\d{4}-\d{1,2}-\d{1,2})(?:[ T][\d:.]+)?", s)
    adaylar = [(iso[1], "%Y-%m-%d")] if iso else [
        (re.sub(r"[/-]", ".", s), f) for f in ("%d.%m.%Y", "%d.%m.%y")]
    for metin, bicim in adaylar:
        try:
            return datetime.strptime(metin, bicim).date()
        except ValueError:
            pass
    return "HATA"


def _sayi(v, binlik=False):
    """binlik=True (tutarlar): "760.000" ve "1.250.000" içindeki noktalar binlik ayracıdır.
    Kur ve yüzde gibi alanlarda "51.650" ondalık kalır.
    binlik=True iken "760,000" veya "1,250,000" "BELIRSIZ" döner: virgül Türkçede ondalık, İngilizcede
    binlik ayracıdır ve yanlış seçim tutarı 1000 kat değiştirir."""
    if _bos(v):
        return None
    if isinstance(v, str):  # "1.250.000,50" veya "1,250,000.50"
        s = re.sub(r"\s+", "", v.replace("%", "").replace("₺", ""))
        if binlik and re.fullmatch(r"[+-]?[1-9]\d{0,2}(,\d{3})+", s):
            return "BELIRSIZ"
        if binlik and re.fullmatch(r"[+-]?[1-9]\d{0,2}(\.\d{3})+", s):
            s = s.replace(".", "")
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
        elif "," in s:
            s = s.replace(",", ".")
        v = s
    try:
        f = float(v)
        if np.isnan(f):
            return None
        return f if np.isfinite(f) else "HATA"
    except Exception:
        return "HATA"


def _yuzde_bicimli(bicim):
    """Hücre Excel'de yüzde biçimli mi? Tırnaklı veya \\ ile yazılmış % sayılmaz (değeri ölçeklemez)."""
    return "%" in re.sub(r'"[^"]*"|\\.', "", bicim or "")


def _hucre_bicimleri(ws):
    """(satır, kolon sırası) -> sayı biçimi. Salt okunur sayfada hücreye tek tek erişmek her seferinde
    sayfayı baştan taradığı için bir kez dolaşılır."""
    return {(r, k): getattr(h, "number_format", None)
            for r, satir in enumerate(ws.iter_rows(), start=1) for k, h in enumerate(satir)}


def _duzeltme(kolon):
    """Hatalı bir hücrenin nasıl düzeltileceği."""
    if kolon.ad == "Ödeme Günü":
        return "1 ile 31 arasında bir gün yazın (31 = ayın son günü)."
    if kolon.ad == "Maks. Erteleme (Gün)":
        return (f"0 ile {MAKS_ERTELEME_GUN} arasında tam gün yazın (ör. 30). Tarih veya kesirli sayı yazmayın; "
                "erteleme yoksa 0 yazın ya da boş bırakın.")
    if kolon.tip == "tarih":
        return "Tarihi GG.AA.YYYY biçiminde yazın (ör. 15.12.2026)."
    if kolon.ad == "Para Birimi":
        return f"{', '.join(PARA_BIRIMLERI)} değerlerinden birini yazın."
    if kolon.tip == "metin":
        return "Hücreyi doldurun; satır gereksizse bütün hücrelerini boşaltın."
    return "Sıfır veya pozitif bir sayı yazın (ör. 1.250.000,50)."


def _belirsiz_mesaji(ham):
    metin = str(ham).strip()
    return f"değeri '{metin}' belirsiz: virgülün ondalık mı binlik ayracı mı olduğu anlaşılamıyor"


BELIRSIZ_DUZELTME = ("Hücreye sayı olarak yazın. Metin kalacaksa binlik için nokta (760.000) veya ayraçsız "
                     "(760000), ondalık için iki hane (760,00) kullanın.")


def _parametreleri_oku(xls, bulgular):
    if PARAMETRE_SAYFASI not in xls.sheet_names:
        raise SablonHatasi(f"'{PARAMETRE_SAYFASI}' sayfası bulunamadı.")
    df = pd.read_excel(xls, sheet_name=PARAMETRE_SAYFASI, header=0, dtype=object)
    ham = {str(r.iloc[0]).strip(): r.iloc[1] for _, r in df.iterrows() if pd.notna(r.iloc[0])}
    p = {}
    for ad, tip, zorunlu, vars_, _ in PARAMETRELER:
        v = ham.get(ad)
        if tip == "tarih":
            v = _tarih(v)
        elif tip in ("sayi", "tutar"):
            v = _sayi(v, binlik=tip == "tutar")
        elif _bos(v):
            v = None
        else:
            v = str(v).strip()
        if ad == "Analiz Tarihi" and v in (None, "HATA"):
            durum = "okunamadı" if v == "HATA" else "boş"
            bulgular.append(Bulgu(
                "hata", PARAMETRE_SAYFASI, f"'Analiz Tarihi' {durum}.",
                "0_Parametreler sayfasında 'Analiz Tarihi' satırına bakiyelerin alındığı günü GG.AA.YYYY "
                "biçiminde yazın (ör. 18.11.2026)."))
            p[ad] = date.today()  # yalnız okumayı sürdürmek için; engelleyici bulgu varken hesap yapılmaz
            continue
        if ad.endswith("Kuru") and v is not None and (v == "HATA" or v <= 0):
            # o dövizde kalem varsa _capraz_kontroller hata verip durdurur
            bulgular.append(Bulgu("uyari", PARAMETRE_SAYFASI,
                                  f"'{ad}' okunamadı veya sıfırdan büyük değil; kur girilmemiş sayıldı."))
            v = None
        elif v == "BELIRSIZ":
            bulgular.append(Bulgu("hata", PARAMETRE_SAYFASI, f"'{ad}' {_belirsiz_mesaji(ham.get(ad))}.",
                                  BELIRSIZ_DUZELTME))
            v = None
        elif tip == "tutar" and v is not None and (v == "HATA" or v < 0):
            durum = "sayı olarak okunamadı" if v == "HATA" else "negatif olamaz"
            bulgular.append(Bulgu(
                "hata", PARAMETRE_SAYFASI, f"'{ad}' {durum}.",
                f"0_Parametreler sayfasında '{ad}' satırına sıfır veya pozitif bir tutar yazın; "
                "tampon istemiyorsanız hücreyi boş bırakın."))
            v = None
        elif v == "HATA":
            bulgular.append(Bulgu("uyari", PARAMETRE_SAYFASI, f"'{ad}' değeri okunamadı."))
            v = None
        if v in (None, ""):
            if zorunlu:
                if ad == "Şirket Unvanı":
                    v = "İsimsiz Şirket"
                else:
                    bulgular.append(Bulgu("hata", PARAMETRE_SAYFASI, f"'{ad}' zorunludur.",
                                          f"0_Parametreler sayfasında '{ad}' satırını doldurun."))
            else:
                v = vars_
        p[ad] = v
    return p


def _sayfayi_oku(xls, sayfa, bulgular):
    if sayfa.ad not in xls.sheet_names:
        if sayfa.zorunlu:
            raise SablonHatasi(f"Zorunlu '{sayfa.ad}' sayfası bulunamadı.")
        bulgular.append(Bulgu("bilgi", sayfa.ad, "Sayfa yok; bu kalem hesaba katılmadı."))
        return pd.DataFrame(columns=[k.ad for k in sayfa.kolonlar])

    df = pd.read_excel(xls, sheet_name=sayfa.ad, header=0, dtype=object)
    df.columns = [str(c).strip() for c in df.columns]

    eksik_zorunlu = [k.ad for k in sayfa.kolonlar if k.zorunlu and k.ad not in df.columns]
    if eksik_zorunlu:
        raise SablonHatasi(f"'{sayfa.ad}' sayfasında zorunlu kolon(lar) yok: {', '.join(eksik_zorunlu)}. "
                           "Güncel şablonu kullandığınızdan emin olun.")
    for k in sayfa.kolonlar:
        if k.ad not in df.columns:
            df[k.ad] = None
            bulgular.append(Bulgu("bilgi", sayfa.ad, f"'{k.ad}' kolonu yok; varsayılan ({k.varsayilan}) kullanıldı."))

    temiz = []
    bicimler = None  # hücre biçimleri (pandas yalnız değeri verir); gerekince sayfa tek geçişte okunur
    basliklar = list(df.columns)
    kesin = set()  # (satır, kolon): yüzdenin ölçeği biçimden/metinden belli, tahmin edilmez

    def hata(metin, kolon):
        return Bulgu("hata", sayfa.ad, metin, _duzeltme(kolon))
    for i, r in df.iterrows():
        excel_satir = i + 2
        if all(_bos(r.get(k.ad)) for k in sayfa.kolonlar):
            continue  # tamamen boş satır
        satir, sorun, uyarilar, duzeltme = {}, None, [], None
        for k in sayfa.kolonlar:
            hatali_kolon = k
            v = r.get(k.ad)
            if _bos(v):
                if k.zorunlu:
                    sorun = f"{excel_satir}. satır: '{k.ad}' boş"
                    break
                v = k.varsayilan
            elif k.tip == "tarih":
                v = _tarih(v)
                if v == "HATA":
                    sorun = f"{excel_satir}. satır: '{k.ad}' tarih olarak okunamadı"
                    break
            elif k.tip in ("tutar", "yuzde", "gun", "sayi"):
                ham = v
                v = _sayi(v, binlik=k.tip == "tutar")
                if v == "BELIRSIZ":
                    sorun = f"{excel_satir}. satır: '{k.ad}' {_belirsiz_mesaji(ham)}"
                    duzeltme = BELIRSIZ_DUZELTME
                    break
                if v == "HATA" or v is None:
                    sorun = f"{excel_satir}. satır: '{k.ad}' sayı olarak okunamadı"
                    break
                if k.tip == "yuzde":
                    if isinstance(ham, str):
                        if "%" in ham:
                            kesin.add((excel_satir, k.ad))
                    else:
                        if bicimler is None:
                            bicimler = _hucre_bicimleri(xls.book[sayfa.ad])
                        if _yuzde_bicimli(bicimler.get((excel_satir, basliklar.index(k.ad)))):
                            v *= 100  # Excel %85'i 0,85 olarak saklar
                            kesin.add((excel_satir, k.ad))
                if k.ad == "Maks. Erteleme (Gün)":
                    # metinde binlik / yüzde işareti kabul edilmez: "1.000" sessizce 1 gün olmasın
                    bozuk = isinstance(ham, str) and not re.fullmatch(r"\s*\d{1,4}([.,]0)?\s*", ham)
                    if bozuk or isinstance(ham, bool) or not erteleme_gecerli_mi(v):
                        sorun = (f"{excel_satir}. satır: '{k.ad}' = '{str(ham).strip()}' geçersiz; "
                                 f"0–{MAKS_ERTELEME_GUN} arasında tam gün olmalı")
                        break
                if k.tip in ("tutar", "gun") and v < 0:
                    sorun = f"{excel_satir}. satır: '{k.ad}' negatif olamaz"
                    break
                if k.ad == "Ödeme Günü" and (isinstance(ham, bool) or not (1 <= v <= 31 and v == int(v))):
                    sorun = f"{excel_satir}. satır: '{k.ad}' 1–31 arasında tam sayı olmalı"
                    break
                if k.ad == "Artış Oranı (%)":
                    if v < -100:  # gideri gelire çevirirdi; satır korunur, oran uygulanmaz
                        bulgular.append(hata(f"{excel_satir}. satır: '{k.ad}' -100'den küçük olamaz", k))
                        v = 0
                elif k.tip == "yuzde" and v < 0:
                    sorun = f"{excel_satir}. satır: '{k.ad}' negatif olamaz"
                    break
            elif k.tip == "evet_hayir":
                metin = str(v).strip()
                anahtar = _sadelestir(metin)
                v = "Evet" if anahtar in EVET else "Hayır"
                if anahtar not in EVET | HAYIR:
                    # kritik işareti anlaşılamıyorsa ödemeyi ertelemek sonucu iyimser gösterir
                    if k.ad == "Kritik Tedarikçi":
                        v = "Evet"
                    uyarilar.append(f"{excel_satir}. satır: '{k.ad}' = '{metin}' anlaşılamadı; '{v}' kabul edildi.")
            elif k.tip == "liste":
                v = str(v).strip()
                eslesen = next((s for s in k.secenekler if _sadelestir(s) == _sadelestir(v)), None)
                if (eslesen is None and sayfa.ad == "3_Tedarikci_Borclari" and k.ad == "Ödeme Aracı"
                        and "cek" in _sadelestir(v)):  # "Çek" vb. ertelenebilir Havale/EFT'ye dönüşmesin
                    eslesen = "Verilen Çek"
                    uyarilar.append(f"{excel_satir}. satır: '{k.ad}' = '{v}' verilen çek kabul edildi; ertelenmez.")
                if eslesen is None:
                    if k.zorunlu and k.ad == "Para Birimi":
                        sorun = f"{excel_satir}. satır: para birimi '{v}' desteklenmiyor ({', '.join(PARA_BIRIMLERI)})"
                        break
                    bulgular.append(Bulgu("uyari", sayfa.ad,
                                          f"{excel_satir}. satır: '{k.ad}' = '{v}' listede yok; '{k.varsayilan}' kabul edildi."))
                    eslesen = k.varsayilan
                v = eslesen
            else:
                if isinstance(v, float) and v.is_integer():  # sayı yazılmış belge no "123.0" olmasın
                    v = int(v)
                v = str(v).strip()
            satir[k.ad] = v
        if not sorun and sayfa.ad == "1_Banka_ve_Kasa" and satir["Bloke Tutar"] > satir["Bakiye"]:
            sorun = f"{excel_satir}. satır: 'Bloke Tutar' 'Bakiye' tutarından büyük"
            duzeltme = "Bloke tutarı en fazla bakiye kadar yazın; bakiye yanlışsa bakiyeyi düzeltin."
        if not sorun and sayfa.ad == "4_Sabit_Giderler":
            ilk, son = satir["Başlangıç Tarihi"], satir["Bitiş Tarihi"]
            if ilk and son and son < ilk:
                sorun = (f"{excel_satir}. satır: 'Bitiş Tarihi' ({son:%d.%m.%Y}) 'Başlangıç Tarihi' "
                         f"({ilk:%d.%m.%Y}) tarihinden önce")
                duzeltme = ("Bitiş tarihini başlangıçla aynı gün veya sonrası yapın ya da başlangıç tarihini "
                            "düzeltin. Süresiz giderde bitişi boş bırakın.")
        if not sorun and sayfa.ad == "3_Tedarikci_Borclari":
            if satir["Maks. Erteleme (Gün)"] > (date.max - satir["Vade Tarihi"]).days:
                sorun = f"{excel_satir}. satır: 'Vade Tarihi' ve erteleme birlikte 31.12.9999 sınırını aşıyor"
                duzeltme = "Vade tarihini kontrol edip düzeltin."
        if sorun:
            b = hata(sorun, hatali_kolon)
            b.duzeltme = duzeltme or b.duzeltme
            bulgular.append(b)
            continue
        bulgular.extend(Bulgu("uyari", sayfa.ad, m) for m in uyarilar)
        satir["_satir"] = excel_satir
        temiz.append(satir)

    out = pd.DataFrame(temiz, columns=[k.ad for k in sayfa.kolonlar] + ["_satir"])

    # Yüzde kolonları: biçimsiz hücrede 0 < değer < 1 kesir kabul edilir (0,85 → %85); 1 ise %1'dir
    for k in sayfa.kolonlar:
        if k.tip == "yuzde" and len(out):
            s = pd.to_numeric(out[k.ad], errors="coerce")
            tahmin = ~out["_satir"].map(lambda r: (r, k.ad) in kesin).astype(bool)
            bir = tahmin & (s == 1)
            if bir.any():
                satirlar = ", ".join(str(x) for x in out.loc[bir, "_satir"].head(5))
                bulgular.append(Bulgu("uyari", sayfa.ad,
                                      f"'{k.ad}' {bir.sum()} satırda 1 yazılmış (satır {satirlar}); "
                                      "%1 kabul edildi. %100 demek istediyseniz 100 yazın."))
            kesir = tahmin & (s > 0) & (s < 1)
            if kesir.any():
                out.loc[kesir, k.ad] = s[kesir] * 100
                satirlar = ", ".join(str(x) for x in out.loc[kesir, "_satir"].head(5))
                bulgular.append(Bulgu("uyari", sayfa.ad,
                                      f"'{k.ad}' {kesir.sum()} satırda 0–1 arasında (satır {satirlar}); "
                                      "Excel yüzde biçimi kabul edilip 100 ile çarpıldı (0,85 → 85)."))
            if (s > 100).any():
                bulgular.append(Bulgu("uyari", sayfa.ad, f"'{k.ad}' 100'den büyük değer içeriyor; 100 kabul edildi."))
                out[k.ad] = pd.to_numeric(out[k.ad]).clip(upper=100)
    return out


def _capraz_kontroller(v: Veri):
    b, bas = v.bulgular, v.analiz_tarihi
    # Kur ölçek denetimi: sonucu durdurmaz, uygulama ve motor açık onay ister
    for metin in v.kur_uyarilari:
        b.append(Bulgu("uyari", PARAMETRE_SAYFASI,
                       f"Olağandışı kur: {metin}. Ondalık ayracı hatası olabilir; değer değiştirilmedi."))
    # Kur kontrolü
    for ad, df in v.tablolar.items():
        if "Para Birimi" in df.columns:
            for para in set(df["Para Birimi"]) - {"TRY"}:
                if not v.kur(para):
                    b.append(Bulgu("hata", ad, f"{para} kalem var ama 0_Parametreler'de {para}/TRY Kuru boş.",
                                   f"0_Parametreler sayfasında '{para}/TRY Kuru' satırına sıfırdan büyük kur yazın."))
    # Vadesi geçmiş kalemler
    for ad, kolon, metin in [("2_Musteri_Alacaklari", "Vade Tarihi", "vadesi geçmiş alacak"),
                             ("3_Tedarikci_Borclari", "Vade Tarihi", "vadesi geçmiş borç"),
                             ("5_Finansman_Odemeleri", "Ödeme Tarihi", "vadesi geçmiş kredi ödemesi"),
                             ("9_Diger_Cikislar", "Tarih", "geçmiş tarihli çıkış (ödendiyse silin)")]:
        df = v.tablolar[ad]
        if len(df):
            gecmis = df[df[kolon] < bas]
            if len(gecmis):
                b.append(Bulgu("bilgi", ad, f"{len(gecmis)} adet {metin} var; ilk günlere yerleştirildi."))
    # Mükerrer belge: satırlar silinmez, ikisi de hesaba katılır
    for ad, taraf in [("2_Musteri_Alacaklari", "Müşteri"), ("3_Tedarikci_Borclari", "Tedarikçi")]:
        gruplar = {}
        for _, r in v.tablolar[ad].iterrows():
            if not _bos(r["Belge No"]):
                gruplar.setdefault((_sadelestir(r[taraf]), _sadelestir(r["Belge No"])), []).append(r)
        for satirlar in gruplar.values():
            if len(satirlar) > 1:
                numaralar = ", ".join(str(r["_satir"]) for r in satirlar)
                b.append(Bulgu("uyari", ad,
                               f"{numaralar}. satırlarda aynı {taraf.lower()} ('{satirlar[0][taraf]}') ve belge no "
                               f"('{satirlar[0]['Belge No']}') tekrarlanıyor. Satırlar silinmedi, hepsi hesaba "
                               "katıldı; mükerrer kayıtsa Excel'den kaldırın."))
    satis = v.tablolar["8_Satis_Tahmini"]
    eski = sum((t.year, t.month) < (bas.year, bas.month) for t in satis["Ay"])
    if eski:
        b.append(Bulgu("uyari", "8_Satis_Tahmini",
                       f"{eski} satır analiz tarihinden önceki aylara ait; hesaba katılmadı."))
    lim = v.tablolar["6_Kredi_Limitleri"]
    if len(lim):
        fazla = lim[lim["Kullanılan (TRY)"] > lim["Toplam Limit (TRY)"]]
        for _, r in fazla.iterrows():
            b.append(Bulgu("uyari", "6_Kredi_Limitleri",
                           f"{r['_satir']}. satır: kullanılan tutar limitten büyük; kullanılabilir limit 0 kabul edildi."))
    if not len(v.tablolar["8_Satis_Tahmini"]) and len(v.tablolar["4_Sabit_Giderler"]):
        b.append(Bulgu("uyari", "8_Satis_Tahmini",
                       "Yeni satış tahmini girilmemiş. Giderler her ay tekrar ederken yeni tahsilat olmadığı için "
                       "uzun projeksiyonlar olduğundan kötü görünür."))


def oku(kaynak) -> Veri:
    """kaynak: dosya yolu veya bayt. SablonHatasi fırlatabilir.

    Dosya belleğe okunup hemen kapatılır: açık kalan tutamaç Windows'ta Excel'in kaydedilmesini,
    silinmesini ve geçici klasör temizliğini engeller.
    """
    try:
        if not isinstance(kaynak, (bytes, bytearray)):
            with open(kaynak, "rb") as f:
                kaynak = f.read()
        xls = pd.ExcelFile(io.BytesIO(kaynak))
    except Exception as e:
        raise SablonHatasi(f"Excel dosyası açılamadı: {e}")
    with xls:
        return _kitabi_oku(xls)


def _kitabi_oku(xls) -> Veri:
    eski = {"1_Banka_ve_Kasa", "2_Musteri_Alacaklari"} <= set(xls.sheet_names) and PARAMETRE_SAYFASI not in xls.sheet_names
    if eski:
        raise SablonHatasi("Bu dosya eski şablon biçiminde (0_Parametreler sayfası yok). "
                           "Lütfen yeni şablonu indirip verileri ona aktarın.")
    bulgular = []
    parametre = _parametreleri_oku(xls, bulgular)
    tablolar = {s.ad: _sayfayi_oku(xls, s, bulgular) for s in SAYFALAR}
    v = Veri(parametre, tablolar, bulgular)
    _capraz_kontroller(v)
    if not len(tablolar["1_Banka_ve_Kasa"]):
        bulgular.append(Bulgu("uyari", "1_Banka_ve_Kasa", "Hiç banka/kasa hesabı yok; başlangıç nakdi 0 kabul edildi."))
    return v
