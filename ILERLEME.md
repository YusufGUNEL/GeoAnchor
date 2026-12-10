# GeoAnchor — İlerleme Günlüğü

Her yapılan iş buraya kısa ve net yazılır. Tarih, ne yapıldı, sonuç ne çıktı.

## 2026-08-21

**Seçim yapıldı.** 13 alan araştırıldı, puanlandı (`C:\Dark\ProjeSecimi\`).
GPS'siz İHA mutlak konumlandırma 890/1000 ile kazandı. İkinci sıradaki
atmosferik türbülans giderme fikri yedek dosyaya kaydedildi.

**Ortam:** Python 3.12.10, PyTorch 2.9.1+cu126 (CUDA çalışıyor),
OpenCV 4.13.0, RTX 3050 Ti 4 GB. gdown/rasterio/kornia kuruldu.

### Faz 0 — Temel ve veri ✅ BİTTİ

**Veri.** UAV-VisLoc örnek kümesi indirildi (2,19 GB), açıldı → `D:\GeoAnchorData\raw`.
İçinde tek uçuş var ama tam istediğim şey: **gerçek bir dizi**.

| Ne | Değer |
|---|---|
| Kare sayısı | 768 |
| Süre / mesafe | 77 dakika / 73,9 km |
| İrtifa | 466 m (±1,3 m, çok kararlı) |
| Kare aralığı | ortalama 96,3 m |
| Bakış | neredeyse dik (eğim ve yalpa ±5° içinde) |
| Uydu haritası | 35092 x 24308 px, 0,275 m/px, 8,8 x 7,3 km |
| Gerçek konum | her karede enlem, boylam, irtifa, yönelim |

**Yazılanlar.** `src/geo.py` (piksel↔coğrafi dönüşüm, haversine, yerel düzlem,
2,6 GB GeoTIFF'ten pencere okuma — dosya asla belleğe alınmıyor),
`src/flight.py` (uçuş yükleme + türetilmiş sütunlar),
`scripts/00_inspect.py` (doğrulama).

**Ölçülenler.**
- Coğrafi dönüşüm gidiş-dönüş hatası: **0,0000 m** — dönüşüm doğru.
- 768/768 kare haritanın içinde.
- İHA görüntü ölçeği ardışık kare eşlemesinden kestirildi: **0,1142 m/piksel**
  (veri kümesinin belirttiği 0,1–0,2 m aralığında, bağımsız doğrulama).
- Kare ayak izi **454 x 303 m**, ardışık örtüşme **%78,8**, medyan iç nokta **254**
  → Faz 2'deki görsel odometri için fazlasıyla sağlam zemin.
- Uydu/İHA ölçek oranı 2,41x.

**Görsel doğrulama yapıldı** (`figures/00_hizalama.png`): İHA karesi ile aynı
koordinattaki uydu kırpması aynı yeri gösteriyor — mavi çatılı depolar, kanal
boyu köy dizisi, tekneli nehir kıvrımı hepsi örtüşüyor.

**Ve asıl zorluk görüldü:** uydu görüntüsü farklı mevsimden (koyu yeşil tarlalar),
İHA kaydı sonbahardan (altın sarısı tarlalar). Üstelik İHA kareleri kuzeye göre
döndürülmüş. Yani bu "aynı görüntüyü bul" değil, **mevsim ve bakış açısı
değişimine rağmen aynı yeri bul** problemi. Projenin zorluğu tam da burada.

`figures/00_yorunge.png`: uçuş klasik tarama deseni; nehir, tarla, yoğun kent ve
sanayi bölgesinden geçiyor — bazı bölgelerde eşleme tutmayacak (su, tekdüze
tarla), bazılarında tutacak. Faz 3'ün gerekçesi bu.

### Geometri kalibrasyonu ✅ (Faz 1 öncesi zorunlu adım)

Üstveride hangi açının kamera yönelimi olduğu ve hangi işaretle
kullanılacağı yazmıyor. Tahmin etmek yerine ölçtüm.

**1. adım — bedava kontrol (uçuş yönü).** Ardışık gerçek konumlardan uçuş
yönünü hesaplayıp açılarla karşılaştırdım (767 kare):

| Bağıntı | Ortalama | Std |
|---|---|---|
| yön − Phi1 | −3,17° | 13,89° |
| **yön − Phi2** | **0,12°** | **9,39°** |

Phi2 uçuş yönüyle birebir örtüşüyor. Ama bu tek başına yeterli değil: uçağın
burnunun baktığı yön ile yer üstünde ilerlediği yön rüzgâr yüzünden farklı olur.

**2. adım — LoFTR ile kesin karar.** İHA karesini dört farklı şekilde döndürüp
(Phi1/Phi2 × işaret ±1) gerçek konumdaki uydu kırpmasıyla eşledim:

| Kaynak | İşaret | Toplam iç nokta | Kalan artık açı |
|---|---|---|---|
| **Phi1** | **−1** | **545** | −0,9° / −2,0° / −2,1° / +1,4° → ≈ 0 |
| Phi2 | −1 | 459 | +10,2° / +10,7° / +11,6° / +14,1° |
| Phi2 | +1 | 8 | — |
| Phi1 | +1 | 6 | — |

**Sonuç:** İHA karesi **−Phi1** ile döndürülür. Phi1 kameranın gerçek yönelimi,
Phi2 ise yer üstündeki ilerleme yönü — aradaki sabit ~12° fark rüzgâr kaynaklı
yengeç açısı. Phi1 ile döndürünce artık açı sıfıra iniyor, Phi2 ile 12° kalıyor.
Veri kümesinin "Phi1 daha güvenilir" notu doğrulandı.

### Eşleyici kararı: SIFT elendi, LoFTR seçildi

Aynı kareler, aynı kırpmalar, iki eşleyici:

| Eşleyici | İç nokta (4 kare) |
|---|---|
| SIFT + oran testi | 12, 4, 24, 7 |
| **LoFTR (outdoor)** | **104, 21, 280, 140** |

SIFT mevsim ve güneş açısı farkını aşamıyor. LoFTR dedektörsüz çalıştığı için
görünüm değişimine dayanıklı. Maliyet: 640×640'ta 0,52 sn ve **1,4 GB VRAM** —
4 GB'lık kartta rahat çalışıyor.

Yan ürün: kestirilen ölçek 0,925–1,091 arasında değişiyor. Yani sabit
0,1142 m/piksel varsayımı arazi yüksekliği değiştikçe ±%8 şaşıyor. Faz 3'te
ölçeğin de durum vektörüne girmesinin gerekçesi bu.

### Faz 1a — Getirme katmanı ✅

Uydu haritası 300 m'lik, %50 örtüşen **2709 karoya** bölündü; her karo için
DINOv2 (ViT-S/14, dondurulmuş) tanımlayıcısı çıkarıldı. Süre 1,1 dk, 7,5 MB.

**Kendi hatamı buldum ve düzelttim.** İlk ölçümde getirme berbattı (R@1 %7,3).
Sebep problemin zorluğu değil, benim boru hattımdı: İHA karesini gri tonlamaya
çevirip uydunun **renkli** karolarıyla kıyaslıyordum. Renk korunduğunda:

| Ayar | R@1 (150 m) | R@5 | R@20 |
|---|---|---|---|
| gri (hatalı) | %7,3 | %16,5 | %32,6 |
| renkli, 224 girdi | %33,1 | %54,7 | %71,6 |
| renkli, 336 girdi | %48,0 | %67,2 | %78,3 |
| **renkli, 448 girdi, cls+GeM** | **%52,7** | **%70,4** | **%79,9** |

Ders: bir sonucu "problem zor" diye kabul etmeden önce boru hattını denetle.

### Faz 1b — Tavan doğruluğu ve dört hipotezli teşhis ✅

Gerçek konum BİLİNİYORKEN eşleme ne kadar hassas? İlk ölçüm **medyan 17,75 m**.
Bu çok yüksekti; sırayla eledim:

| Hipotez | Test | Sonuç |
|---|---|---|
| Gerçek konum gürültülü | Düz uçuş hatlarına doğru uydur | **Hayır** — çapraz sapma sadece 1,50 m, adım std 0,60 m. Gerçek konum temiz |
| Sabit harita kayması | Hata vektörünün ortalaması | **Hayır** — kuzey −0,26 m, doğu +1,56 m. Kayma yok |
| Dönüşüm modeli yetersiz | benzerlik / afin / homografi | **Hayır** — üçü de 17,0–17,4 m |
| Harita en-boy oranı | EPSG:4326 pikselleri metrede kare değil (0,2526 vs 0,2974 m/px, **%17,8 fark**) | **Kısmen** — metrik kare kırpma eklendi, iç nokta 159 → 496 ama hata 17,6 m'de kaldı |

Sonra hatayı **gövde çerçevesine** ayrıştırdım (ileri / sağ) — dünya çerçevesinde
bakmak yön bilgisini yok ediyormuş:

- iz-boyu hata: **+13,81 m** (sabit, her iki uçuş kolunda da aynı)
- iz-dışı hata: −1,82 m (≈ 0)

Sabit bir **ileri** kayma. Sonra duruş açılarına regresyon:

| Bağıntı | R² |
|---|---|
| iz-boyu ~ Omega | 0,002 |
| iz-dışı ~ Kappa | 0,000 |
| **iz-boyu ~ Kappa** | **0,677** (katsayı +0,981) |
| **iz-dışı ~ Omega** | **0,765** (katsayı −0,972) |

**Açı kanalları yer değişmiş.** Veri kümesi belgesi "Omega eğim, Kappa yalpa"
diyor; gerçekte tersi. Katsayıların ±1'e oturması fiziğin (yerdeki kayma =
irtifa × tan(açı)) birebir doğru olduğunu, sadece etiketlerin ters olduğunu
gösteriyor. Phi1/Phi2'de de aynı durum vardı — bu veri kümesinin üstverisi
belgelendiği gibi değil, deneyle doğrulanması şart.

**Fiziksel düzeltme.** Eşleme bize görüntü MERKEZİNİN yere düştüğü noktayı
verir; aradığımız İHA'nın kendi konumu. Kamera dik bakmıyorsa aradaki fark
irtifa × tan(eğim). 466 m'de 2° eğim = 16 m.

Montaj sapması uçuşun **ilk %20'sinde** kalibre edildi, kalan %80'de ölçüldü:

| | Önce | Sonra |
|---|---|---|
| Medyan hata | 16,82 m | **6,12 m** |
| Ortalama | 18,66 m | 6,57 m |
| %90 dilim | 30,95 m | 11,15 m |
| 5 m içinde | %2,6 | **%40,0** |
| 10 m içinde | %17,4 | **%80,9** |
| 20 m içinde | %59,1 | **%99,1** |

Bulunan montaj sapması: **eğim +2,006°**, yalpa −0,137°. Yani kamera 2 derece
öne bakacak şekilde monte edilmiş. Bu fotogrametride "boresight kalibrasyonu"
denen standart iştir ve gerçek sistemlerde bir kez yapılır.

**Not:** duruş ve irtifa bilgisi kullanılıyor. Bu GPS'siz senaryoyu bozmaz —
eğim/yalpa/yönelim ataletsel ölçüm biriminden, irtifa barometre/altimetreden
gelir; hiçbiri uyduya bağlı değildir. (AnyVisLoc kıyas kümesinin "yp"
protokolü de aynı varsayımı kullanıyor.) README'de açıkça yazılacak.

### Faz 2 ve 3 — mimari kararlar (kod yazıldı, ölçüm sürüyor)

**Görsel odometri (`src/odometry.py`).** Ardışık kareler arasında alan farkı
yok (aynı kamera, 7 sn ara, %79 örtüşme), o yüzden burada LoFTR'a gerek yok —
klasik SIFT yetiyor ve CPU'da çalışıyor, GPU'yu uydu eşlemesine bırakıyor.
Kareler zaten kuzey-yukarı ve metrik ölçekte olduğu için iki kare arasındaki
dönüşüm neredeyse saf öteleme: sonuç doğrudan metre cinsinden okunuyor.

**Parçacık süzgeci (`src/particle_filter.py`).** Kalman yerine parçacık
süzgeci seçildi, sebebi şu: uydu eşlemesinin hata dağılımı Gauss değil. Çoğu
zaman doğru yeri birkaç metreyle bulur, ama arada bir bambaşka bir yeri
gösterir (benzer tarla, aynı desende ikinci mahalle). Bu **çok tepeli ve ağır
kuyruklu** bir dağılım. Kalman tek tepeli Gauss varsayar ve tek bir saçma
ölçüm onu kalıcı olarak yanlış yere çeker. Parçacık süzgeci birden çok adayı
canlı tutup zamanla hangisinin uçuşla tutarlı olduğuna karar verir; ayrıca
olabilirliğe düz bir "aykırı değer tabanı" eklendi ki yanlış bir ölçüm tüm
ağırlığı silip süpüremesin.

**Sıralı sistem (`src/sequential.py`) — asıl fikir.** Nerede olduğumuzu kabaca
biliyorsak haritanın tamamında 8 aday denemenin anlamı yok; tahmin edilen tek
noktaya bakmak yeter. Yani sıralı sistem sadece daha doğru değil, **daha az
eşleme çağrısı** yapıyor. Tutmazsa yakın karolara bakılıyor, tamamen kaybolursa
(parçacıklar dağılırsa veya arka arkaya ölçüm gelmezse) haritanın tamamında
yeniden konumlanma devreye giriyor — robotikteki "kaçırılmış robot" kurtarması.

**Bozulma modülü (`src/degrade.py`).** Altı gerçekçi bozulma: hareket
bulanıklığı, sis, düşük ışık, JPEG sıkıştırma, kapanma, çözünürlük kaybı.
Her biri tek bir şiddet parametresiyle ölçekleniyor ki dayanıklılık eğrisi
çizilebilsin. Bir seyrüsefer sisteminin değeri temiz karede değil, bunların
altında ayakta kalmasında.

### Faz 1 — Tek kare, tam uçuş ✅ BİTTİ

768 karenin her biri **haritanın tamamında** arandı (geçmiş bilgisi yok).

| Ölçü | Değer |
|---|---|
| Çözülen kare | **588/768 (%76,6)** |
| Medyan hata (çözülenlerde) | **5,46 m** |
| Ortalama | 6,04 m |
| %90 dilim | 10,71 m |
| 100 m'den büyük ıska | **0 kare** |
| Kare başına süre | 2630 ms (ortalama 3,8 aday denendi) |
| Toplam | 33,7 dk |

Tüm kareler üzerinden başarı: 5 m içinde %34,1 · 10 m içinde %66,1 ·
20 m içinde %76,4. Yani **doğru olduğunda çok iyi, ama karelerin dörtte biri
hiç çözülemiyor** — su üstü, tekdüze tarla, tekrar eden yapı deseni.

Kaba ıskanın sıfır olması önemli: getirme yanlış bölge önerdiğinde LoFTR
doğrulaması onu eliyor, sistem "bilmiyorum" diyor. Sessizce yanlış konum
üretmiyor. Seyrüsefer için doğru davranış budur.

### Faz 2 — Görsel odometri ✅ BİTTİ

| Ölçü | Değer |
|---|---|
| Tutan adım | 724/767 (%94,4) |
| Medyan iç nokta | 154 |
| Artık dönme | +0,046° ± 0,478° → kuzey-yukarı dönüşü doğru |
| Artık ölçek | 1,0057 ± 0,0379 → metrik ölçek doğru |
| **74 km sonra son hata** | **2802,7 m (%3,795 sürüklenme)** |

**Sonra bir sapma yakalandı.** Adım hatası uçuş koluna göre çok farklıydı:
kuzeybatı kolunda 4,90 m, güneydoğu kolunda 12,66 m. Sebep: odometrinin
ölçtüğü hareket yönü ile gerçek yön arasındaki açı farkı kola göre değişiyor
(+1,65° ve +7,22°). Bu manyetometrenin sert-demir hatasının klasik imzası —
yönelim hatası, yönün fonksiyonu. Havacılıkta "pusula sapma eğrisi" denir.

Uçuşun ilk %20'sinde kalibre edilip kalan %80'de ölçüldü:

| | Düzeltmesiz | Kalibrasyonlu |
|---|---|---|
| Adım hatası medyan | 8,671 m | **4,460 m** |
| 74 km sonra son hata | 2802,7 m | **638,6 m** |
| Sürüklenme oranı | %3,795 | **%0,865** |

### Ve asıl bulgu: bu kalibrasyon GPS'siz yapılabiliyor ✅

Yukarıdaki kalibrasyon gerçek konumu kullanıyor — gerçek bir GPS'siz sistemde
elimizde olmayan şey. Ama aynı bilgi **haritadan** okunabilir mi?

Homografinin dönme bileşeni, kuzey-yukarı yapılmış İHA karesi ile kuzey-yukarı
uydu karosu arasındaki artık açıyı verir. Bu açı sıfır değilse yönelim açısının
kendisi o kadar sapmış demektir. Ölçüldü:

| | Haritadan okunan artık dönme | Gerçek konumdan hesaplanan sapma |
|---|---|---|
| Kuzeybatı kolu | **−1,93°** (std 0,86) | +1,65° |
| Güneydoğu kolu | **−7,08°** (std 1,73) | +7,22° |

Aynı büyüklük, beklenen ters işaret. Yani sistem pusula hatasını kendi
kendine, hiçbir konum bilgisi olmadan ölçebiliyor. Bu çevrimiçi kalibrasyon
sıralı sisteme gömüldü (`SequentialLocalizer._note_angle`). Aynı mantıkla
ölçek de haritadan öğreniliyor (`_note_scale`) — arazi yüksekliği değiştikçe
İHA yer örnekleme aralığı kayıyor, homografinin ölçek bileşeni bunu ele veriyor.

### Faz 3 — Sıralı füzyon: iki gerçek hata bulundu ve düzeltildi

İlk çalıştırmada süzgeç tek kareden **daha kötüydü** (medyan 14,5 m, ATE 47 m).
Teşhis için ham ölçümü, tahmini ve süzgeç çıktısını ayrı ayrı kaydettim:

```
kare  ham olcum   tahmin   suzgec   ic nokta
   4        6.6     100.4    100.4        136
   8        4.1     107.0    106.9        424
  16        9.6     105.8    105.8        710
```

**Ölçüm mükemmeldi (4-10 m) ama süzgeç onu tamamen görmezden geliyordu.**

**Hata 1 — parçacık tükenmesi.** Bulut birkaç metreye toplandığında 100 m
uzaktaki ölçüme hiçbir parçacık yakın olmuyor; olabilirlik her yerde sıfıra
iniyor, ağırlıklar hiç değişmiyor. Süzgeç doğru ölçümü görse bile kıpırdamıyor.
Erken bir yanlış eşleşmeye kilitlenince orada kalıyor.

*Çözüm:* küresel konumlandırmada standart olan **karma öneri dağılımı** —
her adımda parçacıkların bir kısmı hareket modeli yerine ölçüm dağılımından
çekiliyor. Ölçüm doğruysa bu parçacıklar yüksek ağırlık alıp bulutu kendine
çekiyor; yanlışsa eleniyor. Yanına bir de "uyuşmazlık sayacı" güvenlik ağı
kondu: ölçüm arka arkaya 5 kare inanıştan 40 m'den uzak düşerse inanış
terk ediliyor.

**Hata 2 — kör gürültü.** Odometri adımı kaçtığında (%5,6 karede) 96 m'lik
izotropik gürültü basıyordum, yani bir karede alınan yol kadar. Tek bir kaçan
adım bulutu 130 m'ye yayıp süzgeci düşürüyordu. Oysa yönelim ataletsel
birimden biliniyor ve hız neredeyse sabit — **son adımı sürdürmek (ölü hesap)**
çok daha iyi bir tahmin. Gürültü 96 m'den 15 m'ye indi.

Ayrıca hareket modeli gürültüsü ölçülen odometri doğruluğuna oturtuldu
(3,1 m varsayımı yerine gerçek 8,7 m) ve ölçüm kapısı belirsizliğe göre
uyarlanır hale getirildi.

**120 karelik denemede etkisi:**

| | Düzeltmeden önce | Sonra |
|---|---|---|
| Medyan hata | 14,45 m | **8,22 m** |
| Ortalama | 30,41 m | **8,60 m** |
| %90 dilim | 102,88 m | **13,53 m** |
| En büyük hata | 111,13 m | **33,86 m** |
| ATE | 47,11 m | **9,94 m** |
| 20 m içinde | %66,7 | **%99,2** |

### Faz 3 — üçüncü hata ve nihai sonuç ✅ BİTTİ

120 karelik denemeler iyiydi ama tam uçuşta en büyük hata 631 m'ye çıkıyordu.
Kopmaları tek tek inceledim: dört blok (kare 192-200, 288-308, 517-522,
576-583), hepsinde iç nokta **sıfır**, hepsi eşlemenin hiç tutmadığı arazi.

İlk teşhisim yanlıştı: "dönüşlerde oluyor, ölü hesap eski yönü sürdürüyor"
dedim, ölü hesabı yönelim tabanlı yaptım — pek bir şey değişmedi. Sonra
odometrinin o bloklarda ne yaptığına baktım:

| | Kopma bloklarında | Diğer yerlerde |
|---|---|---|
| Odometri adım hatası | 8,6 m | 8,2 m |

**Odometri sapasağlamdı.** Sorun girdide değil, benim `step()` akışımdaydı:
süzgeç "kayıp" durumuna girince ayrı bir dala sapıyor ve eldeki geçerli
odometriyi tamamen atıyordu. Yeniden konumlanma, hareket modelinin yerine
geçen bir şey değil, **ek bir ölçüm denemesi** olmalı. Akış düzeltildi
(tahmin her zaman yapılır) + eşlemenin çalışmadığı arazide her karede 8 aday
denemeyi engelleyen soğuma süresi kondu.

En büyük hata **631 m → 338 m**, ATE 83 → 63,8 m.

**NİHAİ SONUÇ (768 kare, 74 km):**

| | Kapsama | Medyan | %90 | 10 m içinde | Eşleme/kare | ms/kare |
|---|---|---|---|---|---|---|
| Sadece odometri | %100 | 2803 m sürükleniyor | — | %0 | 0 | — |
| Tek kare | %76,6 | 5,46 m | 10,71 m | %66,1 | 3,80 | 2630 |
| **Sıralı füzyon** | **%100** | **6,20 m** | 14,76 m | **%76,8** | **1,52** | **866** |

Kopma blokları hariç (%94,3 kare): **medyan 5,97 m, %90 dilim 11,97 m,
20 m içinde %99,9, ATE 7,78 m**.

Füzyon iki girdisinden de iyi ve her karede haritanın tamamını aramaktan
**2,5 kat ucuz** — kabaca nerede olduğunu bilmek küresel aramayı tek yerel
kontrole indiriyor.

### Faz 5/6 — çıktılar ✅

Şekiller (`figures/`): `10_karsilastirma.png` (iki panel: odometrinin
haritadan çıkışı vs harita çapalı sistem), `13_dagilim.png` (birikimli hata
dağılımı — üç yöntem tek grafikte), `11_hata_egrisi.png`, `12_kapsama.png`.

Belgeler: `README.md` (İngilizce, GitHub yüzü), `README.tr.md` (Türkçe),
`LICENSE` (MIT), `requirements.txt`, `.gitignore`.

**README'de dürüst sınırlar bölümü var ve önce o yazıldı:** eşlemenin çöktüğü
%5,7'lik kesim, çevrimdışı işleme, duruş/irtifa varsayımı, tek uçuş-tek
mevsim, iki yönelimle uydurulmuş pusula eğrisi, düzlemsel homografi sınırı.
Hiçbiri gizlenmedi.

### Faz 5 — Ablasyon ✅ BİTTİ

Her satır tam sistemden tek bir bileşen çıkarıyor (aynı 300 kare, aynı tohum):

| Çıkarılan | Medyan | %90 | 20 m içinde |
|---|---|---|---|
| *hiçbiri (tam sistem)* | **6,62 m** | 16,17 m | **%92,7** |
| Çevrimiçi ölçek kalibrasyonu | 7,03 m | 17,18 m | %91,7 |
| Parçacık enjeksiyonu | 7,62 m | 19,50 m | %90,7 |
| Çevrimiçi pusula kalibrasyonu | 7,85 m | 18,53 m | %90,7 |
| Görsel odometri | 9,98 m | **367,66 m** | %77,7 |
| **Duruş/boresight düzeltmesi** | **17,13 m** | 29,93 m | **%67,3** |

**İki bileşen yerini hak etmedi** — bunu gizlemek yerine yazdım:

| Varyant | Medyan | 20 m içinde |
|---|---|---|
| 100 parçacık (600 yerine) | 7,08 m | %92,7 |
| 2000 parçacık | 6,80 m | %92,7 |
| Aykırı değer tabanı YOK | **6,76 m** | **%93,3** |

Parçacık sayısı neredeyse etkisiz → süzgeç parçacık kıtlığı çekmiyor, durum
uzayı küçük. Aykırı değer tabanı da ölçülebilir hiçbir şey değiştirmiyor;
ölçüm kapısı ve enjeksiyon kötü eşleşmeleri zaten daha önce eliyor. Kodda
ucuz bir güvenlik ağı olarak kalıyor ama bu veride ölü ağırlık.

En anlamlı iki satır: **boresight düzeltmesi tek başına en büyük katkı**
(17,13 → 6,62 m) ve **odometriyi çıkarmak medyanı değil KUYRUĞU bozuyor**
(%90 dilim 16 → 368 m) — hareket modelinin varlık sebebi tam olarak bu.

---

## Faz 7 — Çok uçuşlu genişletme (2026-08-22)

Projenin en büyük zayıflığı "tek uçuş"tu. Tam veri kümesi indirilip aynı kod
9 uçuşta çalıştırıldı.

**Veriyi bulmak ayrı bir işti.** Google Drive günlük indirme kotasını
doldurmuştu. Hugging Face'te aynalar arandı; `mvidem/UAV-VisLoc` 11 uçuşun
hepsini klasör klasör tutuyordu. Hugging Face de IP'yi hız sınırına takınca
bekleyip devam eden bir indirici yazıldı. **Bir tuzak:** `snapshot_download`
bağlantı hatasında mevcut klasörü döndürüp "bitti" gibi görünüyor. İlk
indirici buna kandı; tamamlanma artık kütüphanenin dönüşüne değil DOSYALARA
bakılarak doğrulanıyor.

### Uçuş başına sonuçlar (tam otomatik, her uçuş kendi ilk %20'sinde kalibre)

| Uçuş | Kare | İrtifa | Yol | Eşleşme oranı | Kapsama | Medyan | %90 |
|---|---|---|---|---|---|---|---|
| 03 | 768 | 466 m | 74 km | %93 | %100,0 | **8,35 m** | 20,03 m |
| 04 | 738 | 544 m | 83 km | %90 | %100,0 | **15,44 m** | 54,64 m |
| 06 | 344 | 834 m | 24 km | %76 | %99,7 | **15,06 m** | 365,32 m |
| 05 | 473 | 2313 m | 30 km | %50 | %99,8 | **16,69 m** | 182,51 m |
| 01 | 817 | 406 m | 66 km | %77 | %100,0 | **22,51 m** | 114,60 m |
| 11 | 590 | 2572 m | 84 km | %90 | %99,8 | **24,79 m** | 424,41 m |
| 02 | 1071 | 406 m | 86 km | %37 | %99,7 | 53,45 m | 343,39 m |
| 10 | 144 | 773 m | 9 km | %13 | %84,7 | 126,88 m | 324,98 m |
| 08 | 1033 | 551 m | 103 km | %33 | %79,7 | 648,49 m | 3785,02 m |

### Asıl bulgu: başarımı algoritma değil veri belirliyor

Sonuçlar 8 m ile 648 m arasında dağıldı. Soru şuydu: sistem bazı uçuşlarda mı
kötü çalışıyor, yoksa bazı uçuşların verisi mi eşlemeye elverişsiz?

Ölçüt olarak **gerçek konum biliniyorken** elde edilen eşleşme oranı alındı —
konum araması devrede değil, doğru yere bakılıyor; tutmuyorsa sebep veridir.

| | Uçuş | Medyan hata | Kapsama |
|---|---|---|---|
| Eşleşme oranı ≥ %50 | 6 | **8,35 – 24,79 m** (medyan 16,07 m) | ≥ %99,7 |
| Eşleşme oranı < %50 | 3 | 53 – 648 m | %80 – 85 |

Korelasyon (eşleşme oranı ~ log hata): **−0,765**.

**İrtifa ayırt edici değil** — 2572 m'deki uçuş 11 çalışıyor (24,79 m),
551 m'deki uçuş 08 çöküyor. Belirleyici olan İHA görüntüsü ile uydu
haritasının tanınabilir ölçüde aynı dünyayı gösterip göstermediği.

Bunun kullanışlı bir sonucu var: eşleşme oranı **uçmadan önce** planlanan rota
üzerinde ölçülebilir. Yani sistemin o görevde işe yarayıp yaramayacağı önceden
bilinebilir. `figures/15_ucus_zorlugu.png`

### Yol boyunca bulunan iki hata

**1. Duruş düzeltmesi yüksek irtifada ters tepiyordu.** Model "yerdeki kayma =
irtifa × tan(açı)" diyor ve kayıtlı yüksekliğe güveniyor. Uçuş 05'te (kayıtlı
2313 m) düzeltme hatayı **27,8 m'den 131,2 m'ye çıkardı** — o yükseklik
muhtemelen gerçek yerden yükseklik değil. Etkin irtifa artık veriden
kestiriliyor; aynı uçuşta kalibrasyon şimdi 21,4 → 5,5 m.

**2. Zarar verme kuralı eklendi.** Kalibrasyon kareleri ikiye bölünüyor:
yarısında uyduruluyor, diğerinde sınanıyor. Düzeltme sınama yarısında hatayı
azaltmıyorsa **hiç uygulanmıyor**. İki uçuşta gerçekten devreye girdi.

**Uçuş 07 dışlandı:** üstverisinde duruş/yönelim sütunları yok. Yükleyici artık
sessizce yanlış sonuç üretmek yerine açık hatayla reddediyor.

---

## Faz 8 — Daha güçlü eşleyici denemesi: RoMa (2026-08-22)

Dokuz uçuşluk çözümleme darboğazın eşleme kalitesi olduğunu göstermişti.
Mantıklı sonraki adım: LoFTR yerine RoMa (yoğun eşlemede bugünün en iyisi).

**İlk ölçüm heyecan vericiydi.** Gerçek konumda, aynı karelerde:
uçuş 08'de eşleşme oranı %29 → %100, uçuş 10'da %12 → %96. Üç çöken uçuş da
eşiğin üstüne çıkmıştı. 2,7 GB VRAM'e sığıyordu. Kullanıcıya "çözüm bulundu"
diye yazdım.

**Sonra uçtan uca çalıştırdım: uçuş 01'de 1669 m** (LoFTR 22 m veriyordu).

**Hatam neydi:** Kıyaslamada her iki eşleyiciye de sadece DOĞRU uydu karosunu
gösteriyordum. Oysa konumlandırma sistemi asıl mesaisini tersi soruya harcar —
"burası doğru yer mi?". Onu ölçmemiştim.

Ölçtüm — her kareyi haritanın rastgele bir köşesiyle eşledim:

| | Doğru yerde | **Yanlış yerde** | Oran |
|---|---|---|---|
| LoFTR | 709 | **0** | 709 kat |
| RoMa | 4598 | **341** | 13,5 kat |

**RoMa her şeye eşleşiyor.** "%100 eşleşme oranı" bir yetenek değil, sadece
kolay yönü ölçen bir ölçütün yan ürünüymüş.

Eşik ayarı da kurtarmıyor. Doğru/yanlış ayrımı:

| Ölçüt | LoFTR | RoMa |
|---|---|---|
| Ham iç nokta | **%100 temiz** | %98,1, örtüşme var |
| İç nokta oranı | **%100 temiz** | %98,1, örtüşme var |
| Eşleyici güveni | %96,2 | %96,2 |

LoFTR için sıfır hatalı bir eşik VAR. RoMa için yok.

**Uçtan uca, eşikler RoMa lehine ayarlıyken:**

| Uçuş | Yapılandırma | Kapsama | Medyan |
|---|---|---|---|
| 01 | LoFTR | %100 | **21,82 m** |
| 01 | RoMa (ham 3050) | %99,5 | 39,71 m |
| 01 | RoMa (oran 0,61) | %100 | 40,53 m |
| 08 | LoFTR | **%4,5** | 582 m |
| 08 | RoMa (ham 3050) | %95,5 | **6250 m** |
| 08 | RoMa (oran 0,61) | %95,5 | 3689 m |

Uçuş 08 satırı her şeyi anlatıyor: LoFTR %4,5 karede konum üretiyor, yani
**bilmediğini söylüyor**. RoMa %95,5'inde üretiyor ve 6 km yanılıyor.

**Sonuç: RoMa elendi.** Daha zayıf olduğu için değil — daha güçlü. Bu görev
o ölçütlerin ölçmediği bir şey istiyor:

> Bir eşleyicinin buradaki değeri ne kadar eşleştirdiğiyle değil, hiç
> eşleşmemesi gereken yerde susabilmesiyle ölçülür.

Kod `RomaMatcher` ve `--matcher roma` anahtarını koruyor (sonuç yeniden
üretilebilsin diye), `accept_ratio` ölçütü de bu sırada eklendi.

**Ders:** Bir iyileştirmeyi duyurmadan önce uçtan uca ölç. Ara ölçüt (eşleşme
oranı) yanlış yönü ölçüyordu ve neredeyse yanlış bir sonucu rapor ediyordum.

---

## Faz 9 — Onuncu uçuş ve makale taslağı (2026-08-22)

**Uçuş 09 aslında inmişti.** İndirici "eksik" diyordu çünkü `satellite09.tif`
arıyordu; oysa o uçuşun haritası **2×2 dört parçaya** bölünmüş (toplam 4,5 GB).

Parçaları birleştirip diske yazmak 4,5 GB'lik kopya demekti. Bunun yerine
`src/mosaic.py` yazıldı: GDAL sanal raster (VRT) — kaynaklara işaret eden
küçük bir XML. rasterio tek raster gibi açıyor, hiçbir şey kopyalanmıyor.
Sonuç: 44800×33280 px tek harita, 11,5 × 9,9 km, 766 karenin hepsi içinde.

Gerçek konuşlandırmalarda haritalar zaten karolu gelir, yani bu bir yama değil
eksik bir yetenekti.

**Uçuş 09 sonucu:** %100 kapsama, medyan **14,94 m**, %90 dilim 59,33 m.
Kalibrasyon hatası 15,1 → 6,2 m. Eşleşme oranı %70 — eşiğin üstünde, ve
sonuç tam beklenen bantta çıktı. Yasa doğrulandı.

**10 uçuşla güncel tablo:**

| | Uçuş | Medyan hata | Kapsama |
|---|---|---|---|
| Eşleşme oranı ≥ %50 | **7** | 8,35 – 24,79 m (medyan 15,44 m) | ≥ %99,7 |
| Eşleşme oranı < %50 | 3 | 53 – 648 m | %80 – 85 |

Korelasyon −0,764.

### Makale taslağı

`paper/geoanchor.tex` — IEEE konferans biçimi, 6 sayfa.

**Başlık:** *Knowing When You Do Not Know: Sequential Map-Anchored Visual
Localization for GNSS-Denied UAV Flight*

**Literatür taraması (arXiv API):** 2024-2026 arası 20 çapraz görüş
makalesinin **hiçbiri** kare sonucunu hareket modeliyle birleştirmiyor.
Parçacık süzgeci + hava haritası işleri var ama hepsi **yer aracı**
(BEV-Patch-PF 2025, Downes 2022, Dixit 2020). Tek İHA çalışması Shan 2017 —
öğrenilmiş eşleyicilerden önce, optik akış + harita korelasyonu.

Boşluk net: modern dedektörsüz eşleyici + sıralı süzgeç + uçak + metrik hata.

**Hedef:** SİU 2026 temmuzda geçti, SİU 2027 şubat civarı, ELECO iki yılda bir
(sonraki 2027). Bu yüzden **önce arXiv ön baskısı**, aynı metin şubatta SİU'ya.

**Not:** LaTeX kurulu değil sanılmıştı; Faz 10'da yanlış olduğu görüldü (TinyTeX kurulu, yerelde derleniyor).

---

## Faz 10 — Makale yayına hazır (2026-09-06)

Faz 9'un taslağı derleniyordu ama **içinde tek bir şekil yoktu**. Bir görsel
konumlandırma makalesinin dört sayfa düz metin olması, depoda on iki hazır
şekil dururken, savunulacak bir tercih değil.

**LaTeX aslında kuruluydu.** Faz 9'un "LaTeX yok, Overleaf'e yükle" notu
yanlıştı: TinyTeX `~/AppData/Roaming/TinyTeX` altında duruyor, `latexmk` ile
yerelde derleniyor. Not düzeltildi.

### Şekiller

`figures/` altındakiler Türkçe etiketli ve README ölçüsünde — makaleye
giremezler. `scripts/30_paper_figures.py` yazıldı: aynı `results/` dosyalarını
okuyup İngilizce ve IEEE sütun ölçüsünde (tek sütun 3,5", metin bloğu 7,16")
vektör PDF üretiyor. Şekillerin metinden ayrı düşmesi böylece imkânsız.

| şekil | ne gösteriyor |
|---|---|
| `fig1_trajectory.pdf` | uçuş 03, ortofoto üstünde: odometri haritayı terk ediyor, füzyon gerçeğin üstünde kalıyor |
| `fig2_cdf.pdf` | hata birikimli dağılımı, payda **uçuşun her karesi** |
| `fig3_law.pdf` | on uçuşta eşleşme oranı ↔ nihai hata |

İki tasarım kararı ölçüldükten sonra değişti:

1. **İki panel tek çerçeveye alındı.** Başta her panel kendi içeriğine göre
   ölçekleniyordu; okur iki farklı haritayı karşılaştırıyordu. Sürüklenmenin
   büyüklüğü ancak füzyonun çizildiği çerçevede okunur.
2. **CDF'in göstergesi kaldırıldı, eğriler doğrudan etiketlendi.** Tek sütun
   genişliğinde okunacak kadar büyük bir gösterge kutusu, tam da savı taşıyan
   bölgeyi kapatıyordu.

### arXiv paketi

`scripts/31_arxiv_bundle.py`. Klasörü sıkıştırmıyor; gönderimi bozan üç şeyi
tek tek denetliyor: arşivde kalmış `.aux`, metinde geçip diskte olmayan şekil,
ve her göreli yolu kıran fazladan üst dizin. Önce makaleyi baştan derliyor —
yerelde derlenmeyen kaynak sunucuda da derlenmez.

**Sınandı:** paket temiz bir dizine açıldı ve sıfırdan derlendi → 5 sayfa,
çözülmemiş referans yok. 4,9 MB (arXiv sınırı 50 MB).

Üstveri `paper/ARXIV.md`'de: `cs.CV` birincil, `cs.RO` çapraz liste, CC BY 4.0.

### Dizgi

- Başlık üç dengesiz satıra bölünüyordu; satır sonları elle ayarlandı.
- `"will this work here?"` düz tırnakla yazılmıştı, LaTeX ikisini de kapanış
  tırnağı basıyordu → `` ``...'' ``.

**Durum:** 5 sayfa, 3 şekil, 2 tablo. Gönderilmeye hazır; kalan tek iş
arXiv formunu doldurmak.

---

## Faz 11 — Gece: taban çizgisinin dürüst rakamları (2026-09-06)

05 Eylül'de gece termal kolunun taban çizgisi bir günde çıkarılmıştı
(`night/DURUM.md`). Elde bir bulgu vardı ama iki tanesi **güvenilemez**
sayıya dayanıyordu. Bu faz onları ölçtü.

### Kapı n=5 üstüne kuruluydu

`04_kapi.py` "%100 kesinlik / %45 duyarlılık" diyordu; kabul edilen kare
sayısı **beş**. DURUM'un kendi notu şüpheliydi: 5/5'in Wilson alt sınırı ~%57.

1000 karelik doğrulama koşuldu (~37 dk, RTX 3050 Ti). Sıralama değişmedi,
değerler biraz düştü:

| ölçüt | AUC n=1000 | AUC n=120 |
|---|---|---|
| yön uyumu | **0,878** | 0,885 |
| iç nokta | 0,803 | 0,854 |
| -ncc (dog) | 0,781 | 0,807 |
| karşılıklı bilgi | 0,489 | 0,521 |

1000 karenin 86'sında (%8,6) doğru fix var.

### Eşik ölçtüğü verinin üstünde seçiliyordu

Asıl sorun örneklem büyüklüğü değildi. `best_at_precision` eşiği, kesinliği
**ölçtüğü** karelerde arıyordu — az sayıda doğru fix varken geriye dönüp
bakınca hep kusursuz görünen bir eşik bulunur. Faz 7'deki "zarar verme
kuralı"nın aynısı burada eksikti.

`04_kapi.py` artık eşiği karelerin yarısında seçip diğer yarısında ölçüyor,
400 rastgele bölmeyle, medyan ve %10'luk dilim raporlanıyor.

**Dürüst rakam: %92 kesinlik / %28 duyarlılık** (eski: %100 / %45).

Aynı düzeltme ikinci bir hatayı açığa çıkardı: kazanan **yalnızca duyarlılığa**
göre seçiliyordu, yani en çok aşırı-uyan ölçüt kazanıyordu. 120 karelik koşuda
bu `-ncc_dog`'du — üç ölçüt içinde en yüksek duyarlılık, en düşük kesinlik.
Kapının bütün amacı kesinlik olduğu için sıralama düzeltildi: önce kesinlik
hedefini ayrık kümede tutturanlar süzülüyor.

### Kanıt figürü kendi metnini yalanladı

`night/05_kanit.py` üç kolu tek çift üzerinde gösteriyor. İlk çıktıda 2. satırın
başlığı "kendinden emin ve YANLIŞ" diyordu, altındaki ölçüm ise 16 px — yani
**doğru**. Seçim ölçütüm eksikti: "LoFTR kör + clahe+dog doğru" arıyordu, ama
RoMa ham karelerin %2'sinde doğru ve tam öyle bir çifte denk gelinmişti.

Ölçüt üçe çıkarıldı (RoMa ham *yanlış* da olmalı) ve satır başlıklarındaki
oranlar artık `night/sonuclar/` dosyalarından okunuyor, elle yazılmıyor.
Ayrıca ayak izi kutuları uydu panelinin dışına taşıyordu; kare merkezi +
hata oku ile değiştirildi.

Üretilenler: `figures/30_gece_neden.png`, `figures/31_gece_kanit.png`.

### Temsil ailesinin tavanı ölçüldü

02 her temsili tek tek ölçmüştü: sobel %12, dog %12, clahe+dog %16. Bu iki
bambaşka dünyayla uyumlu — aynı kolay kareler mi başarılı, farklı kareler mi?
Birincisiyse %16 tavana yakın; ikincisiyse birleşim çok daha büyük.

`night/06_uzlasma.py` kare bazında kayıt tutuyor. 150 kare, üç temsil:

| | doğru | sadece bu temsil |
|---|---|---|
| clahe+dog | %9 | 1 |
| sobel | %9 | 3 |
| dog | %7 | 0 |
| **birleşim** | **%11** | — |

**Aynı kareler.** 150 karenin 4'ü tek bir temsile özgü. Temsil eklemek
darboğazı açmaz — sıradaki adım eğitimli cross-modal eşleyici olmak zorunda.
Bu artık bir tahmin değil, ölçüm.

**Yan ürün:** iki temsil 20 px içinde aynı yeri gösteriyorsa kabul etmek,
`dog + sobel` için %82 kesinlik / %56 duyarlılık veriyor — 04'ün ayarlanmış
kapısı %92 / %28. Duyarlılık iki katı ve **ayarlanacak eşiği yok**: 20 px
zaten doğruluk toleransı. Güvenilir çapa oranı %2,4 → %6.

Ama n=11; 9/11'in Wilson alt sınırı ~%52. Bu rakam 1000 kareyle doğrulanmadan
kullanılamaz — ve bu fazın dersi tam olarak buydu.

**Ders (tekrar):** Küçük örneklemde seçilen eşik, kendi verisinde her zaman
iyi görünür. Ayırmadan ölçme.

---

## Faz 12 — Gecede de yasa var (2026-09-06)

Faz 11 şunu bırakmıştı: her temsil **aynı** %89'da başarısız. Bunun iki okuması
var ve maliyetleri bambaşka.

- *Eşleyici sorunu*: ortak yapı orada, LoFTR/RoMa kipler arası bulamıyor →
  eğitimli cross-modal eşleyici, günlerce GPU.
- *İçerik sorunu*: o karelerde bulunacak ortak yapı yok → eğitim de kurtarmaz.

Günlerce eğitmeden önce bir saatlik CPU ölçümü bunu ayırt eder. `07_yasa.py`:
her kareyi, eşleşme ve gerçek konum gerektirmeyen ölçütlerle puanla, doğru/
yanlış etiketiyle AUC'ye sok.

| ölçüt | AUC | ne zaman ölçülüyor |
|---|---|---|
| yapı skoru, zayıf taraf | **0,872** | eşleşmeden ÖNCE |
| **yapı skoru, sadece uydu karosu** | **0,852** | **eşleşmeden ÖNCE** |
| uydu yüksek frekans oranı (ters) | 0,799 | eşleşmeden ÖNCE |
| iç nokta sayısı | 0,803 | eşleşmeden sonra |
| yön uyumu | 0,878 | eşleşmeden sonra |

**Sadece haritadan okunan bir sayı, eşleşme yapıldıktan sonra ölçülen iç nokta
sayısından daha iyi yorduyor.** Decile'lara bölününce en yapısız onda birde
hiç doğru fix yok, en yapılıda %43.

Yani **içerik sorunu**, ve gündüzdeki yasanın gece karşılığı. Hatta daha güçlü
biçimde: gündüz yordayıcı (eşleşme oranı) planlanan rotada deneme eşleşmesi
istiyor, gecede sadece harita yetiyor.

**Kendi varsayımım ters çıktı.** Yüksek frekans enerjisini "yapı" sanıp öyle
kodladım; AUC 0,201 geldi — yani ters yönde güçlü bir yordayıcı. Kum benekleri
ve çalı ince dokudur, yapı değil: karoyu doldurur, eşleyiciye tutunacak bir şey
vermez. Betiğin ilk sürümü ham AUC'ye göre sıraladığı için **kendi en güçlü
sonucunu gömüyordu**; sıralama işaret duyarlı hâle getirildi.

### Yasa bir bileşen de oluyor (`08_birlesik.py`)

Ön ölçüt eşleşmeden önce hesaplandığı için maliyeti kesebilir, ve termal kareyi
hiç görmediğinden eşleyicinin söylediği her şeyden bağımsız.

| geçen kare | korunan doğru fix | elenen eşleşme |
|---|---|---|
| %70 | %98 | %30 |
| **%50** | **%90** | **%50** |
| %30 | %77 | %70 |

Aynı ayrık-küme protokolüyle kapılar:

| kapı | kesinlik | duyarlılık |
|---|---|---|
| sonra (04) | %92 | %28 |
| önce (sadece karo) | %90'a ulaşamıyor | — |
| **çarpım** | **%93** | **%34** |

Çarpım kapısı 04'ünkini kesin olarak geçiyor: aynı kesinlikte %21 fazla
duyarlılık, ön bileşen bedava. Güvenilir çapa %2,4 → %2,9.

Tek başına ön-kapının %90'a ulaşamaması beklenen: yapı içeriği hangi karenin
*tutabileceğini* söyler, hangisinin *tuttuğunu* değil.

### Makaleye girdi

Bulgu makalenin 3. katkısını doğrudan güçlendiriyor — yordayıcı ikinci bir
sensöre taşınıyor. `paper/geoanchor.tex`'e yarım sütunluk bir alt bölüm
eklendi (V-C), sistem olarak değil **yordayıcının kanıtı** olarak sunuluyor:
%3'lük güvenilir çapa oranı, tek veri kümesi ve %93/%34 kapı açıkça yazılıyor.
Makale 5 → 6 sayfa. Atıf: STHN (Xiao vd., IEEE RA-L 2024, arXiv:2405.20470) —
Boson-nighttime'ın kaynak makalesi.

### Mekân planı yanlışmış

Depo "arXiv ön baskısı, aynı metin şubatta SİU'ya" diyordu. SİU bildiri
çağrısına bakıldı: **en fazla 4 sayfa ve Türkçe** (yazarlardan biri Türkçe
anadilli değilse İngilizce kabul ediliyor — burada geçerli değil). Elimizdeki
6 sayfa ve İngilizce, yani "aynı metin" hiçbir zaman mümkün değildi.

SİU için ayrı bir Türkçe 4 sayfalık sürüm gerekiyor. Bu bir çeviri işi değil
editoryal karar: iki ikincil katkıdan biri (öz-kalibrasyon ya da eşleyici
çalışması) çıkarılırsa kalan metin tutarlı kalıyor. `paper/README.md`'de yazılı.

Ayrıca bir olgu düzeltildi: veri kümesi sadece çöl değil, **çöl + tarla + yol**
(33 km² termal, 216 km² uydu, 21:00-04:00 gece uçuşları).

---

## Faz 13 — Gece kolunun kapanışı (2026-09-06)

### Uzlaşma kapısı 1000 kareyle doğrulandı

Faz 11'in izi n=11'e dayanıyordu. `06_uzlasma.py 1000 dog,sobel`:

| | n=150 | **n=1000** |
|---|---|---|
| kesinlik | %82 (9/11) | **%82** (76/93) |
| duyarlılık | %56 | **%57** |

Sekiz kat veriyle neredeyse birebir tekrarladı.

**Ama aynı koşu kendi eski cümlemi çürüttü.** Faz 11'de "150 karenin sadece
4'ü tek bir temsile özgü, aynı kareleri buluyorlar" yazmıştım. 1000 karede:
dog 103, sobel 101 doğru, **ikisinde birden 71**, birleşim 133 — yani 62 kare
tek temsile özgü, örtüşme yarı yarıya. O "4" küçük örneklem artefaktıymış (ve
üç temsil arasında teklik arandığı için daha da sıkı bir ölçüttü).

Tavan iddiası ayakta kalıyor ama gerekçesi değişti: birleşim %13,3, en iyi tek
temsil %10,3. Her temsilin kazandığı özgün kareler ötekinin kaybettikleriyle
takas oluyor. Sınırlayan şey temsil değil, **eşleşebilir kare havuzu** — ve 07
havuzu neyin belirlediğini söylüyor.

### En iyi çalışma noktası

Uzlaşmanın sorunu kesinlikti (%82), ön-kapının sorunu tek başına karar
verememesiydi. Ön-kapı termal kareyi hiç görmediği için uzlaşmanın hatalarıyla
ilintisiz; ikisi birleşince:

| ön-kapı geçişi | kabul | kesinlik | duyarlılık | doğru çıkan kare | maliyet |
|---|---|---|---|---|---|
| yok | 93 | %82 | %57 | %7,6 | 2,0× |
| %50 | 78 | %91 | %53 | %7,1 | 1,0× |
| **%30** | 65 | **%95** | %47 | **%6,2** | **0,6×** |

Maliyet, kare başına RoMa çağrısı; taban çizgisi 1,0×. Uzlaşma baktığı her kare
için iki çağrı ister, ön-kapı kaç kareye bakılacağını belirler — bu yüzden %30
geçişte toplam maliyet taban çizgisinin **altına** düşüyor.

**Faz 11'in başlangıcına göre:** %92 → %95 kesinlik, %2,4 → %6,2 güvenilir
çapa, 1,0× → 0,6× hesap. 2,6 kat çapa, üç puan kesinlik, %40 az hesap. Ve iki
bileşenin de etiketlere uydurulmuş eşiği yok: 20 px doğruluk toleransının
kendisi, ön-kapı ise sabit bir yüzdelik.

### `scripts/32_tutarlilik.py`

README "buradaki her sayı `results/`'tan geliyor" diyor, makale de aynısını.
Bunu **doğrulayan** bir şey yoktu. Sayılar dört yerde alıntılanıyor
(README.md, README.tr.md, geoanchor.tex, night/DURUM.md) ve bir yeniden koşu
üçünü eskitip kendinden emin bırakıyor.

Betik sayıları JSON/NPZ'den yeniden türetip her belgede **o belgenin kendi
yazımıyla** arıyor. Üç yazım kuralını bilmesi gerekti, yoksa kendi biçimini
hata olarak raporluyor:

- ondalık ayracı: Türkçe 8,35 / İngilizce 8.35
- yüzde işareti: Türkçe %95 / İngilizce 95%
- LaTeX kaçışları: `95\%` ve `8.35\,m`

İlk koşuşta üçünü de yanlış yaptım ve betik kendi hatalarını gösterdi.
Şu an: **30 iddia, 57 dosya kontrolü, hepsi tutuyor.** Hata koduyla çıkıyor,
yani commit öncesi kapı olarak kullanılabilir.

### Makale

Gece bulgusu makaleye V-C olarak girdi ve son çalışma noktasıyla güncellendi:
%95 kesinlik, karelerin %6,2'si, kare başına 0,6 eşleyici çağrısı — ayarlanmış
tek-ölçüt kapısının %92 / %2,4 / 1,0×'ine karşı. Sistem olarak değil,
**yordayıcının kanıtı** olarak sunuluyor.

**Durum:** 6 sayfa, 3 şekil, 2 tablo, temiz dizinde derleniyor, arXiv paketi
hazır. Gece kolu: ölçülmüş bir yasa, ondan türetilmiş bir çalışma noktası ve
nereye bakılmayacağını söyleyen bir tavan.

---

## Faz 14 — Sunum katmanı ve depo denetimi (2026-09-07)

Bu faz yeni ölçüm üretmedi; projenin **dışarıya bakan yüzünü** düzeltti ve
depoyu baştan sona denetledi.

### İngilizce README Türkçe şekiller gösteriyordu

Metin İngilizceydi, şekillerin üzerindeki yazılar Türkçe. Bir kez çevirmek
yarın yeniden bozulurdu; `src/figtext.py` eklendi ve her şekil betiği dizelerini
iki dilli bir tabloda tutup dili komut satırından alıyor:

```
python scripts/09_figures.py          # Ingilizce -> figures/
python scripts/09_figures.py --tr     # Turkce    -> figures/tr/
```

İngilizce varsayılan, çünkü GitHub'ın açtığı sayfa README.md. Geçirilenler:
hero, karşılaştırma, dağılım, dayanıklılık, uçuş zorluğu, üç gece şekli ve
demo videosu.

### 10_karsilastirma yeniden tasarlandı

Sağ panel gerçek ile kestirimi on yedi paralel kolun üstünde üst üste kalın
çizgiyle çiziyordu. **8,8 km genişlikte 6 m hata çizginin kendisinden küçük**,
yani o iki çizgi hiçbir zaman ayırt edilemezdi — panel tarama deseni gibi
okunuyordu ve beyaz gösterge kutucuğu beyaz zeminde görünmüyordu. Üstelik iki
panel farklı ölçeklerdeydi, yani okur iki farklı harita karşılaştırıyordu.

Artık tek iz çiziliyor ve hataya göre renklendiriliyor: karışma yok, ve şekil
daha çok şey söylüyor — kestirimin iyi olduğunu değil, rotanın *neresinde* kötü
olduğunu.

### Şekiller metinden daha uzun süre yalan söylüyor

Üç ayrı yerde eskimiş sayı bulundu ve üçü de görüntünün içindeydi, yani
`32_tutarlilik.py` onları okuyamıyordu:

- hero'nun özet satırı "9 real survey flights" diyordu (onuncu uçuş aylar önce
  eklenmişti) → `results/22_summary.json`'dan geliyor
- `07_yasa`'nın karşılaştırma çubukları elle yazılmış AUC değerleri
  kullanıyordu, biri 120 karelik eski koşudan kalma → kayıttan okunuyor
- Space tablosunun taban satırındaki %2,4 elle yazılmıştı → türetiliyor

### Demo GIF'i: 32,6 MB → 7,9 MB

Yeniden üretim bir kusuru açtı: GIF paletsiz kaydediliyordu. Ölçülen seçenekler:

| | boyut |
|---|---|
| 800x450, 128 renk, disposal=2 | 32,6 MB |
| 800x450, 128 renk, disposal=1 | 20,0 MB |
| 640x360, 96 renk, disposal=1 | 11,1 MB |
| 640x360, 64 renk, disposal=1, 150 kare | 9,9 MB |
| **640x360, 64 renk, disposal=1, 120 kare** | **7,9 MB** |

Tek uyarlanabilir palet ve `disposal=1` — böylece PIL yalnızca değişen bölgeyi
saklıyor. Kare sayısı 150→120 bir küçültme numarası değil düzeltme: 10 fps'te
120 kare tam 12 saniye, yani README'nin yıllardır yazdığı "12 saniyelik kesit"
ilk kez doğru.

`demo.mp4` de 16,8 MB'den 81,5 MB'ye çıkmıştı: `quality=7` ayarı imageio-ffmpeg
sürümüne göre farklı yorumlanıyor. Açık bit hızı (`bitrate="2500k"`) konuldu,
16,3 MB.

### GeoAnchor Handbook

Projeyi sıfırdan anlatan bir sayfa yayımlandı: problem, dokuz terim, boru
hattının altı adımı, parçacık süzgecinin içi, **her model seçimi ve onu eleyen
ölçüm**, sayılar, yasa, gece, kod yapısı, ayar tablosu ve tuzaklar. Beş
mekanizma diyagramı çizildi. İki README'den ve HF Space'ten bağlantılı.

### `scripts/33_baglanti.py`

`32_tutarlilik.py` sayıları doğruluyordu ama **hiçbir şey yolları
doğrulamıyordu**. Bir README'nin adını verdiği betik, şekil ya da kaynak dosya
sessizce yok olabilir ve bunu ilk fark eden, talimatları izleyip duvara toslayan
okur olur.

Betik 11 belgedeki 102 yolu kontrol ediyor: markdown bağlantıları, gömülü
görseller ve ters tırnak içindeki dosya yolları. Bilerek işaret edilen ama
depoda tutulmayan şeyler (indirilen veri, üretilen varlıklar, TeX Live'ın
sağladığı `IEEEtran.cls`) tahminle değil açık listeyle atlanıyor. Bilerek
bozularak sınandı: yakaladı ve 1 ile çıktı.

### Depo denetimi

| ne | sonuç |
|---|---|
| betik sözdizimi | 49/49 ayrışıyor |
| import çözümü | hepsi çözülüyor |
| belge yolları (`33_baglanti.py`) | 11 belge, 104 yol, hepsi yerinde |
| belge sayıları (`32_tutarlilik.py`) | 28 iddia, 85 kontrol, hepsi tutuyor |
| makaleler | 6 sayfa (arXiv) ve 4 sayfa (SİU), ikisi de temiz derleniyor |

### HF Space hiç dağıtılmamış

Denetim sırasında çıktı: `space/` klasörü aylardır hazır ama Space hiç
oluşturulmamış, ve `PAYLASIM-EN.md`'de dört tane `<SPACE_LINK>` yer tutucusu
duruyor — yani paylaşım taslakları bu hâliyle gönderilemez.

`space/dagit.py` yazıldı: Space'i oluşturup klasörü yüklüyor, varlıklar eksikse
**reddediyor** (açılıp ilk okumada patlayan bir Space, hiç olmayandan kötüdür),
ve `--kuru-calisma` ile ne göndereceğini önce gösteriyor. 18 dosya, 18,0 MB.

**Çalıştırılmadı.** Bir Space, kullanıcının hesabı altında herkese açık bir
sayfa; bu oturumun izni GitHub içindi.

### Kalan

1. **arXiv gönderimi** — paket hazır ve temiz dizinde derlendiği doğrulandı,
   üstveri `paper/ARXIV.md`'de. cs.CV'ye ilk gönderim onay (endorsement)
   istiyor; bu hesap işi.
2. **HF Space** — tek komut, yukarıda.
3. **Eğitimli cross-modal eşleyici** — Faz 12'den sonra beklentisi düşük:
   sınırlayan şey eşleyici değil karo içeriği. Ölçülebilir hedef, yapı içeren
   karolardaki %43'ü yukarı çekmek.

---

## Faz 15 — Eğitimin tavanı ölçüldü (2026-09-07)

Faz 12 "eğitim de olmayan yapıyı bulamaz" diyerek projenin tek açık araştırma
yönünü kapatmıştı. Bu bir **çıkarımdı, ölçüm değildi** — ve tam da bu projenin
kendi dersine aykırıydı: ara bir gözlemden sistem düzeyinde bir sonuç çıkarmak.

Ayırt edici ölçüm zaten önbellekteki veriydi. `night/09_tavan.py`, GPU
kullanmadan, saniyeler içinde:

**Başarısızlıkların çoğu gerçekten içerik.** Doğru fix'lerin termal yapı
ortalaması 1,44; en iyi uydu decile'ındaki başarısızlıklarınki 0,64. Uydu
karosu zengin ama termal sensör o yapıyı yakalamamış.

**Ama hepsi değil.** İki taraf da en iyi %30'daysa 154 karenin 97'si hâlâ
başarısız. O karelerde yapı iki tarafta da var ve hizalama tanım gereği doğru:
karşılık mevcut ve bulunamıyor. Eğitimin düzelttiği şey budur.

| | kare | doğru | başarısız |
|---|---|---|---|
| ikisi de en iyi %30 | 154 | %37 | 97 (karelerin %9,7'si) |
| ikisi de en iyi %20 | 99 | %44 | 55 |
| ikisi de en iyi %10 | 41 | %63 | 15 |

**Tavan: %8,6 → en fazla %18,3.**

Faz 12 iki yönde birden yanlıştı. Fazla karamsardı: eğitim doğru fix oranını
kabaca ikiye katlayabilir. Ve yeterince karamsar değildi diye düşünülemez:
gündüzdeki %70-100 ulaşılamaz, çünkü karelerin çoğunda bir tarafta yapı yok.

Karar artık sayıya dayanıyor: %6,2 güvenilir çapadan ~%13'e çıkmak günlerce
GPU'ya değiyorsa STHN/UASTHN hattı gerekçeli; gece için çalışan bir sistem
bekleniyorsa değmiyor.

**Ders:** "Muhtemelen işe yaramaz" bir sonuç değil, ölçülmemiş bir hipotezdir.
Bu projede aynı hata daha önce ters yönde yapılmıştı (RoMa "muhtemelen daha
iyi" sanılmıştı); ikisi de uçtan uca ölçülünce çözüldü.

---

## Faz 16 — Space yayında: sunucusuz olması gerekiyormuş (2026-09-07)

Faz 14 denetimi `space/` klasörünün aylardır hazır ama hiç dağıtılmamış
olduğunu bulmuştu. Dağıtmaya çalışınca üç engel üst üste çıktı ve üçü de
öğreticiydi.

**Jeton okuma yetkisindeydi.** `create_repo` 403 veriyordu. `izin_kontrol()`
eklendi: ağa dokunmadan önce yetkiye bakıp mevcut yetkiyi, gerekeni ve nereden
alınacağını yazıyor.

**Gizli Gradio Space PRO istiyor.** Kullanıcı önce gizli dağıtım istemişti;
402 geldi. Betiğe bu durumun açıklaması ve alternatifi kondu.

**Ücretsiz hesapta Gradio hiç çalışmıyor.** Herkese açık denendiğinde de 402:
"Static Spaces are free for everyone, but hosting Gradio and Docker Spaces on
free cpu-basic requires a PRO subscription."

Bu bir engel değil düzeltme oldu. **Uygulamada sunucu tarafında tek bir hesap
yok** — bütün sayılar aylar önce offline hesaplanıp `results/`'a yazılmıştı.
Yani Gradio baştan beri gereksiz bir bağımlılıktı ve bunu fatura fark ettirdi.

`space/index.html`: tek JSON çekip grafikleri Plotly ile çizen static sayfa.
`hazirla.py` artık kopyalamıyor damıtıyor — NPZ dizileri 90 KB'lik tek
`space/assets/data.json`'a giriyor (her ikinci kare; 768 nokta 900 pikselden fazla).

Sayfa üç kez boş açıldı, üçü de ayrı sebepten:

1. `json.dumps` **NaN** yazıyordu, geçerli JSON değil, tarayıcı parse'ta ölüyordu.
   Konum üretilemeyen kareler artık `null` — Plotly onu boşluk çiziyor, ki
   doğrusu da bu. `allow_nan=False` kondu ki bir sonraki tarayıcıda değil
   burada yakalansın; hemen yakaladı (iki uçuşun kullanılmayan kalibrasyon
   alanları). Çözüm hepsini temizlemek değil, sayfanın kullandığı alanları
   göndermek oldu.
2. Plotly **olmayan bir sürüme** sabitlenmişti (2.35.2, cdnjs'te 404).
   Doğrulanıp 3.0.1 kondu. Sürüm numarası tahmin edilecek şey değilmiş.
3. `short_description` 60 karakteri aşıyordu, HF yüklemeyi reddetti.

**Sonuç:** https://huggingface.co/spaces/MANOROMAN/GeoAnchor — ücretsiz, anında
açılıyor, uyuyan bir Space'in soğuk başlangıcı yok. `PAYLASIM-EN.md`'deki üç
`<SPACE_LINK>` yer tutucusu dolduruldu; paylaşım taslakları artık olduğu gibi
gönderilebilir.

**Ders:** Bir bağımlılığın gereksiz olduğunu çoğu zaman onu ödemek zorunda
kalınca fark ediyorsun. Sunucu tarafında hiçbir hesap yapmayan bir uygulama
için sunucu kiralanıyordu.

---

## Faz 17 — Sıfırdan yeniden üretim ve arXiv gönderimi (2026-11-27)

`D:\GeoAnchorData` silinmişti. Uçuş 03 Google Drive'dan yeniden indirildi
(ilk deneme günlük kotaya takıldı, ertesi gün tamamlandı) ve hat README'deki
sırayla baştan koşuldu. Her adımın sonucu depodaki ağustos sonucuyla
karşılaştırıldı; yeni sonuç dosyaları commit edilmedi.

| adım | ağustos | bugün |
|---|---|---|
| `00` veri denetimi | 768 kare, 0,1142 m/px, %78,8 örtüşme | birebir aynı |
| `01b` yönelim kuralı | −Phi1 545 / −Phi2 459 iç nokta | 554 / 455, karar aynı |
| `02` karo veritabanı | 2709 karo, 7,5 MB | aynı |
| `03c` getirme R@1/5/20 (150 m) | %52,7 / %70,4 / %79,9 | %52,6 / %70,4 / %80,2 |
| `04f` tavan, kare kırpma | iç nokta 159 → 496, hata ~17,6 m | 163 → 522, 17,8 m |
| `05` tek kare | 588/768, medyan 5,46 m | 588/768, medyan 5,46 m |
| `06` odometri son hata | 2802,7 m | 2798,4 m |
| `06c` haritadan pusula sapması | −1,93° / −7,08° | −1,94° / −6,96° |
| `06b` kalibrasyonlu odometri | 638,6 m, %0,865 | 647,8 m, %0,877 |
| **`07` sıralı füzyon** | **%100, medyan 6,20 m, %90 14,76 m** | **%100, medyan 6,21 m, %90 14,54 m** |

Küçük farklar büyük olasılıkla o günden bu yana güncellenen kütüphanelerden
(kornia 0.9.2, torch 2.11) geliyor; hiçbir karar ve hiçbir makale iddiası
değişmedi. Kare başına süre bugün belirgin şekilde yüksekti (`07`'de 866 yerine
2415 ms, `05`'te 2,6 yerine 3,2 sn). Sebep laptopun "Silent" güç moduydu:
bu modda işlemci kısılıyor (CPU matris çarpımı 165 → 47 ms, SIFT 297 → 156 ms
Dengeli'ye geçince), GPU ise değişmiyor (LoFTR 430 / 428 ms). `07`'nin işlemci
payı büyük (SIFT odometri, 600 parçacık), `05`'in ağırlığı GPU'da; yavaşlama
oranlarındaki fark buradan. `07` Dengeli modda yeniden koşuldu: kare başına
804 ms, doğruluk sayıları Silent koşusuyla birebir aynı. Makaledeki süre
sayıları geçerli; ölçüm yapılırken güç modu Dengeli ya da Performans olmalı.

**README'de bir eksik bulundu.** Yeniden üretim adımlarında
`06b_vo_calibrate.py` yoktu; `07` onun yazdığı `06b_odometry_cal.npz`'yi okuyup
ilk karede düşüyordu. Zip'in nereye açılacağı da hiç yazmıyordu. İkisi eklendi;
betiklerdeki 54 sabit veri yolu `src/paths.py`'ye taşındı (`GEOANCHOR_DATA`).

**Ders:** Belge kendi yazarının makinesinde hep tamamdır. Eksik adım ancak
boş bir diskte, talimatı harfiyen izleyince ortaya çıktı.

**Makale.** Metin yapay zekâ kalıplarından temizlendi ("X değil, Y"
kurguları, iki noktalı sonuç cümleleri, em-dash ara cümleleri, retorik soru);
sayılara dokunulmadı, `32_tutarlilik.py` aynı sonucu verdi. Yerelde LaTeX
kalmadığı için derlemeyi arXiv yaptı: 6 sayfa, çözülmemiş referans yok.
Endorsement Prof. Dr. Sinan Kalkan'dan geldi; gönderim cs.CV birincil, cs.RO
çapraz liste, CC BY 4.0 olarak hazırlandı.

---

## Faz 18 — Uçtan uca süre: ham JPEG'den konuma (2026-11-27)

`07`'nin "kare başına ~0,8 sn"si önbellekli: kuzey-yukarı kırpma, DINOv2
gömmesi ve odometri diskten okunuyor. `scripts/40_profil.py` her kareyi canlı
bir sistemdeki gibi işliyor ve her adımı ayrı ölçüyor (uçuş 03, 768 kare,
Dengeli güç modu, RTX 3050 Ti Laptop).

| adım | medyan | ort | p95 (ms) |
|---|---|---|---|
| JPEG okuma (3976×2652) | 50 | 60 | 96 |
| kuzey-yukarı kırpma | 2 | 2 | 5 |
| SIFT odometri | 110 | 135 | 269 |
| DINOv2 gömmesi (768 karenin 6'sında gerekli) | 14 | 18 | 39 |
| LoFTR + parçacık süzgeci | 473 | 722 | 2000 |
| **toplam** | **670** | **920** | **2227** |

Önbelleksiz yol aynı konumları buluyor: kapsama %100, medyan 6,21 m, %90
14,54 m, `07` ile birebir aynı. İlk denemede 7,23 m çıkmıştı; profil
betiğine odometrinin duruş düzeltmesini (pitch/roll/irtifa kaynaklı merkez
kayması, `06`'da yapılıyor) koymayı unutmuştum. Düzeltme yalnızca uçağın
kendi sensörlerini kullanıyor, canlıda da yapılabilir.

**Sonuç.** Ortalama hız sorun değil; sorun kuyruk. Normal karede tek LoFTR
çağrısı var, ama süzgeç belirsizleşince ya da kaybolunca adaylar art arda
LoFTR'a giriyor ve o kareler 2 sn'yi geçiyor. Yol haritasındaki p95 ≤ 500 ms
hedefi için bakılacak yer bu çağrıların sayısı ve LoFTR'ın kendisi (1.4:
eşlemeyi ayrı iş parçacığına almak, 1.5: hızlı eşleştirici). Odometride
önceki karenin SIFT sonucu her karede yeniden hesaplanıyor; saklanırsa bu
kalem kabaca yarıya iner.

Süre sayıları arka planda veri indirmesi sürerken alındı; aynı betiğin ilk
koşusunda odometri medyanı 222 ms çıkmıştı. Kesin karşılaştırma için makine
boşken yeniden ölçülmeli.

## Faz 19 — Eşleme ayrı iş parçacığında (2026-11-28)

Senkron hatta her kare eşlemeyi bekliyor; eşleme 2 sn sürerse konum da 2 sn
gecikiyor. `src/realtime.py` iki süzgeç tutuyor. Gecikmeli süzgeç eşleme iş
parçacığına ait ve son ölçülen karede duruyor. Canlı süzgeç onun son
kopyasından başlıyor, sonraki karelerin odometrisini uyguluyor ve her karede
konumu hemen veriyor. Eşleme bittiğinde ölçüm ait olduğu karede süzgece
giriyor. Eşleştirici meşgulken gelen kareler yalnızca odometriyle geçiliyor,
eşleştirici boşalınca en yeni kareyi alıyor.

`SequentialLocalizer.step` bunun için `predict` ve `_measure` olarak ikiye
bölündü, davranış aynı (regresyon testi geçiyor). `sync=True` modu 40 karede
`step` ile birebir aynı konumu veriyor (`tests/test_realtime.py`). Odometride
önceki karenin SIFT sonucu artık saklanıyor; sonuç değişmiyor, hesap yarıya
iniyor.

`scripts/41_gercek_zaman.py` kareleri sabit hızda "kameradan düşürüyor". Veri
kümesinde kareler ~7 sn arayla çekilmiş (medyan 95 m), dolayısıyla 2 Hz
oynatma zamanı ~14 kat sıkıştırıyor: hareket aynı, eşlemeye kalan süre 14 kat
az. Uçuş 03, 768 kare:

| mod | konum gecikmesi medyan / p95 (ms) | eşlenen kare | medyan hata | %90 hata |
|---|---|---|---|---|
| senkron (taban) | 910 / 2550 | %100 | 6,21 m | 14,54 m |
| 1 Hz | 215 / 286 | %87 | 7,64 m | 31,81 m |
| 2 Hz | 227 / 319 | %53 | 10,14 m | 148,67 m |
| 2 Hz, tekrar | 210 / 303 | %52 | 10,68 m | 167,29 m |

Senkron taban 6,21 m ile `07` ve `40` ile aynı; önbelleksiz yol ve yeni
kod aynı konumları buluyor.

**Gecikme.** Yayın 1-2 ms; gecikmenin tamamı JPEG okuma (~80 ms) ve SIFT
odometrisi (~125 ms). İlk 100 karelik denemede p95 186 ms ve odometri medyanı
60 ms çıkmıştı; tam koşularda aynı kod 125 ms aldı. Arka planda veri indirmesi
sürüyordu, güç modu da buradan okunamadı. Hedef (p95 ≤ 200 ms) bu koşularda
tutmadı; makine boşken yeniden ölçülmeli.

**Hata kuyruğu.** Kötü bölgeler kare 192, 288, 517 ve 576 civarı, yani tarama
deseninin dönüşleri. Senkron taban da kare 192'de kırılıyor (293 m): dönüşte
odometri kaçıyor, 8 kare boyunca eşleme tutmuyor, kare 200'deki küresel
aramayla düzeliyor. Asenkron hatta kırılma aynı, toparlanma geç: küresel arama
8 LoFTR çağrısı ve 3-5 sn sürüyor, 2 Hz'de bu ~10 kare ediyor ve o karelerde
yayınlanan konum hâlâ eski. Senkron hat aynı süreyi gecikme olarak ödüyor
(2 Hz'de kuyruk sınırsız büyür, çalışamaz).

Denendi ve elendi: eşlenmeden geçilen kareleri "ölçümsüz" saymamak (süzgeç
kayıp kararını geç versin diye). %90 hata 167 m'den 148 m'ye indi, iki koşu
arası farkla aynı büyüklükte; etkisi yok.

**Sonuç.** Altyapı doğru çalışıyor ve konum her karede ~200 ms içinde çıkıyor,
ama "hata tabanla aynı" koşulu 2 Hz'de tutmuyor. Kuyruğu süzgeç değil
küresel aramanın süresi belirliyor; bu 1.5'in (hızlı eşleştirici) konusu.
2 Hz sıkıştırılmış oynatma en kötü durum: gerçek 2 Hz kamerada kareler ~7 m
arayla gelir ve dönüşte odometri bu kadar kolay kaçmaz.

## Faz 20 — Hızlı eşleştirici kıyaslaması (2026-11-29)

Önce süreler boş makinede, Dengeli güç modunda yeniden ölçüldü (Faz 19'daki
sayılar arka planda indirme sürerken alınmıştı). Senkron hat aynı konumları
buluyor (6,21 m, %90 14,54 m); 2 Hz'de gecikme p95 303 → 236 ms, eşlenen kare
%52 → %71, %90 hata 167 → 87 m. Faz 19'daki kuyruğun bir kısmı ölçüm
koşullarından geliyormuş.

`scripts/25_matcher_bakeoff.py` genişletildi: eşleştirici listesi parametre,
ve yeni bir ölçü, **yanlış yerde tutma**. Aynı kare, gerçek konumdan 800 m
uzaktaki bir uydu kırpmasıyla eşleniyor (kırpma 400 m, örtüşme yok); ≥ 40 iç
nokta çıkarsa eşleştirici olmayan bir yeri "bulmuş" sayılıyor. Uçuş başına 24
kare, gerçek konumda (`results/25_matcher_bakeoff_hizli.json`):

| eşleştirici | ms (medyan) | VRAM | tutma 03 / 01 / 05 / 02 / 08 / 10 | yanlış yerde tutma |
|---|---|---|---|---|
| LoFTR | 320-385 | 1411 MB | 100 / 75 / 54 / 42 / 29 / 12 | %0 |
| XFeat (en yakın komşu) | 43-51 | 152 MB | 100 / 46 / 58 / 42 / 46 / 17 | %0 |
| **XFeat + LighterGlue** | **76-94** | **490 MB** | **100 / 71 / 71 / 42 / 58 / 29** | **%0** |
| SuperPoint + LightGlue | 194-232 | 876 MB | 96 / 75 / 58 / 38 / 33 / 25 | %0 |
| DISK + LightGlue | 585-660 | 2654 MB | 96 / 29 / 33 / 25 / 8 / 0 | %0 |

Hiçbir eşleştirici yanlış yerde 40 iç noktaya ulaşmadı (en yüksek 23,
XFeat+LighterGlue, uçuş 10). RoMa'nın "fazla eşleme" tuzağı bu hızlı
eşleştiricilerde bu ölçüyle görülmüyor. XFeat+LighterGlue 4 kat hızlı ve
tutma oranı 01 dışında her uçuşta LoFTR'a eşit ya da yüksek; seçilen bu.

**Canlı hat (uçuş 03, `41_gercek_zaman --matcher xfeat-lg`):**

| mod | gecikme medyan / p95 (ms) | eşlenen kare | medyan hata | %90 hata |
|---|---|---|---|---|
| senkron, LoFTR | 605 / 1996 | %100 | 6,21 m | 14,54 m |
| senkron, XFeat+LG | 289 / 710 | %100 | 6,43 m | 15,60 m |
| 2 Hz, LoFTR | 160 / 236 | %71 | 9,07 m | 86,88 m |
| 2 Hz, XFeat+LG | 87 / 134 | %98 | 7,15 m | 19,35 m |

2 Hz'de gecikme hedefi (p95 ≤ 200 ms) ilk kez tuttu ve hata kuyruğu büyük
ölçüde kapandı: eşleştirici artık neredeyse her kareye yetişiyor, dönüşteki
küresel arama da 8 × 85 ms'de bitiyor.

**10 uçuş (`20_multiflight --matcher xfeat-lg`), medyan hata (m):**

| uçuş | 01 | 03 | 04 | 05 | 06 | 09 | 11 | 02 | 08 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| LoFTR | 22,5 | 8,4 | 15,4 | 16,7 | 15,1 | 14,9 | 24,8 | 53,5 | 648 | 127 |
| XFeat+LG | 20,3 | 8,6 | 14,3 | 15,3 | 18,7 | 11,5 | 23,5 | 27,5 | 62,0 | 98,0 |

Başarılı 7 uçuşun 6'sında fark %+3 ile %-23 arası; uçuş 06'da %24 kötü
(15,1 → 18,7 m), yani yol haritasının "her uçuşta en fazla %15 kötü" koşulu
tek uçuşta tutmuyor. Başarısız üç uçuşta belirgin iyileşme var, en büyüğü 08
(648 → 62 m). Uçuş başına süre 2-2,6 kat kısa. LoFTR satırı daha önceki
bir koşudan (`results/20_multiflight.json`). Aynı kodla yeniden koşuldu
(`results/20_multiflight_loftr_cov.json`): başarılı uçuşlarda 21,4 / 8,2 /
16,1 / 18,1 / 15,2 / 15,1 / 24,7 m. Sonuç değişmiyor: 06 %23 kötü, kalan altısı
%-24 ile %+5 arası, uçuş başına süre medyanda 2,3 kat kısa. Faz 21'in sağlık
kalibrasyonu LoFTR verisinde de aynı çıkıyor (kare bazında %93,7).

## Faz 21 — Sağlık çıktısı: bildirilen belirsizliğin kalibrasyonu (2026-11-29)

Otopilot konumu ne kadar güveneceğini bilmeden alırsa ya hep kabul eder ya hep
reddeder. `src/health.py` her karede bir sigma (m) ve "güvenilir" bayrağı
üretiyor:

    sigma = sqrt((a * sigma_pf)^2 + b^2 + (c * d)^2)

`sigma_pf` süzgeç kovaryansının büyük ekseni; `d` son kabul edilen eşlemeden
bu yana odometriyle katedilen yol (odometri tutmayan karede, süzgecin yaptığı
gibi son adım tekrar sayılır). Bayrak: sigma > 50 m ya da 10 karedir eşleme
yok. İkisi de canlıda elde olan büyüklükler.

`20_multiflight` artık kare başına kovaryansı, ölçüm bayrağını ve odometriyi
kaydediyor. `scripts/42_saglik.py` katsayıları bir uçuşu dışarıda bırakarak
(kalan 9 uçuşta kapsama ≥ %92 olan en dar sigma) seçiyor ve dışarıdaki uçuşta
ölçüyor. XFeat+LighterGlue, 10 uçuş (`results/42_saglik.json`,
`figures/42_saglik.png`):

| uçuş | 01 | 02 | 03 | 04 | 05 | 06 | 08 | 09 | 10 | 11 |
|---|---|---|---|---|---|---|---|---|---|---|
| ham süzgeç, 2σ kapsama | 79 | 68 | 91 | 89 | 87 | 62 | 63 | 88 | 40 | 62 |
| kalibre, 2σ kapsama (LOFO) | 95 | 99 | 98 | 97 | 98 | **67** | 97 | 95 | 99 | **71** |
| medyan σ (m) | 23 | 107 | 12 | 22 | 26 | 17 | 357 | 13 | 319 | 16 |

Ham süzgeç kendini olduğundan emin gösteriyor (10 uçuşun 9'unda 2σ, hatanın
%90'ını kapsamıyor). Kalibrasyondan sonra kare bazında kapsama %93,2, uçuş
ortalaması %91,6; başarısız uçuşlarda (08, 10) sigma kendiliğinden yüzlerce
metreye çıkıyor. Bayrak, hatası 50 m'yi aşan karelerin %93,9'unu yakalıyor,
hatası 20 m altındaki karelerin %7,5'ini boşuna işaretliyor. Tüm uçuşlarla
seçilen katsayılar a = 1, b = 2 m, c = 0,75.

Yol haritasının kontrolü ("10 uçuşta 2σ hatanın en az %90'ını kapsıyor")
toplamda tutuyor, uçuş bazında 06 ve 11'de tutmuyor.

**Uçuş 06'nın kuyruğu.** Kapsanmayan karelerin çoğu 103-125 arasında: süzgeç
843 iç noktalı güçlü bir eşlemeyle 354 m ötede. Bu karelerde, kayıtlı gerçek
konumdaki uydu kırpmasıyla doğrudan eşleme yapıldığında hiç iç nokta çıkmıyor
(kare 95-125; kare 60 ve 200'de aynı deneme 196 ve 759 iç nokta veriyor). Gözle
de drone karesi (tarla) ile kayıtlı konumdaki harita (yoğun köy) uyuşmuyor. Yani
bu kesitte büyük ihtimalle hatalı olan sistem değil, veri kümesinin konum
kaydı. Doğrulanmadı; karelerin hiçbiri sonuçtan çıkarılmadı. Uçuş 11'de
kapsanmayan ölçülmüş karelerin medyan hatası 33 m; orada sigma biraz dar.

## Faz 22 — Canlı arayüz ve uçuşa özgü sabitler (2026-11-29)

**LiveLocalizer (yol haritası 1.2).** `src/live.py`:
`push(kare_bgr, {"yaw", "pitch", "roll", "height"}, t)` bir sözlük döndürüyor:
`lat, lon, north, east, cov (2x2), saglik {sigma_m, guvenilir, ...}`. Önbellek
yok; kuzey-yukarı çevirme, SIFT odometrisi (duruş düzeltmesiyle), DINOv2
gömmesi, eşleme ve süzgeç içeride. Eşleme `AsyncLocalizer` ile ayrı iş
parçacığında; `sync=True` her kareyi bekler. Varsayılan eşleştirici
XFeat+LighterGlue, `matcher="loftr"` ile eskisi. `41_gercek_zaman` artık
yalnızca kareyi okuyup `push` ediyor.

Kontrol: `41 --sync` (LoFTR) `LiveLocalizer` üzerinden medyan 6,21 m, %90
14,54 m, yani taban birebir. `tests/test_live.py` ham JPEG'den ilk 150 karede
medyan ≤ 9 m istiyor, geçiyor. Bu koşuların süre sayıları makine
kullanımdayken alındı (tarayıcı, oyun başlatıcısı açık); kullanılmadı,
`results/41_*.json` sabahki boş makine ölçümleri olarak kaldı.

**Sağlık modeli ikiye ayrıldı.** Asenkron hatta yayınlanan konum son eşlemenin
hep 1-2 kare önünde; tek katsayılı modelde bu, 95 m'lik adımlarla sigmayı
70 m'ye çıkarıp her kareyi "güvenilmez" yapıyordu. Artık son eşlemeden beri
odometriyle geçilen yol (`c_vo`) ve odometri tutmadığı için ölü hesapla
geçilen yol (`c_dr`) ayrı. Kalibrasyon (`42_saglik`, LOFO) bunları 0,3 ve 1,5
seçiyor; kare bazında kapsama %93,0, 06 ve 11 yine %68. Senkron veride
eşlemesiz kareler yalnızca zor bölgelerde oluşuyor, odometri de oralarda kötü;
o yüzden `c_vo` büyük çıkıyor. Asenkron hattaki "eşleştirici meşgul" karelerini
temsil etmiyor. Doğru kalibrasyon için birden çok uçuşta asenkron oynatma
gerekiyor (yapılmadı).

**Uçuşa özgü sabitler (yol haritası 1.3).** `src/sequential.py`:

- `expected_step_m=96`: hiç kullanılmıyordu, kaldırıldı.
- `last_speed=96`: ölü hesabın başlangıç hızıydı (uçuş 03'ün adımı). Artık 0;
  hız yalnızca odometriden öğreniliyor. Öğrenme eşiği 5 m'den 1 m'ye indi
  (yavaş ya da yüksek hızlı kamerada adım 5 m'nin altında kalabilir).
- `expected_scale=0.75`: uçuşa değil kırpma ayarına bağlı, artık
  `query_m / crop_m` (300 / 400) olarak hesaplanıyor.

Zaman damgasından m/s cinsinden hız denendi, bırakıldı: bu veri kümesinde
kamera mesafeye göre tetikleniyor (adım uzunluğunun değişkenlik katsayısı %1-2,
uçuş 05 hariç), zaman damgaları 1 sn çözünürlükte ve adımla ilişkisiz
(korelasyon 0,01-0,09). Kare başına adım modeli sabit hızlı bir kamerada da
doğru.

7 başarılı uçuş, XFeat+LighterGlue (`20_multiflight_xfeatlg_13.json`),
medyan hata (m):

| uçuş | 01 | 03 | 04 | 05 | 06 | 09 | 11 |
|---|---|---|---|---|---|---|---|
| önce | 20,30 | 8,61 | 14,29 | 15,27 | 18,66 | 11,48 | 23,47 |
| sabitsiz | 20,30 | 8,53 | 14,29 | 15,27 | 18,66 | 11,48 | 23,31 |
| her 2. kare | 32,25 | 12,30 | 16,66 | 19,52 | 25,02 | 12,75 | 42,66 |

Sabitlerin kaldırılması sonucu değiştirmiyor (koşul ≤ %10 kötü, tutuyor).
Kare atlatmada sistem çökmüyor (kapsama %98-100), ama %90 hata 03'te 20 m'den
465 m'ye çıkıyor. Sebep sabitler değil odometri: 300 m'lik kırpmada 190 m'lik
adım örtüşmeyi %37'ye düşürüyor, odometri karelerin %95'i yerine %50'sinde
tutuyor (05, 09, 11 gibi yüksek irtifalı uçuşlarda %87-89). Gerçek 2 Hz
kamerada adım ~9 m olacağı için bu durum orada oluşmaz; yine de odometriyi
daha geniş bir kırpmada yapmak kare atlamaya karşı doğrudan çözüm olur.

## Faz 23 — Odometri penceresi: denendi, elendi (2026-11-29)

Faz 22'de her 2. karede odometri tutması %95'ten %50'ye düşmüştü. Hipotez:
300 m'lik kırpma dar, genişletilirse örtüşme kalır; ayrıca döndürmeden kalan
siyah köşelerin kenarı SIFT'i yanıltıyor olabilir. `scripts/43_odometri_pencere.py`
yalnızca odometriyi ölçüyor (süzgeç yok), 7 uçuş, uçuş başına ilk 300 kare
(`results/43_odometri_pencere.json`). 7 uçuş ortalaması:

| ayar | her kare: tutma / adım hatası | her 2. kare: tutma / adım hatası |
|---|---|---|
| 300 m (şimdiki) | %92,3 / 23,9 m | %64,6 / 33,5 m |
| 300 m + köşe maskesi | %92,2 / 24,6 m | %64,8 / 32,0 m |
| 600 m + köşe maskesi | %85,2 / 27,3 m | %52,8 / 35,2 m |

Maske etkisiz, geniş kırpma kötü. Darboğaz pencere değil, İHA'nın kendi görüş
alanı: uçuş 03'te karenin kısa kenarı ~303 m, uçuş 06'da ~266 m. 190 m'lik
adımda gerçek örtüşme zaten az; 600 m'lik kırpma yalnızca siyah alan ve yarı
çözünürlük ekliyor (06'da her karede bile %94 → %51). Kare atlatmadaki kayıp
veri kümesinin seyrek çekiminden geliyor (kare başına ~95 m, görüş alanının
üçte biri); 1-2 Hz bir kamerada örtüşme %95'in üstünde. Şimdiki ayar kalıyor.

## Faz 24 — Sağlık kalibrasyonu asenkron benzeri veriyle (2026-11-29)

Faz 22'deki eksik: kalibrasyon yalnızca senkron koşudan, orada eşlemesiz kare
yalnızca zor bölgelerde oluşuyor. Asenkron hatta ise eşleştirici meşgulken
gelen kareler odometriyle sağlam geçiliyor. Bunu makine hızından bağımsız
üretmek için `20_multiflight --esleme-araligi M`: eşleme yalnızca her M.
karede, aradaki kareler `realtime.py`'deki gibi `predict` + `skip`. 10 uçuş,
M = 2 ve 4 (`20_multiflight_xfeatlg_m{2,4}.json`).

Yan bulgu: bu veride eşlemenin seyrekleşmesi pahalı. M = 2'de medyan hata 03'te
8,6 → 11,5 m, 01'de 20,3 → 30,0 m, 11'de 23,5 → 35,3 m; M = 4'te 03 16,5 m,
02 ve 08 dağılıyor. Kareler arası ~95 m olduğu için iki eşleme arası 190-380 m
odometriyle gidiliyor; gerçek 2 Hz kamerada bu mesafe 9-18 m.

`42_saglik` artık birden çok koşuyu uçuş bazında birleştiriyor; seçim hedefi
(eğitim uçuşlarında kapsama) %92'den %94'e çekildi, ölçüm yine dışarıda kalan
uçuşta. Senkron + M2 + M4 (`results/42_saglik_karma.json`):

| | kare bazında 2σ kapsama | uçuş ort. | en düşük | >50 m yakalama | ≤20 m boşuna bayrak |
|---|---|---|---|---|---|
| yalnız senkron | %94,9 | %93,3 | %71,1 (06) | %94,8 | %7,1 |
| karma | %94,8 | %93,9 | %73,0 (06) | %94,8 | %15,2 |

Karma veride `c_vo` her dışarıda-bırakma katında 0,2 çıkıyor (senkronda
0,3-0,75 arası oynuyordu); varsayılanlar artık karma katsayılar: a = 1,
b = 16 m, c_vo = 0,2, c_dr = 1,5. Bedeli taban sigmanın 16 m olması ve 20 m
altındaki karelerin %15'inin boşuna işaretlenmesi. Uçuş bazında 06 (%73) ve
11 (%88) hâlâ %90'ın altında.

## Faz 25 — Uçuş öncesi uygunluk: haritadan eşleme tahmini (2026-11-29)

Yol haritası 3.1: eşleme oranı uçuş verisi olmadan, yalnızca harita ve rotadan
tahmin edilebilir mi? `scripts/44_uygunluk.py`: rota üzerindeki her noktada
400 m'lik uydu kırpmasından doku öznitelikleri (Sobel, Laplace, kenar, köşe,
entropi, düz alan oranı, bitki örtüsü oranı). Hedef yalnızca değerlendirme
için gerçek karelerden: kare, gerçek konumdaki kırpmayla XFeat+LighterGlue ile
eşlenince ≥ 40 iç nokta. 25 karelik kesimler, 10 uçuş, 263 kesim; ridge
regresyon, bir uçuş dışarıda (`results/44_uygunluk.json`,
`figures/44_uygunluk.png`).

- Kesim bazında Spearman ρ = **0,47** (kontrol ≥ 0,6, **tutmuyor**).
- Uçuş bazında ρ = 0,71: 08'i %53 tahmin ediyor (ölçülen %53), 03 ve 04'ü
  %90-94 (ölçülen %99).
- "Riskli" demesi güvenilir, ama az şey yakalıyor: tahmin < 0,4 olan 15
  kesimin %93'ü gerçekten kötü (ölçülen < 0,5), fakat kötü kesimlerin yalnızca
  %23'ü bunlar.

Tek öznitelikler ters yönde: doku arttıkça eşleme kötüleşiyor (Laplace
ρ = −0,43, köşe −0,37, bitki örtüsü −0,33). Bol ince doku tarla ve bitki
örtüsünden geliyor, onlar da mevsimle değişiyor. Haritanın DINOv2 gömmeleri
(PCA 4-32 bileşen, tek başına ya da el özniteliklerle) de denendi; 24 ayarın en
iyisi ρ = 0,50, yani anlamlı bir kazanç yok. Kalan belirsizliğin büyük kısmı
muhtemelen harita ile uçuş arasındaki zaman/mevsim farkı ve bu haritanın
kendisinden okunamıyor. Harita çekim tarihi ile planlanan uçuş tarihi
arasındaki farkı bir öznitelik olarak eklemek mantıklı ama bu veri kümesinde
haritaların tarihi yok `[doğrulanmadı]`.

## Faz 26 — Veri kümesinde konum kaydı hatası (uçuş 06) ve Aşama 1'in kapanışı (2026-11-29)

Faz 21'de uçuş 06'nın kare 95-125'inde şüphelenilen durum kanıtlandı. Gerçek
konum (veri kümesinin GPS kaydı) **kare 92-183 arasında ~360 m kaymış**:

- Kayıtta üç sıçrama var: kare 92'de 1884 m, kare 98'de 1387 m, kare 184'te
  377 m (adım normalde ~60 m). Kare 92'de zaman damgası +356 sn'den −1854 sn'ye
  geri atlıyor. Odometri aynı karelerde normal 40-90 m'lik adımlar görüyor.
- Kayıtlı konumdaki uydu kırpması kare 92-183'te karelerle **hiç** eşleşmiyor
  (84/84 karede 0 iç nokta); bu aralığın dışında 12 karenin 10-12'sinde
  eşleşiyor (`results/44_uygunluk_06.npz`, 3.1'in hedef verisi).
- Sistemin hatası tam bu aralıkta sabit ~355 m, dışında 6-15 m; kayıt kare
  184'te düzelince sistem hatası da 10 m'ye iniyor.

Diğer uçuşlarda iki sıçrama daha var ama kayıt hatası değiller: uçuş 05 kare
51'de 360 m (kayıtlı konum her iki tarafta da haritayla eşleşiyor; kayıtta
kare boşluğu var, sistem iki-üç karede toparlanıyor) ve uçuş 11 kare 2'de
4,9 km (ilk iki kare başka yerden; süzgeç ilk karenin konumuyla başladığı için
ilk ~10 karede 4,8 km hata). Sonuç tablolarında bütün kareler olduğu gibi
duruyor; aşağıdaki "hariç" sayıları duyarlılık için.

Uçuş 06, kare 92-183 hariç:

| | medyan (m) | %90 (m) | 2σ kapsama |
|---|---|---|---|
| LoFTR, tüm kareler | 15,15 | 362,0 | |
| LoFTR, hariç | 11,04 | 148,1 | |
| XFeat+LG, tüm kareler | 18,66 | 372,9 | %70,8 |
| XFeat+LG, hariç | 12,85 | 195,4 | %91,4 |

**Aşama 1 kapanışı (karar ve gerekçesi):**

- 1.5 bitti: XFeat+LighterGlue başarılı 7 uçuşun 6'sında LoFTR'a eşit ya da
  daha iyi; 06'da hatalı kesim hariç %16 kötü (koşul %15, sınırda). Eşleştirici
  4 kat hızlı ve 2 Hz gecikme hedefini (p95 ≤ 200 ms) tutturan tek seçenek;
  başarısız uçuşlarda büyük kazanç (08: 637 → 62 m).
- 1.6 bitti: kalibre 2σ 10 uçuşun toplamında %94,8; uçuş bazında 06 hatalı kesim
  hariç %91,4, %90'ın altında kalan tek uçuş 11 (%88).

## Faz 27 — Simülasyon: Windows SITL ve konum yolunun seçimi (2026-11-29)

Yol haritası 2.1'in tam hali (WSL2 + Gazebo) yönetici izni ve yeniden başlatma
istiyor. Kamerasız kısmı beklemesin diye ArduPilot'un Windows için derlenmiş
SITL'i kullanıldı (Mission Planner'ın indirdiği ArduCopter, kararlı sürüm,
commit 4197ced). Sistem kurulumu yok: `D:\GeoAnchorData\sitl\copter` altına
indirilen exe + Cygwin DLL'leri, `.venv`'e `pymavlink` 2.4.50. Dosya `.elf`
adıyla geliyor ama Windows PE; `.exe` kopyasıyla çalışıyor.

**2.1b — GPS'li görev** (`sitl/01_gps_gorev.py`, `results/sitl_01_gps_gorev.json`):
uçuş 03'ün ilk karesinde kalkış, 120 m'de 600 m kenarlı kare, RTL, iniş.
5/5 görev noktası, evden 0,03 m uzağa indi ve motorları kapattı.

**2.2 — GeoAnchor konumu hangi yoldan?** (`sitl/02_konum_yolu.py`). Simüle GPS
hiç yok; konum = SITL'in gerçek konumu + 0,2 s gecikme + σ 10 m Gauss gürültü
(GeoAnchor'ın canlı yolundaki medyan hatanın ölçeği). Aynı kare görev.

| | GPS_INPUT (GPS1_TYPE=14) | VISION_POSITION_ESTIMATE (VISO_TYPE=1) |
|---|---|---|
| görev | 5/5, indi ve disarm | 4/4 + RTL, yere değdi ama 15 dk içinde disarm olmadı |
| hazırlık | iki parametre (aşağıda) | EKF kökeni SET_GPS_GLOBAL_ORIGIN ile; ilk gönderimler düşüyor, onay gelene kadar yinelemek gerekti |
| uçuşta | olay yok | EKF şeritleri (lane) dört kez yer değiştirdi |
| `results/` | `sitl_02_gps_input_s10.json` | `sitl_02_vision_s10.json` |

Seçim: **GPS_INPUT**. GeoAnchor zaten mutlak enlem/boylam üretiyor; bu yol
köken istemiyor ve otopilotun olağan GPS yedekleme mantığıyla (GPS_AUTO_SWITCH)
çalışıyor, yani GPS kesilince kaynak değiştirmek için ek komut gerekmiyor.
Ölçülen iki koşul:

- ArduPilot GPS'i, güncellemeler arası ortalama süre 215 ms altında değilse
  "not healthy" sayıyor (AP_GPS::is_healthy). GeoAnchor'ın 2 Hz çıktısı
  doğrudan gönderilince araç arm edilemedi (`sitl_02_gps_input_s10_2hz.json`).
  Köprü ölçümü 2 Hz'de yeniliyor, son ölçümü hızla ileri iterek 10 Hz gönderiyor.
- EKF, hAcc'si ~5 m üstündeki GPS'i başlangıçta reddediyor ("AHRS: waiting for
  home"). Doğruluğu küçük göstermek yerine `EK3_CHECK_SCALE` 500'e çıkarıldı;
  hAcc dürüstçe σ olarak gönderiliyor.

Sınır: bu testte hız gürültüsüz verildi, EKF hatası bu yüzden iyimser (medyan
~1 m). Bu sayı yalnızca yol seçimi için; doğruluk iddiası değil. Doğruluk 2.4a'da
gerçek hata dizisiyle ölçülüyor. Gelecek adım için `scripts/20_multiflight.py`
artık işaretli hatayı da (`err_ne`) kaydediyor; uçuş 03, 09, 05 yeniden koşuldu
(`20_multiflight_xfeatlg_ne.json`), sonuç önceki koşuyla aynı (03: 8,61 → 8,53 m
medyan; 09 ve 05 birebir).

## Faz 28 — GPS görev ortasında kesiliyor: GeoAnchor'la görev (2026-11-29)

`sitl/03_gps_kesintisi.py`. Kamera simülasyonu yok; GeoAnchor'ın çıktısı yerine
gerçek uçuşlarda ölçülmüş hata dizisi oynatılıyor: XFeat+LighterGlue koşusunun
işaretli (kuzey, doğu) hatası ve sağlık modelinin σ'sı, SITL'de uçulan yola göre
(`20_flight_<uçuş>_xfeatlg_ne.npz`). GPS1 = SITL'in GPS'i, GPS2 = GeoAnchor
(GPS_INPUT, hAcc = σ, daha az uydu). 1 km kuzeye uçulunca GPS1 kapatılıyor
(SIM_GPS1_ENABLE=0); sonra 3 ayaklı 2 km tarama, RTL, iniş; 15 m/s, 120 m.
Başarı: bütün görev noktaları ve gerçek eve ≤ 30 m iniş.

Önce hızın nasıl verileceği belirleyici çıktı. Aynı rota (uçuş 03 dizisi):

| GeoAnchor'ın verdiği hız | sonuç | `results/` |
|---|---|---|
| kusursuz (SITL'in gerçek hızı) | başarılı, eve 13 m; oynatılan hata 300 m'yi aşsa da EKF hatası ≤ 56 m | `sitl_03_kusursuz_hiz/` |
| hiç (yatay hız yok sayılıyor) | GPS kesildikten 3 sn sonra EKF failsafe, olduğu yere indi (eve 984 m) | `sitl_03_03_hizsiz.json` |
| gürültülü, her 0,5 sn bağımsız (σ = %5·|v|) | ilk köşede "GPS Glitch or Compass error", yönelim sıfırlandı, failsafe (eve 2141 m) | `sitl_03_03_hizbeyaz.json` |
| gürültülü, zamanla ilişkili (σ = %5·|v|, AR(1) τ 20 sn) | aşağıda | |

Kusursuz hız iyimser: EKF tutarsız konumları reddedip hatasız hızla ilerliyor ve
GeoAnchor'ın sıçramalarını gizliyor. Hızsız ve beyaz gürültülü hız iki yönden
kötümser. Son satır odometri hızına en yakın model: odometri kayması yolun
~%4'ü (03: 2,8 km / 74 km) ve hatası yavaş değişen ölçek/yön sapması. Asıl
sonuçlar bu modelle:

| rota (oynatılan dizi) | uçulan pencerede oynatılan hata medyan / p95 | görev | eve iniş | kesinti sonrası EKF hatası medyan / p95 / max |
|---|---|---|---|---|
| uçuş 03, %30'dan | 10 / 306 m | 7/7 | **12,5 m** | 17,9 / 36,9 / 60,2 m |
| uçuş 09, %30'dan | 9 / 333 m | 7/7 | **17,2 m** | 17,1 / 99,8 / 111,3 m |
| uçuş 09, %20'den | 11 / 29 m | 1/7 | EKF failsafe, 1379 m | 10,5 / 33,2 / 57,2 m |
| GeoAnchor yok | — | 1/7 | EKF failsafe, 1018 m | — |

GeoAnchor yokken otopilot GPS kesildikten 8 sn sonra failsafe'e geçip olduğu
yere iniyor. GeoAnchor'la iki rotada 9,5 km GPS'siz görev tamamlanıp eve 12-17 m
yakına iniliyor. 2.5'in kontrolü (3 rotanın en az 2'sinde eve ≤ 30 m) bu haliyle
tutuyor, ama dürüst okuma şu:

- Üçüncü rotada GeoAnchor hatası sakindi (doğuya sabit ~26 m, σ 18 m). Failsafe'i
  konum değil hız tetikledi: 212. sn'de "GPS Glitch or Compass error", 216'da acil
  yönelim sıfırlaması, 228'de "EKF variance". Aynı hız modeli diğer iki rotada
  sorun çıkarmadı; yani sonuç rastlantıya ve hız kalitesine duyarlı.
- Her rota bir kez koşuldu (tek tohum). "3'te 2" bir oran değil, bir gözlem.
- Simüle IMU neredeyse kusursuz; gerçek IMU ile EKF'nin sıçramaları reddetme payı
  daha dar olur.
- Zayıf rotada sağlık bayrağının otopilotu failsafe'e geçirmesi (2.5'in ikinci
  koşulu) henüz bağlanmadı; burada failsafe'i EKF'nin kendisi verdi.

Sıradaki: (1) hızı gerçek odometri adımlarından üret (npz'de `odo_dn/de` var,
yerdeki karşılığıyla farkı hız hatasının ölçülmüş dizisi); (2) her rotayı 5 tohumla
koş; (3) sağlık bayrağı → GPS_INPUT fix_type 0 ya da hAcc büyütme ile otopilota
bildirilsin, failsafe davranışı ölçülsün.

## Faz 29 — Ölçülmüş odometri hızı, 5 başlangıç penceresi, sağlık bayrağı (2026-11-30)

Faz 28'in üç maddesi koşuldu. Düzen aynı (rota, GPS1 kesintisi, 30 m başarı
eşiği). Değişen tek şey hızın hatası: AR(1) varsayımı yerine uçuşun gerçek
odometri hatası, `(odometri adımı − gerçek adım) / Δt` (`--hiz olcum`).
Kareler 5-7 sn arayla, hata medyanı 2,4-2,6 m/s, σ (%68'lik) 3,3-3,6 m/s; kare
kare neredeyse bağımsız. Faz 28'in %5·|v| varsayımının ~3 katı.

**Hız nasıl verilir.** İlk sürümde her karenin hatası bir sonraki kareye kadar
sabit tutuldu, yani gönderilen hız ~6 sn'de bir 2-4 m/s basamak yapıyordu. İki
rotada da GPS kesilir kesilmez "GPS Glitch or Compass error", 1-2 sn sonra
"EKF variance" ve Land geldi (03: eve 973 m, 09: 1043 m). Konum bozulmamıştı
(EKF hatası 3-7 m); failsafe'i hızın IMU ile çelişmesi tetikledi, Faz 28'deki
beyaz gürültü bulgusunun aynısı. sAcc'yi 8 kat büyütmek (her kare 10 Hz'de ~65
kez tekrarlandığı için) sonucu değiştirmedi. Bu üç koşunun json'ı aşağıdakilerin
üstüne yazıldı; sayılar konsol çıktısından. Sonrasında karenin ortalama hız
hatası adımın orta noktasına konuyor ve uçulan mesafeye göre doğrusal
aradeğerleniyor; odometri tutmayan kareler atlanıyor. Gerçek bir uygulama da
5-7 sn'lik ölçümleri böyle düzgünleştirmek zorunda.

**5 başlangıç penceresi** (dizi deterministik; "tohum" = oynatmanın başladığı
kare oranı `--bas`). Görev sütunu ulaşılan nokta / 7 (6 görev noktası + RTL):

| pencere | uçuş 03: görev, eve iniş | uçuş 09: görev, eve iniş |
|---|---|---|
| %10 | 3/7, failsafe 385. sn, 2181 m | 5/7, failsafe 737. sn, 1918 m |
| %20 | 1/7, failsafe 107. sn, 1049 m | 7/7, failsafe yok, **321 m** |
| %30 | 5/7, failsafe 754. sn, 2072 m | 7/7, failsafe yok, **30,1 m** |
| %40 | 1/7, failsafe 125. sn, 1047 m | 1/7, failsafe 107. sn, 985 m |
| %50 | 6/7, RTL'de failsafe 1107. sn, 224 m | 3/7, failsafe 554. sn, 1439 m |

Oynatılan konum hatası medyanı 03'te 8 m, 09'da 12 m; pencereler arasında
neredeyse aynı. `results/sitl_03_<uçuş>[_bas<oran>]_hizolcum.json`.

Okuma:

- 10 koşunun hiçbiri 30 m ölçütünü tutmuyor. En iyisi 09 %30: 7/7, eve 30,1 m,
  eşiğin 10 cm üstünde. Faz 28'deki "3'te 2", %5 hız varsayımına dayanıyordu;
  ölçülmüş hızla tutmuyor.
- 10 koşunun 8'inde son EKF varyans failsafe'i, ve bunların 3'ü GPS kesildikten
  1-20 sn sonra. Konum hatası değil hız belirleyici: aynı konum dizisiyle hem
  ilk saniyede hem 750. saniyede düşebiliyor.
- Failsafe gelmeyen iki koşuda (09 %20, %30) görev tamamlanıyor; %20'de eve
  321 m, yani EKF RTL sırasında kaymış (kesinti sonrası EKF hatası p95 316 m).
- Hız düzgünleştirmesi tek bir seçenekle (doğrusal aradeğerleme) denendi. Daha
  uzun pencere ya da Kalman'la düzgünleştirme denenmedi.

**Sağlık bayrağı → fix_type 0** (`--saglik bayrak`, %30 penceresi). Güvenilmez
karelerde GPS_INPUT fix_type 0 gönderiliyor (03'te karelerin %6'sı, 09'da %17'si):

| rota | yalnız hAcc = σ | bayrak |
|---|---|---|
| 03 | 5/7, failsafe 754. sn, 2072 m | 3/7, failsafe 472. sn, 1714 m |
| 09 | 7/7, 30,1 m | 1/7, failsafe 272. sn, 1760 m |

Bayrak iki rotada da işi kötüleştiriyor. fix_type 0 gelince GPS2 de kayboluyor,
GPS1 zaten yok; EKF birkaç saniye ölü hesapla gidip failsafe'e düşüyor.
Bayrak 2.5'in istediği "otopilot failsafe'e geçsin" davranışını üretiyor ama
çok erken: tek tek güvenilmez kareler için tüm görevi bitiriyor. Daha uygun
yol, tek karede hAcc'yi büyütmek, fix_type 0'ı yalnız art arda N güvenilmez
karede vermek; bu denenmedi.

Sıradaki: (1) hız düzgünleştirmesini kuvvetlendirmek (daha uzun pencere ya da
odometriyi IMU'dan ayrı bir filtreyle birleştirmek) ve aynı 10 koşuyu
tekrarlamak; (2) bayrak için "art arda N kare" kuralı; (3) Faz 28 sonuçlarının
AR(1) hızla aynı 5 pencerede tekrarı (karşılaştırmayı eşitlemek için).

## Faz 30 — Hız düzgünleştirmesi, art arda N kare bayrak, AR(1) ile eşit karşılaştırma (2026-12-01)

Faz 29'un üç maddesi koşuldu. Düzen aynı: 03 ve 09 rotaları × 5 başlangıç
penceresi, başarı = bütün görev noktaları, disarm ve gerçek eve ≤ 30 m.

**Hızı 30 sn kayan ortalamayla vermek** (`--hiz-pencere 30`). Kare i'nin hızı veri
zamanında ±15 sn içindeki odometri hızlarının ortalaması; hata = bu ortalama −
karenin gerçek hızı, yani düzgünleştirmenin gecikme hatası da içinde. Hız hatası
medyanı 2,4-2,6 m/s'den 2,0-2,7 m/s'ye, σ 03'te 3,6'dan 3,5'e, 09'da 3,3'ten
2,5 m/s'ye iniyor. Görev sütunu ulaşılan nokta / 7:

| pencere | uçuş 03: görev, eve iniş | uçuş 09: görev, eve iniş |
|---|---|---|
| %10 | 1/7, failsafe 192. sn, 1270 m | 3/7, failsafe 553. sn, 1352 m |
| %20 | 3/7, failsafe 404. sn, 2179 m | 6/7, failsafe 1091. sn, 509 m |
| %30 | 4/7, failsafe 574. sn, 1532 m | 1/7, failsafe 280. sn, 1669 m |
| %40 | 1/7, failsafe 107. sn, 1066 m | 5/7, failsafe 850. sn, 2566 m |
| %50 | 6/7, failsafe 945. sn, 1415 m | 6/7 + RTL, failsafe yok, eve 14,3 m'de yere değdi, disarm yok |

`results/sitl_03_<uçuş>[_bas<oran>]_hizolcum_p30.json`. 0/10 başarılı, 9'unda
EKF varyans failsafe'i. Aradeğerlemeye (Faz 29) göre iyileşme yok: hatanın
gürültü kısmı azalıyor, gecikme kısmı ekleniyor; dönüşlerde 15 sn geriden gelen
hız IMU ile çelişiyor.

**Bayrak, art arda 3 güvenilmez karede** (`--saglik bayrak --bayrak-n 3`, %30
penceresi, aradeğerli ölçülmüş hız). fix_type 0 alan kare oranı 03'te %6'dan
%4'e, 09'da %17'den %11'e iniyor:

| rota | yalnız hAcc = σ | bayrak, N = 1 | bayrak, N = 3 |
|---|---|---|---|
| 03 | 5/7, failsafe 754. sn, 2072 m | 3/7, failsafe 472. sn, 1714 m | 4/7, failsafe 631. sn, 1894 m |
| 09 | 7/7, 30,1 m | 1/7, failsafe 272. sn, 1760 m | 1/7, failsafe 312. sn, 1932 m |

N = 3 de bayraksızdan kötü. fix_type 0'ın her verilişi GPS2'yi düşürüyor; bu
düzende onu sürdürebilecek başka konum kaynağı olmadığı için N'nin büyüklüğü
sonucu kurtarmıyor, yalnız erteliyor.

**AR(1) hız (σ = %5·|v|, τ 20 sn) aynı 5 pencerede**, Faz 28 karşılaştırmasını
eşitlemek için:

| pencere | uçuş 03: görev, eve iniş | uçuş 09: görev, eve iniş |
|---|---|---|
| %10 | 6/7 + RTL, eve 9,4 m'de yere değdi, disarm yok | 7/7, **27,7 m** |
| %20 | 6/7 + RTL, 11,8 m'de yere değdi, disarm yok | 1/7, failsafe 228. sn, 1379 m |
| %30 | 7/7, **12,5 m** | 7/7, **17,2 m** |
| %40 | 6/7 + RTL, 7,1 m'de yere değdi, disarm yok | 6/7 + RTL, 19,9 m'de yere değdi, disarm yok |
| %50 | 7/7, **11,3 m** | 7/7, **15,6 m** |

`results/sitl_03_<uçuş>[_bas<oran>].json`. Katı ölçütle 5/10. Disarm olmayan 4
koşuda araç RTL'yi bitirip ~0,5 m/s ile eve 7-20 m'de yere değiyor (STATUSTEXT
"SIM Hit ground", 1188-1192. sn), ama ölçüm döngüsünün 1800 sn sınırına kadar
geçen ~600 sn'de disarm olmuyor. Yere değme ölçütüyle 9/10. Disarm'ın neden
gelmediği incelenmedi; iniş algılayıcısı EKF'nin dikey ya da yatay hızını
durgun görmüyor olabilir. Ölçülmüş hızın 30 sn ortalamalı %50 koşusunda da aynı
şey var.

Okuma:

- Belirleyici olan konum hatası değil, hız hatası. Aynı konum dizileriyle hız
  hatası %5·|v| (≈ 0,75 m/s, yavaş değişen) iken 10 koşunun 9'unda araç eve
  ≤ 30 m'ye dönüyor; ölçülmüş odometri hızıyla (2-2,5 m/s) aradeğerli 0/10,
  30 sn ortalamalı 1/10 (yere değme).
- Ölçülmüş hızı sonradan düzgünleştirmek ve sağlık bayrağını seyreltmek bu açığı
  kapatmıyor. 5-7 sn arayla gelen kare-kare odometri, EKF'ye hız olarak
  verilebilecek kalitede değil.
- AR(1)'deki tek düşüş (09 %20) Faz 28'de de vardı: konum hatası sakin, failsafe
  hızdan.
- Hâlâ tek tohum: pencereler deterministik dizinin farklı bölümleri, AR(1)
  gürültüsünün tohumu sabit.

Sıradaki: (1) failsafe'in kaynağını ayırmak: GPS_INPUT'ta hızı yok sayılan
alan olarak göndermek (yalnız konum) ve hız sAcc'sini kare kare ölçülen hataya
göre vermek; (2) RTL sonrası disarm olmamasının nedeni; (3) 2.1 tam yol (WSL +
Gazebo) için onay.

## Faz 31 — Failsafe'in kökü: EKF hız inovasyonu; EK3_VEL_I_GATE 1000 (2026-12-01)

`sitl/03_gps_kesintisi.py` artık EKF_STATUS_REPORT'u kaydediyor (hız / yatay
konum / dikey konum / pusula varyans oranları, bayraklar; npz'de `ekf_durum`,
JSON'da `ekf_varyans_max`). Failsafe varsa pencere failsafe öncesi son 10 sn,
yoksa kesinti sonrası tümü.

**Kök.** Ölçülmüş hızla 03 %40 (kapı 500, `results/sitl_03_03_bas0.4_hizolcum_ekfdurum.json`):
failsafe 125. sn'de, öncesindeki 10 sn'de hız oranı ≥ 1,6 (= 2 × FS_EKF_THRESH),
konum ve pusula oranları düşük. Failsafe'i tek başına hız inovasyonu tetikliyor.

**Kapıyı genişletmek (`--vel-gate 1000`, EK3_VEL_I_GATE 500 → 1000)**, ölçülmüş
aradeğerli hız, 5 pencere:

| pencere | uçuş 03 | uçuş 09 |
|---|---|---|
| %10 | 3/7, failsafe 396. sn, 2211 m (hız oranı 1,68) | 6/7 + RTL, 31,8 m'de yere değdi, disarm yok |
| %20 | 6/7 + RTL, 27,0 m'de yere değdi, disarm yok | 7/7, 318 m |
| %30 | 6/7 + RTL, 12,4 m'de yere değdi, disarm yok | 7/7, 31,6 m |
| %40 | 7/7, **4,7 m** | 6/7 + RTL, 42,4 m'de yere değdi, disarm yok |
| %50 | geçersiz (aşağıda) | 7/7, **4,5 m** |

`results/sitl_03_<uçuş>[_bas<oran>]_hizolcum_vg1000.json` (%30 dosya adında
`bas` yok). 03 %50 geçersiz: araç ilk görev noktasına (GPS hâlâ açık) ancak
1327. sn'de vardı, GPS kesintiden sonra döngü sınırına yalnız ~470 sn kaldı.
Nedeni incelenmedi; ilk bacakta GPS1 + GPS2 birlikteyken takılmış.

Okuma:

- Failsafe 9 geçerli koşudan 1'inde (kapı 500'de ölçülmüş hızla 10'da 8).
  Kök doğru: kapı genişleyince EKF hız ölçümünü reddedip failsafe'e düşmüyor.
- Ama başarı gelmiyor: katı ölçütle 2/9 (Faz 29 aynı hızla 0/10, AR(1) %5 ile
  Faz 30'da 5/10). Eve ≤ 30 m yere değme 4/9, ≤ 45 m 7/9.
- Kesinti sonrası EKF hatası p95 çoğu koşuda 160-320 m: araç düşmüyor ama yolda
  yüzlerce metre sapıp sonra GeoAnchor konumuyla geri toparlanıyor. 09 %20'de
  toparlanma iniş öncesine yetişmedi (318 m).
- Kapı genişletmek bir ayar, çözüm değil: EKF kötü hız ölçümünü daha az
  reddettiği için konum sapıyor. Hız ölçümünün kendisi düzelmeden (ya da hiç
  verilmeden) katı ölçüt AR(1) düzeyine çıkmıyor.
- RTL sonrası disarm olmaması 4 koşuyu daha katı ölçütün dışında bırakıyor ve her
  koşuyu 1800 sn'ye uzatıyor. Faz 30'daki gibi; hâlâ incelenmedi.

Sıradaki: (1) disarm olmamasının nedeni; (2) GPS_INPUT'u hızsız göndermek
(hız alanı yok sayılan) ve kapı 500 ile denemek; (3) 03 %50'nin ilk bacakta
takılması; (4) 2.1 tam yol (WSL + Gazebo) için onay.

## Faz 32 — Disarm olmamasının kökü test düzeneğinde; duran araçta hız hatası (2026-12-01)

**Kök.** Faz 30-31'de birkaç koşu eve yakın yere değip hiç disarm olmuyordu.
SITL kayıtları (disarm olmayan 09 %40 ile olan 09 %50, kapı 1000): yerdeyken
istenen yatış ~27,5°, yunuslama ~15° (olan koşuda 0-4°). İniş algılayıcısı
"LAND_COMPLETE_MAYBE"de kalıyor, "LAND_COMPLETE"e geçmiyor: büyük açı isteği
sayacı sıfırlıyor. Açı isteğinin nedeni hız hatası modeli: hata uçulan yola
bağlı, araç durunca yol artmıyor ve hata son değerinde donuyor; AR(1)'de de
taban 0,5 m/s. EKF olmayan bir kaymayı düzeltmeye çalışıyor. Duran bir kamera
aynı kareyi görür, odometri ~0 verir; yani bu GeoAnchor'ın değil test
düzeneğinin hatası.

**Düzeltme** `--durgun 1.0` (`sitl/ortak.py`): gönderilen hız hatası
min(1, |v| / 1 m/s) ile ölçekleniyor. Varsayılan kapalı, önceki sonuçlar aynen
tekrarlanabilir. Bu yalnız inişi değil, aracın 1 m/s altına yavaşladığı her anı
(köşeler, kalkış, iniş) etkiliyor.

Ölçülmüş hız, kapı 1000, `--durgun 1.0`
(`results/sitl_03_<uçuş>[_bas<oran>]_hizolcum_vg1000_dur1.json`):

| pencere | uçuş 03 | uçuş 09 |
|---|---|---|
| %10 | 7/7, disarm, **2,5 m** | 7/7, disarm, **18,0 m** |
| %20 | 7/7, disarm, **14,8 m** | 7/7, disarm, 328,7 m |
| %30 | 7/7, disarm, **9,2 m** | 7/7, disarm, **16,0 m** |
| %40 | 7/7, disarm, **4,6 m** | 7/7, disarm, **18,2 m** |
| %50 | 7/7, disarm, **6,0 m** | 7/7, disarm, **9,3 m** |

10 koşunun 9'u katı ölçütü tutuyor (Faz 31'de aynı ayarla düzeltmesiz 2/10).
Tutmayan 09 %20: disarm var ama eve 328,7 m; Faz 31'de de 318 m'ydi. EKF RTL
sırasında kaymış, düzeltme bunu çözmüyor.

Okuma:

- Disarm sorunu tamamen kalktı: 10/10 disarm; 9'u eve ≤ 18,2 m.
- 03 %10 düzeltmesiz failsafe'e düşmüştü (396. sn, 2211 m); şimdi 2,5 m'de. Yani
  düzeltme yavaş anlardaki hız hatasını da kaldırıyor ve bu, sonucu
  değiştiriyor. Hız oranı bu koşuda yine 1,64'e çıktı ama failsafe gelmedi.
- EKF yine de yolda sapıyor: 7 koşunun 4'ünde kesinti sonrası EKF hatası p95
  200-270 m, sonra GeoAnchor konumuyla toparlanıyor. Eve iniş iyi; yoldaki
  doğruluk değil.
- Hâlâ tek tohum ve kapı 1000 (varsayılan 500 değil).

**03 %50'nin ilk bacakta takılması (Faz 31) altyapı arızası.** SITL kaydında
uçuş normal (ilk görev noktası kalkıştan ~105 sn sonra); ama simülasyon saati
ilk bacakta ~20 dk duvar saati boyunca durmuş, betik süreyi duvar saatiyle
ölçtüğü için GPS'i 1327. sn'de kesip sınıra takıldı. Paralel kopyada yeniden
koşuldu (düzeltmesiz, Faz 31 ayarı; dosyanın üstüne yazıldı): GPS 105. sn'de
kesildi, 6/7 + RTL, eve 13,3 m'de yere değdi, disarm yok. Faz 31 böylece 10
geçerli koşu: failsafe 1/10, katı 2/10, eve ≤ 30 m yere değme 5/10.

**Paralel koşu.** `--kopya N`: her SITL kopyası `D:\GeoAnchorData\sitl\copter\iN`
klasöründe kendi eeprom/parametre/log dosyalarıyla, portlar 10'ar kayarak.
5 kopya aynı anda koştu; dördü de ilk görev noktasına 105. sn'de vardı, yani
saat geri kalmadı. Bir kopya ~14 MB + betik ~100 MB RAM, işlemci %11.

Sıradaki: kalan 3 pencere + 03 %50 tekrarı; her rotada çok tohum (paralel);
kapı 500 + `--durgun` (kapı genişletmeye gerek kaldı mı?); hızsız GPS_INPUT.

## Faz 33 — Hızsız GPS_INPUT: EKF yalnız konum görünce 20 pencerede 17 başarı (2026-12-01)

Faz 29-32'nin ortak sonucu: darboğaz otopilota verilen hız. Faz 28'deki "hızsız"
deneme (kesintiden 3 sn sonra failsafe) adil değildi: GPS_INPUT'ta hız yok
sayılıyordu ama EKF'nin hız kaynağı hâlâ GPS'ti (EK3_SRC1_VELXY=3). Bu fazda
`--hizsiz`: GPS_INPUT'ta yatay hız yok sayılıyor **ve** EK3_SRC1_VELXY=0,
EK3_SRC1_VELZ=0. EKF hızı yalnız IMU ile konum farklarından çıkarıyor. Kapı
varsayılan (500).

**Önce bir test düzeneği hatası.** 16-18 SITL kopyası aynı anda koşunca simülasyon
saati duvar saatinin gerisinde kalıyor (ilk görev noktası 105 yerine 132. sn).
`KonumKaynagi` hızı "konum farkı / duvar saati" ile hesapladığı için gönderilen
hız o oranda düşük çıkıyordu (~%20, 15 m/s'de ~3 m/s sahte hata). İlk dalga bu
yüzden atıldı. Düzeltme (`sitl/ortak.py`): SYSTEM_TIME.time_boot_ms'den 5 sn
pencerede simülasyon/duvar oranı ölçülüyor; hız ve gecikme simülasyon saatine
çevriliyor. Oran sonuçta `sim_saat_orani_min` olarak kaydediliyor (18 kopyada en
düşük 5 sn pencere ~0,15). Kontrol: aynı ayarla 03 %30 9,2 → 9,0 m, 09 %30
16,0 → 19,6 m; düzeltilmiş betik önceki sonuçları yeniden üretiyor. Faz 32'nin
5 kopyalı koşuları gecikmesizdi (105. sn), onlar geçerli.

03 %25 penceresi hiç arm olmuyor (iki kopyada denendi): dizi 288 m hatayla
başlıyor, yerde GPS1-GPS2 tutarsızlığı arm öncesi kontrolde takılıyor. Yerine
%27 koşuldu.

Uçuş 03 ve 09, 10'ar başlangıç penceresi (%10-%55), `--hiz olcum --durgun 1`
(`results/sitl_03_<uçuş>[_bas<oran>]_hizolcum_...json`):

| GPS_INPUT'taki hız | EKF hız kapısı | katı başarı | failsafe |
|---|---|---|---|
| ölçülmüş odometri hızı | 500 (varsayılan) | 1/10 | 9/10 |
| ölçülmüş odometri hızı | 1000 | 15/20 | 1/20 |
| **yok (EKF hız kaynağı kapalı)** | 500 (varsayılan) | **17/20** | **0/20** |

Hızsız, pencere başına (eve uzaklık, m; hepsi 7/7 nokta ve disarm):

| pencere | %10 | %15 | %20 | %25/27* | %30 | %35 | %40 | %45 | %50 | %55 |
|---|---|---|---|---|---|---|---|---|---|---|
| uçuş 03 | 16,2 | 4,8 | 20,9 | 17,6* | 8,9 | 6,0 | 6,7 | 9,2 | 6,2 | 6,2 |
| uçuş 09 | 6,9 | 7,4 | 146,3 | 5,8 | 17,3 | 13,7 | 6,1 | 40,7 | 6,5 | 195,1 |

Ölçülmüş hız + kapı 1000, aynı pencereler: 03'te %45 failsafe (kesinti anında
5,5 m/s hız hatası; düzeltmeden önce ve sonra aynı), %55 31,3 m; 09'da %20
328,7 m, %45 54,8 m (duvar saati sınırına takıldı, disarm yok), %55 178,0 m.

Okuma:

- Hızsız konum, ölçülmüş hızlı her ayardan iyi: 20 koşuda hiç failsafe yok,
  kapı genişletmeye gerek yok. Kötü bir hız ölçümü, hiç olmamasından kötü.
- Tutmayan 3 koşunun üçü de uçuş 09'da ve üçü de aynı biçimde: görev tamam,
  failsafe yok, ama dönüşte EKF kayıyor (eve 41-195 m). 09 %20 ve %55 ölçülmüş
  hızla da tutmuyordu (329 ve 178 m); bu pencerelerde dönüş yolundaki GeoAnchor
  hatası belirleyici.
- Yoldaki doğruluk düzelmedi: kesinti sonrası EKF hatası p95 20 koşunun 12'sinde 216-324 m.
  Bu, oynatılan dizinin yeniden çapa sıçramalarından (p95 ~300 m) geliyor; EKF
  hızsız olunca konumu daha yakından izliyor. İniş iyi, yol değil (Faz 32 ile aynı).
- Kapı 500 + `--durgun` 1/10: `--durgun` ölçülmüş hızda kapı genişletmeyi
  gereksiz kılmıyor.
- Tek tohum hâlâ geçerli: hata dizisi deterministik, çeşitlilik pencereden geliyor.

2.5 kontrolü (3 rotanın en az 2'sinde görev + eve ≤ 30 m) bu düzenekte hızsız
yolla tutuyor: 03'te 10/10, 09'da 7/10. Kamera (2.3/2.4) ve zayıf rotada sağlık
bayrağı → failsafe bağlantısı eksik.

Sıradaki: 09'un dönüş kaymasını incelemek (σ/hAcc'nin yeniden çapa
sıçramalarında yeterince büyümemesi mi?); hızsız yolu README'ye ana sonuç olarak
taşımak; 2.1 tam yol (WSL + Gazebo) için onay.

## Faz 34 — İniş kapısı: GeoAnchor emin olmadan inme, 20 pencerede 20 başarı (2026-12-02)

Faz 33'te tutmayan üç koşu (09 %20, %45, %55) incelendi. Kök neden EKF değil:
EKF oynatılan GeoAnchor hatasını izliyor, iniş noktasının eve uzaklığı o anki
oynatılan hataya eşit. Yere değmeden önceki son dakikada oynatılan hata 40-360 m,
eşleme yok, sağlık modelinin σ'sı 70-330 m. Araç, GeoAnchor kaybolduğunu
bildirirken inmiş. (09 %20'de son anda yeniden çapa geliyor, EKF hatası 29 m'ye
iniyor, ama araç alçalırken ~320 m kaymıştı ve 146 m'ye değdi.)

`--inis-kapisi S` (`sitl/03_gps_kesintisi.py`): son görev noktasına varınca
görevin RTL'si yerine GUIDED; eve git. Evde (EKF'ye göre 15 m içinde) son
ölçümün σ'sı ≤ S, eşlemeli ve fix 3 ise LAND. Değilse evin çevresinde 400 m
kenarlı kare (`--tur-kenar`), her köşede bak; kapı açıksa eve dön, evde yeniden
bak. En çok 4 tur (`--tur-max`), sonra yine de in. Olaylar sonuçta `inis_log`.
Kapı yalnız uçuşta elde olan bilgiye bakıyor (σ, eşleme), gerçek konuma değil.

Aynı düzenekte süre sınırı simülasyon saatine alındı (GLOBAL_POSITION_INT.time_boot_ms,
1800 sn; duvar saati 5400 sn emniyet). Sonuçta `sim_sure_sn`.

S = 25 m, `--hiz olcum --durgun 1 --hizsiz`, 10'ar kopya paralel (sim/duvar oranı
en düşük 0,96), `results/sitl_03_<uçuş>[_bas<oran>]_hizolcum_dur1_hizsizsrc0_kapi25.json`:

| pencere | %10 | %15 | %20 | %25/27* | %30 | %35 | %40 | %45 | %50 | %55 |
|---|---|---|---|---|---|---|---|---|---|---|
| uçuş 03 | 15,2 | 3,2 | 21,1 | 13,6* | 7,9 | 7,8 | 5,2 | 8,4 | 4,5 | 6,4 |
| uçuş 09 | 8,1 | 7,7 | **5,3** | 7,3 | 16,4 | 12,2 | 17,8 | **1,5** | 8,5 | **4,8** |

(eve uzaklık, m; 20/20 katı başarı, failsafe yok. Kalın: Faz 33'te 146, 41, 195 m.)

Okuma:

- Kapı yalnız önceden tutmayan üç pencerede devreye girdi: 09 %20 bir tam tur
  ve 2 km fazla, %45 iki köşe (1,0 km), %55 dört köşe (2,0 km). Kalan 17 koşu
  evde σ 17-23 m ile doğrudan indi, sonuçları Faz 33'tekine yakın (en büyük fark 09 %40: 6,1 → 17,8 m;
  kapı orada tetiklenmedi; fark RTL yerine GUIDED+LAND'den mi koşu
  oynamasından mı, ayrılmadı).
- Çekince: oynatılan hata uçulan yola göre sıralı. Tur atmak, kaydedilmiş uçuşun
  daha ilerisindeki karelere geçmek demek; evin çevresinin görüntüsü değil.
  Gerçekte evin çevresinde eşleme tutar mı, o haritanın özelliği; kamera
  düzeneğinde (2.3/2.4) bakılmalı.
- Yoldaki kayma değişmedi (kesinti sonrası p95 20 koşunun 12'sinde 216-325 m).
  Kapı inişi düzeltiyor, yolu değil.

Ayrıca (Faz 33 notu, `scripts/32_tutarlilik.py`): "odometri son hata 2798"
belgelerde yok, çünkü belgeler 2803 diyor. `scripts/06_odometry.py` ve
`06b_vo_calibrate.py` yeniden koşuldu: npz'ler bire bir aynı çıkıyor (2798,4 m),
json özetleri eski bir koşudan kalmış (2802,7). Doğru değerler: odometri son hata
2798 m (2803 değil), sürüklenme %3,789 (%3,795), kalibrasyonlu son hata 648 m
(639), %0,877 (%0,865). json'lar yenilendi; README/makaledeki sayılar henüz
değiştirilmedi (makale arXiv'de, karar bekliyor).

Ek (aynı gece): eşik ve yoldaki kayma.

Uçuş 09, 10 pencere, aynı ayarlar, yalnız S değişiyor
(`results/sitl_03_09*_kapi15.json`, `results/sitl_03_09*_kapi40.json`):

| S | katı başarı | not |
|---|---|---|
| 15 m | 0/10 | σ hiç ≤ 15 olmuyor; 3 tam tur (5,3-6,0 km fazla) sonra 1800 sn sim sınırına havada takıldı |
| 25 m | 10/10 | yukarıdaki tablo |
| 40 m | 10/10 | aynı üç pencerede tur (%20, %45, %55), eve 1,5-16,5 m |

Sağlık modelinin σ'sı eşlemeli, sağlıklı karelerde 17-23 m'nin altına inmiyor;
eşik bu tabanın altındaysa kapı hiç açılmıyor. Kapsamlı bir eşik taraması
değil ama 25-40 m arası 09'da aynı sonucu veriyor. 09 %40 S=25'te 17,8 m,
S=40'ta 7,4 m (kapı ikisinde de tetiklenmedi): koşudan koşuya ~10 m oynama var.
`--tur-max 4` S=15'te hiç devreye girmedi, sim süre sınırı önce doldu.

Yoldaki EKF kayması (p95 ~300 m) entegrasyon sorunu değil. Dört koşuda (03 %10,
%40; 09 %10, %30) kesinti sonrası EKF hatası ile o yolda oynatılan GeoAnchor hatası
arasındaki fark medyan 1-2 m. EKF > 200 m olan anlarda oynatılan hata ~280-350 m,
σ 150-310 m ve konum mesajı kesilmiyor. EKF'nin elinde başka mutlak konum yok,
GeoAnchor'ı izlemesi doğru. Yoldaki doğruluğu ancak GeoAnchor'ın o kesimlerdeki
hatası (yeniden çapa sıçramaları) düzeltir; otopilot tarafında yapılacak bir şey
görünmüyor.

Ek 2 (aynı gece): üçüncü rota, uçuş 05, ve kapıya süre sınırı.

Uçuş 05 (29,5 km kayıt, eşleme oranı 0,72) aynı ayarlarla, 9 pencere
(`results/sitl_03_05[_bas<oran>]_hizolcum_dur1_hizsizsrc0[_kapi25].json`). %50
penceresi iki ayrı koşuda arm olmadı (03 %25 gibi, başlangıç hatası arm kontrolüne
takılıyor), dışarıda.

İlk kapılı dalga bir kod hatası gösterdi: σ eşik çevresinde gidip gelince araç
köşe → ev → köşe döngüsüne giriyor, bu döngü tur sayacını artırmıyor, `--tur-max`
hiç devreye girmiyor ve araç 1800 sn sınırına havada takılıyordu (%25, %45).
Düzeltme: `--kapi-sure` (varsayılan 300 sim sn, eve ilk varıştan sayılır), dolunca
yine de in. (İlk denemede süre GUIDED'e geçişten sayılıyordu; eve bacak tek başına
~330 sn olduğu için her koşu ilk kontrolde zorla indi, o dalga atıldı.) 03 ve 09'un
kapı 25 koşuları bu sınırdan önce yapıldı; içlerinde eve ilk varıştan inişe en uzun
süre 280 sn (09 %20), yani sınır onları değiştirmezdi.

| pencere | %10 | %15 | %20 | %25 | %30 | %35 | %40 | %45 | %55 |
|---|---|---|---|---|---|---|---|---|---|
| kapısız | 5,5 | 4,5 | 49,5 | 30,2 | 65,3† | 5,3 | 9,4 | 11,1 | 5,0 |
| kapı 25 | 17,2* | 17,4 | 20,2 | 21,3* | 9,1 | 2,6 | 4,1 | 3,2 | 53,8*‡ |

(eve uzaklık, m. † disarm yok. * süre sınırıyla zorla iniş, σ 29/40/55 m.
‡ veri bitti: uçulan 14,1 km, oynatılabilen 13,2 km; son karenin hatası donuyor.)

Kapısız 6/9, kapılı 8/9. Kapı 05'te üç başarısızlığı (%20, %25, %30) kurtarıyor,
iki başarılı koşuyu 12-13 m kötüleştiriyor (%10, %15: tur sonrası iniş, ölçüt
içinde), ikisini 3-8 m iyileştiriyor (%35, %45)
ve %55'i bozuyor; o pencerede veri bittiği için sonuç geçersiz. Kapısız
koşuların bir kısmı (ilk dalga) 0,5 sim oranında koştu; ikinci dalga 0,99 ve
sonuçlar ±1 m aynı, yalnız %25 29,5 → 30,2 m ile ölçütün öbür yanına geçti.

2.5 kontrolü üç rotada (kamerasız, hızsız, kapı 25): 03 10/10, 09 10/10, 05 8/9.

## Yayın: arXiv:2612.00042 ve odometri düzeltmesi (2026-12-02)

Makale [arXiv:2612.00042](https://arxiv.org/abs/2612.00042) olarak yayımlandı
(v1, gönderim 27 Kasım; cs.CV, çapraz cs.RO). README'lere bağlantı eklendi,
`paper/geoanchor.pdf` arXiv'in derlediği PDF ile değiştirildi.

Faz 34'te bulunan odometri farkı için karar: README, README.tr ve SİU sürümü
(henüz gönderilmedi) doğru değerlere çekildi: son hata 2798 m, sürüklenme
%3,789, kalibrasyonlu 648 m / %0,877. `paper/geoanchor.tex` arXiv v1'in metni
olarak bırakıldı (2803 / %3,795 / 639 / %0,865); fark %1,5'in altında, hiçbir
sonucu değiştirmiyor, bir sonraki arXiv sürümünde düzeltilecek.
`paper/README.md`'ye düzeltme notu kondu; `32_tutarlilik.py` odometri iddiasını
bu dosyada aramıyor (gerekçesi kodda). Denetim: 26 iddia, hepsi tutuyor.

## Faz 35 — Sağlık bayrağı → failsafe: zayıf rotada kayıp ilanı (2026-12-02)

2.5'in kontrolünde kalan son kamerasız parça: "zayıf rotada sağlık bayrağı
kalkıyor ve otopilot failsafe'e geçiyor". Faz 29'da kare başına bayrak
(güvenilmez karede fix_type 0) iyi rotalarda görevi erken bitirmişti; art arda
3 kare de kurtarmamıştı (Faz 30). Bu kez bayrak kısa düşüşlere değil, uzun
kayba bakıyor.

**Kural** (`--kayip-yol L --kayip-sigma 100`, `sitl/03_gps_kesintisi.py`): σ
art arda L metre yol boyunca 100 m'nin üstündeyse GeoAnchor kendini kayıp ilan
eder; o kareden sonra hep fix_type 0 (kilitli). Eşik çevrimdışı, 9 uçuşun
`_cov` dizileri ve her uçuşta 10 başlangıç penceresi (%10-%55, görevin tükettiği
~12 km) üzerinde seçildi:

| L (m) | 01 | 02 | 03 | 04 | 05 | 06 | 08 | 09 | 10 |
|---|---|---|---|---|---|---|---|---|---|
| 1500 | 0 | 10 | 4 | 0 | 0 | 4 | 9 | 0 | 6 |
| 2000 | 0 | 10 | 0 | 0 | 0 | 0 | 7 | 0 | 5 |
| 2500 | 0 | 9 | 0 | 0 | 0 | 0 | 6 | 0 | 4 |
| 3000 | 0 | 2 | 0 | 0 | 0 | 0 | 6 | 0 | 3 |

(10 pencereden kaçında tetikleniyor. İyi uçuşlarda σ > 100 m'nin en uzun
kesintisiz kesimi 03'te 1,8 km.) L = 2000 seçildi. `_ne` dizileriyle ayrıca
bakıldı: 03, 05, 09'un Faz 34'teki 29 kapı-25 penceresinin hiçbirinde, kaydın
sonuna kadar tetiklenmiyor; yani o koşulara giden girdi bire bir aynı, sonuçları
değişmez.

**Zayıf rota: uçuş 08** (eşleme %36, on uçuşun en kötüsü). `20_multiflight.py
--matcher xfeat-lg --tag xfeatlg_ne --flights "08 10"` ile işaretli hata dizisi
üretildi (08 medyan 62,02 m, önceki koşuyla aynı; 10 da üretildi ama 9,2 km,
görev ~11 km tükettiği için kullanılmadı). İlk dalgada %10, %15, %20, %40, %45,
%50 arm olmadı: ilk oynatılan hata 100 m - 5 km (03 %25 = 298 m, 05 %50 = 96 m
ile aynı düzenek sınırı). Bunların yerine ilk üç karesinin hatası < 40 m olan
pencereler seçildi: %25, 28, 30, 32, 35, 37, 39, 48, 53, 55. Ayarlar Faz 34'le aynı
(`--hiz olcum --durgun 1 --hizsiz --inis-kapisi 25`), kurallı (`_kayip2000`) ve
kuralsız.

| pencere | kuralsız: eve (m) | disarm | kurallı: eve (m) | ilan (yol, m) | LAND (yol, m) | ilan anında EKF hatası (m) |
|---|---|---|---|---|---|---|
| %25 | 20 ✓ | ✓ | 18 ✓ | — | — | — |
| %28 | 994 | – | 701 | 14 225 | 14 279 | 802 |
| %30 | 1391 | ✓ | 625 | 12 226 | 12 294 | 783 |
| %32 | 2963 | – | 1711 | 9 963 | 10 047 | 784 |
| %35 | 348 | – | 2569 | 6 871 | 6 943 | 802 |
| %37 | 10 | – (1800 sn) | 3147 | 4 775 | 4 841 | 802 |
| %39 | 11 ✓ | ✓ | 2241 | 2 777 | 2 833 | 783 |
| %48 | 2113 | ✓ | 158 | 12 145 | 12 220 | 91 |
| %53 | 2482 | – | 1912 | 6 770 | 6 845 | 63 |
| %55 | 2503 | – | 1832 | 4 678 | 4 754 | 64 |

(✓ katı başarı. Kurallı koşuların hepsi disarm. "İlan anında EKF hatası" LAND
anındaki; aynı ~800 m'nin tekrar etmesi pencerelerin kaydın aynı kötü kesimine
girmesinden: ilan aynı karede oluyor.)

Okuma:

- Kural 9/10 pencerede tetikleniyor; dokuzunda da ArduPilot ilan noktasından
  55-85 m (~5 sn) sonra "EKF Failsafe: changed to Land Mode". 2.5'in "bayrak →
  failsafe" kısmı kamerasız düzenekte tutuyor.
- Kuralsız hiçbir koşu failsafe'e geçmiyor. 9 koşuda kesinti sonrası EKF hatası
  p95 0,9-3,7 km; altısı 1800 sn sınırında hâlâ havada ya da yerde disarm'sız.
  Katı başarı 2/10 (%25 ve %39), kurallı 1/10.
- Bedel: %39'da (eve 11 m) ve %37'de (eve 10 m, sınırda havada) araç
  toparlanacaktı; kural ikisini de yolda indiriyor.
- Zayıflık: geç. İlan anında hata 63-808 m. Sebep hem 2 km'lik bekleme hem
  sağlık modelinin 08'de yer yer fazla güvenmesi: %10 penceresinde ilk 4 km'de
  hata ~1,5 km iken σ < 100 m. Daha erken ilan, 1500 m'de 03'ün 4/10 penceresini
  de yanlışlıkla durdurur. σ'yı zayıf uçuşta dürüst tutmak (ya da σ dışında bir
  işaret) ayrı iş.
- Failsafe burada "olduğu yere in" demek; evden uzakta. Kayıp konumda yapılacak
  daha iyi bir şey (eve dönmek) konum gerektiriyor, yok.

2.5 kamerasız düzenekte kontrolün iki parçası da tutuyor: 3 iyi rotada görev
(03 10/10, 09 10/10, 05 8/9), zayıf rotada bayrak → failsafe (08 9/9). Eksik:
kamera (2.3/2.4).

---

## Faz 36 — İkinci veri kümesi: VPAIR (2026-12-02)

Tek veri kümesi (UAV-VisLoc, Çin) açığı. VPAIR: Almanya, Bonn güneyi–Eifel,
tek uçuş, 2706 kare, 106 km, yerden medyan ~310 m, 800×600 aşağı bakan kamera,
sonbahar; lisans yalnız akademik kullanım.

**Harita:** VPAIR'in kendi referans görüntüleri kare başına gerçek konumda
render, konum sızdırır; kullanılmadı. Yerine eyaletlerin açık ortofotosu
(`scripts/50_vpair_harita.py`): NRW DOP (dl-de/zero-2-0) + Rheinland-Pfalz
DOP20 (dl-de/by-2-0, ©GeoBasis-DE / LVermGeoRP 2026), yörüngenin ±2 km
koridoru, 0,5 m/px, EPSG:4326. 496 blok, 42'sinde NRW boşluğu RLP'den.
Koridor dışı siyah; `build_tiles` yarısı boş karoyu artık atlıyor (UAV-VisLoc
haritalarında etkisi yok). 23 002 karo.

**Yükleyici** (`scripts/51_vpair_ucus.py`) VPAIR'i UAV-VisLoc klasör düzenine
çeviriyor, hat değişmeden koşuyor (`20_multiflight.py --veri`). Deneyle
belirlenenler:
- görüntü yönü: Phi1 = yaw (ofset 0, ayna yok). LoFTR ile 30 düz karede
  bu kural 22/30 eşleşti, diğer yedi aday 0/30. (SIFT mevsim farkında hiçbir
  adayı ayıramadı.)
- eğim/yalpa işaretleri: 274 karede ileri = +1,19·h·tan(pitch),
  sağ = −1,18·h·tan(roll) → Kappa = +pitch, Omega = +roll.
- irtifa deniz seviyesine göre (elipsoit değil): geoit çıkarılınca beklenen
  ölçek 0,349 m/px, ardışık karelerden ölçülen 0,415, çıkarılmayınca 0,412.
  AGL = altitude − Copernicus GLO-30.

**Sonuç** (kalibrasyon ilk %20, ölçüm tüm uçuş, `results/20_multiflight_vpair_*.json`):

| eşleyici | kapsama | medyan | p90 | ≤10 m | kalibrasyon |
|---|---|---|---|---|---|
| xfeat-lg | %100 | **7,70 m** | 437,5 m | %58,7 | 9,4 → 1,3 m |
| LoFTR | %100 | **8,53 m** | 562,6 m | | 11,7 → 0,7 m |

Medyan UAV-VisLoc'un en iyi uçuşu (03, 8,35 m) düzeyinde: yöntem başka ülke,
kamera, mevsim ve harita kaynağında değişmeden çalışıyor. p90'ı kayıplar
taşıyor: ~49, ~79 ve ~90. km'de yoğun sonbahar ormanı üstünde ölçüm %0'a
düşüyor, yalnız odometriyle sürükleniyor (xfeat-lg en kötü 19,9 km; tek bir
yanlış kabul). Hepsinden kendiliğinden dönüyor, rota sonu 5-6 m. Zayıflık:
kayıptan sonra yeniden yakalama yavaş — 2040. karede açık bir köy görünüyor
ama tahmin zaten uzakta olduğu için eşleşmiyor.

Açık: eşleme oranı (yasa VPAIR'de tutuyor mu; `21_why_flights_differ.measure`
`DATA` VPAIR'e çevrilerek), kare başına ölçek (AGL p5-p95 ±%20) çeşidi,
README'ye tablo.

## Faz 37 — VPAIR'de eşleme oranı yasası (2026-12-03)

Soru: UAV-VisLoc'ta bulunan kural ("gerçek konumda eşleme oranı ≥ %50 ise uçuş
çalışır") başka ülkede, başka kamera ve haritada da tutuyor mu?
`scripts/52_vpair_zorluk.py` 21'deki ölçümü (30 örnek, LoFTR 640, 400 m kesit,
≥40 iç nokta) değiştirmeden VPAIR'e uyguluyor; sonuç `results/52_vpair_zorluk.json`.

| | eşleme oranı | medyan iç nokta | medyan hata | kapsama |
|---|---|---|---|---|
| VPAIR | **%70** | 150 | 8,53 m (LoFTR) / 7,70 m (xfeat-lg) | %100 |
| UAV-VisLoc ≥%50 grubu (7 uçuş) | %50-93 | | 8,35-24,79 m | ≥%99,7 |

- **Uçuşlar arası: tutuyor.** VPAIR önceden ölçülen orana göre "çalışır"
  grubuna düşüyor ve gerçekten çalışıyor. Eşleme oranı–log hata korelasyonu
  10 uçuşta −0,764, VPAIR eklenince −0,749.
- İç nokta sayısına dayalı log-log eğilim (yalnız UAV-VisLoc'tan kurulu)
  22,8 m öngörüyor (1σ 8,4-61,9 m); ölçülen 8,5 / 7,7 m aralığın alt ucunda.
  Yani VPAIR öngörülenden biraz iyi; eğilim kaba bir kestirici, eşik kuralı
  daha sağlam.
- **Uçuş içinde: güçlü.** 300 karede (eşit aralıklı) gerçek konumda iç nokta ile
  o karedeki hata: iç nokta <40 olan karelerin (%32) medyan hatası **120 m**,
  ≥40 olanlarınki **5,5 m**; Spearman −0,72. Kayıplar Faz 36'daki orman
  bölgeleriyle aynı yerde. Ölçüt rota üzerinde *nerede* zorlanılacağını da
  önceden gösteriyor.

## Faz 38 — VPAIR'de kare başına ölçek (2026-12-03)

VPAIR'de yerden yükseklik uçuş boyunca değişiyor (Eifel vadileri): p5–p95
271–363 m, medyan 309 m, yani −%12 / +%17. Hat uçuş başına tek ölçek
kullanıyor. Çeşit: `20_multiflight.py --kare-olcek` ölçeği kare başına
`gsd · h / medyan(h)` yapıyor (h = Faz 36'daki AGL), ayrı önbellek
(`northup_vp_ko_640.npy`, `qemb_vp_ko.npy`); varsayılan kapalı, önceki
sonuçlar değişmiyor.

**Düzeltme fiziksel olarak doğru** (`scripts/53_vpair_olcek.py`, 300 kare,
gerçek konumda benzerlik dönüşümünün ölçeği, ≥60 iç nokta):

| sorgu önbelleği | n | log ölçek ~ log(h/medyan) eğimi | korelasyon |
|---|---|---|---|
| sabit ölçek | 178 | **0,99** | 0,95 |
| kare başına | 172 | **0,02** | 0,06 |

Sabit ölçekte ölçek hatası yükseklikle birebir orantılı; kare başına ölçek
onu tamamen kaldırıyor.

**Ama uçtan uca sonuç iyileşmiyor** (`results/20_multiflight_vpair_*_ko.json`):

| | medyan | p90 | ≤10 m | ≤20 m | >100 m |
|---|---|---|---|---|---|
| xfeat-lg sabit | 7,70 m | 437,5 m | %58,7 | %72,8 | %14,2 |
| xfeat-lg kare başına | **7,21 m** | 678,1 m | %60,6 | %72,5 | %15,9 |
| LoFTR sabit | 8,53 m | 562,6 m | %54,0 | %65,3 | %22,4 |
| LoFTR kare başına | 9,03 m | 678,5 m | %52,9 | %63,5 | %25,3 |

Medyan bir eşleyicide 0,5 m iyi, ötekinde 0,5 m kötü; p90 ikisinde de
kötüleşiyor. Kayıp bölgeleri (>100 m) iki koşuda da aynı yerlerde: ~42-50,
~78, ~85-90. km, yoğun orman. p90'daki fark hangi kaybın biraz daha uzun
sürdüğüne bağlı (xfeat-lg sabitte en uzun kayıp 90. km'de 5,6 km, kare
başında 47. km'de 8,6 km). Yani:
- ±%15 ölçek hatasını eşleyiciler zaten tolere ediyor ve çevrimiçi ölçek
  öğrenimi (`_note_scale`) odometride telafi ediyor; ölçek darboğaz değil.
- Kayıplar ölçekten değil içerikten (sonbahar ormanı, Faz 37'deki iç nokta
  <40 kareler). Çözüm ölçekte değil, yeniden yakalamada.

Karar: seçenek kodda kalıyor, varsayılan kapalı; README'ye girmiyor.
Bir not: gerçek kullanımda AGL, barometrik irtifa − DEM (tahmin edilen
konumda) olurdu; burada DEM gerçek konumda okunuyor. Sonuç iyileşme
getirmediği için bu ayrımın önemi kalmadı.

## Faz 39 — VPAIR'de kayıptan sonra yeniden yakalama (2026-12-03)

Faz 38'in sonucu: kayıplar ölçekten değil ormandan, sorun yeniden yakalamada.

**Teşhis** (`results/20_flight_vp_vpair_xfeatlg.npz` + `52_vpair_ucus_ici.npz`):
- Kayıplar sırasında süzgeç her ~5 karede tam harita araması yapıyor
  (78-83. km'deki 130 karelik kayıpta 25 kez), ama hiçbiri tutmuyor.
- Oysa gerçek konumda kare çoğu zaman eşlenebilir: 2053. karede 1322 iç
  nokta varken hata 463 m; 2343-2370 arası 235-1124 iç nokta varken hata
  ~19,9 km. Gerçek konum tahminden 0,2-1 km uzakta: yakın arama (400 m, en
  yakın 3 karo) oraya ulaşmıyor, 23 002 karoluk tam harita getirmesi de
  doğru karoyu ilk sıralara koyamıyor.
- Yanlış yeniden konumlanmalar 40-80 iç noktayla kabul ediliyor (eşik 40);
  19,9 km'lik sıçrama 40 iç noktalık bir kabul. Doğru olanlar 271-1074.

**Çeşitler** (`20_multiflight.py`, ikisi de varsayılan kapalı, önceki
sonuçlar değişmiyor):
- `--yakalama-yaricap R`: kayıpken getirme önce tahmin çevresindeki R
  metrelik diskle sınırlanıyor (`localize(near=...)`), tutmazsa tam harita.
- `--yakalama-ic N`: yeniden konumlanma yalnız ≥N iç noktayla kabul.

**Sonuç** (VPAIR, xfeat-lg, tüm uçuş, `results/20_multiflight_vpair_xfeatlg*.json`):

| | medyan | p90 | en kötü | ≤10 m | ≤20 m | >100 m | çağrı/kare |
|---|---|---|---|---|---|---|---|
| taban | 7,70 m | 437,5 m | 19 939 m | %58,7 | %72,8 | %14,2 | 2,34 |
| disk 1500 m | 7,29 m | 471,3 m | 20 723 m | %60,1 | %73,9 | %14,5 | 2,49 |
| eşik 100 | 7,46 m | 554,8 m | 2 431 m | %59,3 | %72,4 | %17,3 | 2,38 |
| **disk 1500 + eşik 100** | **6,92 m** | **106,2 m** | **762 m** | **%63,3** | **%78,1** | **%10,2** | 2,31 |

- İkisi tek başına işe yaramıyor, birlikte p90'ı 4 kat düşürüyor.
  Disk tek başına doğru yeri buluyor ama zayıf yanlışları da (51. km'de
  kayıp 41 → 145 kare, en kötü 5,6 km). Eşik tek başına yanlışları kesiyor
  ama tam harita getirmesi doğruyu zaten bulamadığı için kayıplar uzuyor.
  Disk adayları getiriyor, eşik ayıklıyor.
- Maliyet artmıyor (2,34 → 2,31 eşleyici çağrısı/kare).
- Kalan kayıplar (>100 m, ≥5 kare): 47,3 km 15 kare, 50,5-55,1 km 127 kare
  (en kötü 762 m), 81,4-83,4 km 48 kare, 85,2-85,9 km 21 kare, 90,3-91,7 km
  33 kare. Faz 37'nin örneklediği karelerde bu kesimlerin çoğunda gerçek
  konumda iç nokta 0-10: eşlenebilir değiller, odometriyle geçiliyorlar.

**Dürüstlük notu:** eşik (100) ve yarıçap (1500 m) bu uçuşun kayıplarına
bakılarak seçildi, ayrık bir veride ölçülmedi. Bu sonuç ayarlanmış sonuçtur.
Varsayılan açılmadan önce UAV-VisLoc'un 10 uçuşunda (LoFTR ve xfeat-lg)
denenmeli: oradaki doğru yeniden konumlanmalar 100 iç noktanın altında
kalıyorsa eşik zarar verir. README'ye girmiyor.

Süre notu: koşular 23-34 dk, Faz 36'daki taban 78 dk; çağrı sayısı aynı
olduğu için fark yöntemden gelmiyor, nedeni ölçülmedi.

## Faz 40 — Ayarlı yeniden yakalama UAV-VisLoc'ta (2026-12-04)

Soru: Faz 39'un VPAIR'de ayarlanan çeşidi (`--yakalama-yaricap 1500
--yakalama-ic 100`) UAV-VisLoc'un 10 uçuşunda zarar veriyor mu?
Karşılaştırma `scripts/54_yakalama_visloc.py`, sonuç `results/54_yakalama_visloc.json`.

**Taban:** xfeat-lg tabanı bugünkü kodla yeniden koşuldu
(`20_multiflight_xfeatlg_t40.json`); 29.11 sonucunu uçuş uçuş medyanda 0,2 m
içinde tekrarlıyor. LoFTR tabanı 29.11 koşusu (`20_multiflight_loftr_cov.json`),
yeniden koşulmadı (160 dk).

**xfeat-lg (10 uçuş): zarar yok, zayıf uçuşta kazanç.**

| uçuş | medyan | p90 | en kötü |
|---|---|---|---|
| 02 | 27,5 → 24,9 m | 390 → 365 m | aynı |
| 08 | 62,0 → **38,6 m** | 1809 → 1781 m | 5135 → 4063 m |
| 05 | aynı | 68 → 74 m | aynı |
| diğer 7 | ±0,3 m | ±1 m | aynı ya da iyi |

≤10 m oranı 5 uçuşta artıyor, hiçbirinde düşmüyor. Eşleyici çağrısı/kare
10 uçuşun hepsinde artıyor (%0-15, en çok 10: 4,87 → 5,59).

**LoFTR (10 uçuş): kötüleştiriyor.**

| uçuş | medyan | p90 | en kötü |
|---|---|---|---|
| 01 | 21,4 → 22,8 m | 118 → 153 m | 245 → 445 m |
| 02 | 47,9 → 52,0 m | 391 → 416 m | 1097 → 1408 m |
| 03 | 8,2 → 8,2 m | 20,0 → 20,6 m | aynı |
| 04 | 16,1 → 16,1 m | 245 → 280 m | 798 → 921 m |
| 05 | 18,1 → 17,1 m | 193 → 219 m | 491 → 504 m |
| 06 | 15,2 → 15,1 m | 362 → 362 m | aynı |
| 08 | 637 → 668 m | 3806 → 4200 m | aynı |
| 09 | aynı | aynı | aynı |
| 10 | 136,6 → **395,5 m** | 330 → 567 m | 450 → 712 m |
| 11 | 24,7 → 24,7 m | 427 → 426 m | 4820 → 4787 m |

p90 10 uçuşun 8'inde, en kötü hata 6'sında kötüleşiyor; çağrı/kare medyanı
2,93 → 3,19. Kayıpları kısaltmıyor, uzatıyor.

Okuma (doğrulanmadı): eşik 100 iç nokta xfeat-lg'nin iç nokta ölçeğinde
seçildi; LoFTR'de doğru yeniden konumlanmaların bir kısmı 100'ün altında
kalıyor olabilir — Faz 39'un uyardığı durum. Çağrı sayısındaki artış da
reddedilen denemelerle uyumlu. Kontrol: LoFTR'de kabul edilen yeniden
konumlanmaların iç nokta dağılımı.

Karar: varsayılan kapalı kalıyor. Eşik eşleyiciden bağımsız değil; LoFTR
için ayrı ayarlanmadan açılamaz. LoFTR tabanının bugünkü kodla yeniden
koşulması eksik.

## Faz 41 — LoFTR'de yeniden konumlanma eşiği (2026-12-07)

Soru: Faz 40'ta LoFTR'yi bozan şey 100 iç nokta eşiği mi; LoFTR'de doğru
ve yanlış yeniden konumlanmalar iç nokta sayısıyla ayrılıyor mu?

**Tanı:** `SequentialLocalizer` her yeniden konumlanma denemesinin iç nokta
sayısını ve konumunu kabul/ret fark etmeksizin `StepResult`'a yazıyor
(`reloc_*`); `20_multiflight.py` bunu NPZ'de `reloc` olarak saklıyor.
Faz 40'ın LoFTR çeşidi (`--yakalama-yaricap 1500 --yakalama-ic 100`) bu
kayıtla yeniden koşuldu (`loftr_yk1500_ic100_tani`); 10 uçuşun sonuçları
Faz 40 ile aynı (ör. 10: medyan 395,5 m). Dağılım
`scripts/55_yakalama_ic_dagilim.py`, `results/55_yakalama_ic_dagilim.json`.
Doğru: yeniden konumlanma gerçek konuma ≤150 m.

353 denemenin 60'ı eşleşme buldu; 58'i doğru, 2'si yanlış.

| | iç nokta p10 | p25 | p50 | p75 | p90 |
|---|---|---|---|---|---|
| doğru (58) | 66 | 101 | 208 | 428 | 1173 |
| yanlış (2) | 304 | 316 | 338 | 359 | 372 |

Eşik 100 doğruların %24'ünü atıyor, yanlışların hiçbirini atmıyor; iki
yanlışı ayıklamak için gereken eşik (≥400) doğruların %72'sini atıyor.
LoFTR'de iç nokta sayısı yanlışları ayırmıyor; Faz 40'taki bozulma
reddedilen doğru denemelerden geliyor.

**Eşiksiz çeşit:** `--yakalama-yaricap 1500 --yakalama-ic 0` (kabul için
yalnız yerelleştiricinin kendi 40 iç nokta sınırı), 10 uçuş,
`20_multiflight_loftr_yk1500_ic0.json`, karşılaştırma `54_yakalama_visloc.py`
("LoFTR ic0"). Taban yine 29.11 koşusu (`loftr_cov`).

| uçuş | medyan | p90 | en kötü |
|---|---|---|---|
| 02 | 47,9 → 44,8 m | 391 → 365 m | aynı |
| 08 | 637 → **579 m** | 3806 → 3674 m | aynı |
| 09 | 15,1 → 15,3 m | 67,2 → **52,4 m** | 378,9 → 379,2 m |
| 03 | 8,2 → 8,1 m | 20,0 → 19,4 m | aynı |
| 11 | aynı | 427 → 426 m | 4820 → 4787 m |
| 06 | aynı | 362,0 → 362,3 m | aynı |
| 01, 04, 05, 10 | aynı | aynı | aynı |

p90 5 uçuşta iyileşiyor, 1'inde 0,3 m kötüleşiyor; ≤10 m oranı 3 uçuşta
artıyor, 11'de %14,7 → %14,1 düşüyor. Faz 40'ın 10. uçuştaki bozulması
(136,6 → 395,5 m) yok. Çağrı/kare medyanı 2,93 → 3,10 (ic100'de 3,19).

Yan bulgu: 01, 04, 05 ve 10'da sonuç 29.11 tabanıyla 0,1 m içinde aynı; bu,
eski LoFTR tabanının bugünkü kodu temsil ettiğine dolaylı işaret (taban
yeniden koşulmadı).

**Dürüstlük notu:** eşik seçimi bu 10 uçuşun tanısına bakılarak yapıldı;
ama seçilen değer "ek eşik yok", yani ayarlanan bir sayı değil. Kazanç küçük
ve 4 uçuşta toplanıyor.

Karar: eşik eşleyiciye bağlı — xfeat-lg için 100 (VPAIR'de gerekli, Faz 39),
LoFTR için 0. Varsayılan kapalı kalıyor; README'ye girmiyor. Açmadan önce
LoFTR ic0'ın VPAIR'de sınanması gerekir (Faz 39'da xfeat-lg'de disk tek
başına işe yaramamıştı).

## Faz 42 — LoFTR eşiksiz yeniden yakalama VPAIR'de (2026-12-08)

Soru: Faz 41'in LoFTR kararı (`--yakalama-yaricap 1500 --yakalama-ic 0`)
VPAIR'de de tutuyor mu? Faz 39'da xfeat-lg'de disk tek başına işe
yaramamış, eşik gerekmişti.

Koşu: `20_multiflight.py --veri <veri>/vpair/ucus --flights vp --matcher loftr
--yakalama-yaricap 1500 --yakalama-ic 0 --tag vpair_loftr_yk1500_ic0`
(82,6 dk). Taban Faz 36'nın `vpair_loftr` koşusu (yeniden koşulmadı).

| | medyan | p90 | en kötü | ≤10 m | ≤20 m | >100 m | çağrı/kare |
|---|---|---|---|---|---|---|---|
| LoFTR taban | 8,53 m | 562,6 m | 2 899 m | %54,0 | %65,3 | %22,4 | 2,79 |
| **LoFTR disk 1500 + ic0** | **8,22 m** | **360,7 m** | **1 961 m** | **%55,6** | **%68,0** | **%19,6** | 3,06 |
| xfeat-lg disk 1500 + eşik 100 (Faz 39) | 6,92 m | 106,2 m | 762 m | %63,3 | %78,1 | %10,2 | 2,31 |

- Her ölçüde iyileşme var; xfeat-lg'deki gibi bir yanlış sıçrama yok.
- Yeniden konumlanma kaydı (`reloc`): 131 denemenin 8'i eşleşme buldu,
  8'i de doğru (≤150 m); iç nokta 56-520. Eşik 100 bunların 5'ini atardı.
  LoFTR'de VPAIR'de de yanlış kabul yok; Faz 41'in "LoFTR için 0" kararıyla
  uyumlu.
- Kayıp kesimleri (>100 m, ≥5 kare): 9 kesim 588 kare → 10 kesim 507 kare.
  En büyüğü (41,6-55,4 km, 341 kare, en kötü 2,9 km) ikiye bölünüyor:
  41,6-46,1 km 105 kare ve 46,4-55,4 km 231 kare (en kötü 1,96 km).
  85. km'deki kesim 45 → 5 kareye iniyor; 91,2 km'de 7 karelik yeni kesim.
- Kazanç xfeat-lg'ninkinden küçük (p90 563 → 361 m; xfeat-lg'de 437 → 106 m).
  Kalan uzun kayıp Faz 37/39'daki orman kesimi.

**Eşik 100 çeşidi** (`--yakalama-ic 100 --tag vpair_loftr_yk1500_ic100`,
94 dk, 2026-12-09):

| | medyan | p90 | en kötü | ≤10 m | ≤20 m | >100 m | çağrı/kare |
|---|---|---|---|---|---|---|---|
| LoFTR taban | 8,53 m | 562,6 m | 2 899 m | %54,0 | %65,3 | %22,4 | 2,79 |
| LoFTR disk 1500 + ic0 | 8,22 m | 360,7 m | 1 961 m | %55,6 | %68,0 | %19,6 | 3,06 |
| LoFTR disk 1500 + ic100 | 8,73 m | **971,6 m** | 2 946 m | %53,6 | %64,6 | %26,4 | 3,28 |

- Eşik 100 tabandan da kötü: p90 563 → 972 m, >100 m %22,4 → %26,4.
  28,7-35,4 km'de 182 karelik yeni kayıp (en kötü 1,2 km); ic0'da burada
  7, 8 ve 28 karelik üç kısa kesim var.
- 164 denemenin 14'ü eşleşme buldu, 14'ü de doğru (iç nokta 46-573);
  eşik bunların 5'ini (46-65) attı, atacak yanlış yoktu.
- Faz 41'in UAV-VisLoc tanısı VPAIR'de doğrudan ölçümle doğrulandı:
  LoFTR'de eşik 100 doğru yeniden konumlanmaları atıyor, yanlış ayıklamıyor.

**Dürüstlük notu:** tek uçuş; eşik değeri (0) bu veride seçilmedi,
UAV-VisLoc tanısından geliyor.

Karar: eşik eşleyiciye bağlı kalıyor (xfeat-lg 100, LoFTR 0); iki veri
kümesinde de zararsız. `--yakalama-ic` verilmezse artık eşleyiciye göre
seçiliyor: `--yakalama-yaricap` açıksa xfeat-lg 100, diğerleri 0
(`yakalama_ic_sec`, `tests/test_yakalama.py`); açıkça verilen değer korunuyor.
Yeniden yakalamanın kendisi (yarıçap) varsayılan olarak kapalı kalıyor.

## Faz 43 — LoFTR tabanı bugünkü kodla (2026-12-10)

Faz 40-41'in LoFTR karşılaştırmaları 29.11 tabanına (`loftr_cov`) karşıydı.
Taban bugünkü kodla yeniden koşuldu: `20_multiflight.py --matcher loftr
--tag loftr_t40` (10 uçuş, 209 dk). `54_yakalama_visloc.py` artık LoFTR
için `loftr_t40`'ı taban alıyor; ilk satırı tekrar kontrolü.

**Tekrar:** 8 uçuş 29.11 sonucuyla aynı (medyan, p90, en kötü, ≤10 m).
Farklı olan ikisi:

| uçuş | medyan | p90 | en kötü | ≤10 m |
|---|---|---|---|---|
| 03 | 8,2 → 8,1 m | 20,0 → 19,4 m | 331,2 → 331,1 m | %63,0 → %63,3 |
| 11 | aynı | 427,4 → 425,5 m | 4 820 → 4 787 m | %14,7 → %14,1 |

Uçuşların medyanı değişmiyor (19,77 m).

**Düzeltme (Faz 41):** Faz 41'de eşiksiz çeşide (ic0) yazılan 03 ve 11
farkları yöntemden değil bu taban kaymasından geliyor; yeni tabana göre
ic0 03 ve 11'de birebir aynı. Yeni tabana göre ic0:

| uçuş | medyan | p90 | en kötü |
|---|---|---|---|
| 02 | 47,9 → 44,8 m | 390,9 → 365,1 m | aynı |
| 08 | 637,2 → 578,9 m | 3 806 → 3 674 m | aynı |
| 09 | 15,1 → 15,3 m | 67,2 → 52,4 m | 378,9 → 379,2 m |
| 06 | 15,2 → 15,1 m | 362,0 → 362,3 m | aynı |
| 01, 03, 04, 05, 10, 11 | aynı | aynı | aynı |

p90 3 uçuşta iyileşiyor (Faz 41'de 5 yazılmıştı), 1'inde 0,3 m kötüleşiyor;
≤10 m 2 uçuşta artıyor, hiçbirinde düşmüyor (Faz 41'deki 11. uçuş düşüşü
taban kaymasıydı). Sonuç değişmiyor: ic0 zararsız, kazanç küçük ve 02, 08,
09'da.

**Faz 40 (ic100) yeni tabanla:** p90 8 uçuşta kötü, 0'ında iyi; en kötü 6
uçuşta kötü; 10. uçuş medyanı 136,6 → 395,5 m. Faz 40'ın kararı aynen
geçerli.

Karar değişmiyor: LoFTR için eşik 0, xfeat-lg için 100; yeniden yakalama
varsayılan olarak kapalı.
