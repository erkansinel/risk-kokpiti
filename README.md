# Likidite Kokpiti

Monte Carlo yöntemiyle nakit akışı stres testi. Şirketin Excel'deki verisinden binlerce senaryo üretir ve şu soruları cevaplar: nakit ne zaman tükenir, ne kadar ek kaynak gerekir, mevcut limitler ve yönetim aksiyonları yeterli mi?

## Kurulum ve çalıştırma
**Windows:** `baslat.bat` dosyasına çift tıklayın. Başlatıcı paket kurmaz; `.venv` veya paket eksikse yönergeyi yazar. Sunucu yalnız `127.0.0.1` adresine bağlanır. `ornek_baslat.bat` yalnız sentetik veriyle açar, `dogrula.bat` testleri çalıştırır. Kısa rehber: `HIZLI_BASLANGIC.txt`.

**Elle:**
```bash
pip install -r requirements.txt
streamlit run app.py --server.address 127.0.0.1
```
Uygulama `C:\Programlarim\montecarlo\montecarlo_veri\Likidite_Sablonu.xlsx` dosyasını açar. Dosya yoksa, okunamıyorsa veya şeması eksikse sonuç gösterilmez; hata ve çözüm yazılır. Örnek veri yalnızca **Sentetik örneği aç** düğmesiyle, **Örnek dosya** yüklenerek ya da `ornek_baslat.bat` ile görünür ve "ÖRNEK VERİ" diye etiketlenir. Başlıktaki logo bu klasördeki `Decisora Logo2jpg.jpg` dosyasından okunur; dosya değiştirilmez, yoksa ad yazıyla gösterilir. Kaynak planındaki "Kullanıldığında" sütunları yalnız kaynağın kullanıldığı senaryoların medyanıdır.

## Ekran
- **Karar kartı:** alarm (ekranda ne yapılacağı) ile **temerrüt riski** etiketi ayrıdır (%10 ve üzeri Orta, %50 ve üzeri Yüksek). Kartta kritik tarih, gereken tutar, örnek veri ve eksik satış ayı uyarısı yer alır. Veri kaynağı, varsayımlar ve veri notları kartın hemen altındadır.
- **Sıra:** karar kartı, özet şeridi, nakit projeksiyonu grafiği, kaynak planı. Kartta tarih sırasıyla tek zaman çizgisi ve **90 / 180 / 365 gün** (ve seçili süre) temerrüt olasılığı yan yana yazar; diğer tüm rakamlar seçili süreye aittir. Kaynak planında kullanılma olasılığı en yüksek 5 kaynak açıkta, diğerleri açılır bölümdedir.
- **Özet şeridi:** dört ölçüt; dar ekranda 2×2. **Açılış nakdi** yalnız bloke tutarlar düşülmüş nakittir. Kaynaklar açıksa ve aktif limit varsa altında **koşullu ek kredi üst sınırı** ayrıca yazılır (kesilme riski %100 olan limitler hariç). Kredi nakde eklenmez ve garanti değildir; kaynaklar kapalıyken kredi limiti gösterilmez. Kesilme riski %100 olan limit kaynak planında 0 kapasiteyle "kullanılamaz" diye yazılır.
- **Grafikler:** medyan kalın mavi çizgi, senaryo aralıkları açık mavi, kaynaksız medyan kesikli, kötü senaryo noktalı; sıfır ve tampon çizgileri etiketlidir.
- Telefon genişliğinde (390 px) geniş tablolar yana kaydırılır, ilk sütun yerinde kalır. Dış font, görsel veya ek paket kullanılmaz.

## Dosyalar
| Dosya | Görev |
|---|---|
| `sema.py` | **Excel şablonunun tek tanımı.** Kolon eklemek/değiştirmek için yalnızca burası düzenlenir. |
| `sablon.py` | Boş şablonu ve örnek dosyayı üretir (`python sablon.py` → `sablonlar/`). |
| `veri.py` | Excel'i okur, temizler, satır satır kontrol eder; hataları raporlar. |
| `motor.py` | Simülasyon motoru (korelasyon, gecikme, kur, finansman sırası). |
| `app.py`, `stil.py` | Ekran ve görünüm. |
| `test_*.py` | Testler: `python -m pytest -q` |

## Excel şablonu
`0_Parametreler`, `1_Banka_ve_Kasa` ve `2_Musteri_Alacaklari` sayfaları zorunludur, diğerleri opsiyoneldir. Turuncu başlıklı kolonlar zorunlu, lacivert başlıklı kolonlar opsiyoneldir. Başlıkların üzerine gelince açıklama görünür. Ayrıntılar şablonun `Talimatlar` sayfasındadır.

## Veri kontrolleri
- **Sabit gider tarihleri:** iki tarih de girilmişse `Bitiş Tarihi`, `Başlangıç Tarihi`nden önce olamaz (**hata**, sayfa ve satır yazılır). Aynı gün ve boş bırakılan uç geçerlidir.
- **Maks. Erteleme (Gün):** 0–3650 arası tam gün (üst sınır `sema.MAKS_ERTELEME_GUN`). Kesirli sayı, tarih, `1.000` veya `%7` gibi metin ve sınır dışı değer **hata** verir; boş hücre 0 sayılır. Vade ile erteleme toplamı 31.12.9999'u aşamaz. Elle kurulan veride motor ve erteleme uyarısı geçersiz değeri kırpmaz, `ValueError` verir.
- **Olağandışı kur:** kur 1000 ve üzeri, 0,1'in altında veya USD ile EUR kuru arasında en az 10 kat fark varsa (kalemi olmayan döviz dahil) uygulama, o dosya ve kur değerleri için kutu işaretlenmeden sonuç göstermez. Dosya veya kur değişince onay sıfırlanır. Değer otomatik düzeltilmez. Motoru doğrudan çağırırken `Ayarlar(kur_onayi=v.kur_onay_anahtari)` gerekir. Eşikler `sema.py` içindedir (`KUR_UST`, `KUR_ALT`, `KUR_KAT`) ve piyasa verisine dayanmaz: 10 kattan küçük bir yazım hatası yakalanmaz. Sıfır veya boş kur, o dövizde kalem varsa sonucu durdurmayı sürdürür.
- **Sonuç üretilmez:** herhangi bir sayfada hatalı satır (zorunlu alan boş, okunamayan sayı veya tarih, negatif değer, desteklenmeyen para birimi), boş veya okunamayan analiz tarihi, negatif veya okunamayan nakit tamponu ya da kuru eksik döviz kalemi varsa. Ekran sayfayı, satırı, alanı ve düzeltmeyi gösterir. Tamamen boş satırlar ve boş bırakılan isteğe bağlı alanlar hata değildir. Uyarılar hesabı durdurmaz.
- Tarihler Excel tarih hücresi, GG.AA.YYYY veya YYYY-AA-GG olmalıdır; biçimlenmemiş sayı tarih sayılmaz.
- Negatif yüzde, sonsuz sayı, 1'den küçük ödeme günü ve -100'den küçük artış oranı da **hata** sayılır.
- Anlaşılamayan Evet/Hayır değeri "Hayır" kabul edilir ve **uyarı** verir. Tek istisna **Kritik Tedarikçi**: anlaşılamazsa "Evet" sayılır, ödeme ertelenmez.
- Listeler büyük/küçük harf, Türkçe İ/ı, aksan ve boşluk farkı gözetmeden eşleşir (`VERİLEN ÇEK` = `Verilen Çek`). Tedarikçi sayfasında içinde "çek" geçen ödeme aracı verilen çek sayılır ve ertelenmez.
- **Ödeme Günü** 1–31 arasında tam sayı olmalıdır; 31, kısa ayda son güne düşer. **Bloke Tutar** bakiyeyi aşarsa **hata** verilir.
- Metin olarak yazılmış `760,000` veya `1,250,000` gibi tutarlar belirsizdir ve **hata** verir (`760.000`, `760000`, `760,00` okunur). Kur ve yüzde alanlarında virgül ondalıktır.
- Aynı karşı taraf ve boş olmayan belge numarası alacak veya borç sayfasında tekrarlanırsa satır numaralarıyla **uyarı** verilir; satırlar silinmez.
- Satış tahmini projeksiyonun bir ayını (başta, arada veya sonda) kapsamıyorsa eksik aylar ana kararın altında yazılır; o aylarda yeni satış sıfırdır. Kontrol ay düzeyindedir, para birimi ayrımı yapmaz.
- Analiz tarihinden önceki aylara ait satış tahmini hesaba katılmaz (uyarı). Geçmiş tarihli alacak, borç ve çıkışlar ilk günlere yerleştirilir (bilgi).

Ekranda veri notları, **Kritik belirsizlikler** kutusu ve **Bir varsayım hiç tutmazsa ne olur?** tablosu görünür. Tablo uç durum testidir (`motor.sinir_testleri`), tahmin değildir.

## Projeksiyon, erteleme ve satış düşüşü
- Projeksiyon 30–365 gün arasında 5 günlük adımla seçilir; varsayılan 90 gündür.
- Tedarikçi ertelemesi açıkken, yalnız erteleme yüzünden dönem sonrasına kayan ödemeler karar bölümünde adet, analiz günü kuruyla TL karşılığı ve kaydığı tarih aralığıyla yazılır. Borç silinmez ve sonuçlardan ayrıca düşülmez; dönem sonu nakdi bu ödemeyi içermediği için daha iyi görünür.
- **Satış tahsilatı düşerse** anahtarı açılınca yeni satış tahsilatı tüm aylarda ve para birimlerinde %10, %20 ve %30 azaltılıp temel durumla aynı ayar ve senaryo setiyle karşılaştırılır. Kapalıyken hesaplanmaz; asıl veri değişmez. Dönemde sıfırdan büyük satış tahmini yoksa karşılaştırma yapılmaz.

## Alarm rengi
Kırmızı: kaynaklarla temerrüt %50 ve üzeri (kaynaksız modda medyan eksiye düşüyor). Yeşil için kaynaklarla temerrüt %10'un altında olmalı ve finansman ihtiyacı sıfır olmalı (kaynaksız modda temerrüt %5'i geçmemeli ve günlük %5 çizgisi eksiye inmemeli). Diğer durumlar sarı.

## Modelin varsayımları
- **Müşteri tahsilatı:** Her fatura kendi ihtimaliyle tahsil edilir. Gecikme süresi, girilen ortalama ve belirsizlik değerine göre senaryodan senaryoya değişir. Kötü bir piyasa senaryosunda bütün müşteriler birlikte daha az ve daha geç öder; yeni satış ve kredi yenileme azalır, limit kesilmesi artar (piyasa korelasyonu). Girilen ihtimaller senaryoların tamamındaki ortalamayı korur. Aynı segmentteki müşteriler ayrıca birlikte hareket eder. Kısmi tahsilat yoktur: fatura ya tamamen ödenir ya hiç ödenmez.
- **Yeni satış:** Aylık tahmin ayın günlerine eşit dağıtılır. Belirsizlik payı piyasa şokuyla birlikte hareket eder.
- **Tedarikçi:** Varsayılan olarak vadesinde ödenir. İyimser mod seçilirse maksimum erteleme süresinin sonunda ödenir. Kritik tedarikçi ve verilen çek hiçbir zaman ertelenmez.
- **Kredi ve leasing:** Ödeme planına göre işler. Yenilenebilir krediler belirtilen ihtimalle yenilenir; yenilenince sadece faiz ödenir. Kriz senaryolarında yenilenme ihtimali düşer.
- **Kur:** USD ve EUR, TL'deki ortak bir değer kaybı yolunu izler. Elde kalan döviz mevduatının TL karşılığı da bu yola göre değişir: döviz ödemeleri önce mevduattan yapılır, TL yetmediğinde döviz bozdurulur. Döviz tahsilatları alındığı gün TL'ye çevrilmiş sayılır.
- **Kaynak kullanımı:** Bakiye tamponun altına düşünce sırasıyla kullanılır:
  1. Kredi limitleri, en düşük faizliden başlayarak. Kriz senaryolarında limit kesilebilir.
  2. Yönetim aksiyonları, öncelik sırasına göre, gerçekleşme ihtimaliyle ve tek seferde tamamı.

  Çekilen kredinin faizi günlük işler. Nakit fazlası oluşunca en pahalı kredi önce kapatılır.
- **Temerrüt:** Projeksiyon boyunca en az bir gün bakiyenin eksiye düşmesi.
- **Henüz modellenmeyenler:** Faktoringin alacak tutarıyla sınırlanması, döviz cinsinden limitler, kur şokunun piyasa kriziyle bağlantılı olması.

## 3D nakit yüzeyi

Projeksiyon grafiğinin altındaki "3D görünüm: nakit yüzeyi" bölümü tarih, senaryo yüzdeliği ve nakit bakiyesini
birlikte gösterir. Yüzdelikler her gün için ayrı hesaplanır; yüzey tek bir senaryonun izlediği yol değildir.

## Nakit tükenme eğrisi, dip noktası ve nakit hikayesi

- Projeksiyon grafiğinde kötü senaryonun en düşük noktası tutar ve tarihle etiketlenir.
- "Nakit ne zaman tükenir?" grafiği, her tarihe kadar en az bir gün eksi bakiye görmüş senaryoların payını gösterir.
- "Nakit hikayesi (animasyon)" bölümü güncel sonuçlardaki dönüm noktalarını sırayla anlatır; "Oynat" ile başlar,
  noktalara tıklanarak da gezilir.
