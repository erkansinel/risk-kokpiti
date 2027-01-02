"""Renk paleti, CSS ve ortak grafik ayarları. Uzaktan font veya varlık yüklenmez."""

C = {
    "bg": "#F5F5F7",
    "card": "#FFFFFF",
    "line": "#E3E3E8",
    "text": "#1D1D1F",
    "muted": "#55555A",   # açık gri zeminde de 6:1'den yüksek kontrast
    "blue": "#0066CC",    # tek vurgu rengi
    "green": "#1D6B45",   # yeşil / kırmızı / kehribar yalnız durum anlatır
    "red": "#B3261E",
    "amber": "#8A5300",
    "slate": "#6E6E73",
}
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI Variable Text', 'Segoe UI', system-ui, sans-serif"

# Haftalık akış: girişler mavi, çıkışlar gri tonları. Kimlik yalnız renge bağlı kalmasın diye
# bilgi balonunda ad yazar ve aynı verinin tablo görünümü vardır.
KATEGORI_RENK = {
    "Müşteri Tahsilatı": "#0066CC",
    "Yeni Satış": "#7DB4EC",
    "Tedarikçi Ödemesi": "#2C2C2E",
    "Sabit Gider": "#636366",
    "Kredi / Leasing": "#98989D",
    "Diğer Çıkış": "#C7C7CC",
}

def eksen_yazisi(d):
    """Grafik ekseni etiketi: 10.000.000 → "10 Mn ₺", 2.500.000 → "2,5 Mn ₺". Yalnız virgülden sonraki
    gereksiz sıfırlar atılır."""
    for bolen, ek in ((1e6, " Mn"), (1e3, " Bin"), (1, "")):
        if abs(d) >= bolen or bolen == 1:
            sayi = f"{d / bolen:,.2f}".rstrip("0").rstrip(".")
            return sayi.replace(",", "X").replace(".", ",").replace("X", ".") + ek + " ₺"


CSS = f"""
<style>
html, body, .stApp, button, input, textarea, label, p, li, td, th {{ font-family: {FONT}; }}
.stApp {{ background: {C['bg']}; color: {C['text']}; }}
section[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"], [data-testid="collapsedControl"],
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
#MainMenu, footer {{ display: none !important; }}
.block-container, [data-testid="stMainBlockContainer"] {{
    max-width: 1200px !important; margin: 0 auto; padding: 1.25rem 2rem 4rem 2rem !important;
}}
*:focus-visible {{ outline: 3px solid {C['blue']} !important; outline-offset: 2px !important; }}

.marka {{ display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }}
.logo {{ height: 52px; width: auto; max-width: 100%; object-fit: contain; mix-blend-mode: multiply; }}
.logo-yazi {{ font-size: 1.05rem; font-weight: 700; color: {C['text']}; }}
.ad-urun {{ font-size: 1.05rem; color: {C['text']}; font-weight: 650; line-height: 1.25; }}
.ad-urun span {{ display: block; font-weight: 400; font-size: .9rem; color: {C['muted']}; }}
.ad-sirket {{ font-size: 1.5rem; font-weight: 650; line-height: 1.25; margin-top: 12px; overflow-wrap: anywhere; }}
.kapsam {{ font-size: .95rem; color: {C['muted']}; margin-top: 4px; }}

.karar {{ margin: 8px 0; padding: 28px 32px; background: {C['card']}; border-radius: 20px;
          border: 1px solid {C['line']}; }}
.rozetler {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.rozet, .karar .seviye {{ display: inline-block; font-size: .9rem; font-weight: 650; padding: 4px 12px;
          border-radius: 999px; border: 1px solid {C['line']}; color: {C['text']}; }}
.karar .seviye {{ color: var(--tc); border: 2px solid var(--tc); }}
.karar h2 {{ font-size: 2rem; line-height: 1.22; letter-spacing: -.015em; font-weight: 700; margin: 14px 0 18px 0;
             padding: 0; max-width: 52rem; color: {C['text']}; }}
.olgu {{ display: flex; flex-wrap: wrap; gap: 16px 56px; margin: 0 0 18px 0; }}
.olgu div {{ min-width: 0; }}
.olgu dt {{ font-size: .9rem; color: {C['muted']}; }}
.olgu dd {{ margin: 2px 0 0 0; font-size: 1.9rem; font-weight: 700; line-height: 1.2; overflow-wrap: anywhere;
            font-variant-numeric: tabular-nums; }}
.ozet {{ display: flex; flex-wrap: wrap; column-gap: 56px; }}
.olgu.zaman {{ gap: 12px 24px; }}
.olgu.zaman div + div {{ border-left: 2px solid {C['line']}; padding-left: 24px; }}
.vade-baslik {{ font-size: .9rem; color: {C['muted']}; margin-top: 16px; }}
.karar ul.vadeler {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0 0 0; padding: 0; list-style: none; }}
.karar li.vade {{ display: flex; align-items: baseline; gap: 8px; margin: 0; padding: 8px 14px;
                  border: 1px solid {C['line']}; border-radius: 12px; font-size: .95rem;
                  font-variant-numeric: tabular-nums; }}
.karar li.vade b {{ font-size: 1.25rem; }}
.karar li.vade.secili {{ border: 2px solid {C['blue']}; }}
.karar p {{ font-size: 1rem; line-height: 1.55; margin: 0; max-width: 52rem; }}
.karar p.karar-notu {{ margin-top: 14px; padding: 10px 14px; border-radius: 10px; background: #FFF4E0;
                        color: #6B4000; }}

.damga {{ font-size: .95rem; color: {C['muted']}; margin: 4px 0; line-height: 1.5; overflow-wrap: anywhere; }}
.damga b {{ color: {C['text']}; font-weight: 600; }}
.varsayim {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 0 0; padding: 0; list-style: none; }}
.varsayim li {{ margin: 0; padding: 3px 10px; font-size: .9rem; background: {C['card']}; color: {C['text']};
                border: 1px solid {C['line']}; border-radius: 999px; }}

.olcutler {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 8px 0;
             background: {C['card']}; border: 1px solid {C['line']}; border-radius: 20px; }}
.kpi {{ display: flex; flex-direction: column; padding: 20px; min-width: 0; container-type: inline-size; }}
.kpi + .kpi {{ border-left: 1px solid {C['line']}; }}
.kpi-t {{ font-size: .9rem; color: {C['muted']}; font-weight: 600; min-height: 2.6em; line-height: 1.3; }}
.kpi-v {{ display: flex; flex-wrap: wrap; align-items: baseline; column-gap: 6px; margin-top: 6px;
          font-size: 1.75rem; font-size: clamp(1.3rem, 12cqi, 2.1rem); font-weight: 700; line-height: 1.15;
          letter-spacing: -.01em; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }}
.kpi-v small {{ font-size: .85rem; font-weight: 600; color: {C['muted']}; }}
.kpi-n {{ font-size: .88rem; color: {C['muted']}; margin-top: 8px; line-height: 1.4; overflow-wrap: anywhere;
          font-variant-numeric: tabular-nums; }}

.bolum {{ font-size: 1.35rem; font-weight: 700; letter-spacing: -.01em; margin: 40px 0 4px 0; }}
.bolum-alt {{ font-size: .92rem; color: {C['muted']}; margin-bottom: 8px; line-height: 1.5; max-width: 60rem; }}

.belirsizlik {{ margin: 0; padding: 4px 20px; background: {C['card']}; border-radius: 16px; }}
.belirsizlik div {{ display: grid; grid-template-columns: 15rem minmax(0, 1fr); gap: 16px; padding: 12px 0;
                    font-size: .95rem; line-height: 1.45; }}
.belirsizlik div + div {{ border-top: 1px solid {C['line']}; }}
.belirsizlik dt {{ font-weight: 650; }}
.belirsizlik dd {{ margin: 0; }}

.tablo {{ overflow-x: auto; max-width: 100%; background: {C['card']}; border-radius: 16px; padding: 4px 16px; }}
.tablo table {{ width: 100%; border-collapse: collapse; font-size: .95rem; margin: 0; border: 0; }}
.tablo th, .tablo td {{ border: 0 !important; padding: 12px 14px 12px 0; text-align: left; vertical-align: top;
                        background: transparent !important; color: {C['text']}; }}
.tablo tbody tr {{ border-top: 1px solid {C['line']}; }}
.tablo th {{ font-size: .88rem; font-weight: 600; color: {C['muted']}; }}
.tablo .sayi {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.tablo .alt {{ display: block; font-size: .88rem; color: {C['muted']}; }}
.tablo tr.temel td {{ font-weight: 700; }}
.tablo th.sayi {{ white-space: normal; }}
.tablo td:has(.alt) {{ min-width: 13rem; overflow-wrap: anywhere; }}

.ayrinti {{ display: grid; grid-template-columns: minmax(0, 1fr) auto; column-gap: 24px; max-width: 36rem;
            font-size: .95rem; background: {C['card']}; border-radius: 16px; padding: 4px 20px; }}
.ayrinti span {{ padding: 10px 0; border-bottom: 1px solid {C['line']}; }}
.ayrinti span:nth-child(even) {{ text-align: right; font-weight: 650; font-variant-numeric: tabular-nums; }}

[data-testid="stPlotlyChart"] {{ background: {C['card']}; border-radius: 16px; overflow: hidden; }}

@media (max-width: 900px) {{
    .olcutler {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .kpi:nth-child(3) {{ border-left: 0; }}
    .kpi:nth-child(n+3) {{ border-top: 1px solid {C['line']}; }}
}}
@media (max-width: 640px) {{
    .block-container, [data-testid="stMainBlockContainer"] {{ padding: 1rem 1rem 3rem 1rem !important; }}
    .karar {{ padding: 20px 18px; }}
    .karar h2 {{ font-size: 1.5rem; }}
    .olgu dd {{ font-size: 1.5rem; }}
    .olgu.zaman div + div {{ border-left: 0; padding-left: 0; }}
    .kpi {{ padding: 16px 14px; }}
    .belirsizlik div {{ grid-template-columns: minmax(0, 1fr); gap: 4px; }}
    .tablo td:has(.alt) {{ min-width: 10rem; }}
    /* geniş tabloda ilk sütun yerinde kalır, diğerleri yana kaydırılır */
    .tablo {{ padding-left: 0; }}
    .tablo th:first-child, .tablo td:first-child {{ position: sticky; left: 0; padding-left: 14px;
        background: {C['card']} !important; min-width: 7rem; max-width: 12rem; overflow-wrap: break-word; }}
    .tablo::before {{ content: "Tablo yana kaydırılabilir →"; position: sticky; left: 0; display: block;
        padding: 8px 0 0 14px; font-size: .85rem; color: {C['muted']}; }}
    .rozet, .karar .seviye {{ font-size: .82rem; padding: 3px 9px; }}
    /* Varsayımlar ve yeniden simülasyon yan yana */
    .st-key-ust [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; gap: 8px; }}
    .st-key-ust [data-testid="stColumn"]:not(:first-child) {{ min-width: 0 !important; flex: 1 1 40% !important;
        width: auto !important; }}
}}

[data-testid="stAlertContainer"] {{ border-radius: 14px; overflow-wrap: anywhere; }}
[data-testid="stExpander"] details {{ border-radius: 14px; border-color: {C['line']}; }}
.stButton button, .stDownloadButton button, [data-testid="stPopover"] button,
[data-testid="stFileUploaderDropzone"] button {{ min-height: 44px; min-width: 44px; border-radius: 12px; }}
.stButton button[kind="tertiary"] {{ color: {C['blue']}; font-weight: 600; padding: 0 10px; }}
[data-testid="stExpander"] summary {{ min-height: 44px; }}
[data-testid="stExpander"] details {{ background: {C['card']}; }}
[data-testid="stCheckbox"] label {{ min-height: 44px; align-items: center; }}

[data-baseweb="tab-list"], [role="tablist"] {{ overflow-x: auto; }}
[data-baseweb="tab"], [role="tab"] {{ min-height: 44px; flex-shrink: 0; }}
[data-baseweb="tab"] p, [role="tab"] p {{ font-size: 1rem; white-space: nowrap; }}
[data-testid="stExpander"] summary p {{ font-size: 1.05rem; font-weight: 600; }}
[data-testid="stTooltipContent"], [data-testid="stTooltipContent"] p {{ font-size: .95rem !important; }}

/* Yükleme alanındaki İngilizce metinler Türkçe karşılığıyla değiştirilir */
[data-testid="stFileUploaderDropzoneInstructions"] {{ display: none !important; }}
[data-testid="stFileUploaderDropzone"] {{ flex-direction: column; align-items: stretch; gap: 4px; }}
[data-testid="stFileUploaderDropzone"] button[kind="secondary"] {{ width: 100%; }}
[data-testid="stFileUploaderDropzone"] button[kind="secondary"] * {{ display: none !important; }}
[data-testid="stFileUploaderDropzone"] button[kind="secondary"]::after {{ content: "Dosya seç (.xlsx)"; font-size: 1rem; }}

/* Yeniden hesaplama sürerken hiçbir eski sonuç gösterilmez; üst denetimler yerinde kalır */
.stApp[data-test-script-state="running"] :is([data-testid="stElementContainer"], [data-testid="stLayoutWrapper"]),
.stApp[data-test-script-state="running"] :is([data-testid="stElementContainer"], [data-testid="stLayoutWrapper"]) *,
.stApp [data-stale="true"], .stApp [data-stale="true"] * {{ visibility: hidden !important; }}
.stApp .st-key-ust.st-key-ust.st-key-ust, .stApp .st-key-ust.st-key-ust.st-key-ust *,
.stApp [data-testid="stLayoutWrapper"]:has(> .st-key-ust.st-key-ust) {{ visibility: visible !important; }}
.stApp[data-test-script-state="running"]::after, .stApp:has([data-stale="true"])::after {{
    content: "Hesaplanıyor… Yeni sonuç hazır olana kadar önceki sonuç gizlendi.";
    position: fixed; left: 50%; bottom: 20px; transform: translateX(-50%); z-index: 999999;
    background: {C['text']}; color: #fff; padding: 10px 18px; border-radius: 6px; font-size: 1rem;
    max-width: 90vw; text-align: center;
}}
</style>
"""
