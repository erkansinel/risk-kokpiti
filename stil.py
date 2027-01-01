"""Renk paleti, CSS ve ortak grafik ayarları. Uzaktan font veya varlık yüklenmez."""

C = {
    "bg": "#FBFAF8",
    "card": "#FFFFFF",
    "line": "#E4E1DB",
    "text": "#1C1F23",
    "muted": "#565C66",   # beyaz üzerinde 6:1'den yüksek kontrast
    "blue": "#1F5A96",
    "green": "#1D6B45",
    "red": "#A8322A",
    "amber": "#8A5300",
    "slate": "#7A808A",
}
FONT = "'Segoe UI Variable Text', 'Segoe UI', system-ui, -apple-system, sans-serif"

# Grafik serileri: dataviz doğrulayıcısıyla açık zeminde sıralı komşu çiftler için denetlendi.
# Kimlik yalnız renge bağlı kalmasın diye haftalık akışın tablo görünümü de vardır.
KATEGORI_RENK = {
    "Müşteri Tahsilatı": "#257de0",
    "Yeni Satış": "#f47230",
    "Tedarikçi Ödemesi": "#00b894",
    "Sabit Gider": "#f2a600",
    "Kredi / Leasing": "#ee7fac",
    "Diğer Çıkış": "#008a17",
}

CSS = f"""
<style>
html, body, .stApp, button, input, textarea, label, p, li, td, th {{ font-family: {FONT}; }}
.stApp {{ background: {C['bg']}; color: {C['text']}; }}
section[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"], [data-testid="collapsedControl"],
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
#MainMenu, footer {{ display: none !important; }}
.block-container, [data-testid="stMainBlockContainer"] {{
    max-width: 1240px !important; margin: 0 auto; padding: 1.5rem 2rem 4rem 2rem !important;
}}
*:focus-visible {{ outline: 3px solid {C['blue']} !important; outline-offset: 2px !important; }}

.ad-urun {{ font-size: 1.05rem; color: {C['muted']}; font-weight: 600; }}
.ad-sirket {{ font-size: 1.6rem; font-weight: 650; line-height: 1.25; margin-top: 2px; }}
.kapsam {{ font-size: 1rem; color: {C['muted']}; margin-top: 4px; }}

.karar {{ margin: 28px 0 8px 0; }}
.karar .seviye {{ font-size: 1rem; font-weight: 700; color: var(--tc); }}
.karar h2 {{ font-size: 1.75rem; line-height: 1.3; font-weight: 650; margin: 6px 0 8px 0; padding: 0;
             max-width: 56rem; color: {C['text']}; }}
.karar p {{ font-size: 1.05rem; line-height: 1.55; margin: 0; max-width: 56rem; }}

.olcutler {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 24px 0 8px 0;
             border-top: 1px solid {C['line']}; border-bottom: 1px solid {C['line']}; }}
.kpi {{ padding: 18px 20px 18px 0; min-width: 0; }}
.kpi + .kpi {{ border-left: 1px solid {C['line']}; padding-left: 20px; }}
.kpi-t {{ font-size: .98rem; color: {C['muted']}; font-weight: 600; min-height: 2.6em; line-height: 1.3; }}
.kpi-v {{ font-size: 2rem; font-weight: 650; line-height: 1.15; margin-top: 4px; white-space: nowrap;
          font-variant-numeric: tabular-nums; }}
.kpi-v small {{ font-size: .95rem; font-weight: 600; color: {C['muted']}; margin-left: 6px; }}
.kpi-n {{ font-size: .95rem; color: {C['muted']}; margin-top: 6px; line-height: 1.4; }}
@media (max-width: 900px) {{
    .olcutler {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .kpi:nth-child(3) {{ border-left: 0; padding-left: 0; }}
    .kpi:nth-child(n+3) {{ border-top: 1px solid {C['line']}; }}
}}

.bolum {{ font-size: 1.25rem; font-weight: 650; margin: 36px 0 4px 0; }}
.bolum-alt {{ font-size: .95rem; color: {C['muted']}; margin-bottom: 8px; line-height: 1.45; }}

.belirsizlik {{ margin: 0; }}
.belirsizlik div {{ display: grid; grid-template-columns: 15rem 1fr; gap: 16px; padding: 10px 0;
                    border-bottom: 1px solid {C['line']}; font-size: .98rem; line-height: 1.45; }}
.belirsizlik dt {{ font-weight: 650; }}
.belirsizlik dd {{ margin: 0; }}

.tablo {{ overflow-x: auto; }}
.tablo table {{ width: 100%; border-collapse: collapse; font-size: 1rem; margin: 4px 0 0 0; }}
.tablo th, .tablo td {{ border: 0 !important; border-bottom: 1px solid {C['line']} !important;
                        padding: 10px 12px 10px 0; text-align: left; vertical-align: top;
                        background: transparent !important; color: {C['text']}; }}
.tablo th {{ font-size: .95rem; font-weight: 600; color: {C['muted']}; }}
.tablo .sayi {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.tablo .alt {{ display: block; font-size: .95rem; color: {C['muted']}; }}
.tablo tr.temel td {{ font-weight: 700; }}
.tablo th.sayi {{ white-space: normal; }}
.tablo td:has(.alt) {{ min-width: 15rem; }}

.ayrinti {{ display: grid; grid-template-columns: 1fr auto; column-gap: 24px; max-width: 36rem; font-size: .98rem; }}
.ayrinti span {{ padding: 7px 0; border-bottom: 1px solid {C['line']}; }}
.ayrinti span:nth-child(even) {{ text-align: right; font-weight: 650; font-variant-numeric: tabular-nums; }}

[data-testid="stAlertContainer"] {{ border-radius: 6px; }}
[data-testid="stExpander"] details {{ border-radius: 6px; border-color: {C['line']}; }}
button[kind="secondary"], .stDownloadButton button, [data-testid="stPopover"] button {{
    min-height: 44px; border-radius: 6px;
}}

.marka {{ display: flex; align-items: center; gap: 18px; flex-wrap: wrap; }}
.logo {{ height: 96px; width: auto; max-width: 100%; object-fit: contain; mix-blend-mode: multiply; }}
.logo-yazi {{ font-size: 1.2rem; font-weight: 700; color: {C['text']}; }}
.ad-urun span {{ display: block; font-weight: 400; font-size: .95rem; }}
.damga {{ font-size: .95rem; color: {C['muted']}; margin-top: 8px; line-height: 1.5;
          border-left: 3px solid {C['blue']}; padding-left: 10px; overflow-wrap: anywhere; }}

[data-baseweb="tab"] p {{ font-size: 1.05rem; }}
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
