"""Nakit hikayesi: sonuçlardaki dönüm noktalarını zaman içinde anlatan animasyon.

Hesap yapmaz; simülasyon sonucundan gelen serileri ve hazır metinleri tek bir HTML parçasına yerleştirir.
Dışarıdan dosya veya kütüphane yüklemez.
"""
import html
import json

MAVI, AMBER, KIRMIZI = "#0066CC", "#9A6700", "#B3261E"


def donum_noktasi(gun, renk, kisa, baslik, metin, tarih):
    """Metinler Excel'den gelen adlar içerebilir; ekrana yazılmadan önce kaçışlanır."""
    return dict(g=int(gun), r=renk, k=html.escape(kisa), h=html.escape(baslik), p=html.escape(metin),
                t=html.escape(tarih))


def hikaye_html(alt_baslik, tarihler, medyan, kotu, kaynaksiz_kotu, tampon, noktalar):
    """`kaynaksiz_kotu` yalnız kaynaklar açıkken verilir; aksi halde None."""
    veri = dict(
        medyan=[round(float(x)) for x in medyan], kotu=[round(float(x)) for x in kotu],
        ham=None if kaynaksiz_kotu is None else [round(float(x)) for x in kaynaksiz_kotu],
        tampon=float(tampon), tarih=[f"{t:%d.%m.%y}" for t in tarihler],
        noktalar=sorted(noktalar, key=lambda n: n["g"]))
    # "<" kaçışlanır: veri içindeki bir metin <script> etiketini kapatamaz
    gomulu = json.dumps(veri, ensure_ascii=False).replace("<", "\\u003c")
    return (_SAYFA.replace("__ALT__", html.escape(alt_baslik))
            .replace("__HAM__", "" if kaynaksiz_kotu is None else _HAM_LEJANT)
            .replace("__VERI__", gomulu))


_HAM_LEJANT = ("<span><i style='color:#8E8E93;border-top-style:dashed'></i>"
               "Kötü senaryo, kaynak kullanılmadan</span>")

_SAYFA = r"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{margin:0;background:#fff;color:#1D1D1F;font:16px/1.45 "Segoe UI",system-ui,sans-serif}
.alt{color:#6E6E73;margin:0 0 8px;font-size:14px}
svg{width:100%;height:auto;display:block}
#kart{min-height:104px;border-left:6px solid #0066CC;padding:4px 14px;margin:0 0 12px}
#kart .t{color:#6E6E73;font-size:14px}#kart h2{margin:2px 0 4px;font-size:19px}#kart p{margin:0}
#kart.yeni{animation:gir .5s ease-out}@keyframes gir{from{opacity:0;transform:translateY(8px)}}
ol{display:flex;gap:4px;list-style:none;padding:0;margin:10px 0 12px;overflow-x:auto}
li{flex:1;min-width:104px}
li button{width:100%;height:100%;border:0;border-top:5px solid #D2D2D7;background:none;font:inherit;font-size:13px;text-align:left;padding:6px 2px;cursor:pointer;color:#6E6E73}
li.gecti button{border-color:var(--r);color:#1D1D1F}li.simdi button{font-weight:600;background:#F5F5F7}
.dug button{font:inherit;min-height:44px;padding:0 20px;border-radius:22px;border:1px solid #0066CC;background:#fff;color:#0066CC;cursor:pointer}
.dug button:first-child{background:#0066CC;color:#fff}
.lej{display:flex;gap:16px;flex-wrap:wrap;font-size:13px}.lej i{display:inline-block;width:22px;border-top:3px solid;vertical-align:middle;margin-right:6px}
button:focus-visible{outline:3px solid #0066CC;outline-offset:2px}
@media (prefers-reduced-motion:reduce){#kart.yeni{animation:none}}
</style></head><body>
<p class="alt">__ALT__</p>
<svg id="g" viewBox="0 0 960 360" role="img" aria-label="Medyan ve kötü senaryo nakit bakiyesi"></svg>
<div class="lej"><span><i style="color:#0066CC"></i>Medyan</span><span><i style="color:#B3261E"></i>Kötü senaryo (%5)</span>__HAM__</div>
<ol id="cizgi"></ol>
<div id="kart" aria-live="polite"></div>
<div class="dug"><button id="oynat">Oynat</button> <button id="tumu">Tümünü göster</button></div>
<script>
const D=__VERI__;
const M=D.noktalar, N=D.medyan.length;
const W=960,H=360,SOL=92,SAG=12,UST=16,ALT=28;
const hepsi=D.medyan.concat(D.kotu,D.ham||[],[0,D.tampon]);
const enaz=Math.min(...hepsi), encok=Math.max(...hepsi);
const ham=(encok-enaz)/5||1, taban=10**Math.floor(Math.log10(ham)), adim=[1,2,2.5,5,10].map(k=>k*taban).find(a=>a>=ham);
const lo=Math.floor(enaz/adim)*adim, hi=Math.ceil(encok/adim)*adim||adim;
const X=i=>SOL+(W-SOL-SAG)*i/Math.max(N-1,1), Y=v=>UST+(H-UST-ALT)*(hi-v)/(hi-lo||1);
const yol=a=>a.map((v,i)=>(i?"L":"M")+X(i).toFixed(1)+" "+Y(v).toFixed(1)).join("");
const para=v=>Math.abs(v)>=1e6?(v/1e6).toLocaleString("tr-TR")+" Mn ₺":Math.abs(v)>=1e3?(v/1e3).toLocaleString("tr-TR")+" Bin ₺":v.toLocaleString("tr-TR")+" ₺";
let s="";
for(let n=0;n<=Math.round((hi-lo)/adim);n++){const v=lo+n*adim;s+=`<line x1="${SOL}" x2="${W-SAG}" y1="${Y(v)}" y2="${Y(v)}" stroke="${Math.abs(v)<adim/2?"#1D1D1F":"#EDEDF0"}"/><text x="${SOL-8}" y="${Y(v)+4}" text-anchor="end" font-size="13" fill="#6E6E73">${para(v)}</text>`}
for(let n=0;n<6;n++){const i=Math.round(n*(N-1)/5);s+=`<text x="${X(i)}" y="${H-6}" text-anchor="${n===0?"start":n===5?"end":"middle"}" font-size="13" fill="#6E6E73">${D.tarih[i]}</text>`}
if(D.tampon>0)s+=`<line x1="${SOL}" x2="${W-SAG}" y1="${Y(D.tampon)}" y2="${Y(D.tampon)}" stroke="#9A6700" stroke-dasharray="10 6"/>`;
s+=`<clipPath id="k"><rect id="per" x="0" y="0" width="${SOL}" height="${H}"/></clipPath><g clip-path="url(#k)" fill="none">`;
if(D.ham)s+=`<path d="${yol(D.ham)}" stroke="#8E8E93" stroke-width="2" stroke-dasharray="6 5"/>`;
s+=`<path d="${yol(D.kotu)}" stroke="#B3261E" stroke-width="2.5"/><path d="${yol(D.medyan)}" stroke="#0066CC" stroke-width="3.5"/></g>`;
M.forEach((m,n)=>s+=`<g data-n="${n}" opacity="0"><line x1="${X(m.g)}" x2="${X(m.g)}" y1="${UST}" y2="${H-ALT}" stroke="${m.r}" stroke-dasharray="2 4"/><circle cx="${X(m.g)}" cy="${UST}" r="10" fill="${m.r}"/><text x="${X(m.g)}" y="${UST+4}" text-anchor="middle" font-size="12" fill="#fff">${n+1}</text></g>`);
const g=document.getElementById("g");g.innerHTML=s;
const per=document.getElementById("per"),cizgi=document.getElementById("cizgi"),kart=document.getElementById("kart"),oynat=document.getElementById("oynat");
let gun=0,bekle=0,akiyor=false,son=null,acik=-1;
M.forEach((m,n)=>{const li=document.createElement("li");li.style.setProperty("--r",m.r);li.innerHTML=`<button>${n+1}. ${m.k}<br>${m.t}</button>`;li.firstChild.onclick=()=>{calis(false);gun=m.g;bekle=0;ciz(n)};cizgi.appendChild(li)});
function ciz(secilen){
 per.setAttribute("width",X(gun)+1);
 let a=0;M.forEach((m,n)=>{const v=gun>=m.g;if(v)a=n;g.querySelector(`[data-n="${n}"]`).setAttribute("opacity",v?1:0)});
 if(secilen!==undefined)a=secilen;
 [...cizgi.children].forEach((li,n)=>{li.className=(gun>=M[n].g?"gecti":"")+(n===a?" simdi":"")});
 if(a!==acik){acik=a;const m=M[a];kart.style.borderColor=m.r;kart.innerHTML=`<div class="t">${a+1} / ${M.length} · ${m.t}</div><h2>${m.h}</h2><p>${m.p}</p>`;kart.classList.remove("yeni");void kart.offsetWidth;kart.classList.add("yeni")}
}
function calis(x){akiyor=x;son=null;oynat.textContent=x?"Duraklat":"Oynat";if(x)requestAnimationFrame(kare)}
function kare(z){
 if(!akiyor)return;
 const dt=son===null?0:Math.min((z-son)/1000,.1);son=z;
 if(bekle>0)bekle-=dt;
 else{const h=M.find(m=>m.g>gun);const yeni=gun+dt*Math.max(N/9,8);
  if(h&&yeni>=h.g){gun=h.g;bekle=3.5}else gun=Math.min(yeni,N-1);
  ciz();if(gun>=N-1){calis(false);return}}
 requestAnimationFrame(kare);
}
oynat.onclick=()=>{if(akiyor){calis(false);return}if(gun>=N-1){gun=0;acik=-1;ciz()}bekle=gun===0?2:0;calis(true)};
document.getElementById("tumu").onclick=()=>{calis(false);gun=N-1;ciz()};
ciz();
</script></body></html>"""
