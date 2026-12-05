# Abstract-CoT Proje Röntgeni — Teknik

5 Aralık 2026 · Pilot-002 → v7 · Kaynak commit: 37c46852f967dbaa2f72050b45a090b4b08fc2e6

Bu belge, aynı adlı PDF’nin metinsel kaynağıdır. Bölüm numaraları teknik ve sezgisel raporda eşleşir.

## 1. Raporu okuma rehberi ve kanıtın kapsamı

Bu rapor, bağımsız Abstract-CoT projesinin ilk tamamlanmış pilotundan experiment-v7 sonucuna kadar olan gelişimini inceler. LoRA, temel modeli dondurup düşük ranklı ağırlık eklerini eğitme yöntemidir. LatentMAS deneyleri bu raporun veri evreninde değildir. Amaç; çalışan bir yazılım, öğrenilmiş bir ara temsil ve yararlı bir muhakeme mekanizması arasındaki farkı görünür kılmaktır. Bunlar aynı başarı ölçütü değildir.

Kayıt terimleri: revision belirli kaynak/model sürümünü, checkpoint kaydedilmiş ağırlık ve eğitim durumunu, manifest sabit veri ve ayar sözleşmesini belirtir. Hash, içeriğin kimliğini kontrol eden özet değerdir. Smoke test, kısa uçtan uca çalışma kontrolüdür. HF, Hugging Face model uygulaması; vLLM hızlı üretim motorudur. RL, cevaplara verilen ödülle politika güncellemesidir. Bu bileşenlerin matematiği ilerleyen bölümlerde açılır.

### 1.1 Eşlenmiş iki okuma yolu

Teknik ve sezgisel PDF aynı 16 ana bölüm başlığını ve numarasını kullanır. Örneğin sezgisel belgenin 13. bölümü v7’nin neyi değiştirdiğini açıklar; bu belgenin 13. bölümü aynı olayın amaç fonksiyonlarını, karşılaştırmalarını ve sınırlarını verir. Sayfa sayılarının eşit olması gerekmez. Bölüm numarası ortak bağlantıdır.

### 1.2 Bu incelemede gerçekten yapılanlar

Sürüm commitleri, kayıtlı konfigürasyonlar, eğitim/RL günlükleri, ana ve müdahale yanıtları, puanlama CSV’leri ve önceki raporlar incelendi. Toplam 4.400 vLLM cevabı için içerik hash’i ve kayıtlı değerlendirme etiketi çıkarıldı; buna v7’nin 500 maskeli HF cevabı ayrıca eklendi. Aynı soruların kimlikleri, veri bölümleri ve koşul başına kayıt sayıları kontrol edildi. Ortalama süre ve token değerleri ham kayıtlardan yeniden hesaplandı.

Bu işlem bütün 4.900 cevabın bağımsız olarak elle yeniden notlandırıldığı anlamına gelmez. V2–v7 vLLM doğrulukları kayıtlı correct_manual alanlarından, v7 maskeli HF doğrulukları auto_ok alanından gelir. Pilotun boş bırakılmış inceleme alanları nedeniyle o sürümde doğru sayıları tarihsel rapordan alınmıştır. Bu provenance, yani her sonucun hangi kanıttan türetildiği, audit.json ve CSV’lerde korunur.

> Kanıt ayrımı: Gözlem = kayıtta ölçülen olay. Yorum = olayın olası açıklaması. Nedensel sonuç = alternatif açıklamaları denetleyen karşılaştırmanın desteklediği etki. Bu raporda bu üç düzey birbirinin yerine kullanılmaz.

### 1.3 Kapsam sınırı

Yeni GPU eğitimi veya yeni checkpoint değerlendirmesi başlatılmadı. Küçük bir CPU modeliyle attention yoluna ilişkin yapısal kontrol yapıldı. Mevcut test takımı da çalıştırıldı; Windows dosya temizliği kısıtları ve atlanan testler 15. bölümde açıklanır. Raporlar 5 Aralık 2026 tarihindeki yerel main birleşiminin kanıt kesitidir; yeni bir replikasyon sonucu değildir.

Berty’nin resmî olmayan uygulaması yöntem referansıdır. Bizim kod; LoRA, farklı veri, az sayıda güncelleme ve zamanla eklenen karşıolgusal hedeflerle ayrı bir araştırma protokolüne dönüşmüştür. Bu sonuçları makalenin bütün iddialarının doğrudan testi saymak doğru olmaz.

## 2. Araştırma sorusu ve başarı ölçütü

### 2.1 İncelenen hipotez

Chain of Thought (CoT), modelin cevaptan önce ürettiği ara çözüm dizisidir. Burada hedef, doğal dildeki uzun CoT yerine küçük bir özel alfabe üzerinde kısa bir ara dizi üretip benzer doğruluğa daha düşük üretim maliyetiyle ulaşmaktır. Abstract dizi sürekli vektörlerin doğrudan taşınması değildir: ayrık token kimlikleri üretilir; bunların bağlama göre hesaplanan gizli temsilleri transformer içinde işlenir.

> x = soru, z = özel kod dizisi, y = cevap;  pθ(y, z | x) = pθ(z | x) pθ(y | x, z)

Bu çarpanlara ayırma bir görev tasviridir. İkinci terimde soruya doğrudan erişim varsa modelin z’yi kullanması zorunlu değildir. Dolayısıyla doğru cevap üretmek tek başına abstract dizinin bilgi taşıdığına kanıt oluşturmaz. Buna kestirme yol veya shortcut denir: model ölçmek istediğimiz mekanizmayı kullanmadan hedef kaybı azaltabilir.

### 2.2 Üç ayrı başarı şartı

- Geçerlilik: veri, maske, checkpoint ve değerlendirme yolu tanımlanan işlemi gerçekten uygulamalı.

- İşlev: özgün z, aynı uzunluktaki bozulmuş z’ye göre daha doğru sonuç üretmeli; sırf cevapları değiştirmesi yeterli değildir.

- Verimlilik: benzer kalite düzeyinde toplam üretim tokenı, gecikme veya hesaplama maliyeti azalmalı.

Pareto karşılaştırması, bir yöntem başka bir yönteme göre kaliteyi düşürmeden maliyeti azaltıyorsa veya maliyeti artırmadan kaliteyi artırıyorsa üstünlük tanımlar. %79 doğruyu %16 doğruya indirip daha hızlı olmak, yüksek kaliteli muhakemenin sıkıştırıldığını göstermez. Mevcut veride asıl açık bu kalite–maliyet bağlantısıdır.

### 2.3 Bilgi iddiasının sınırı

64 kodun her biri en fazla log₂64 = 6 bitlik bir ayrık seçim sunar. Sabit L uzunluğundaki kimlik dizisi için en çok 6L bitlik kombinatoryal seçim alanı vardır; 128 kod için bu üst sınır 768 bittir. Bu, modelin gerçekten 768 bit görev bilgisi öğrendiği anlamına gelmez. Ayrıca cevaplayıcı soruya da eriştiğinden bütün sistemin bilgisi bu sınırla kısıtlı değildir.

Kodların sıklık entropisi H(K) ile soru veya doğru cevap hakkındaki karşılıklı bilgi I(Z;Y|X) farklı niceliklerdir. H(K)’nin yükselmesi, daha çok kodun kullanıldığını söyler. Koşullu bilgi, güvenilir görev bilgisi ve semantik yorumlanabilirlik için ek deney gerekir. Bu nedenle temsil grafikleri keşif aracıdır; kendi başına dil keşfinin kanıtı değildir.

## 3. Model, özel alfabe ve eğitilebilir ağırlıklar

### 3.1 Temel model ve LoRA

Qwen/Qwen3-4B, burada temel dil modelidir; kayıtlı revision 1cfa9a72 ile başlayan sabit model sürümüdür. Transformer, geçmiş token konumlarının temsillerini attention ile birleştirir. Embedding, token kimliğini vektöre çeviren tablodur. Çıkış başlığı son gizli vektörden sözlükteki her token için logit, yani normalize edilmemiş seçim skoru üretir.

Low-Rank Adaptation (LoRA), temel ağırlıkları dondurup seçili doğrusal dönüşümlere düşük ranklı ekler öğrenir. Rank r, güncellemenin kapasitesini belirler; yalnızca token başına bir anlam etiketi öğrenmiyoruz. Attention ve MLP dönüşümlerine eklenen uyarlamalar, bütün bağlamsal işlemeyi etkileyebilir.

> Wuyarlanmış = Wdonuk + (α/r) B A;  A ∈ R^(r×din), B ∈ R^(dout×r)

Pilot–v3 rank 16 kullanır: 33.030.144 LoRA parametresi ve 168.960 yeni token satırı eğitilir. V4–v7 rank 32’ye çıkar: 66.060.288 LoRA parametresi + 168.960 satır = 66.229.248 eğitilebilir parametre. V7 parameters.json toplamı 4.088.697.344 olduğundan oran yaklaşık %1,62’dir. Bu azınlık, davranış üzerinde küçük etki yapacağı anlamına gelmez.

### 3.2 Alfabe ve paylaşılan satırlar

64 içerik kodu <token_1>…<token_64> ve iki ayraç <beginabstract>, <endabstract> eklenir: toplam 66 özel token. Qwen’de girdi ve çıktı embedding ağırlıkları bağlıdır; yeni 66 satır da hem okumada hem çıktıda kullanılır. Gizli boyut 2.560 olduğundan 66 × 2.560 = 168.960 yeni eğitilebilir sayı vardır. Kod adları insanlar için keyfî etiketlerdir; <token_7> önceden “toplama” anlamına gelmez.

### 3.3 Sınırlı çıktı seçimi

Abstract üretimde izinli küme 64 kod ve endabstract içerir; başlangıç ayracı program tarafından prefix’e eklenir. İzin dışı logitlerin örnekleme olasılığı sıfırlanır. Normal cevapta özel alfabe kapatılır. Bu çıktı maskesi, attention maskesinden farklıdır: biri hangi tokenın seçilebileceğini, diğeri hangi konumdan bilgi okunabileceğini belirler.

> p(k|h, A) = exp(lk) / Σj∈A exp(lj), k∈A;  k∉A için p=0

Inference için adapter ve yeni satırlar standart HF ağırlıklarına birleştirilip export edilir. Eğitim HF üzerinde, ana üretim vLLM üzerinde yürür. HF, Hugging Face Transformers uygulamasını; vLLM, üretim için optimize edilmiş ayrı yürütme motorunu ifade eder. Aynı ağırlıklar, farklı attention kuralları uygulanırsa aynı deneyi tanımlamaz.

## 4. Veri, promptlar ve karşılaştırma protokolü

### 4.1 Sabit veri evreni

Kaynak SevenAIGmbH/MATH-lighteval; yalnız Level 4–5 soruları kullanılır. Ham havuz eğitimde 7.500, testte 5.000 satırdır. Seviye ve uzunluk filtrelerinden sonra uygun havuzlar 3.978 ve 2.535’tir. Seed 67, yerel sıralama ve örneklemeyi sabitler; aynı seed farklı model/algoritmalarda aynı cevabı garanti etmez.

| Sürüm | Train / Val / Test | Faz / Rank | RL grubu |
| --- | --- | --- | --- |
| pilot-002 | 1.000 / 50 / 25 | 4 / 16 | Yok |
| v2–v3 | 1.000 / 50 / 25 | 6 / 16 | 180 |
| v4 | 3.800 / 100 / 100 | 6 / 32 | 300 |
| v5–v6 | 2.600 / 100 / 100 | 4 / 32 | 200 |
| v6.5 | Yeni eğitim yok | v6 ağırlıkları | Yok |
| v7 | 2.600 / 100 / 100 | 4 / 32 | 200 |

Pilot/v2/v3 aynı 25 test kimliğini, v4–v7 aynı 100 test kimliğini kullanır; ilk 25 bu 100 içinde yer alır. 25 ve 100 soruluk oranları tek bir kesintisiz öğrenme eğrisi gibi karşılaştırmamak gerekir. Kaydedilmiş normalize soru metinlerinde eğitim–test ve validation–test birebir çakışması bulunmadı. Bu kontrol, modelin ön eğitiminde bu soruları görmediğini ispatlamaz.

### 4.2 Gerçekte hangi prompt veriliyor?

> SYSTEM: You solve mathematical problems carefully and accurately.

> DIRECT: Return your final answer without explaining your reasoning.
TEXT: Work through the problem carefully, then give your final answer.
ABSTRACT = DIRECT.

prompt_ids(), bütün koşullarda enable_thinking=False ile chat template oluşturur. Dolayısıyla original_text adı Qwen’in native think anahtarının açıldığı anlamına gelmez; modelden normal yanıt içinde metinsel çözüm istenir. Direct talimatına rağmen açıklama yazılması yasaklayan bir attention veya çıktı grameri yoktur. V7 trained_direct ortalama 822,65 token üretir: bu, saf “reasoning yok” kontrolü değildir.

### 4.3 Koşullar ve bütçeler

| Kısaltma | Model / ara yol | Ne ölçüyor? |
| --- | --- | --- |
| OD / original_direct | Baz model; özel kod yok | Doğrudan cevap talimatı |
| OT / original_text | Baz model; metinsel çözüm | Öğrenme öncesi çözüm referansı |
| TD / trained_direct | Eğitilmiş model; özel kod yok | Normal davranışın korunması |
| TT / trained_text | Eğitilmiş model; metinsel çözüm | Metinsel muhakeme kontrolü |
| TA / trained_abstract | Eğitilmiş model; özel kod → cevap | Hedeflenen abstract yol |

İlk sürümlerde doğrudan/abstract cevap bütçesi 1.024; text 4.096; kod bütçesi 128 üretim adımıdır. V7 doğrudan/abstract cevap bütçesini 2.048’e çıkarır, text 4.096’da kalır. Kod tavanına gelince endabstract program tarafından eklenir ve forced_closure kaydedilir. Bu olay ile cevap tavanında kesilme farklıdır.

Aynı soru için koşullar eşlenebilir; buna paired analiz denir. McNemar’ın exact testi yalnız bir yöntemin doğru olduğu ve yalnız diğerinin doğru olduğu örnekleri karşılaştırır. Bu raporun p-değerleri adaptif geliştirme ve çoklu karşılaştırma nedeniyle keşifsel kabul edilir. %95 Wilson aralığı, yalnız sonlu örneklem belirsizliğini gösterir; puanlama hatasını veya veri sızıntısını kapsamaz.

## 5. Eğitim döngüsü ve öğrenme hedefleri

### 5.1 Fazlar: bottleneck ve self-distillation

Supervised fine-tuning (SFT), bilinen hedef tokenlara yüksek olasılık vermeyi öğreten denetimli eğitimdir. Bottleneck fazında dizi [soru, öğretmen çözümü, BEGIN, kodlar, END, gold cevap] biçimindedir. Gold, veri setinin referans cevabıdır. END/ANSWER, öğretmen çözümü ve BEGIN konumlarına doğrudan attention yapamaz; kod konumları öğretmen çözümünü okuyabilir. Cevap kaybının gradyanı bu bağlamsal kod temsilleri üzerinden uyarlanan ağırlıklara ulaşır.

Self-distillation, öğretmen çözümü olmadan modelin kendi kod dizisini üretip bu diziyi ve doğru cevabı denetim hedefi olarak kullanmasıdır. Gold cevap hâlâ dış veri kaynağından gelir; modelin kendi yanlış cevabı otomatik doğru hedef yapılmaz. Kod kimliklerinin aynı olması, öğretmen varken ve yokken gizli temsillerinin aynı olduğu anlamına da gelmez.

T policy iteration, yerel kodda 2T faz oluşturur. Veri her faz için ayrık kovaya bölünür; aynı 2.600 örnek dört kez baştan gezilmez. V7 dört fazın her birinde 650 örnek, toplam 328 SFT optimizer güncellemesi ve ardından 200 GRPO adımı kaydeder. İlk fazın kodları rastgele üretilir; bu ilk trace aşaması LLM inference değildir. Sonraki fazlarda örnek başına autoregressive kod üretimi vardır. Öğretmen zorlamalı eğitimde bütün hedef konumlar tek forward içinde paralel puanlandığından token token üretimden daha hızlı görünebilir.

> LCE = −(1/N) Σt log pθ(yt | prefix);  Ltemel = Lcevap + 0,25 Lkod (dengelenmiş sürümlerde)

### 5.2 Düzenlileştirme ve karşıolgusal hedefler

Düzenlileştirme, ana hedefe ek davranış kısıtı getirir. Entropi dengelemesi tek bir kodun tekelleşmesini azaltır. Label smoothing hedef dağılımını yumuşatır. Counterfactual (CF, karşıolgusal) örnek, aynı soruda kodları bozup cevabın nasıl değiştiğini sınar. Hinge/marj kaybı bozuk ve özgün kod altındaki cevap kayıpları arasına mesafe koyar.

> LCF = max(0, m − (Lbozuk − Lözgün));  Lunlik = −ortalama log(1 − pbozuk(gold token))

Bu hedefler bozuk kod altında doğru cevabı bastırarak da iyileşebilir. O nedenle ayrışma, özgün cevabın doğruluğuyla birlikte ölçülmelidir. KL divergence, iki olasılık dağılımının yönlü ayrışmasıdır; kosinüs benzerliği iki vektörün yön benzerliğidir. Bunların artması veya azalması tek başına doğruluk artışı sağlamaz.

### 5.3 GRPO: grup içi göreli ödül

Group Relative Policy Optimization (GRPO), aynı soru için G aday üretip grup içi göreli ödüle göre politikayı günceller. Politika, modelin sıradaki token dağılımıdır. Buradaki uygulama tek güncellemeli, normalize avantajlı politika gradyanıdır; ayrıca referans politikadan uzaklaşmayı cezalandıran KL terimi içerir. Standart büyük ölçekli GRPO’nun bütün uygulama ayrıntılarını birebir içerdiği varsayılmamalıdır.

> Ai = (ri − r̄)/std(r);  LRL ≈ −ortalama[Ai log pθ(zi,yi|x) − β KLi]

Bütün adayların ödülü aynıysa göreli öğrenme sinyali yoktur; RL adımı atlanabilir. V7’de yine de Self-KL koruma kaybı güncellenebildiği için skipped=True, mutlaka hiçbir optimizer adımı yapılmadı anlamına gelmez. Rollout, değerlendirilmek üzere örneklenen tam aday dizidir; hakem, bunun cevabına puan veren dış değerlendirme bileşenidir.

## 6. İlk pilot: çalışan sistem, boş abstract kanal

### 6.1 Önce uçtan uca çalışabilirlik

İlk sayısal sonuçtan önce hazırlık sürümleri de önemlidir: bağımsız proje, smoke profil ölçümü, adapter inference, birleşik model export, vLLM geçişi ve müdahale donörlerinin dengelenmesi sırasıyla eklendi. Resume, tamamlanan soru/koşulu tekrar üretmeden ilerleme ve eğitimde kayıtlı optimizer/checkpoint durumundan devam etme mekanizmasıdır; kesinti anındaki kaydedilmemiş işin her zaman korunacağı anlamına gelmez.

| Commit | Hazırlık adımı |
| --- | --- |
| a1fd5e2 | Bağımsız LoRA pilotu ve dondurulmuş deney kayıtları |
| d515e0c | Smoke batch profili ve sade promptlar |
| c8bec01 | Checkpoint inference ve birleşik HF export |
| 92884b1 | Varsayılan vLLM; diagnostics üretim sayacından ayrı |
| 6da9444 | Eşlenmiş müdahaleler ve görünmeyen stop tokenı kontrolü |
| 5dbebdf | Tek donör yerine soru sırasına göre döngüsel donör |
| 8fd65b6 / a433e72 | Gerçek checkpoint kaydı, dört faz ve resume yolu |

İlk pilotun hedefi Qwen3-4B’yi rank-16 LoRA ve yeni token satırlarıyla eğitmek, export etmek ve aynı 25 soruda dört koşulu çalıştırmaktı. 1.000 eğitim ve 50 validation sorusu, dört faz, RL olmadan kullanıldı. Kontrol–smoke–train–export–vLLM sırası; donmuş manifest, kaynak hash’i, cevap günlükleri ve resume kayıtları bu dönemde kuruldu.

İlk eğitim checkpoint kaydında save_adapter import edilmediği için NameError oluştu. Bu öğrenme algoritması değil, kalıcı kayıt yolunun test eksikliğiydi. 8fd65b6 ve a433e72 commitleri gerçek checkpoint ve dört fazlı devam etme yolunu sınamak için eklendi. İlk başarısız 82,5 saniyelik deneme ile sonraki tamamlanan 400,8 saniyelik train oturumu ayrı olay kayıtlarıdır; bunları tek kusursuz koşu gibi birleştirmemek gerekir.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 18/25 (%72) | 596,28 | 0,00 | 4,146 |
| Baz text | 20/25 (%80) | 858,60 | 0,00 | 5,923 |
| Abstract | 7/25 (%28) | 5,68 | 0,00 | 0,109 |
| Eğitilmiş direct | 3/25 (%12) | 4,92 | 0,00 | 0,092 |

### 6.2 Ana olgu: özel kanal kullanılmadan cevap

25 sorunun tamamında abstract içerik kodu sayısı sıfırdı. TA’nın 7 doğru cevabı, öğrenilmiş özel dizinin başarısı olarak yorumlanamaz; dizi oluşmamıştır. Ortalama 5,68 tokenlık çıktı ve 0,109 saniye, uzun çözümün kayıpsız sıkıştırıldığı anlamına gelmez. Model erken kapanıp kısa tahmin üretmiştir. Aynı eğitilmiş modelin direct sonucu da 3/25’e düşmüştür.

### 6.3 Gizli bilgi yolu

İlk maske tasarımında BEGIN öğretmen CoT’sini görebiliyor, cevap da BEGIN temsiline erişebiliyordu. Kod dizisi boşken bile öğretmen bilgisi BEGIN üzerinden taşınabilirdi. Bu, yalnız attention’ın bir kenarını kapatmanın bütün hesaplama grafiğindeki bilgi yolunu kapatmadığını gösteren erken bir uyarıdır. V2’de BEGIN ayrı segment yapılıp END/ANSWER erişiminden çıkarıldı.

> Pilotun öğrettiği: başarılı checkpoint, çalışan üretim ve küçük gecikme teknik altyapının sonucudur. “Model abstract muhakeme öğrendi” sonucuna varmak için içerik kodlarının oluşması ve faydasının kontrol edilmesi gerekir.

Pilotun tarihsel inceleme CSV’si boş olduğundan doğruluk sayıları önceki raporun adjudication toplamlarıdır. Özellikle original_direct için 17 normal bitişte doğruya, tavan öncesi doğru cevabı zaten yazmış bir örnek eklenerek 18/25 sayılmıştır. Bu istisna sonraki sürümlerde daha açık kaydedilmiştir.

![Sürümler arası doğruluk; N=25 ve N=100 ayrı paneller.](figures/timeline.png)
Sürümler arası doğruluk; N=25 ve N=100 ayrı paneller.

## 7. V2: sızıntı onarımı ve tek kod çöküşü

### 7.1 Boş kanalı önlemeye çalışmak

V2; BEGIN izolasyonu, cevap/kod kaybı dengesi, warm-up minimum uzunluğu ve ilk GRPO aşamasını ekledi. Aynı 1.000 eğitim ve 25 test sorusu korundu; policy_iterations=3 ile altı faz uygulandı. LoRA öğrenme oranı 5×10⁻⁵’e, yeni satırlar 2×10⁻³’e ayarlandı. Binary reward, yani yalnız doğru/yanlış ödülü, SymPy tabanlı matematiksel doğrulayıcıyla üretildi.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 18/25 (%72) | 596,28 | 0,00 | 4,154 |
| Baz text | 20/25 (%80) | 858,60 | 0,00 | 6,056 |
| Abstract | 3/25 (%12) | 132,08 | 127,24 | 0,969 |
| Eğitilmiş direct | 4/25 (%16) | 48,84 | 0,00 | 0,391 |

### 7.2 Çöküşün biçimi değişti

Abstract diziler artık boş değildi; ortalama 127,24 kodla sınıra dayandı. Fakat örnek başına farklı kod sayısı 1 idi: aynı <token_1> tekrarlanıyordu. Mode collapse, üretim dağılımının çok az moda sıkışmasıdır; burada boş dizi çöküşü tek sembol çöküşüne dönüştü. Uzun dizi tek başına daha çok görev bilgisi taşımadı.

180 GRPO grubunun 141’i aynı ödüller yüzünden RL güncellemesi üretmedi; yalnız 39 grup göreli sinyal verdi. Bu %78,3 atlama oranı, seyrek ödül sorunudur. 174. adımda kayıtlı KL yaklaşık 16,79’a çıktı. Bu gözlem optimizasyonun bazı adımlarda referanstan uzaklaştığını gösterir; tek başına nedenin yalnız öğrenme oranı olduğunu kanıtlamaz.

### 7.3 Sıradaki değişiklik neden geldi?

Sadece “daha uzun üret” demek yerine kod seçiminin eğitim hedefini ve kullanım dağılımını değiştirmek gerekti. Bütün normal sözlük üzerinde kayıp hesaplamak, izinli özel alfabedeki öğrenmeyle uyumsuzdu. V3, abstract CE’yi izinli 65 seçeneğe indirdi; entropi ve tekrar kontrolleriyle tekelleşmeye müdahale etti.

Bu sürüm henüz tam dil öğrenimi başarısızlığına ilişkin genel hüküm vermez. Doğrudan gözlem; bu veri ve hedef altında modelin tek kodla uzun hesaplama yapmayı seçtiği, bunun da 3/25 doğruluğa karşılık geldiğidir. “128 kod üretildi, öyleyse 128 anlamlı düşünce oluştu” çıkarımı yanlıştır.

## 8. V3: çeşitlilik geri geldi; anlam henüz gelmedi

### 8.1 Doğru seçim uzayında öğrenme

V3’te abstract CE yalnız 64 içerik kodu ve kapanış üzerinde hesaplandı. Batch düzeyinde marjinal dağılım entropisi teşvik edildi; ağırlık 0,5, label smoothing 0,05’ti. Repetition penalty 1,25, daha önce kullanılan kodların skorlarını değiştirerek tekrarı azalttı. Kod üretim politikası, artık salt ham logit softmax’ı değildi.

CoT anchor, normal metin çözme becerisini korumak için insan çözümü üzerinde ek CE kaybıdır; ağırlık 0,15’ti. Hibrit GRPO hakemi, sembolik doğrulama ve Groq üzerinden gpt-oss-120b puanını birlikte kullandı. RL öğrenme oranı 3×10⁻⁶, KL katsayısı 0,04’e çekildi. Bunlar birden fazla eşzamanlı değişiklik olduğu için tek değişkene atfedilen başarı dili kullanılmamalıdır.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 18/25 (%72) | 596,28 | 0,00 | 4,121 |
| Baz text | 20/25 (%80) | 858,60 | 0,00 | 5,925 |
| Abstract | 6/25 (%24) | 118,24 | 112,96 | 0,880 |
| Eğitilmiş direct | 3/25 (%12) | 5,48 | 0,00 | 0,095 |

### 8.2 Müdahaleler neden belirleyici?

Müdahale, aynı model ve soruda kodları değiştirip cevabı yeniden hesaplamaktır. Shuffled kod sırasını bozar; random aynı uzunlukta rastgele kod verir; other_question başka sorunun dizisini taşır; repeated tek kodu tekrarlar. Prefix yeniden hesaplanır; eski cevaba ait KV cache taşınmaz. KV cache, önceki konumların attention key/value tensörlerini saklayan bellektir; yanlış cache kullanımı kod değişikliğinin etkisini gizleyebilir.

TA 6/25 doğruyken repeated 3/25, shuffled 5/25, random ve other_question 7/25 verdi. Rastgele veya başka soruya ait kodların TA’dan geri kalmaması, dizinin soru-özgü yararlı içeriğinin henüz gösterilmediğini söyler. Örneklem küçüktür; bütün farklar için güçlü kesinlik iddiası kurulamaz.

> V3’ün başarısı dağılımsaldır: 53/64 kod etkin, ortalama 23,24 farklı kod/örnek. Bu, V2’nin tek kod çöküşünden gerçek bir çıkıştır. Fakat daha çeşitli semboller, daha doğru akıl yürütmeyle eş anlamlı değildir.

GRPO’da 84/180 grup güncelleme verdi, en yüksek kayıtlı KL yaklaşık 0,281 oldu. Optimizasyonun ölçülen kararlılığı iyileşti. Buna karşın eğitilmiş direct 3/25’te kaldı: ana modelin normal çözüm becerisindeki bozulma ayrı bir problem olarak sürüyordu.

## 9. V4: bilgi taşıma hedefi ve karşılaştırma kusuru

### 9.1 Daha büyük pilot ve bilgi taşıma hedefi

V4 eğitim verisini 3.800’e, test örneklemini 100’e, LoRA rankını 32’ye çıkardı. CF marj kaybı, öğretmenin cevap dağılımına KL yaklaştırması ve gizli temsil yönünü yaklaştıran kosinüs hedefi eklendi. İyi kod ile bozuk kodun farklı sonuç vermesi doğrudan eğitim amaçlarından biri oldu. Frequency penalty 0,25, sık kullanılan kodları sayıya bağlı cezalandırdı.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 59/100 (%59) | 600,94 | 0,00 | 4,165 |
| Baz text | 79/100 (%79) | 1025,79 | 0,00 | 7,100 |
| Abstract | 19/100 (%19) | 18,68 | 11,96 | 0,198 |
| Eğitilmiş direct | 24/100 (%24) | 188,96 | 0,00 | 1,353 |

### 9.2 Neden CF sonucu güvenilir değildi?

İlk uygulamada iyi kol öğretmen çözümü içeren bottleneck bağlamından, bozuk kol çözüm içermeyen farklı bağlamdan puanlanıyordu. Karşılaştırma yalnız kodu değiştirmediği için karıştırıcı değişken oluştu. İyi sonuç, kodların yararından veya öğretmen bağlamındaki farktan gelebilirdi. V5’in simetrik düzeneği bu farkı kaldırmayı amaçladı.

Teacher logit distillation, öğretmenin gold cevap konumlarındaki dağılımını öğrencinin dağılımına yaklaştırır. Bu eğitim sırasında çözüm bilgisini damıtma çabasıdır; çıkarımda kullanılabilir özel dizinin kesin öğrenildiğini göstermez. Benzer şekilde yüksek end-state kosinüsü cevapların doğru olduğunu garanti etmez.

### 9.3 Puanlama da araştırma sisteminin parçası

Otomatik çıkarım, final cevabı boxed biçiminde değil düzyazı içinde veren 18 trained_direct örneğini kaçırmıştı. Kaydedilmiş inceleme sonrası TD 6/100’den 24/100’e çıktı. Bu, modeli yeniden eğiterek elde edilen artış değildir; ölçümün düzeltilmesidir. Genel doğrulayıcıda ayrıca aralık, oran ve birim biçimlerine ilişkin kaçaklar bulundu.

Abstract dizi ortalama 11,96 koda kadar kısaldı. TA 19/100, random 16/100, donor 17/100, repeated 14/100’dü. Bu küçük farklar ve asimetrik öğrenme hedefi birlikte değerlendirildiğinde, güçlü bir iletişim dili kanıtı oluşmadı. 0,198 saniyelik TA üretimini %79 metinsel doğrulukla aynı kapasite diye sunmak da uygun değildi.

> Bu aşamanın en önemli ilerlemesi yalnız yeni loss eklemek değildi: bir kontrol kolunun gerçekten aynı koşulları taşıması ve puanlayıcının matematiksel eşdeğerliği tanıması gerektiği görüldü.

## 10. V5: simetrik müdahale ve yetersiz ayrışma

### 10.1 Simetriyi sağlamak

V5, iyi ve bozuk kodu aynı soru ve öğretmen çözümü bulunmayan aynı bağlam altında karşılaştırdı. Bu, CF hedefini kod değişkenine daha yakın hâle getirdi. Ek olarak donor state repulsion, farklı kodlardan gelen END vektörlerinin kosinüs benzerliğini 0,85’in altına itmeye çalıştı. Marj kaybı ağırlığı 0,6; temsil itmesi 0,3’tü.

Eğitim 2.600 örneğe indi; dört SFT fazı kullanıldı. Repetition penalty 1,08 ve frequency penalty 0,08 ile daha geniş kod alanı açıldı. GRPO sırasında minimum 20 kod şartı vardı; testte aynı minimum dayatılmadı. Bu eğitim–test farkı kapanış davranışının ayrıca izlenmesini gerektirir.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 59/100 (%59) | 600,94 | 0,00 | 4,158 |
| Baz text | 79/100 (%79) | 1025,79 | 0,00 | 7,089 |
| Abstract | 19/100 (%19) | 28,11 | 21,55 | 0,263 |
| Eğitilmiş direct | 12/100 (%12) | 18,42 | 0,00 | 0,184 |

### 10.2 Sayısal ayrışma neden yeterli değildi?

Ortalama kod uzunluğu 21,55’e ve etkin sözlük 52 koda çıktı; TA yine 19/100’dü. Random 17, donor 18, shuffled 17, repeated 16 doğru verdi. Müdahalelerde cevapların %75–82’si aynı kaldı. Kayıtlı durum benzerliği yaklaşık 0,985–0,995 seviyelerindeydi.

CF marj farkının sıfıra yakın kalması, mevcut hedefin istenen ayrımı oluşturamadığını gösterir. Bunun tek nedeninin sorunun açık olması olduğu söylenemez: hedefler arası çatışma, kısa gold cevaplar, zayıf veriye dayalı öğrenme, dağılım farkı ve z’nin gereksizliği de açıklama adaylarıdır. İyi bir sonraki deney bu adayları ayrı ayrı sınamalıdır.

### 10.3 Maliyet ve hakem darboğazı

Kayıtlı train aşaması 8.712,2 saniye, yaklaşık 2,42 saat sürdü. GPU örneklerinde ortalama kullanım %35,3 ve en yüksek bellek 16.631 MiB idi. Bu değerler modelin sığmadığı anlamına gelmez; seri kod üretimi, hakem beklemesi ve yardımcı forward’lar toplam akışı belirler. Ortalama kullanım, her kernelin verimliliğini tek başına tanımlamaz.

V6’ya geçişte amaç bir yandan hakem maliyetini azaltmak, bir yandan farklılaştırma kaybını yalnız bozuk kola uygulamaktı. Ancak bu ikinci değişiklik de özgün cevabın daha doğru olmasını tek başına garanti etmeyecekti.

![Kod uzunluğu ve çeşitlilik, doğruluğun yerine geçmez.](figures/code_usage.png)
Kod uzunluğu ve çeşitlilik, doğruluğun yerine geçmez.

## 11. V6: hesaplama iyileşti; kanal faydası güçlenmedi

### 11.1 Ön ablasyon ve yönlü logit ayrımı

Ablation, bir bileşenin etkisini ayırmak için diğerlerini olabildiğince sabit tutan karşılaştırmadır. V6 öncesi dört kollu küçük taramada 480 eğitim, 50 değerlendirme sorusu ve RL’siz SFT kullanıldı. Seçilen ana düzenekte özgün cevap dağılımı detach edildi: CF hedefinin bu kol üzerinden gradyan vermesi durdurulup bozuk kod kolu ondan uzaklaştırıldı.

> Llogit-CF = max(0, m − DKL(stopgrad(pözgün) || pbozuk))

Bu yön, iyi kolu sırf uzaklık yaratmak için doğrudan bozma yolunu azaltır. Fakat iyi kolun zaten doğru olduğu varsayımı yoktur. Özgün cevap yanlışsa onun etrafında da ayrışma öğrenilebilir. Prefix bilgi kazancı hedefi kodda bulunsa da ana ayarda ağırlığı sıfırdır; “mevcut fonksiyon” ile “aktif deney bileşeni” ayrılmalıdır.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 59/100 (%59) | 600,94 | 0,00 | 4,245 |
| Baz text | 79/100 (%79) | 1025,79 | 0,00 | 7,206 |
| Abstract | 16/100 (%16) | 22,12 | 15,65 | 0,226 |
| Eğitilmiş direct | 8/100 (%8) | 7,95 | 0,00 | 0,114 |

### 11.2 Hakem hızlandı

Pure-LLM hakem yaklaşımı gpt-oss-120b’ye altılı grubu kısa promptla puanlatır. 200 RL grubunda toplam hakem zamanı yaklaşık 141,4 saniyeye indi; train aşaması 4.884,9 saniyeydi. GPU örnekleme ortalaması %56,4’e çıktı. Bu bir mühendislik ilerlemesidir; daha iyi hakem ödülünün daha iyi test doğruluğu verdiği ayrıca sınanmalıdır.

TA 16/100, TD 8/100; OT 79/100’deydi. TA/TD oranının iki olması, TA’nın orijinal modele göre iyileştiği anlamına gelmez. Eşlenmiş TA–TD karşılaştırmasında 11’e 3 discordant örnek, iki yönlü exact p≈0,057 verir. Test soruları sürekli geliştirmede kullanıldığından bunu doğrulayıcı bir keşif gibi sunmuyoruz.

### 11.3 Eğitim ve inference yolları ayrıştı

HF üretiminde 3-gram tekrar engelleme aktifken vLLM aynı özel kuralı uygulamıyordu; vLLM’de ayrıca presence penalty 0,15 vardı. Bu fark, benzer ağırlıklarla farklı davranış doğurabilir. V6.5 bu şüpheyi ceza kaldırarak sınadı. V6’da random/donor/shuffled/repeated doğruluğu %13–15 ve cevap aynılığı %59–87 aralığında kaldı: kanal faydası hâlâ zayıftı.

800 cevabın kayıtlı dış hakem çapraz kontrolünde yüksek mutabakat olması yararlıdır; fakat iki otomatik hakemin anlaşması mutlak doğruluk değildir. Sembolik olarak eşdeğer birkaç kesir ve oran örneği ayrıca düzeltilmiştir.

## 12. V6.5: yeni eğitim yerine kontrollü teşhis

### 12.1 Teşhis eğitimi büyütmekten farklıdır

V6.5 yeni ağırlık üretmedi; v6 checkpoint’i ve baz modeli farklı bütçe/talimatlarla aynı 100 soruda yeniden değerlendirdi. Bu sayede performans kaybının yalnız abstract kanala mı yoksa genel metinsel çözme becerisine mi yayıldığı soruldu. Trained_text koşulu özellikle kritik kontroldür: eğitilmiş modelin normal çözüm yazabilmesini ölçer.

| Teşhis koşulu | Doğru / 100 | Token / soru | Süre (s) |
| --- | --- | --- | --- |
| original_direct_2048 | 68 | 740,57 | 5,223 |
| original_direct_strict | 62 | 645,42 | 4,550 |
| ta_no_pp_other_question | 15 | 5,60 | 0,098 |
| ta_no_pp_repeated | 14 | 5,96 | 0,100 |
| trained_abstract_no_pp | 17 | 23,26 | 0,232 |
| trained_direct_strict | 12 | 8,20 | 0,115 |
| trained_text | 36 | 506,34 | 3,631 |

### 12.2 İki farklı sorun ayrıldı

Baz direct bütçesini 1.024’ten 2.048’e çıkarmak doğruluğu %59’dan %68’e taşıdı; cevap tavanına ulaşma 23’ten 7’ye indi. Burada gözlenen +9 puan, eğitimden gelmez; üretim bütçesi değişmiştir. Exact paired karşılaştırmada yeni doğru 9, tersine dönen 0 örnek vardı (p≈0,0039).

Trained_text 36/100’de kaldı; baz text 79/100’dü. 21 cevabın en çok 30 tokena düşmesi, kısa tahmine çöküşün bir parçasıdır; daha uzun 79 cevabın yalnız 35’inin doğru olması ise tek sorunun erken kapanma olmadığını gösterir. Eğitim modelin normal çözüm davranışını da bozmuştu.

Presence penalty’nin kaldırılması TA kod uzunluğunu 15,65’ten 16,80’e, doğruluğu 16’dan 17’ye taşıdı. Dolayısıyla bu cezanın önceki bütün başarısızlığın temel nedeni olduğu güçlü biçimde desteklenmedi. Kontrolün değeri, makul bir açıklamayı sınırlamış olmasıdır.

### 12.3 V7’ye taşınan hipotez

İnsan çözümü üzerinde CE anchor kullanmak, baz modelin alışık olduğu çözüm dağılımını korumaya yetmemiş olabilir. V7, doğrudan baz model dağılımını referans alan Self-KL korumasına yöneldi. Aynı anda sayı maskesi ve bozuk kod cezaları da değiştiği için v7’nin toparlanmasını tek başına Self-KL’nin kesin nedensel etkisi olarak etiketlememek gerekir. Küçük ön ablasyonlar bu mekanizmayı destekler, fakat ana koşu tek faktörlü değildir.

## 13. V7: metinsel beceri toparlandı, abstract kanal geriledi

### 13.1 Yeni koruma kaybı

V7 öncesi beş SFT kolunda 480 eğitim / 50 TA / 25 text değerlendirmesi kullanıldı. GRPO yokken ve minimum kod uzunluğu sıfırken çoğu kol greedy üretimde boş diziye çöktü. Bu sonuç, test edilen küçük protokoller için geçerlidir; her model ve eğitimde minimum uzunluğun zorunlu olduğunu kanıtlamaz. Ardından iki Self-KL + minimum-16 takip kolu çalıştırıldı.

| Ön SFT kolu | TA / 50 | Trained text / 25 |
| --- | --- | --- |
| Kontrol / insan-CoT koruması | 8 | 11 |
| Bütün promptu kapat | 1 | 9 |
| Sayı maskesi | 6 | 14 |
| Bozuk kod unlikelihood | 5 | 10 |
| Sayı maskesi + unlikelihood | 4 | 12 |

Takipte sayı maskesi + Self-KL kolu maskeli TA’da 1/50, trained_text’te 19/25; unlikelihood da eklenen kol 4/50 ve 22/25 verdi. Baz text 20/25’ti. Bu, koruma fikrini destekleyen küçük geliştirme verisidir; 22/25 sonucu “beceri yüzde yüz kurtuldu” veya 4/50 sonucu “tam nedensel dil bulundu” anlamına gelmez. Ayrıntılı ham scratch sonuçları repoda bulunmadığından bu ön çalışma sayıları kayıtlı ablasyon raporu düzeyinde kanıttır.

Self-KL, burada ayrı bir modelden etiket istemek değildir. Aynı Qwen’in LoRA kapalı hâli, TEXT promptu ve insan çözümünün ilk 128 tokenı üzerinde öğretmen dağılımını üretir. LoRA açık hâli bu dağılıma yaklaştırılır; eos eklenmez. Böylece kısa insan çözümünü zorla sonlandırma yerine baz dağılım korunmaya çalışılır. Bunun baz modelin kendi serbest üretimindeki bütün muhakemesini koruduğu iddia edilemez.

> Lkoruma = T² DKL(pbaz(· | x, c< t) || pLoRA(· | x, c< t)); burada c insan çözümü prefix’idir.

SFT ağırlığı 1,0; GRPO ağırlığı 0,75’tir. Sayı/denklem tokenları END/ANSWER attention’ından çıkarılır; abstract konumlar sorunun tamamını görebilir. Bozuk kod unlikelihood ağırlığı 0,35, CF marjı 1,25 ve cevap-logit CF marjı 1,5’e yükselir. Presence penalty ve 3-gram kuralı kaldırılır. Bu bileşik müdahale, önceki sürümlerle birçok eksende ayrılır.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 68/100 (%68) | 740,57 | 0,00 | 5,309 |
| Baz text | 79/100 (%79) | 1025,79 | 0,00 | 7,329 |
| Abstract | 7/100 (%7) | 217,93 | 123,94 | 1,617 |
| Eğitilmiş direct | 70/100 (%70) | 822,65 | 0,00 | 5,876 |
| Eğitilmiş text | 71/100 (%71) | 1060,22 | 0,00 | 7,594 |

![V7’de aynı 100 sorudaki ana koşullar. Hata çubukları Wilson %95 aralığıdır; puanlayıcı hatasını kapsamaz. Maskeli HF ayrı protokoldür ve 1/100 otomatik puanla ayrıca gösterilir.](figures/v7_accuracy.png)
V7’de aynı 100 sorudaki ana koşullar. Hata çubukları Wilson %95 aralığıdır; puanlayıcı hatasını kapsamaz. Maskeli HF ayrı protokoldür ve 1/100 otomatik puanla ayrıca gösterilir.

### 13.2 Desteklenen ilerleme ve sınırı

Trained_text %36’dan %71’e, trained_direct %8’den %70’e çıktı. Bu, genel metinsel becerinin güçlü toparlanmasıdır. Baz text %79 hâlâ daha yüksektir; “tamamen eski hâline döndü” sonucu güçlüdür. TD %70 ile OD %68 arasındaki farkta 10 yeni doğru ve 8 kayıp vardır; exact p≈0,815. Baz modeli geçtiği kanıtlanmış değildir. Üstelik v6→v7 direct karşılaştırmasında cevap bütçesi de artmıştır.

### 13.3 Abstract kanaldaki negatif sonuç

TA vLLM’de 7/100, maskeli HF’de 1/100 verdi. VLLM kod uzunluğu 123,94; 91/100 dizide 128 adımlık tavan ve zorunlu kapanış var. Maskeli HF’de 94/100 ve ortalama 126,71 kod görülür. Kod sözlüğünün 64/64 kullanılması ve entropinin 4,849 bit olması bu başarısızlığı telafi etmez.

| Kod koşulu | vLLM doğru /100 | Maskeli HF doğru /100 |
| --- | --- | --- |
| Abstract | 7 | 1 |
| Karıştırılmış | 4 | 4 |
| Rastgele | 1 | 1 |
| Başka soru | 3 | 2 |
| Tek kod | 14 | 7 |

Repeated kontrolü vLLM’de 14/100, maskeli HF’de 7/100 ile özgün diziden daha iyidir. TA’nın random’a karşı 7’ye 1 üstünlüğünde 6–0 discordant örnek ve nominal p=0,031 vardır; fakat shuffled/donor karşılaştırmaları güçlü değildir ve birçok karşılaştırma yapılmıştır. Düşük doğruluk tabanında bu tek sonuç yararlı bir abstract dilin kanıtı olamaz.

### 13.4 Eğitim sinyali ve kök neden iddiası

GRPO’da 1.200 adayın yalnız 26’sı kayıtlı doğru ölçütünü sağladı (%2,17). En yüksek KL 59,318; son adım KL’si 0,156’dır. Yani sürekli 59 düzeyinde kalma değil, büyük bir geçici sıçrama vardır. cf_gain ortalaması +1,480’dir; bu değer üretilen cevabın özgün kod altında bozuk koda göre daha olası olduğunu ölçer, gold doğruluğunu değil.

![V7 GRPO’da kayıtlı KL ve doğru aday sayısı. Sonuç korelasyon gösterir; hangi bileşenin düşük doğruluğa neden olduğunu tek başına ayırmaz.](figures/grpo.png)
V7 GRPO’da kayıtlı KL ve doğru aday sayısı. Sonuç korelasyon gösterir; hangi bileşenin düşük doğruluğa neden olduğunu tek başına ayırmaz.

Uzun diziler, KL sıçraması ve seyrek doğru ödül açık risklerdir; ancak başarısızlığın kesin iki kök nedeni olarak kanıtlanmamıştır. P3 validation’ında GRPO öncesi 1/10, sonrası da 1/10 vardır. Dolayısıyla RL’den önce zaten zayıf olan abstract mekanizma ayrıca incelenmelidir. Sadece kapanışı düzeltip KL katsayısını yükseltmenin yeterli olacağı söylenemez.

### 13.5 Gecikme ve sonlanma sözleşmesi

| Koşul | İlk normal token (s) | Cevap tavanı /100 | Kod tavanı /100 |
| --- | --- | --- | --- |
| Baz direct | 0,084 | 7 | 0 |
| Baz text | 0,089 | 2 | 0 |
| Abstract | 0,959 | 4 | 91 |
| Eğitilmiş direct | 0,086 | 10 | 0 |
| Eğitilmiş text | 0,090 | 5 | 0 |

İlk tokenın normal sözlükten gelmesi onun final cevap olduğu anlamına gelmez. TA’da ilk normal token zamanı kod üretimini de bekler; direct/text üretiminde ara çözümün ilk sözcüğü olabilir. Ortalama token sayısı modelin bastığı kimliklerdir; prefill hesabı ve yeniden hesaplanan prefix işlem maliyeti yalnız bu sayıya sığmaz.

![V7 müdahaleleri; vLLM ve maskeli HF ayrı protokoller.](figures/interventions.png)
V7 müdahaleleri; vLLM ve maskeli HF ayrı protokoller.

![V7 kalite ve gecikme birlikte.](figures/quality_cost.png)
V7 kalite ve gecikme birlikte.

## 14. Aynı sorularda gerçek dönüşümler

Bu bölüm aynı soru kimliğini, gold cevabı ve gerçek model çıktısını karşılaştırır. Örnekler otomatik olarak dört tanı türünden kısa ve okunabilir olanlar seçilerek bulunmuştur; rastgele temsilî örneklem değildir. Amaç mekanizmayı göstermek, başarı oranı tahmin etmek değil. Tam yanıtlar ve ölçümler data/paired_examples.json içinde korunur.

### Gerçek örnek · test:2096
Soru: Compute $\cos 1050^\circ$.
Gold: \frac{\sqrt{3}}{2}
Sol: trained_direct, doğru=False, 0 kod, 0.152 s
\boxed{-\frac{\sqrt{3}}{2}}
Sağ: trained_direct, doğru=True, 0 kod, 1.552 s
To compute $\cos 1050^\circ$, we first reduce the angle to an equivalent angle between $0^\circ$ and $360^\circ$ by subtracting multiples of $360^\circ$.

$$
1050^\circ \div 360^\circ = 2 \text{ remainder } 330^\circ
$$

So,
$$
\cos 1050^\circ = \cos 330^\circ
$$

Now, recall that:
$$
\cos 330^\circ = \cos(360^\circ - 30^\circ) = \cos(-30^\circ) = \cos 30^\circ
$$

And:
$$
\cos 30^\circ = \frac{\sqrt{3}}{2}
$$

### Final Answer:
$$
\boxed{\frac{\sqrt{3}}{2}}
$$

Burada matematiksel kontrol nettir: 1050 mod 360 = 330 ve cos 330° = √3/2. V7’nin doğru sonuca giderken daha çok token ve zaman kullanması, yalnız doğruluk kazanımı değil, çözüm davranışının geri dönmesidir. Trained_direct adına rağmen çözüm metni ürettiği için bunu düşünmesiz kontrol sayamayız.

### Gerçek örnek · test:357
Soru: If $f(x)=x^3+3x^2+3x+1$, find $f(f^{-1}(2010))$.
Gold: 2010
Sol: trained_abstract, doğru=True, 18 kod, 0.234 s
2010
Sağ: trained_abstract, doğru=False, 128 kod, 1.003 s
22010

İnvertibl fonksiyon için f(f⁻¹(a))=a olduğundan gold 2010’dur. V6’nın 18 kodla doğru verdiği örnekte V7 128 koda ulaşıp 22010 yazmıştır. Daha çok kodun mutlaka daha fazla işe yarar düşünce olmadığı tek örnekte görülebilir; toplam tablolar da doğruluk artışı olmadığını doğrular.

### Gerçek örnek · test:357
Soru: If $f(x)=x^3+3x^2+3x+1$, find $f(f^{-1}(2010))$.
Gold: 2010
Sol: trained_abstract, doğru=False, 128 kod, 1.003 s
22010
Sağ: repeated, doğru=True, 128 kod, 0.129 s
 $\boxed{2010}$

Repeated kolun süresi yalnız değiştirilmiş cevabın üretimidir; ortak abstract hazırlık süresi ayrıca kaydedilir. Dolayısıyla 0,129 saniyeyi TA’nın bütün 1,003 saniyesiyle doğrudan “sekiz kat hızlı sistem” diye karşılaştırmak hatalıdır. Burada bilimsel ilgi hızdan çok, anlamsızlaştırılmış dizinin doğru cevabı geri getirmesidir.

### Gerçek örnek · test:48
Soru: Factor the following expression: $7x^2-63$.
Gold: 7(x+3) (x-3)
Sol: trained_abstract, doğru=True, 128 kod, 1.034 s
7(x - 3)(x + 3)
Sağ: random, doğru=False, 128 kod, 0.153 s
777.777......

7x²−63 = 7(x−3)(x+3); özgün dizi bu soruda yararlıdır. Random kolun tekrarlı 7’ler üretmesi kod müdahalesinin çıktıyı etkileyebildiğini gösterir. Ancak diğer örnekte repeated’ın daha iyi olmasıyla birlikte okunduğunda, düzenli ve genellenebilir bir bilgi kodlaması kanıtı henüz yoktur. Yerel olumlu örnek ile sistematik üstünlük farklı iddialardır.

## 15. Bilimsel ve teknik röntgen: neyi biliyoruz?

### 15.1 Sayı maskesi bütün bilgi yollarını kapatmıyor

attention_bias(), END/ANSWER sorgularının seçili PROMPT sütunlarına bakmasını engeller. Fakat maskelenmemiş PROMPT konumları daha önceki sayıları okuyabilir; BEGIN de soruyu okuyabilir. Sonraki katmanlarda ANSWER bu ara konumların bağlamsal vektörlerinden bilgiyi alabilir. Bu nedenle “cevap sayıları doğrudan göremiyor” doğru; “sayı bilgisi yalnız abstract üzerinden gelebilir” kanıtlanmış değildir.

> maskelenmiş sayı → açık PROMPT/BEGIN → sonraki katmanda END/ANSWER

Bu rapor için mevcut attention_bias fonksiyonu, hiç ABS konumu bulunmayan üç katmanlı küçük bir Qwen üzerinde sınandı. Bloklu giriş tokenı değiştirildiğinde END’in birinci katman farkı 0, son normalizasyon sonrası farkı 0,27227 çıktı. Bu yapısal geçiş yolu kanıtıdır; eğitilmiş 4B checkpoint’in bu yolu kullandığının ölçümü değildir. Deney AST ile gerçek maske fonksiyonunu kullanır; sonuç mask_probe.json’dadır.

### 15.2 VLLM ve maskeli HF aynı protokol değil

VLLM worker(), kodları normal causal prefix’e ekler; sayısal attention sütunlarını kapatmaz. Maskeli HF decode_masked_answer() ise prefix cache’i oluşturduktan sonra END ve cevap adımlarına seçili sütun maskesi uygular. V7 için bunlar 7/100 ve 1/100 sonuç verir. Backend farkını performans farkından önce bilgi erişimi farkı olarak etiketlemek gerekir; ham süreler de eşit mekanizmalı hız kıyası değildir.

Ana HF runner.evaluate() yolu blocked_prompt_indices() çağırır ama fonksiyon o kapsamda import edilmemiştir. Başka fonksiyon içindeki import burada geçerli değildir. Bu, v7 sonuçlarının var olmadığı anlamına gelmez: kaydedilmiş maskeli eval dosyaları vardır. Ancak bu ek değerlendirmeyi üreten bağımsız script repoda bulunmadığından aynı değerlendirmeyi tek komutla yeniden üretmenin izlenebilirliği eksiktir. Bulguyu tarihsel koşu üzerinde değişiklik yapmadan raporluyoruz.

### 15.3 Örnekleme politikası ile puanlanan politika

GRPO rollout’ları sıcaklık 0,9/0,5 ve abstract tekrar/sıklık cezalarıyla örnekleniyor. rollout_log_probs() ise izinli logitlere ham softmax uygulayıp bu sıcaklıkları ve cezaları aynı şekilde yeniden kurmuyor. Dolayısıyla örneklenen dağılım qθ ile log-olasılığı türetilen pθ eşit değil. Küçük sıcaklık farkı bile önemlidir: iki logit 0 ve 1 için p(ikincisi)=0,731 iken T=0,5 altında 0,881’dir.

Ayrıca k3 KL tahmini exp(log pref−log p)−(log pref−log p)−1 biçimindedir; beklenen KL yorumu örneklemenin hangi dağılımdan yapıldığına bağlıdır. Bu nedenle kayıtlı sayıya koşulsuz “tarafsız gerçek KL” demek doğru değildir. Tüm rollout/puanlama dönüşümlerinin aynı dağılımı tanımlaması veya açık önem ağırlığı gerekçesi gerekir. Bu kusur doğrudan yarınki ana deneyden önce düzeltilmesi gereken bir matematiksel uyum sorunudur.

### 15.4 Vekil hedefi kazanmak, görevi kazanmak değil

Unlikelihood ve CF ayrımı, özgün yanıta bilgi eklemek yerine bozuk kod altında gold’u bastırarak ilerleyebilir. GRPO cf_gain ise kendi üretilen cevabını daha olası yapmayı ödüllendirir; yanlış ama koda bağımlı bir cevap pozitif gain alabilir. 1125/1200 pozitif gain ile 26/1200 doğru cevabın birlikte görülmesi tam da bu ayrımı izlemeyi gerektirir. Bu oranlar mekanizmanın tek başına nedenini değil, ödül hizası riskini gösterir.

Uzunluk eşikleri ek kaçışlar yaratır: SFT CF yardımcı kayıpları iki koddan kısa dizilerde, GRPO gain kontrolü dört koddan kısa dizilerde atlanır. Empty cezası bu yolu caydırabilir ama semantik faydayı garanti etmez. Test dizisinin 128’e vurması da bir kalite belirtisi değildir; doğal kapanış, başarı ve maliyet birlikte izlenmelidir.

### 15.5 Veri, hakem, ölçüm ve test kapsamı

Sabit 100 soru sürümler boyunca hipotez seçmekte kullanıldı. Birebir train/test ayrımı korunmuş olsa da test seti geliştirme setine dönüştü. Yeni ve dokunulmamış bir holdout üzerinde doğrulama olmadan son p-değerleri genelleme kanıtı olarak sunulmamalı. Gold ve otomatik etiketler yeniden denetlenebilir tutulmalı; v7 review_note alanları bağımsız dış hakem doğrulamasını belgelemiyor.

Hakem promptu soruyu 450, aday cevabı 100 karakterde kesiyor; referans çözüm fonksiyona verilse de prompta eklenmiyor. Bu hız kazandırır fakat son cevabı kaçırabilir. Pure-LLM correct_count, en az 9 puan ve normal stop şartına bağlıdır; tüm matematiksel doğrulukla birebir aynı ölçü değildir.

Süre alanı üretim sorusu içindir; model yükleme ve sonradan aktivasyon replay’i ayrı tutulur. TTFT ilk normal çıktı tokenına kadar süredir; tokenın çözüm mü final cevap mı olduğunu anlayan semantik sayaç değildir. Intervention süresine ortak kod hazırlığı eklenmeden ana yöntemle toplam hız kıyası yapılmaz. train_compute_seconds = elapsed − judge_seconds ise saf GPU kernel zamanı değildir; CPU ve veri taşıma işlerini de içerir.

Yerel CPU test denemesinde 59 test çalıştı: 46’sı normal tamamlandı, 1’i atlandı, 12’si Windows’ta memory-mapped model.safetensors dosyasını temizlerken PermissionError ile ERROR oldu. Geçici dizini izinli çalışma alanına taşımak sonucu değiştirmedi. Bu koşuya “tüm testler geçti” denmedi. Ayrı, dosyaya model yazmayan maske testi geçti. GPU/vLLM doğrulaması bu makinede tekrarlanmadı.

> Bilimsel karar: metinsel beceriyi koruma yönünde güçlü ilerleme var. Güvenilir, faydalı ve daha ucuz bir abstract muhakeme kanalı henüz gösterilmedi. V7’nin olumsuz sonucu yalnız iki hiperparametreye indirgenemez.

## 16. Bir sonraki deney ve kaynak haritası

### 16.1 Öncelik sırası: yeni loss değil, tanımlanabilir deney

- Önce uygulama sözleşmesini onar: HF değerlendirme importu, maskeli değerlendirme scripti ve imzaları, exact attention erişimi ve rollout/puanlama politikası eşliği. Bunlar çözülmeden yeni uzun eğitimden gelen farkı yorumlamak zordur.

- P3 SFT ve final GRPO checkpoint’ini aynı decoder/aynı bütçe altında karşılaştır. Yalnız son modeli ölçmek, abstract kanalın hangi aşamada bozulduğunu ayırmaz. Maskeli ve açık soru erişimini ayrı deney faktörü yap.

- Self-KL korumasını sabit tutup sayı maskesi ve unlikelihood’u 2×2 tasarımla ayır. Büyük bir loss yığını yerine az sayıda tanımlı etkiyi ölç. Aynı başlangıç, veri ve güncelleme bütçesi kullan.

- Gerçek bottleneck iddiası için bütün dolaylı yolları modelle. Tam bir kimlik-dizisi kanalı isteniyorsa soru+koddan alıcıyı yeniden hesaplamak ile öğretmen bağlamsal vektörlerini aktarmanın farklı deneyler olduğunu açıkça yaz. Eğitim/inference grafiği aynı hedef mekanizmaya uymalı.

### 16.2 Gerekli kontroller

Her checkpoint için zero-code, sabit kod, aynı uzunlukta random, shuffled, donor ve özgün kod karşılaştırması yapılmalı. Bozuk kolun yalnız başarısız olması değil, özgün kolun baz modele göre geri kazandığı doğru örnekler ölçülmeli. Donor’ın uzunluğunu ve soru atamasını kaydet; farklı uzunlukları içerik etkisiyle karıştırma. Örnek başına özgün doğru/bozuk yanlış ve ters örnek sayıları raporlanmalı.

Kalite kıyasında eğitilmiş text kontrolünü zorunlu tut. Aynı cevap bütçesinde özgün model ve eğitim görmüş model karşılaştırması; eşit ara-token bütçesinde text ve abstract; benzer doğruluk düzeyinde toplam süre/token frontier’i ayrı sorulardır. Tek bir dört koşullu tablo bütün bu nedensel iddiaları aynı anda çözmez.

### 16.3 Devam etme ölçütü

Önce 25–50 geliştirme sorusunda asgari kanal faydası aranmalı: özgün kodun zero-code ve random’a tutarlı üstünlüğü, korunmuş trained_text, kontrollü kapanış. Sonra önceden ayrılmış yeni holdout ve birden fazla seed üzerinde teyit edilmeli. Başarı sürerse LoRA rankı, eğitim verisi ve RL bütçesi ölçeklenir. Mevcut durumda daha büyük modele hemen geçmek, bilgi yolu ve hedef uyumu kusurlarını çözmez.

Proje mühendislik ve tanı altyapısı açısından gelecek vaat ediyor: model satırları, eğitim, export, üretim, müdahale ve günlükler mevcut. Yöntemin etkili bir abstract dil öğrendiğine dair vaat ise henüz gerçekleşmedi. En yakın somut kazanım, metinsel beceriyi bozmadan ara kanalın ölçülebilir katkısını küçük ve temiz bir deneyde göstermektir.

| Kaynak | Ne için kullanıldı? |
| --- | --- |
| experiments/abstract-cot-qwen3-4b-{sürüm}/manifest.json | Sabit veri/model revision, ayarlar, örnekleme |
| data/{train,validation,test}.json | Soru kimliği, gold, bölümler arası çakışma |
| training.jsonl / traces/ / trace-timing.jsonl | Fazlar, kayıplar, kod üretimi, süre |
| grpo.jsonl / gpu.jsonl / events.jsonl | Ödül, KL, hakem, donanım ve oturum maliyeti |
| vllm/{full,interventions}/answers.jsonl + manual-review.csv | Ham yanıt, kayıtlı etiket, token ve gecikme |
| v7/masked_eval/*.jsonl | Özel HF protokolü; otomatik puan kaynağı |
| abstract_cot_pilot/{modeling,grpo,protocol,runner,vllm_backend,judge}.py | Matematik–kod eşliği ve çalışma yolları |
| reports/project-xray-20261205/audit.json + data/ | Yeniden hesaplanan metrik ve kanıt envanteri |

### 16.4 Matematikten koda yürüyüş

| Konum (abstract_cot_pilot/) | İşlem / denetlenecek sözleşme |
| --- | --- |
| protocol.py:77–95 | Dizi segmentleri, hedef maskesi ve izinli attention kenarları |
| modeling.py:56–98 | Donmuş temel model, LoRA, yeni satırlar ve adapter kaydı |
| modeling.py:100–181 | Prompt, SFT batch, text prefix ve Self-KL hedefi |
| modeling.py:183–235 | 4D attention bias ve sayı konumlarının seçimi |
| modeling.py:297–411 | CF marjı, logit ayrımı, unlikelihood, teacher distillation |
| modeling.py:425–505 | Cevap/kod CE dengesi ve marjinal entropi kaybı |
| modeling.py:549–736 | Tekli/gruplu decode ve maskeli cevap cache yolu |
| runner.py:374–554 | Trace üretimi, fazlar, optimizer, checkpoint ve devam |
| grpo.py:31–83 / 116–281 | Rollout log-olasılığı, örnekleme, ödül ve gradyan |
| vllm_backend.py:54–185 | Greedy izinli-token üretimi, süre, kod replay ve kayıt |
| judge.py:43–65 | Hakem girdisi ve karakter kesme sözleşmesi |

Tablodaki satır numaraları v7 sonuç commit’i 63118cc üzerindedir. Daha eski davranışı incelerken güncel dosyaya bakmak yerine ilgili sürüm commit’indeki dosya okunmalıdır. Tam kaynak ağacı, ayarlar ve çıktı kayıtları bu ayrımı yapmak için korunmuştur.

Bu raporun yeniden üretim kaynakları aynı klasördeki audit_evidence.py, build_reports.py, report_content.py, audit.json ve data/*.csv dosyalarıdır. Tarihsel raporlar korunur; bu belge onların daha güçlü ifadelerinin eleştirel güncellemesidir. Model ağırlıkları repoda yer almadığından kayıtlar tek başına GPU koşusunu yeniden oynatmaya yetmez; checkpoint/export erişimi de gerekir.

### Hesaplama oturumlarının özeti
| Sürüm | Train oturumu (dk) | Ort. GPU (%) | Tepe VRAM (MiB) |
| --- | --- | --- | --- |
| pilot-002 | 6,7 | 45,2 | 11260 |
| v2 | 31,0 | 55,0 | 11748 |
| v3 | 41,6 | 39,9 | 14733 |
| v4 | 126,1 | 53,8 | 18735 |
| v5 | 145,2 | 35,3 | 16631 |
| v6 | 81,4 | 56,4 | 17211 |
| v7 | 148,9 | 55,1 | 12169 |
Train oturumu trace üretimini, SFT’yi, varsa RL ve hakem beklemesini içerir; saf GPU kernel süresi değildir.
