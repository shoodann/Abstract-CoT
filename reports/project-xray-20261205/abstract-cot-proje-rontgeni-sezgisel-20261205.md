# Abstract-CoT Proje Röntgeni — Sezgisel

5 Aralık 2026 · Pilot-002 → v7 · Kaynak commit: 37c46852f967dbaa2f72050b45a090b4b08fc2e6

Bu belge, aynı adlı PDF’nin metinsel kaynağıdır. Bölüm numaraları teknik ve sezgisel raporda eşleşir.

## 1. Raporu okuma rehberi ve kanıtın kapsamı

Bu hikâyenin başında basit bir istek vardı: model uzun uzun yazıyla düşünmek yerine, kendi kısa işaretleriyle düşünüp aynı doğru cevaba daha ucuza ulaşabilir mi? İlk çalışan deneyden v7’ye kadar giderek şunu öğrendik: modele yeni işaretler yazdırmak, o işaretleri işe yarar hâle getirmekten çok daha kolay.

### 1.1 İki belgeyi nasıl kullanmalı?

Bu PDF önce büyük resmi kurar. Aynı numaralı teknik bölüm, oradaki fikrin kodunu, formülünü ve ölçüm sınırını açar. Burada 7. bölümde “tek işarete sıkışma”yı anladıysan teknik 7. bölümde hangi eğitim ayarlarıyla ortaya çıktığını bulursun. Bölümler aynıdır; paragraflar birbirinin sözcük sözcük çevirisi değildir.

### 1.2 Neye bakarak konuşuyoruz?

Burada geçen birkaç kayıt sözcüğünü sabitleyelim: checkpoint modelin kaydedilmiş hâli, manifest deneyin veri ve ayar kimliği, hash içeriğin değişip değişmediğini denetleyen özettir. Smoke kısa çalışma kontrolü, vLLM hızlı metin üretim motoru, HF ise modelin eğitim ve özel değerlendirme tarafında kullandığımız uygulamadır. Bunları bir sonuç değil, sonucun hangi şartlarda çıktığını gösteren etiketler olarak oku.

Kodun sürüm geçmişine, eğitim günlüklerine, gerçek cevaplara ve daha önce verilmiş doğruluk kararlarına baktık. 4.400 vLLM cevabının kayıt ve puanlama kökenini çıkardık; son sürümdeki 500 özel maskeli değerlendirme cevabını ayrıca inceledik. Sayıları yalnız eski raporlardan kopyalamadık; süre ve token ortalamalarını yeniden hesapladık.

Buna rağmen “4.900 cevabın hepsini yeniden elle çözdük” demiyoruz. Önceki inceleme kararlarını nerede kullandığımızı, nerede yalnız otomatik puan bulunduğunu belirtiyoruz. Bir sınav kâğıdını arşivden bulmak, eski notunu toplamak ve kâğıdı yeniden notlandırmak üç ayrı iştir. Burada çoğunlukla ilk ikisi yapıldı; seçili gerçek örnekler matematiksel olarak ayrıca kontrol edildi.

> Rapor boyunca üç cümleyi ayır: “Bunu gördük.” “Böyle olmuş olabilir.” “Bunu kontrollü karşılaştırmayla gösterdik.” Araştırmanın güvenilirliği bu ayrımda yatıyor.

### 1.3 Sonucu baştan bilmek

En son model normal metinle yeniden iyi çözüm üretebiliyor. Bu önemli bir toparlanma. Fakat özel kodlarla çözüm yolu hâlâ baz modelden çok geride. Yani altyapı ve teşhis ilerledi; hedeflenen verimli yeni düşünme dili henüz ortaya konmadı. Sonraki bölümler bu sonuca nasıl geldiğimizi anlatıyor.

## 2. Araştırma sorusu ve başarı ölçütü

### 2.1 Uzun çözüm yerine kısa not defteri

Bir öğrencinin bir sayfa çözüm yerine birkaç kısa sembolle kendine not aldığını düşün. İyi not, kısadır ama sınavda doğru cevabı buldurur. Bizim özel tokenlarımız bu not defterinin alfabesi. Token, modelin bir üretim adımında seçtiği kimliktir; bir harf, hece veya özel işaret olabilir. CoT, cevaptan önceki ara çözüm akışıdır.

Hedefimiz öğrencinin daha az yazması değil, yeterince iyi çözüp daha az yazması. Öğrenci bütün çözümü bırakıp rastgele tahmin yaparsa çok hızlanır; bu başarılı sıkıştırma sayılmaz. İlk deneylerde karşılaştığımız temel tuzak buydu.

### 2.2 Üç sorunun üçünü de cevaplamak gerekir

- İşaretler gerçekten üretiliyor mu? Hiç not almadan cevap veriliyorsa ortada özel bir not dili yoktur.

- İşaretler işe yarıyor mu? Doğru notu rastgele bir notla değiştirince başarı düşmüyorsa, model asıl işi başka yoldan yapıyor olabilir.

- Kazanç var mı? Benzer doğruluk korunurken daha az token ve süre harcanıyor mu?

Bir soruya hem soru metni hem özel notlar veriliyorsa, model notları yok sayıp soruyu yeniden çözebilir. Bunun tersi de mümkündür: notlar modelin kafasını karıştırabilir. Bu yüzden “kodlar değişince cevap değişti” demek yetmez; değişimin doğru cevaba katkısı olması gerekir.

### 2.3 Neden 64 sembol ilginç ama yeterli değil?

64 seçenek, tek seçimde 6 bitlik bir seçim alanı verir; 128 sembollük dizinin teorik kombinasyon alanı çok büyüktür. Fakat büyük bir not defteri, içinde yararlı not bulunduğunu göstermez. Rastgele bir şifre de çok çeşitli görünür. Kullanılan sembol sayısını ve çeşitliliği ölçmek başlangıçtır; ne işe yaradığını ayrıca sınarız.

Bu yüzden projeyi değerlendirirken “daha çok kod kullanıyor” ile “daha çok problemi çözüyor” cümlelerini ayrı tutacağız. İlkinde birkaç kez başarı sağladık. İkincisinde henüz yeterli sonuç alamadık.

## 3. Model, özel alfabe ve eğitilebilir ağırlıklar

### 3.1 Aynı modelin yanına küçük bir öğrenme katmanı

Temel model Qwen3-4B. Bunu büyük, önceden eğitilmiş bir uzman gibi düşün. LoRA, uzmanın bütün beynini baştan eğitmek yerine bazı hesaplama yollarına küçük ayar mekanizmaları eklememizdir. Bu ayarlar küçük olsa da uzmanın çalışma alışkanlığını ciddi biçimde değiştirebilir. Sonraki sürümlerde normal çözme becerisinin bozulması bunun örneği oldu.

İlk sürümlerde yaklaşık 33,2 milyon, sonraki sürümlerde 66,2 milyon sayı eğitildi. Son sayı yaklaşık 4,09 milyarlık kayıtlı toplamın %1,62’si. “Az ağırlık eğitiyoruz” bellek ve zaman açısından avantajdır; “eski beceriyi kesin koruruz” garantisi değildir.

### 3.2 Yeni alfabe nasıl görünüyor?

> Soru → <beginabstract> → <token_12>, <token_7>, … → <endabstract> → normal cevap

64 içerik tokenı ve iki sınır işareti var: toplam 66 yeni token. Başlangıç işaretini bizim kod ekliyor. Model sonra izin verilen özel işaretlerden seçim yapıyor; bitiş işareti gelince normal cevap alfabesine dönüyor. Model <token_12> adını görüyor diye onun “çarpma” demek olduğunu bilmiyor. Anlamlı kullanım gelişecekse eğitim sırasında gelişecek.

Embedding, her tokenın model içine girerken kullandığı sayı vektörüdür. Qwen’de aynı tablo çıktı seçiminde de paylaşılıyor. Biz yeni tokenların bu satırlarını da eğitiyoruz. Ama her özel tokenın her soruda aynı bağlamsal anlamı taşıması gerekmez: insan dilindeki “yüz” sözcüğünün bağlama göre değişmesi gibi, tek kimlik farklı bağlamlarda farklı temsiller oluşturabilir.

### 3.3 İki farklı kapı

Çıktı maskesi, “bu aşamada hangi işaretleri yazabilirsin?” kapısıdır. Attention maskesi, “hangi eski konumlara bakabilirsin?” kapısıdır. Özel alfabe açıkken normal kelime seçimini engellemek, soruyu veya önceki çözümü okuyamamak anlamına gelmez. Bu iki maskeyi karıştırmamak bütün hikâyeyi anlamayı kolaylaştırır.

Eğitimi HF ile, hızlı cevap üretimini çoğunlukla vLLM ile yaptık. Bunlar aynı ağırlıkları çalıştıran farklı motorlar. Birine bilgi okumayla ilgili özel kural ekleyip diğerine eklemezsek yalnız motor değişmiş olmaz; modelin görebildiği bağlam da değişir. V7’deki önemli farklardan biri budur.

## 4. Veri, promptlar ve karşılaştırma protokolü

### 4.1 Aynı sınav kâğıdı neden önemli?

MATH-lighteval içinden Level 4–5 matematik soruları seçildi. Başlangıçta 25 test sorusu vardı; sonra 100’e çıktık. Aynı 100 soru v4’ten v7’ye korundu. Böylece örneğin “bu soruyu eskiden çözüyor, şimdi çözemiyor” diyebiliyoruz. 25 soruda tek cevap 4 puan, 100 soruda tek cevap 1 puan değiştirir; bu iki ölçeği karıştırmamalıyız.

| Sürüm | Train / Val / Test | Faz / Rank | RL grubu |
| --- | --- | --- | --- |
| pilot-002 | 1.000 / 50 / 25 | 4 / 16 | Yok |
| v2–v3 | 1.000 / 50 / 25 | 6 / 16 | 180 |
| v4 | 3.800 / 100 / 100 | 6 / 32 | 300 |
| v5–v6 | 2.600 / 100 / 100 | 4 / 32 | 200 |
| v6.5 | Yeni eğitim yok | v6 ağırlıkları | Yok |
| v7 | 2.600 / 100 / 100 | 4 / 32 | 200 |

Eğitim soruları modele alıştırma yaptırdığımız sorular; validation, gelişmeyi takip ettiğimiz kontrol grubu; test ise ölçüm için ayrılan grup. Metin olarak aynı sorunun eğitim ve testte bulunmadığı kontrol edildi. Ancak bu matematik sorularının modelin çok eski ön eğitiminde hiç görülmediğini buradan bilemeyiz.

### 4.2 Gerçekte modelden ne istiyoruz?

> Sistem: You solve mathematical problems carefully and accurately.
Direct: Return your final answer without explaining your reasoning.
Text: Work through the problem carefully, then give your final answer.

“Text” koşulunda normal cevap içinde çözüm yazmasını istiyoruz. Qwen’in native thinking anahtarı burada bütün koşullarda kapalı. Bu yüzden text = özel think modu açık demek değil. Direct koşulunda çözüm yazmamasını söylüyoruz ama zorla engellemiyoruz; son model bazen yine uzun uzun çözüm yazıyor.

| Kısaltma | Model / ara yol | Ne ölçüyor? |
| --- | --- | --- |
| OD / original_direct | Baz model; özel kod yok | Doğrudan cevap talimatı |
| OT / original_text | Baz model; metinsel çözüm | Öğrenme öncesi çözüm referansı |
| TD / trained_direct | Eğitilmiş model; özel kod yok | Normal davranışın korunması |
| TT / trained_text | Eğitilmiş model; metinsel çözüm | Metinsel muhakeme kontrolü |
| TA / trained_abstract | Eğitilmiş model; özel kod → cevap | Hedeflenen abstract yol |

### 4.3 Sınav süresi herkeste aynı mı?

Bütçeler ilk sürümlerde direct cevap için 1.024, text için 4.096 token; abstract kod için 128 adımdı. V7 direct/abstract cevap bütçesini 2.048’e çıkardı. Dolayısıyla sonuçlar yalnız alfabe farkını ölçen kusursuz eşit maliyetli bir yarış değil. Bütçeyi ve fiilen kullanılan tokenları birlikte göstermemiz gerekiyor.

Kod kısmı 128 adıma geldiğinde program kapanışı ekleyebilir. Bu, öğrenci notunu bitirdi demek değil; süre dolduğu için kalemi bıraktırdık demek. Cevabın da ayrıca yarıda kesilmesi mümkün. İki ayrı kesilme kaydını izliyoruz.

## 5. Eğitim döngüsü ve öğrenme hedefleri

### 5.1 Önce öğretmenin çözümüne bakarak not al

İlk eğitim türünde modelin önünde soru, insanın yazdığı çözüm, özel kodlar ve doğru cevap var. Fakat cevap üretilecek konumların insan çözümüne doğrudan bakması engelleniyor. Kod konumları çözümü okuyabiliyor. Amaç, öğretmenin uzun açıklamasından yararlı bilgiyi özel notlara taşıyıp cevaba oradan yardımcı olmak.

Bu bir dikkat/attention düzenlemesi. “Görmek” dediğimiz, ilgili konumun diğer konumun vektöründen bilgi okuyabilmesi. Ağırlıklar bu eğitim sırasında değişiyor; token adları kendi başına büyülü anlama kavuşmuyor. Model, o tokenları kullanırken nasıl işlem yapacağını öğreniyor.

### 5.2 Sonra öğretmenin çözümü olmadan dene

İkinci türde insan çözümü kaldırılıyor. Model yalnız sorudan özel kodlar üretiyor. Bu kod dizisi eğitimde tekrar kullanılıyor; doğru cevap ise yine veri setinin gold cevabı. Kendi yanlış cevabını doğru diye ezberletmiyoruz. Self-distillation, bu anlamda modelin kendi ürettiği ara yolu kullanarak öğrenmesi.

Bu iki tür sırayla uygulanıyor. V7’de 2.600 eğitim sorusu dört ayrı 650’lik parçaya dağılıyor. Hepsi dört defa baştan çözülmüyor. İlk parçanın başlangıç kodları rastgele hazırlanıyor; sonraki parçalarda model gerçekten token token kod üretiyor. Bu yüzden eğitimin her saniyesi inference değil.

### 5.3 Eğitim neden bazen şaşırtıcı hızlı?

Cevap metni zaten elimizdeyse model bütün hedef konumları aynı forward içinde puanlayabilir. Buna teacher forcing denir. Serbest üretimde ise sonraki tokenı görmek için öncekinin çıkmasını bekler. Tahtadaki tamamlanmış çözümü kontrol etmek ile çözümü sıfırdan satır satır yazmak arasındaki fark gibi. Eğitimde ayrıca gradyan hesabı var; fakat işlem biçimleri farklı olduğundan sadece saniye/token kıyası yanıltabilir.

### 5.4 Ödülle öğrenme ve ek kurallar

GRPO’da aynı soruya birkaç aday cevap çıkarıyoruz; daha iyi puan alan yolları güçlendirmeye çalışıyoruz. Bütün adaylar aynı kötülükteyse hangisinin daha iyi olduğunu söyleyen sinyal zayıf kalıyor. Kod çeşitliliği ödülü, eski beceriyi koruma kaybı ve bozuk kodla yanlış cevap vermeyi teşvik eden ek kayıplar da zamanla eklendi.

Bu ek kuralları bir öğrencinin çalışma yönergeleri gibi düşün: “tek işareti tekrarlama”, “eski matematik becerini unutma”, “başkasının notuna aynı cevabı verme”. Kuralları tutturmak sınavı doğru çözmekle aynı şey değildir. Son sürümde bazı kurallar çalışırken görev başarısının düşmesi bu ayrımı çok açık gösterdi.

## 6. İlk pilot: çalışan sistem, boş abstract kanal

### 6.1 İlk amaç bütün hattı çalıştırmaktı

Sayısal deneyden önce bağımsız proje, kısa smoke kontrolleri, modeli birleştirip export etme ve vLLM üretimi adım adım kuruldu. Resume dediğimiz özellik tamamlanmış işleri atlayarak devam etmektir; eğitimde ayrıca son kayıtlı ağırlık ve optimizer durumunu geri açar. Kayıt öncesindeki son işlerin tekrarı gerekebilir.

| Commit | Hazırlık adımı |
| --- | --- |
| a1fd5e2 | Bağımsız LoRA pilotu ve dondurulmuş deney kayıtları |
| d515e0c | Smoke batch profili ve sade promptlar |
| c8bec01 | Checkpoint inference ve birleşik HF export |
| 92884b1 | Varsayılan vLLM; diagnostics üretim sayacından ayrı |
| 6da9444 | Eşlenmiş müdahaleler ve görünmeyen stop tokenı kontrolü |
| 5dbebdf | Tek donör yerine soru sırasına göre döngüsel donör |
| 8fd65b6 / a433e72 | Gerçek checkpoint kaydı, dört faz ve resume yolu |

Önce yeni tokenları ekledik, LoRA eğitimi kurduk, modeli kaydedip vLLM’de ürettik ve sonuçları dosyalara yazdık. İlk checkpoint kaydında save_adapter import edilmediği için eğitim durmuştu. Bu matematik fikrinin çökmesi değil, kayıt yolunun gözden kaçmasıydı. Sonra gerçek kaydetme ve kaldığı yerden devam etme testleri eklendi.

Tamamlanan pilotta 1.000 eğitim, 25 test sorusu ve henüz RL yoktu. Bir motorun çalıştığını kanıtlamak için iyi bir adımdı. Ama motorun istediğimiz işi yaptığını ayrıca ölçmemiz gerekiyordu.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 18/25 (%72) | 596,28 | 0,00 | 4,146 |
| Baz text | 20/25 (%80) | 858,60 | 0,00 | 5,923 |
| Abstract | 7/25 (%28) | 5,68 | 0,00 | 0,109 |
| Eğitilmiş direct | 3/25 (%12) | 4,92 | 0,00 | 0,092 |

### 6.2 Model not defterini boş bıraktı

En belirleyici bulgu: 25 sorunun tamamında sıfır özel içerik kodu. Model başlangıçtan sonra kapanışa atlayıp kısa cevap tahmin ediyordu. 7 soruyu doğru bilmesi özel dil öğrendiği anlamına gelmiyordu; özel dizi hiç oluşmamıştı.

Çok hızlıydı: yaklaşık 0,109 saniye. Fakat bu hız, 80 puanlık çözüm kalitesini 28 puana indirerek geliyordu. Bir sayfa çözüm yerine cevap anahtarından tahmin yapan öğrencinin hızlı olması gibi. Hız rakamını bağlamından koparınca başarı varmış gibi görünebilirdi.

### 6.3 Bir de gizli arka kapı vardı

İlk düzende başlangıç işareti öğretmenin çözümünü okuyabiliyor, cevap da bu işaretin içinde biriken bilgiyi okuyabiliyordu. Yani ortada özel not yokken bile öğretmen bilgisi aradan sızabiliyordu. Bu yol v2’de kapatıldı. Daha sonra öğrendiğimiz ders şuydu: bir satırın üstünü kapatmak, o satırın bilgisini daha önce okumuş herkesi susturmak değildir.

> İlk pilotun gerçek sonucu: sistem çalışıyor, fakat özel muhakeme mekanizması henüz çalışmıyor. Bunu erken görmek, sonraki deneyi doğru seçmemizi sağladı.

![Sürümler arası doğruluk; N=25 ve N=100 ayrı paneller.](figures/timeline.png)
Sürümler arası doğruluk; N=25 ve N=100 ayrı paneller.

## 7. V2: sızıntı onarımı ve tek kod çöküşü

### 7.1 Bu sefer boş geçmesin dedik

Başlangıç işaretinden öğretmen çözümü sızmasını düzelttik. Kod öğrenme kaybı ile cevap kaybını dengeledik. İlk kez ödüllü öğrenme ekledik. Aynı 25 soruyu tekrar ölçtük. Ama bir kusuru kapatınca modelin başka bir kolay yol bulabildiğini gördük.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 18/25 (%72) | 596,28 | 0,00 | 4,154 |
| Baz text | 20/25 (%80) | 858,60 | 0,00 | 6,056 |
| Abstract | 3/25 (%12) | 132,08 | 127,24 | 0,969 |
| Eğitilmiş direct | 4/25 (%16) | 48,84 | 0,00 | 0,391 |

### 7.2 Defter doldu ama tek işaretle

Model artık boş not üretmiyordu. Neredeyse 128 kodun tamamını dolduruyordu. Fakat hep aynı tokenı yazıyordu: <token_1>, <token_1>, <token_1>… Bu, “uzun düşünce üret” baskısının yararlı içeriğe dönüşmediği bir çöküş biçimi.

Bir öğrenciyi “en az bir sayfa yaz” diye zorlayınca bütün sayfaya aynı sözcüğü yazması gibi. Kâğıt dolu, ama çözüm yok. Özel dizi uzunluğu 127,24’e çıkarken doğruluk 3/25’e düştü. Uzunlukla muhakeme kalitesini ayırmak zorundaydık.

### 7.3 Ödül neden tek başına kurtarmadı?

Ödüllü öğrenmede birkaç aday arasında daha iyisini arıyoruz. Çoğu grupta hepsi yanlışsa, karşılaştırma “hepsi aynı” diyor. 180 grubun 141’inde böyle oldu. Yol gösterecek fark olmayınca modelin iyi bir çözüm alışkanlığı kazanması zorlaştı.

Bazı güncellemelerde model önceki davranışından çok uzaklaştı. KL dediğimiz sayı bu uzaklaşmayı takip ediyor. V2’de büyük bir sıçrama görüldü. Bir sonraki adım, yalnız daha çok ödül denemek değil, özel alfabenin nasıl öğrenildiğini ve neden tek koda sıkıştığını değiştirmekti.

## 8. V3: çeşitlilik geri geldi; anlam henüz gelmedi

### 8.1 Daha çok sembol kullanmayı öğrettik

V3’te kod seçimini gerçekten izin verdiğimiz küçük alfabe içinde öğrettik. Tek kodun her yere yayılmasını azaltan dengeleme ve tekrar cezaları ekledik. Böylece model artık bir sürü farklı işaret kullanmaya başladı.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 18/25 (%72) | 596,28 | 0,00 | 4,121 |
| Baz text | 20/25 (%80) | 858,60 | 0,00 | 5,925 |
| Abstract | 6/25 (%24) | 118,24 | 112,96 | 0,880 |
| Eğitilmiş direct | 3/25 (%12) | 5,48 | 0,00 | 0,095 |

53 farklı kod kullanıldı; bir soruda ortalama 23 civarında farklı işaret vardı. Bu, önceki tek sembol çöküşüne göre açık bir ilerleme. Fakat asıl soru değişmedi: bu işaretler doğru çözümü gerçekten taşıyor mu?

### 8.2 Notları karıştırırsak ne olur?

Dört bozma yaptık: sırayı karıştırmak, aynı uzunlukta rastgele kod koymak, başka sorunun kodunu vermek ve tek kodu tekrar etmek. Cevap her seferinde yeni bağlamdan yeniden üretildi. Eski cevabın belleğini gizlice kullanmaya devam etmedik.

Gerçekten yararlı bir nota sahipsen başka sorunun notunu koyunca başarın düşmeli. Bizde özgün kod 6/25 doğruyken rastgele ve başka sorunun kodu 7/25 verdi. Bu, “özel alfabe çeşitli görünüyor ama yararlı içerik kanıtı zayıf” sonucuna götürdü.

### 8.3 Çeşitlilik neden yanıltabilir?

Bir deftere 53 farklı işaret çizmek, matematik problemini özetlemek değildir. Rastgele bir çizim de çeşitli olabilir. Model ek hesaplama adımlarından yararlanıyor, soruyu doğrudan çözüyor veya belirli yazı kalıplarını taklit ediyor olabilir. Müdahaleler bu seçenekleri ayırmaya başlıyor ama her şeyi tek seferde açıklamıyor.

> V3 bize gerçek bir alt başarı verdi: üretim artık tek koda hapsolmuyordu. Fakat bir sonraki aşamada çeşitlilik değil, kodun göreve katkısı hedeflenmeliydi.

## 9. V4: bilgi taşıma hedefi ve karşılaştırma kusuru

### 9.1 İyi not ile bozuk not arasında fark olsun

V4’te eğitimin içine açık bir karşılaştırma koyduk: doğru kod dizisiyle cevap daha kolay, bozuk diziyle daha zor üretilsin. Buna counterfactual, yani karşıolgusal kontrol diyoruz. Aynı öğrencinin aynı soruyu, yalnız notu değiştirilerek çözmesi fikri.

Ayrıca eğitim sorusu 3.800’e, test 100’e çıktı; LoRA kapasitesi artırıldı. Öğretmenin cevap dağılımından ve iç temsilinden daha fazla şey aktarmaya çalıştık. Ancak deneyin bir kontrol kolunda önemli bir fark gözden kaçmıştı.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 59/100 (%59) | 600,94 | 0,00 | 4,165 |
| Baz text | 79/100 (%79) | 1025,79 | 0,00 | 7,100 |
| Abstract | 19/100 (%19) | 18,68 | 11,96 | 0,198 |
| Eğitilmiş direct | 24/100 (%24) | 188,96 | 0,00 | 1,353 |

### 9.2 Sadece notu değiştirmemişiz

İyi kod kolunda öğretmenin çözümü de varken, bozuk kod kolunda yoktu. Böyle bir yarışta sonucu yalnız not kalitesine bağlayamayız. Bir öğrenciye öğretmenin açıklamasını da verip diğerinden yalnız notla çözmesini istemek gibi. V5’te iki tarafın koşulları eşitlendi.

### 9.3 Ölçümde de hata yakalandı

Modelin normal metinle verdiği bazı doğru cevaplar otomatik okuyucunun beklediği kutulu biçimde değildi. 18 doğru trained_direct cevabı bu yüzden kaçmıştı. Elle inceleme kaydından sonra başarı 6’dan 24’e çıktı. Model bir anda zeki olmadı; bizim ölçümümüz düzeldi.

Bu ayrım bilimsel olarak çok önemli. Sonuç değişince önce “yöntem iyileşti mi, yoksa ölçüm mü düzeldi?” diye sormalıyız. Burada her ikisini ayrı ayrı kayıt altına alma ihtiyacı ortaya çıktı.

Abstract cevaplar 19/100’de ve çok hızlıydı; metinsel baz model 79/100’dü. 12 kodluk kısa dizinin hızı ilginçti ama kalite çok düşük olduğu için beklenen somut verimlilik kazanımına ulaşmamıştık.

## 10. V5: simetrik müdahale ve yetersiz ayrışma

### 10.1 İki kolu gerçekten aynı koşula getirdik

V5’in ana düzeltmesi iyi ve bozuk notun aynı soru, aynı erişim ve öğretmen çözümü olmadan karşılaştırılmasıydı. Böylece kontrolün daha adil olması sağlandı. Ayrıca iki farklı notun içeride neredeyse aynı vektöre dönüşmesini azaltmaya çalıştık.

Kosinüs benzerliği, iki vektörün ne kadar aynı yöne baktığını ölçer. Burada bunu “model iyi ve bozuk notu içeride ayırt ediyor mu?” sorusuna yardımcı işaret olarak kullandık. Ama farklı vektör üretmek de tek başına doğru çözüm demek değil.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 59/100 (%59) | 600,94 | 0,00 | 4,158 |
| Baz text | 79/100 (%79) | 1025,79 | 0,00 | 7,089 |
| Abstract | 19/100 (%19) | 28,11 | 21,55 | 0,263 |
| Eğitilmiş direct | 12/100 (%12) | 18,42 | 0,00 | 0,184 |

### 10.2 Daha uzun not, aynı başarı

Ortalama kod uzunluğu yaklaşık 12’den 22’ye çıktı; daha çok kod kullanıldı. Başarı yine 19/100 kaldı. Bozuk notlarla da 16–18 doğru cevap geliyordu. Çoğu cevabın notu değiştirsek de aynı kalması, notun beklediğimiz kadar belirleyici olmadığını düşündürdü.

Sorunun kendisi açık olduğu için model onu yeniden çözebilir; bu makul bir ihtimal. Fakat bunu tek neden diye ilan edemeyiz. Öğrenme hedefi zayıf olabilir, öğrendiği şey yanlış olabilir veya modelin genel çözme becerisi bozulmuş olabilir. Sonraki teşhisler bu ihtimallerden bazılarını test etti.

### 10.3 Neden makineyi büyütmek ilk cevap değildi?

Bu eğitim yaklaşık 2,42 saat sürdü; GPU ortalama %35 dolulukla örneklendi. Bütün vaktin hesaplamaya gitmediğini anladık. Dış hakem beklemesi ve seri üretim de süreyi etkiliyordu. Daha fazla GPU belleği tek başına yanlış öğrenme hedefini veya hakem beklemesini çözmez.

> V5’te daha düzgün kontrol ve daha geniş not kullanımı vardı. Fakat yararlı yeni dil sonucu hâlâ yoktu. Bir sonraki adım hem hesaplama akışını hem de kodun nasıl ödüllendirildiğini iyileştirmekti.

![Kod uzunluğu ve çeşitlilik, doğruluğun yerine geçmez.](figures/code_usage.png)
Kod uzunluğu ve çeşitlilik, doğruluğun yerine geçmez.

## 11. V6: hesaplama iyileşti; kanal faydası güçlenmedi

### 11.1 Bozuk notu iyi nottan uzaklaştırdık

V6’da iyi notun cevabını bu karşılaştırma kaybında sabit hedef gibi tuttuk, bozuk notun cevabını ondan uzaklaştırdık. Amaç, modelin fark yaratmak için iki kolu birden bozmasını azaltmaktı. Bunu küçük ön deneylerle seçtik.

Bu yaklaşımın sınırı basit: iyi diye adlandırdığımız notun cevabı gerçekte yanlışsa, bozuk notu ondan uzaklaştırmak doğru cevabı kendiliğinden öğretmez. Ayrım yapmak ile problemi çözmek yine farklı işler.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 59/100 (%59) | 600,94 | 0,00 | 4,245 |
| Baz text | 79/100 (%79) | 1025,79 | 0,00 | 7,206 |
| Abstract | 16/100 (%16) | 22,12 | 15,65 | 0,226 |
| Eğitilmiş direct | 8/100 (%8) | 7,95 | 0,00 | 0,114 |

### 11.2 Mühendislik tarafında gerçek kazanım

Hakeme daha kısa sorular ve gruplu cevaplar göndererek bekleme süresini azalttık. 200 ödül grubunun toplam API zamanı yaklaşık 141 saniyeye indi. Eğitim 1,36 saate düştü; GPU kullanımı yükseldi. Bu, sistemin çalıştırılmasını belirgin biçimde kolaylaştırdı.

### 11.3 Fakat başarının ölçüsü oran oyunu değil

Abstract 16/100, aynı eğitilmiş modelin direct hâli 8/100 oldu. “İki kat başarı” diye söylenebilir ama bu ifade büyük resmi saklar: baz text hâlâ 79/100. Eski beceriyi çok bozup onun bir kısmını abstract yolla geri almak, hedeflediğimiz kaliteyi koruyan sıkıştırma değildir.

Eğitim motorunda tekrar engelleyen bir kural varken vLLM’de başka tekrar cezaları vardı. “Acaba kodlar o yüzden mi kısa?” diye şüphelendik. Bu iyi bir araştırma sorusuydu; ama şüpheyi sonuç diye sunmak yerine sonraki sürümde küçük bir teşhis yaptık.

Bu aşamada dış hakemle yanıtların büyük çoğunluğunda anlaşma sağlandı. Yine de hakem de hata yapabiliyor; eşdeğer kesirleri kaçırdığı örnekler oldu. Bir otomatik puanı ikinci otomatik puanın onaylaması, matematiksel incelemenin yerini bütünüyle almıyor.

## 12. V6.5: yeni eğitim yerine kontrollü teşhis

### 12.1 Bir tur daha eğitmek yerine soru sorduk

V6.5, aynı modelin ağırlıklarını değiştirmeden farklı kontroller yaptı. “Sorun kodlarda mı, modelin genel becerisinde mi? Cevap için verdiğimiz zaman az mı? Tekrar cezası mı fazla?” sorularını ayırdık. Bu tür bir teşhis bazen yeni eğitimden daha çok bilgi verir.

| Teşhis koşulu | Doğru / 100 | Token / soru | Süre (s) |
| --- | --- | --- | --- |
| original_direct_2048 | 68 | 740,57 | 5,223 |
| original_direct_strict | 62 | 645,42 | 4,550 |
| ta_no_pp_other_question | 15 | 5,60 | 0,098 |
| ta_no_pp_repeated | 14 | 5,96 | 0,100 |
| trained_abstract_no_pp | 17 | 23,26 | 0,232 |
| trained_direct_strict | 12 | 8,20 | 0,115 |
| trained_text | 36 | 506,34 | 3,631 |

### 12.2 Süreyi artırınca baz model toparlandı

Baz direct cevaba 1.024 yerine 2.048 token verince başarı 59’dan 68’e çıktı. Tavan yüzünden kesilen cevap sayısı 23’ten 7’ye indi. Burada kazanım yeni öğrenmeden değil, modelin çözümünü bitirebilmesinden geldi. Bu yüzden sürümleri kıyaslarken bütçeyi de hatırlıyoruz.

### 12.3 Asıl alarm: normal çözüm de bozulmuş

Eğitilmiş modelden metinsel çözüm isteyince başarı yalnız 36/100 oldu. Baz model aynı tarzda 79/100 yapıyordu. Demek ki sorun yalnız özel not dilini öğrenememek değil; eğitim normal matematik alışkanlığını da bozmuş.

Tekrar cezasını kaldırınca kod uzunluğu yalnız 15,65’ten 16,80’e çıktı. Bu küçük değişim bize “bütün mesele o ceza değilmiş” dedi. Negatif bir sonuç da iyi bilgidir; yanlış şüpheyi eleyerek zaman kazandırır.

### 12.4 Sonraki fikir nereden geldi?

Modele insanın kısa çözümünü taklit ettirmek, onun eski uzun çözme alışkanlığını korumaya yetmeyebilir. Onun yerine baz modelin aynı yerde hangi tokenları ne kadar olası gördüğünü korumayı denedik. Bu yeni korumaya Self-KL deniyor. V7’nin en umut verici tarafı burada ortaya çıktı.

## 13. V7: metinsel beceri toparlandı, abstract kanal geriledi

### 13.1 Eski uzmanı masada tuttuk

V7 öncesinde küçük kolları ayrı ayrı denedik. Önceki beş kollu çalışmada özel kodlar çoğu zaman boş kaldı; normal metinsel çözüm de yeterince korunmadı. Sonra Self-KL koruması ve eğitimde en az 16 kod şartıyla iki takip deneyi yapıldı. Bunlar ana 100 soruluk koşudan daha küçük geliştirme çalışmalarıdır.

| Ön SFT kolu | TA / 50 | Trained text / 25 |
| --- | --- | --- |
| Kontrol / insan-CoT koruması | 8 | 11 |
| Bütün promptu kapat | 1 | 9 |
| Sayı maskesi | 6 | 14 |
| Bozuk kod unlikelihood | 5 | 10 |
| Sayı maskesi + unlikelihood | 4 | 12 |

Takipte iki kol normal çözümde 19/25 ve 22/25 yaptı; baz model 20/25’ti. Ama özel kodlu çözüm yalnız 1/50 ve 4/50’ydi. Yani önce öğrencinin eski becerisini korumayı başarmaya yaklaştık; yeni notların işe yaradığını hâlâ gösteremedik. Küçük sayıların sıralanması kesin mekanizma kanıtı değildir.

Self-KL’yi şöyle düşün: öğrenci yeni not dilini öğrenirken eski hâlinin metinsel çözüm alışkanlığından tamamen kopmasın. Aynı modelin LoRA kapalı hâli, belirli çözüm prefix’lerinde ne yazacağını söyler; LoRA açık hâli bu dağılımdan çok uzaklaşmamaya çalışır. Bu bütün eski becerileri eksiksiz korumak değil, seçili bağlamlarda bir emniyet halatı.

Aynı anda cevap aşamasından sorudaki sayı ve denklemlerin bir kısmını gizledik; kod üretimi onları görebildi. Bozuk kodla doğru cevabı vermeye de ceza ekledik. Böylece modeli özel notlara daha bağımlı yapmayı hedefledik. Ancak bu birden fazla değişiklik içerdiğinden sonucu tek bir düğmeye bağlayamıyoruz.

| Koşul | Doğru / N | Token / soru | Kod / soru | Süre (s) |
| --- | --- | --- | --- | --- |
| Baz direct | 68/100 (%68) | 740,57 | 0,00 | 5,309 |
| Baz text | 79/100 (%79) | 1025,79 | 0,00 | 7,329 |
| Abstract | 7/100 (%7) | 217,93 | 123,94 | 1,617 |
| Eğitilmiş direct | 70/100 (%70) | 822,65 | 0,00 | 5,876 |
| Eğitilmiş text | 71/100 (%71) | 1060,22 | 0,00 | 7,594 |

![Aynı 100 soruda v7 sonuçları. Metinsel koşullar toparlandı; özel kodlu çözüm hâlâ çok geride. Maskeli HF ayrı bir okuma kuralıyla çalışır.](figures/v7_accuracy.png)
Aynı 100 soruda v7 sonuçları. Metinsel koşullar toparlandı; özel kodlu çözüm hâlâ çok geride. Maskeli HF ayrı bir okuma kuralıyla çalışır.

### 13.2 Ne gerçekten iyileşti?

Normal metinsel çözüm 36’dan 71’e çıktı. Trained_direct de 8’den 70’e çıktı; fakat artık çok daha uzun çözüm yazıyor ve bütçesi de daha yüksek. Bu, önceki kısa tahmin çöküşünden önemli bir dönüş. Yine de baz text 79; dolayısıyla “eski uzman bütünüyle geri geldi” demek erken.

Trained_direct’in baz direct’ten 70’e 68 üstün olması da kesin zafer değil. Aynı sorularda 10 yeni doğru kazanırken 8 eski doğruyu kaybediyor. Toplam fark küçük. Büyük bir başarı hikâyesi kurmak yerine “normal çözme becerisi büyük ölçüde toparlandı” diyebiliriz.

### 13.3 Özel defter bu kez çok doldu

Özgün abstract çözüm vLLM’de yalnız 7/100, eğitimdeki maskeyi uygulayan HF’de 1/100 doğru verdi. Kodlar neredeyse her seferinde 128 sınırına dayandı. Bütün 64 kod kullanılıyordu, yani defter rengârenkti; ama daha iyi not olduğuna dair sonuç yoktu.

| Kod koşulu | vLLM doğru /100 | Maskeli HF doğru /100 |
| --- | --- | --- |
| Abstract | 7 | 1 |
| Karıştırılmış | 4 | 4 |
| Rastgele | 1 | 1 |
| Başka soru | 3 | 2 |
| Tek kod | 14 | 7 |

En sarsıcı kontrol, aynı kodun tekrarından daha iyi sonuç gelmesi: vLLM’de 14/100. Yani karmaşık öğrendiği diziyi basit bir tekrarla değiştirince bazı doğru cevaplar geri geliyor. Bu, “cevaplar koda bağlı hâle geldi” ile “kodlar iyi bilgi taşıyor” arasındaki farkı çok net gösteriyor.

### 13.4 Neyi henüz açıklayamadık?

Ödüllü eğitimde 1.200 adayın yalnız 26’sı doğru ölçütünü sağladı. Bazı adımlarda model referanstan çok uzaklaştı; ayrıca diziler doğal bitmek yerine sınıra vuruyordu. Bunlar ciddi uyarılar. Fakat “tek sorun kapanış ve KL; iki ayarla biter” demek için kanıt yok. RL başlamadan önceki küçük kontrolde de sonuç 1/10’du.

![Eğitimdeki uzaklaşma ve doğru aday sayısı. Birlikte görülmeleri neden-sonuç ilişkisini tek başına kanıtlamaz.](figures/grpo.png)
Eğitimdeki uzaklaşma ve doğru aday sayısı. Birlikte görülmeleri neden-sonuç ilişkisini tek başına kanıtlamaz.

> V7’nin dürüst özeti: eski metinsel beceriyi koruma fikri umut verdi; özel not dili ise daha bağımlı ama daha yararlı olmayan bir davranışa dönüştü.

### 13.5 İlk token ile bitmiş cevap farklıdır

| Koşul | İlk normal token (s) | Cevap tavanı /100 | Kod tavanı /100 |
| --- | --- | --- | --- |
| Baz direct | 0,084 | 7 | 0 |
| Baz text | 0,089 | 2 | 0 |
| Abstract | 0,959 | 4 | 91 |
| Eğitilmiş direct | 0,086 | 10 | 0 |
| Eğitilmiş text | 0,090 | 5 | 0 |

TTFT, ilk normal çıktı tokenını beklediğimiz süre. Model çözüm yazacaksa ilk sözcüğü sayar; doğru cevabı bulduğu anı ölçmez. Abstract yol önce özel kodları bitirdiği için bu bekleyişe onları da ekler. Kod tavanı ile cevap tavanının ayrı sayılması, gecikmenin ve kesilmenin nerede oluştuğunu anlamamızı sağlar.

![V7 müdahaleleri; vLLM ve maskeli HF ayrı protokoller.](figures/interventions.png)
V7 müdahaleleri; vLLM ve maskeli HF ayrı protokoller.

![V7 kalite ve gecikme birlikte.](figures/quality_cost.png)
V7 kalite ve gecikme birlikte.

## 14. Aynı sorularda gerçek dönüşümler

Şimdi sayıların arkasındaki gerçek cevaplara bakalım. Bunlar aynı soru kimliğindeki kayıtlar; okunabilir örnekler olarak seçildiler. Bütün testin temsilî örneklemi olduklarını iddia etmiyoruz. Her örnekte önce gold cevabı, sonra modelin gerçekten yazdığını gösteriyoruz.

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

Eski model işareti yanlış koymuş. Yeni model açıyı 330 dereceye indirip doğru cevabı bulmuş. Ama bunun için daha uzun çözüm yazmış. Hem kalite artışını hem de artan işi görüyoruz. Bu örnek “trained_direct hiç düşünmüyor” yorumunun neden doğru olmadığını da gösteriyor.

### Gerçek örnek · test:357
Soru: If $f(x)=x^3+3x^2+3x+1$, find $f(f^{-1}(2010))$.
Gold: 2010
Sol: trained_abstract, doğru=True, 18 kod, 0.234 s
2010
Sağ: trained_abstract, doğru=False, 128 kod, 1.003 s
22010

Bir fonksiyondan sonra onun tersini uygulamak başlangıç değerini geri verir: cevap 2010. V6 kısa notla doğru biliyor; V7 çok daha uzun notla 22010 yazıyor. Defteri daha çok doldurmak bu soruda çözümü iyileştirmemiş, kötüleştirmiş.

### Gerçek örnek · test:357
Soru: If $f(x)=x^3+3x^2+3x+1$, find $f(f^{-1}(2010))$.
Gold: 2010
Sol: trained_abstract, doğru=False, 128 kod, 1.003 s
22010
Sağ: repeated, doğru=True, 128 kod, 0.129 s
 $\boxed{2010}$

Aynı soruda karmaşık notu tek sembolün tekrarıyla değiştirince doğru cevap geri geliyor. Bu özel notun kimi zaman bilgi taşımaktan çok bozucu bir işaret dizisine dönüştüğünü düşündüren somut bir örnek. Ama bu tek sorudan bütün sistemin her zaman böyle davrandığı sonucunu çıkarmıyoruz; genel kontrol tablosu da benzer uyarı veriyor.

### Gerçek örnek · test:48
Soru: Factor the following expression: $7x^2-63$.
Gold: 7(x+3) (x-3)
Sol: trained_abstract, doğru=True, 128 kod, 1.034 s
7(x - 3)(x + 3)
Sağ: random, doğru=False, 128 kod, 0.153 s
777.777......

Burada özgün kod işe yarayan tarafta: doğru çarpanlara ayırıyor. Rastgele kodda tekrarlı 7’lere düşüyor. Bu olumlu örneği saklamıyoruz. Fakat bir önceki olumsuz örnekle birlikte bakınca henüz güvenilir, düzenli bir düşünme diline sahip olmadığımızı görüyoruz.

Bozuk kodlu cevabın yanında görülen süre, çoğunlukla yalnız yeni cevabı üretme süresi. İlk kodları hazırlamanın ortak maliyeti ayrıca var. Bir parçanın süresini bütün yöntemin süresiyle kıyaslayıp “çok daha hızlı” dememek gerekiyor.

## 15. Bilimsel ve teknik röntgen: neyi biliyoruz?

### 15.1 Sayıları kapatmak her yolu kapatmıyor

Bir sınıfta bazı öğrencilerin tahtadaki sayıları görmesini engellediğini düşün. Diğer öğrenciler sayıları okuyup onlara fısıldayabiliyorsa bilgi yine ulaşır. Transformer’da da açık kalan eski konumların vektörleri sayı bilgisini taşıyabilir. Cevap doğrudan sayı sütununa bakmasa da başka bir konumdan dolaylı okuyabilir.

Bunu çok küçük bir CPU modeliyle kontrol ettik: özel kod hiç yokken, gizlenen sayı tokenı değişince son cevap konumunun vektörü yine değişti. İlk katmanda fark yoktu; sonraki katmanlarda bilgi dolaylı geldi. Bu gerçek 4B modelin kesin böyle yaptığını kanıtlamıyor; “yalnız kodlardan öğrenebilir” garantimizin mimari olarak kurulmadığını gösteriyor.

### 15.2 İki motorun masası aynı değil

VLLM koşusunda cevap soruyu normal biçimde okuyabiliyor. Özel maskeli HF koşusunda cevap aşamasında bazı sayı konumları kapatılıyor. Dolayısıyla 7/100 ile 1/100 yalnız “hangi motor daha iyi?” sorusunun cevabı değil. Farklı bilgi erişimi olan iki görev var. Önce aynı sınav koşulunu sağlamalı, sonra hız farkına bakmalıyız.

Bir teknik yeniden üretim açığı da var: ana HF değerlendirme fonksiyonunda eksik import bulunuyor; maskeli sonuçları üreten ayrı script ise repoda yok. Sonuç dosyalarının varlığını kontrol ettik, fakat aynı işi yeniden yapmak için yolun eksiksiz kaydedilmesi gerekiyor. Bu altyapı boşluğu yeni büyük testten önce giderilmeli.

### 15.3 Modeli neye göre ödüllendirdiğimiz çok önemli

Modele “bozuk notla aynı cevabı verme” dersek bunu gerçekten daha iyi not öğrenerek yapabilir. Ama bozuk not görünce saçmalamayı öğrenerek de yapabilir. V7’de not değişince cevaplar çok değişiyor; buna rağmen doğruluk düşük. Yani kuralı öğrenmek, görevi öğrenmekle aynı değil.

Benzer bir uyum sorunu ödüllü eğitimde var: adayları bir sıcaklık/tekrar ayarıyla üretiyor, öğrenme sırasında olasılıklarını başka ayarla hesaplıyoruz. Olasılıklar değişince “hangi kararı ne kadar güçlendirmeliyim?” hesabı da değişir. Bu yalnız hız optimizasyonu değil, öğrenme matematiğinin tutarlılığıyla ilgili.

### 15.4 Sınavı fazla görmenin bedeli

Aynı 100 soruyu birçok sürümde görüp ona göre yöntemi değiştirdik. Eğitim dosyasına eklememiş olsak bile test grubu artık araştırmanın gelişimini etkiledi. Sonraki başarı iddiasını yeni ve hiç dokunulmamış bir grupta sınamak gerekiyor. Eski grup teşhis için çok değerli; son karar için tek başına yeterli değil.

Hakem de sorunun ve cevabın yalnız kısa başını görüyor; bazı doğru son cevapları kaçırabilir. Süre ölçümleri de neyi içerdiğine göre okunmalı: model yükleme, kod hazırlığı ve aktivasyon kaydı aynı şey değil. TTFT ilk çıktı tokenına kadar geçen süredir; “doğru cevabı bulduğu an” değildir.

### 15.5 Bu incelemenin kendi kontrolü

Yeni GPU koşusu açmadık. Yerelde 59 CPU testi denendi: 46’sı tamamlandı, 1’i atlandı, 12’si Windows’un açık model dosyasını temizletmemesi yüzünden ERROR verdi. Bu yüzden her şey yeşil demiyoruz. Ayrı küçük maske kontrolü geçti. Çalışma ortamındaki bir dosya temizleme sorunu ile bilimsel yöntemin başarısını ayrı tutuyoruz.

> Bugün bildiğimiz: normal çözme becerisi toparlanabiliyor. Henüz bilmediğimiz: özel kodlarla bu beceriyi daha ucuza, güvenilir biçimde taşıyabiliyor muyuz? Araştırmanın kalan temel sorusu bu.

## 16. Bir sonraki deney ve kaynak haritası

### 16.1 Bir sonraki hamle daha büyük model olmak zorunda değil

Önce masanın kurallarını netleştirelim: cevap hangi bilgiyi görüyor, kodlar nasıl üretiliyor, hangi olasılığa göre öğreniyor ve değerlendirme tam olarak nasıl tekrar ediliyor? Bu sorular açıkken model büyütmek daha pahalı ama yine belirsiz bir sonuç üretebilir.

### 16.2 En çok bilgi getirecek küçük deney

Eski metinsel beceriyi koruyan Self-KL’yi sabit tutup sayı maskesi ile bozuk-kod cezasını ayrı ayrı açıp kapatmak en anlamlı başlangıç. Dört küçük kol, birçok bileşenin aynı anda değiştiği tek büyük koşudan daha açıklayıcı olabilir. Ayrıca RL öncesi ve sonrası aynı soruları, aynı okuma kuralıyla ölçmeliyiz.

Her durumda gerçek not, notsuz cevap, rastgele not, karıştırılmış not, başka sorunun notu ve tek sembol tekrarı olsun. Şu soruyu cevaplayalım: “Gerçek not, aynı miktarda ek hesaplamadan ve rastgele işaretlerden daha çok doğru kazandırıyor mu?” Eğer evetse özel dil araştırmasına somut bir dayanak elde etmiş oluruz.

### 16.3 Başarı çıtası

İlk hedef dünyadaki bütün problemleri çözmek değil: küçük, önceden belirlenmiş bir geliştirme grubunda normal çözme becerisi korunurken özel dizinin tutarlı katkısını göstermek. Sonra yeni bir holdout grubuna geçmek. Bu iki basamak geçilirse daha çok veri, daha büyük LoRA veya daha büyük model için gerekçe oluşur.

Kaliteyi aynı düzeyde tutup maliyeti düşürdüğümüz noktayı aramalıyız. “Özel dizi daha kısa” veya “daha farklı kodlar var” ara bulgulardır. Esas kazanç, aynı işi daha verimli yapabilmek. Hedef hâlâ anlamlı; mevcut v7 sonucu bunu başarmış sayılmaz.

### 16.4 Projenin değeri nerede?

Bugüne kadar yapılanlar boşa gitmedi: çalışan eğitim/export hattı, karşılaştırmalar, gerçek müdahaleler, hata kayıtları ve normal beceriyi korumaya dair umut veren bir mekanizma var. Daha da değerlisi, bizi yanlış başarı yorumundan koruyan kontroller oluştu. Şimdi ihtiyaç yeni kavram eklemekten çok, daha sade ve cevabı açık bir deney yapmak.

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

Bu rapor teknik belgenin yerine geçmez; ona giriş kapısıdır. Örneğin maske konusunu burada sezgisel kavradıysan teknik 15. bölümden kod yoluna ve CPU kontrolüne geçebilirsin. Her iki PDF aynı kanıt paketine bağlıdır; grafiklerin ve tabloların sayıları ortak kaynaklardan üretilmiştir.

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
