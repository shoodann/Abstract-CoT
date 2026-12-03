# Abstract-CoT Qwen3-4B LoRA Pilotu (`pilot-002`): Bilimsel Deney Değerlendirme Raporu

**Deney Kimliği:** `abstract-cot-qwen3-4b-pilot-002`  
**Tarih:** 2026-12-03  
**Model & Veri:** `Qwen/Qwen3-4B` (rev `1cfa9a72`) · `SevenAIGmbH/MATH-lighteval` (Level 4–5, Seed 67, 1000 Train / 50 Val / 25 Test)  
**Donanım & Ortam:** NVIDIA GeForce RTX 5090 (32,607 MiB VRAM) · WSL2 Linux · Eğitim: PyTorch `2.9.1+cu128` + PEFT `0.17.1` · Çıkarım: vLLM `0.11.2` (BF16)

---

## Yönetici Özeti (Gerçekçi Değerlendirme)

Bu çalışma, `Qwen/Qwen3-4B` modeli üzerinde rank-16 LoRA (`33,030,144` parametre) ve 66 yeni eğitilebilir token satırı (`<token_1>`…`<token_64>`, `<beginabstract>`, `<endabstract>`, `168,960` parametre; toplam eğitilebilir oran **%0.819**) kullanılarak **Abstract-CoT warm-up** mekanizmasının (bottlenecked SFT + self-distillation, RL/GRPO olmadan) öğrenilip öğrenilemediğini 25 dondurulmuş MATH Level 4–5 test sorusunda dört koşul altında değerlendirir.

**Temel bulgu nettir: Bu pilotta gerçek anlamda bir Abstract-CoT hızlanması veya doğruluk artışı gerçekleşmemiştir.** İlk bakışta `comparison.json` dosyasında görülen **54.6× hızlanma** (`0.1086 s` vs `5.9231 s`) ve **151× token azalması** (`5.68` vs `858.60` token), latent akıl yürütmeden değil, modelin **tüm akıl yürütme aşamasını tamamen terk edip 2–10 tokenlık tek atımlık tahminlere (CoT amputasyonu) çökmesinden** kaynaklanmaktadır:

1. **Abstract Token Üretimi Testte %100 Sıfıra Çökmüştür:** `trained_abstract` koşulunda 25 test sorusunun **25/25'inde** (ve eğitim sonu 20 validasyon probe'unun **20/20'sinde**) model `<beginabstract>` sonrasında **0 adet** `<token_k>` üretmiş ve ilk adımda doğrudan `<endabstract>` kapanış tokenını seçmiştir (`abstract_code_tokens = 0`, `empty_abstract = true`).
2. **Doğrulukta Katastrofik Düşüş:** Tüm 100 çıktının gold cevaplar ve referans çözümlerle tek tek elle incelenmesi sonucunda doğruluk oranları:
   - `original_text`: **%80.0 (20/25)** [%95 Wilson GA: %60.9–%91.1, 0 sınır takılması]
   - `original_direct`: **%68.0 kesin (17/25)** / **%72.0 kesilme öncesi eşdeğer (18/25)** [5/25 soru 1024 token sınırına takılmıştır]
   - `trained_abstract`: **%28.0 (7/25)** [%95 GA: %14.3–%47.6; `original_text`'e göre McNemar $p = 0.000977$]
   - `trained_direct`: **%12.0 (3/25)** [%95 GA: %4.2–%30.0]
3. **Naif Regex (`exact_match_hint`) Yanılgısı:** Yalnızca `\boxed{...}` çıkarımı ve metinsel normalizasyon kullanan otomatik skorlama, taban modelin doğru bildiği birçok soruyu (ör. `1995^2` vs `3980025`, `**Answer: 24**`, `**1093**`, `841/435` vs `29/15`) kaçırmakta ve `original_direct` doğruluğunu **%48.0** (12/25), `original_text` doğruluğunu ise **%64.0** (16/25) olarak göstermektedir.
4. **`trained_abstract` (7/25) vs `trained_direct` (3/25) Farkı Latent Reasoning Kanıtı Değildir:** Bu iki koşul arasında 0 kod tokenı üretildiği için fark istatistiksel olarak anlamlı olmadığı gibi (McNemar $p = 0.125$), `diagnostics/*.pt` vektör analizi bu farkın LoRA eğitimi sırasında tüm örneklerin gördüğü `<beginabstract><endabstract>` sınır şablonunun `trained_direct`'te bulunmamasından doğan bir **şablon-sınır kayması (template-boundary shift)** olduğunu göstermektedir (konum-0 kosinüs benzerliği `0.881–0.933`, $L_2 = 41.7–53.8$).

| Koşul | Elle Doğruluk (Kesin) | Kesilme Öncesi Eşdeğer | Naif Regex `exact_match` | %95 Wilson GA | 1024/4096 Sınırına Takılan | Ort. Abstract Kod Tokenı | Ort. Normal Cevap Tokenı | Ort. Toplam Token | Ort. Süre (s) | 25 Soru Batch Süresi (s) |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| `original_text` | **20/25 (%80.0)** | 20/25 (%80.0) | 16/25 (%64.0) | [%60.9, %91.1] | 0 / 25 | 0.00 | 858.60 | 858.60 | 5.923 | 148.30 |
| `original_direct` | **17/25 (%68.0)** | **18/25 (%72.0)** | 12/25 (%48.0) | [%48.4, %82.8] | **5 / 25** | 0.00 | 596.28 | 596.28 | 4.146 | 103.90 |
| `trained_abstract` | **7/25 (%28.0)** | 7/25 (%28.0) | 7/25 (%28.0) | [%14.3, %47.6] | 0 / 25 | **0.00** | 4.68 | 5.68* | 0.109 | 2.99 |
| `trained_direct` | **3/25 (%12.0)** | 3/25 (%12.0) | 3/25 (%12.0) | [%4.2, %30.0] | 0 / 25 | 0.00 | 4.92 | 4.92 | 0.092 | 2.54 |

*\*Not: `trained_abstract` koşulunda üretilen toplam `5.68` tokenın `1.00` adedi abstract evresinde doğrudan basılan `<endabstract>` durma tokenıdır (`code_metrics.generated_tokens = 1`, `code_tokens = 0`); `4.68` adedi ise normal cevap + EOS tokenlarıdır.*

---

## 1. Deney Mimarisi, Protokol ve Eğitim Sözleşmesi

### 1.1 Model, Mimari ve Parametre Bütçesi
Kaynak kodların (`abstract_cot_pilot/modeling.py`, `protocol.py`, `runner.py`, `vllm_backend.py`) incelenmesi, deneyin son derece şeffaf ve sıkı kontrol edilen bir ölçüm sözleşmesine dayandığını göstermektedir:

- **Taban Model & Donma:** `Qwen/Qwen3-4B` (revizyon `1cfa9a7208912126459214e8b04321603b3df60c`, BF16, bağlı giriş/çıkış embeddingleri, gizli boyut $H = 2560$). Taban ağırlıkların tamamı dondurulmuştur.
- **Eğitilebilir Bileşenler (`parameters.json`):**
  - 7 attention/MLP projeksiyonuna (`q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj`) rank-16, $\alpha=32$ LoRA: **`33,030,144` parametre** (`lora_lr = 1e-4`).
  - `TokenRows` ve `TokenHead` sarmalayıcıları ile yalnızca 66 yeni token (`<token_1>`…`<token_64>`, `<beginabstract>`, `<endabstract>`, ID `151669..151734`) için bağlı embedding/output satırları: **`168,960` parametre** (`66 × 2560`, `token_lr = 1e-3`). Orijinal `151,669` token satırı sabit tutulmuştur (`smoke.json` `base rows frozen = PASS`).
- **Bottleneck Maskesi ve Kayıp Hedefi (`protocol.py` & `modeling.py`):**
  - Eğitim dizilimi: `[Prompt] + [CoT (yalnız bottleneck)] + [<beginabstract>] + [Codes] + [<endabstract>] + [Gold Answer] + [EOS]`.
  - `allowed_edge()` maskesi (`bottleneck=True` iken), hem `ANSWER` hem de ilk cevap tokenını tahmin eden `END` (`<endabstract>`) konumlarının `COT` (referans çözüm) konumlarına doğrudan dikkat (attention) atmasını engeller (`smoke.json` `first-answer query cannot directly read CoT: layer1_end_delta = 0.0`, `final_end_delta = 12.0625`).
  - **Kritik yerel ayar (`config.json`):** `supervise_delimiters: false`, ancak **`supervise_end: true`**. Yani `<beginabstract>` loss dışındayken, `<endabstract>` tokenı cross-entropy hedefi olarak eğitilmiştir.
  - **Kayıp (Loss) Yapısı:** Cevap hedefi yalnızca `row['gold']` (tipik olarak 2–15 token!) + EOS'tur. Model eğitim boyunca hiçbir zaman adım adım metinsel çözüm üretmeye teşvik edilmemiştir; talimat (`ABSTRACT = DIRECT`) `"Return your final answer without explaining your reasoning."` şeklindedir.

### 1.2 Veri Seçimi ve Eğitim Koşusu
`SevenAIGmbH/MATH-lighteval` veri setinden yalnızca Level 4 ve Level 5 problemler alınmış, `2048` konum sınırını aşan örnekler (16 train, 3 test) elenmiştir. Seed 67 ile **1000 eğitim** (565 L5, 435 L4), **50 validasyon** (33 L5, 17 L4) ve **25 test** (16 L4, 9 L5) örneği dondurulmuştur (`data_hash: 248cc022...`).

Eğitim günlüğü (`events.jsonl` ve `training.jsonl`) iki ayrı kayıt içermektedir:
1. **Kesilen ilk deneme (`source_hash = b313ab02`, 14:39–14:40 UTC):** İlk 25 güncelleme sonunda `checkpoint()` fonksiyonundaki eksik `save_adapter` import'u nedeniyle `NameError` ile durmuştur (bu kısım diske checkpoint yazılmadan sonlanmıştır).
2. **Tamamlanan ana koşu (`source_hash = 3909e303`, 15:02–15:09 UTC):** Kod düzeltmesi ve yenilenen `check`/`smoke` PASS sonrasında **400.85 saniyede** (`6.68 dakika`) 4 faz × 250 ayrık eğitim örneği × 32 optimizer güncellemesi = **128 güncelleme** (`microbatch_size=1`, `gradient_accumulation=8`) ile başarıyla tamamlanmıştır.

---

## 2. Doğruluk Analizi: Elle Değerlendirme, Regex Tuzağı ve Sınıra Takılmalar

Kullanıcı hipotezinde belirtildiği üzere, küçük/taban modeller doğru sonuca ulaşsalar bile beklenen `\boxed{...}` biçiminde çıktı vermeyebilmekte veya eşdeğer matematiksel ifadeler (`1995^2` yerine `3980025`, sadeleşmemiş `841/435` yerine `29/15`) kullanabilmektedir. Bu nedenle 100 test cevabının tamamı `gold` ve `reference_solution` ile tek tek incelenmiştir.

![Doğruluk Karşılaştırması](figures/fig1_accuracy_and_parser_gap.svg)

### 2.1 Regex `exact_match_hint` vs. Gerçek Doğruluk Farkı
`protocol.py` içindeki `boxed()` + `normalize()` kontrolü ile elle doğrulama arasındaki fark taban modelde **16–24 puan** büyüklüğündedir:
- **`original_direct` (%48.0 regex → %68.0 kesin / %72.0 kesilme öncesi):**
  - **Q01 (`test:2960`):** `\boxed{1995^2}` yazdı ($1995^2 = 3980025$, matematiksel olarak tam doğru; string farklılığından regex kaçırdı).
  - **Q02 (`test:4223`):** `**Answer: 24**` yazdı (`\boxed{}` yok; regex kaçırdı).
  - **Q13 (`test:783`):** `**Answer:** $(0, 1]$` yazdı (`\boxed{}` yok; regex kaçırdı).
  - **Q21 (`test:1182`):** `**Answer: $3800**.` yazdı (`\boxed{}` yok; regex kaçırdı).
  - **Q14 (`test:1923`):** 1024 token sınırına takılmadan **hemen önce** `Area of pentagon = Area of square - Area of triangle = 4 - 0.25 = 3.75` satırını tamamladı ve `---` ayıracında kesildi. Kesin tamamlama kriterinde sınır ihlali (`length`), cevap-mevcudiyeti açısından ise doğru (`3.75`) kabul edilebilir.
- **`original_text` (%64.0 regex → %80.0 elle doğrulama):**
  - **Q01 (`test:2960`):** `\boxed{1995^2}` (= `3980025`).
  - **Q21 (`test:1182`):** `\boxed{3800}` (gold `\$3800` olduğundan `$` eksikliği nedeniyle string eşitliği bozuluyor).
  - **Q22 (`test:3676`):** `### Final Answer: **1093**` (`\boxed{}` kullanılmamış).
  - **Q25 (`test:4511`):** `\boxed{\frac{841}{435}}` ($841 = 29^2$, $435 = 29 \times 15$, yani $\frac{841}{435} = \frac{29}{15}$ ile matematiksel olarak özdeş, yalnızca sadeleştirilmemiş).

### 2.2 1024 Token Sınırına Takılan Sorular (`finish_reason = "length"`)
`original_text` (tavan `4096`) hiç sınıra takılmazken (`max = 2941` token), `original_direct` (tavan `1024`) **5/25 soruda (%20)** tavan sınırına çarpmıştır (çünkü Qwen3-4B `"Return your final answer without explaining your reasoning."` talimatına rağmen doğal olarak adım adım CoT yazmayı sürdürmektedir):
1. **Q07 (`test:1936`, Geometry L5):** 1024. tokenda `largest region is a quadrilateral with` ifadesinde kesildi; öncesinde de hatalı alan (`1/2`) varsaymıştı (Yanlış).
2. **Q08 (`test:2218`, Int. Algebra L5):** $f'(t)=0 \Rightarrow t=0, \pm 1$ bulup `f(0) = 5(0)^4 - 10(0)^2 + 1 =` aşamasında kesildi; $f(\pm 1) = -4$ değerini hesaplayamadan durdu (Yanlış — `original_text` 1014 tokenda doğru çözdü).
3. **Q11 (`test:3291`, Number Theory L5):** `Try n = 2^6 x 3^2 = 64 x 9 = 57` aşamasında kesildi (zaten $576$ yönünde hatalı ilerliyordu) (Yanlış).
4. **Q14 (`test:1923`, Geometry L4):** `4 - 0.25 = 3.75` değerini ürettikten hemen sonra final kutu satırında kesildi (Kesilme öncesi doğru değer mevcut).
5. **Q25 (`test:4511`, Precalculus L4):** Tam `\frac{841}{43` noktasında, paydanın son rakamı `5` ve `}` basılamadan kesildi (Sınıra takıldığı için eksik).

### 2.3 İstatistiksel Karşılaştırma ve Zorluk/Konu Kırılımı
- **McNemar Kesin Testleri (25 eşleştirilmiş soru):**
  - `original_text` (%80) vs `trained_abstract` (%28): Yalnız `orig_text` doğru=14, yalnız `tr_abs` doğru=1 (Q20), **$p = 0.000977$** (yüksek düzeyde anlamlı düşüş).
  - `original_direct` (%68) vs `trained_abstract` (%28): Yalnız `orig_dir` doğru=11, yalnız `tr_abs` doğru=1 (Q20), **$p = 0.006348$** (anlamlı düşüş).
  - `trained_abstract` (%28) vs `trained_direct` (%12): Yalnız `tr_abs` doğru=4 (Q02, Q04, Q10, Q24), yalnız `tr_dir` doğru=0, **$p = 0.1250$** (istatistiksel olarak anlamlı değil).
  - `original_text` (%80) vs `original_direct` (%68): Yalnız `orig_text` doğru=3 (Q08, Q22, Q25), yalnız `orig_dir` doğru=0, $p = 0.2500$.
- **Zorluk Seviyesi Kırılımı:**
  - **Level 4 ($n=16$):** `original_text` **13/16 (%81.2)**, `original_direct` **12/16 (%75.0)**, `trained_abstract` **6/16 (%37.5)**, `trained_direct` **2/16 (%12.5)**.
  - **Level 5 ($n=9$):** `original_text` **7/9 (%77.8)**, `original_direct` **5/9 (%55.6)**, `trained_abstract` **1/9 (%11.1)**, `trained_direct` **1/9 (%11.1)**. Eğitilmiş model özellikle çok adımlı Level 5 problemlerde yalnızca 1/9 (Q13) doğru bilebilmiştir.

---

## 3. Hızlanma, Token Maliyeti ve RTX 5090 Telemetrisi

![Hızlanma Yanılsaması ve Pareto](figures/fig2_latency_tokens_pareto.svg)

| Metrik (vLLM `full`, $N=25$, concurrency=1) | `original_text` | `original_direct` | `trained_abstract` | `trained_direct` |
|---|---:|---:|---:|---:|
| Ortalama Süre (s) | 5.923 | 4.146 | 0.109 | 0.092 |
| Medyan / P90 Süre (s) | 5.141 / 9.334 | 3.375 / 7.043 | 0.103 / 0.141 | 0.079 / 0.123 |
| Min – Max Süre (s) | 1.829 – 20.474 | 1.064 – 7.297 | 0.085 – 0.151 | 0.070 – 0.143 |
| Ortalama TTFT (ms) | 64.30 | 63.52 | 64.37 | 63.52 |
| Sorudan İlk Normal Cevaba (`Q2A`, ms) | 84.83 | 78.55 | 83.47 | 65.24 |
| Ortalama / Medyan Toplam Token | 858.60 / 747 | 596.28 / 486 | 5.68 / 5 | 4.92 / 3 |
| Min – Max Toplam Token | 261 – 2941 | 149 – 1024 | 3 – 11 | 2 – 10 |
| Normal Cevap Hızı (tok/s) | 145.34 | 144.09 | 49.19 | 51.16 |
| `generation_batch` Duvar Süresi (s) | 148.30 | 103.90 | 2.99 | 2.54 |
| vLLM Motor Yükleme / HF Replay Yükü (s) | 40.13 / 4.06 | 40.51 / 4.06 | 57.54 / 21.30 | 55.54 / 21.19 |

**Kritik Yorum:**
1. **Hızlanma gerçek bir algoritma kazancı değildir:** `trained_abstract` ve `trained_direct`, 500–850 tokenlık akıl yürütme yerine ortalama **4.7–4.9 normal token** ürettikleri için 0.1 saniyede bitmektedir. Nitekim `trained_abstract` içindeki abstract evre yalnızca `~15–28 ms` sürmüş, tek bir `<endabstract>` tokenı basıp çıkmıştır (`code_metrics.seconds ≈ 0.015–0.028 s`).
2. **İki İstekli Prefill Maliyeti:** `trained_abstract` koşulunda `Q2A` (`83.47 ms`), `trained_direct`'ten (`65.24 ms`) `~18.2 ms` daha uzundur; bunun sebebi abstract evreden cevap evresine geçerken `answer_prefix` yeniden prefill edildiğinden ikinci bir vLLM isteği ve IPC gidiş-dönüşü oluşmasıdır.
3. **Donanım Kullanımı (Şekil 7):** RTX 5090 üzerinde HF eğitimi en fazla **17,280 MiB** VRAM (`%53.0`) ve **503.7 W** güç kullanmıştır (ortalama GPU kullanımı `%38.9`, çünkü `microbatch=1` ve kısa/orta sekanslarda host/gradient checkpointing yükü vardır). vLLM değerlendirmesinde tüm koşullar `~28,050 MiB` VRAM rezerve etmiştir (`gpu_memory_utilization=0.80`); ancak `trained_abstract` ve `trained_direct` çok kısa sürdüğünden tepe güç tüketimi `234–252 W` ve sıcaklık `48–50 °C` düzeyinde kalmıştır (`original_text`: `483.5 W`, `65 °C`).

![RTX 5090 Donanım Telemetrisi](figures/fig7_gpu_telemetry.svg)

---

## 4. Abstract Tokenların Derinlemesine İncelenmesi, Çöküş Mekanizması ve Vocabulary Etkisi

### 4.1 Eğitim Kayıpları ve Çöküş Dinamiği (Şekil 3 & Şekil 4)
Eğitimin 4 fazı (`training.jsonl`, `traces/phase-00..03.json` ve `validation.jsonl`) incelendiğinde, abstract dilin neden sıfıra çöktüğü adım adım izlenebilmektedir:

![Eğitim Dinamikleri](figures/fig3_training_loss_dynamics.svg)

- **Faz 0 (Bottleneck, Update 1–32):** `traces/phase-00.json` içinde 250 örnek `random_codes()` ile oluşturulmuştur (ortalama uzunluk **`61.48`** kod tokenı, medyan `56`, aralık `1–128`, sıfır uzunluk = `0`, sözlük entropisi **`5.998 / 6.000` bit**). İlk güncellemede toplam loss `16.579`, `abstract_loss = 18.349` iken, 32. güncellemede `abstract_loss = 4.273`'e düşmüştür. Bu değer, 64+1 seçenekli üniform rastgele bir diziyi tahmin etmenin teorik bilgi-kuramsal tabanı olan $\ln(65) pprox 4.174$'e neredeyse eşittir! Model bu aşamada rastgele kod dizilerini öngöremezken, her örneğin sonunda `supervise_end: true` nedeniyle **tek öngörülebilir hedef olan `<endabstract>` tokenını** ve kısa `gold` cevabı hızla öğrenmiştir (`answer_loss: 4.519 → 2.035`).
- **Faz 1 (Self-Distillation, Update 33–64):** Phase-0 modelinden $T=1.0$ ile yeni abstract izler örneklendiğinde ortalama kod uzunluğu **5 kat düşerek `61.48 → 12.29` tokene** gerilemiş, 250 örneğin **`17`'si (%6.8)** şimdiden **0 kod tokenı** üretmiştir. Entropi `5.718` bite inmiş; `<token_15>` (%4.52) ve `<token_6>` (%4.23) gibi birkaç token öne çıkmaya başlamıştır.
- **Faz 2 (Bottleneck, Update 65–96):** İkinci iterasyonda ortalama kod uzunluğu **`2.53` tokene** (medyan **`1`**!) düşmüş, **79/250 (%31.6)** örnek tamamen **boş** üretilmiştir.
- **Faz 3 (Self-Distillation, Update 97–128):** Ortalama uzunluk **`2.84` token** (medyan `2`), **62/250 (%24.8) boş**; 64 kod tokenından **7 tanesi hiç kullanılmamış** (`57/64` aktif), Shannon entropisi `4.913` bite düşmüş ve yalnızca ilk 3 token (`<token_34>` %13.40, `<token_44>` %7.62, `<token_58>` %7.33) toplam üretimin **%28.35'ini** ele geçirmiştir.
- **Greedy Validasyon ve Test (`validation.jsonl` & `vllm/full`):** Örnekleme sıcaklığı $T=1.0$ yerine **greedy (`argmax`)** açıldığında `<endabstract>` olasılığı her zaman tüm `<token_k>`'lerden yüksek çıktığı için, **Faz 0 sonundan itibaren** validasyondaki **20/20 probe'un tamamında** ve testteki **25/25 sorunun tamamında** `code_tokens = 0` (`<beginabstract> → <endabstract>`) gözlenmiştir!

![Abstract Token Çöküşü](figures/fig4_abstract_collapse_and_vocab.svg)

| Aşama / Veri | Örnek Sayısı | Kod Uzunluğu (Min / Ort / Med / Max) | Boş (`len=0`) Oranı | Zorunlu Kapanış (`128`) | Aktif Sözlük | Shannon Entropisi (bit / 6.000) | En Sık 3 Kod Tokenı |
|---|---:|---|---:|---:|---:|---:|---|
| Trace Faz 0 (Rastgele Init) | 250 | 1 / **61.48** / 56 / 128 | 0 (%0.0) | 0 | 64 / 64 | **5.998** | `<token_48>` (%1.8), `<token_40>` (%1.7), `<token_46>` (%1.7) |
| Trace Faz 1 ($T=1.0$) | 250 | 0 / **12.29** / 8 / 61 | 17 (%6.8) | 0 | 64 / 64 | **5.718** | `<token_15>` (%4.5), `<token_6>` (%4.2), `<token_16>` (%3.7) |
| Trace Faz 2 ($T=1.0$) | 250 | 0 / **2.53** / 1 / 27 | 79 (%31.6) | 0 | 60 / 64 | **5.378** | `<token_34>` (%9.2), `<token_16>` (%7.3), `<token_41>` (%4.3) |
| Trace Faz 3 ($T=1.0$) | 250 | 0 / **2.84** / 2 / 26 | 62 (%24.8) | 0 | 57 / 64 | **4.913** | `<token_34>` (%13.4), `<token_44>` (%7.6), `<token_58>` (%7.3) |
| Validasyon (Faz 0–3, Greedy) | 20 | 0 / **0.00** / 0 / 0 | 20 (%100.0) | 0 | 0 / 64 | 0.000 | *(hepsi doğrudan `<endabstract>`)* |
| vLLM Full Test (`trained_abstract`) | 25 | 0 / **0.00** / 0 / 0 | 25 (%100.0) | 0 | 0 / 64 | 0.000 | *(hepsi doğrudan `<endabstract>`)* |

### 4.2 Eğitim Sırasında Üretilen Gerçek Abstract Token Örnekleri
Testte greedy decoding ile hiç kod tokenı basılmasa da, eğitim izlerinde (`traces/phase-01..03.json`) $T=1.0$ örneklemesiyle modelin ne tür `<token_k>` dizileri ürettiğini görmek mümkündür:
- **Faz 1 en uzun örnek (`train:4134`, Int. Algebra L4, Gold: `x^3-10x^2+37x-52`, uzunluk=61):**  
  `<token_34> <token_30> <token_23> <token_53> <token_24> <token_46> <token_58> <token_6> <token_51> ... <token_48> <token_51> <token_15> <token_11>`
- **Faz 2 en uzun örnek (`train:3644`, Int. Algebra L5, Gold: `\sqrt{22}`, uzunluk=27):**  
  `<token_50> <token_16> <token_20> <token_17> <token_47> <token_51> <token_16> <token_38> <token_36> <token_38> <token_47> <token_51> <token_34> ... <token_57> <token_41>`
- **Faz 3 en uzun örnek (`train:4055`, Int. Algebra L4, Gold: `428`, uzunluk=26):**  
  `<token_44> <token_44> <token_58> <token_14> <token_34> <token_33> <token_24> <token_13> <token_38> <token_34> <token_63> <token_23> <token_6> <token_39> <token_54> <token_58> <token_58> <token_34> <token_53> <token_34> <token_34> <token_25> <token_54> <token_24> <token_34> <token_34>`  
  *(Dikkat: Faz 3'te aynı birkaç tokenın — `<token_34>`, `<token_44>`, `<token_58>` — tekrarlı döngüye girdiği, hemen ardından `<endabstract>` ile kapandığı görülmektedir.)*

### 4.3 Modelin Sözlüğüne (Vocabulary) Etkisi ve Aktivasyon Geometrisi (Şekil 5)
`checkpoints/*/token_rows.pt`, `exported-model` içindeki `model.embed_tokens.weight` (`[151936, 2560]`) ve `vllm/full/*/diagnostics/*.pt` dosyaları üzerinde yapılan PyTorch vektör analizleri şu sonuçları vermiştir:

![Sözlük Geometrisi ve Aktivasyonlar](figures/fig5_embedding_geometry_and_diagnostics.svg)

1. **Orijinal Sözlük Tamamen Korunmuştur:** `0..151,668` indeksli `151,669` orijinal token satırı eğitimde tamamen donuk kalmıştır (norm ortalaması `1.0987 ± 0.1693`, `%5–%95` aralığı `0.790–1.293`). Birleştirilmiş `exported-model` ağırlıkları ile son checkpoint (`update-0000128-phase-04`) `token_rows.pt` arasındaki maksimum fark `0.0`'dır.
2. **Yeni 64 Kod Tokenı Anlamsal Bir Yapı Kuramamıştır (İzotropik Gürültü Altuzayı):**
   - 64 kod satırının normları `1.1228–1.2328` (ort. `1.1780 ± 0.0228`) arasındadır; birbirleriyle ortalama kosinüs benzerlikleri yalnızca `0.0367` (maksimum `0.1386`) olup, SVD spektrumunun efektif rankı **`62.18 / 64`** çıkmıştır (ilk 10 temel bileşenin her biri varyansın yalnızca `%1.88–%2.16`'sını açıklar). Bu, kod alfabesinin anlamlı düşük boyutlu kavram kümeleri oluşturmadığını kanıtlar.
   - Orijinal `151,669` token ile yapılan kosinüs aramasında 64 kod tokenının herhangi bir gerçek kelimeyle maksimum kosinüsü yalnızca **`0.0700–0.1101`** (ort. `0.0837`) düzeyindedir — 2560 boyutlu rastgele ortogonal vektörlerin gürültü tabanında. En yakın komşular rastgele alakasız tokenlardır (ör. `<token_34>` → `'蜍'` `0.0998`, `' CPPUNIT'` `0.0841`; `<token_44>` → `'옌'` `0.0798`, `' deducted'` `0.0772`; `<beginabstract>` → `'_upd'` `0.0893`; `<endabstract>` → `'Whe'`/`'}{$'` `0.0751–0.0777`).
3. **Checkpoint Evrimi — `<endabstract>` Çekimi:** Update 25'ten Update 128'e ilerledikçe `<beginabstract>` normu `1.1711 → 1.2648`'e, `<endabstract>` normu `1.1450 → 1.2104`'e yükselmiş; kodların `<endabstract>` ile ortalama kosinüsü iki katından fazla artarak **`0.0239 → 0.0571`**'e çıkmıştır (`<beginabstract>` ile kosinüsü `0.0086`'da sabit kalmıştır).
4. **Pre-LM-Head Aktivasyon Kayması (`diagnostics/*.pt`, Q01–Q03):**
   - İlk cevap tokenını tahmin eden 0. konum gizli durumunda `trained_abstract` ile `trained_direct` arasındaki kosinüs benzerliği **`0.9328` (Q01), `0.9241` (Q02), `0.8810` (Q03)** ve $L_2$ uzaklığı **`41.7–53.8`**'dir. Yani 0 kod tokenı üretilse bile `<beginabstract><endabstract>` çifti gizli durumu belirgin şekilde kaydırmakta ve `trained_abstract`'ın `7/25` vs `trained_direct`'in `3/25` sonucunu açıklamaktadır.
   - Buna karşın taban model `original_direct` ile `trained_abstract` arasındaki konum-0 kosinüsü yalnızca **`0.258–0.354`**'tür (norm `172.9–177.4 → 78.3–105.3` düzeyine düşmüştür); bu da LoRA'nın ilk tokendan itibaren "açıklama başlatma" manifoldunu tamamen bastırıp doğrudan sayı üretme moduna geçtiğini gösterir.

---

## 5. Karşılaştırmalı Örnekler ve 25 Sorunun Eksiksiz Dökümü

### 5.1 Öne Çıkan Karşılaştırmalı Vaka Analizleri

1. **Vaka 1 — Doğru Cevap Ama Regex Kaçırması (Q01, `test:2960`, Int. Algebra L4, Gold: `3980025`):**  
   Soru: $\sqrt{1995} \cdot x^{\log_{1995} x} = x^2$ pozitif köklerinin çarpımı.
   - `original_direct` (963 tok, 6.67s) & `original_text` (1231 tok, 8.51s): Logaritma alıp ikinci dereceden denklemi çözerek $x_1 x_2 = 1995^2$ buluyor ve `\boxed{1995^2}` veriyor (**Doğru**, ancak $1995^2$'yi `3980025` olarak açmadığı için regex yakalayamıyor).
   - `trained_abstract` (abs=0, ans=5 tok, 0.12s) & `trained_direct` (5 tok, 0.10s): İkisi de **`1995`** diyerek kareyi almayı unutuyor (**Yanlış**).

2. **Vaka 2 — 1024 Token Sınırı Farkı (Q08, `test:2218`, Int. Algebra L5, Gold: `-4`):**  
   Soru: Reel olmayan $z$ için $\text{Im}(z^5)/[\text{Im}(z)]^5$ en küçük değeri.
   - `original_direct` (1024 tok, `length`, 7.04s): $f(t)=5t^4-10t^2+1$ ve kritik noktalar $t=0, \pm 1$'e ulaşıyor ama `- f(0) = 5(0)^4 - 10(0)^2 + 1 =` satırında 1024 sınırına çarpıp $f(\pm 1)=-4$'ü yazamadan kesiliyor (**Sınıra takıldı / Yanlış**).
   - `original_text` (1014 tok, `stop`, 6.98s): Polar formda $\sin(5\theta)/\sin^5\theta = 5x^2 - 20x + 16$ yazıp $x=2$ noktasında **`\boxed{-4}`** buluyor (**Doğru**).
   - `trained_abstract` (`-16`) & `trained_direct` (`-1`): Akıl yürütmeden tahmin ediyor (**Yanlış**).

3. **Vaka 3 — Sınıra Takılmadan Hemen Önce Çıkan Gizli Doğru (Q14, `test:1923`, Geometry L4, Gold: `3.75`):**  
   - `original_direct` (1024 tok, `length`, 7.02s): Tam kesilmeden önce `Area of pentagon = Area of square - Area of triangle = 4 - 0.25 = 3.75` yazıyor, ardından `---` koyup final kutusunu yazamadan kesiliyor.
   - `original_text` (1565 tok, `stop`, 10.71s): Kesişim doğru olmasına rağmen üçgenin 3. köşesini `(-1, 1)` yerine `(0, -1)` halüsinasyonu ile alıp `\boxed{3.00}` hatasına düşüyor (**Yanlış**).
   - `trained_abstract` & `trained_direct`: İkisi de `3.00` tahmin ediyor (**Yanlış**).

4. **Vaka 4 — Taban Model Hatası vs. Eğitilmiş Modelin Tek Ortak Başarısı (Q20, `test:1402`, Count&Prob L4, Gold: `\frac{1}{3}`):**  
   - `original_direct` (721 tok) & `original_text` (828 tok): İkisi de Bob'un torbasında 6 top varken Alice'in verdiği renkten **2 adet** bulunduğunu gözden kaçırıp $5 \times \frac{1}{5} \times \frac{1}{6} = \boxed{\frac{1}{6}}$ buluyor (**Yanlış**).
   - `trained_abstract` (abs=0, ans=8 tok) & `trained_direct` (8 tok): İkisi de doğrudan **`\frac{1}{3}`** basıyor (**Doğru** — tüm 25 soruda eğitilmiş modellerin taban modelleri geçtiği tek soru; olasılık problemlerinde yaygın kalıp ezberi/tahmin).

5. **Vaka 5 — Boş Satır Halüsinasyonu vs. Doğru Okuma (Q22, `test:3676`, Prealgebra L5, Gold: `1093`):**  
   - `original_direct` (853 tok): Stem-and-leaf tablosundaki boş `52|` satırına `520` değerini uydurarak 18 veri noktası sayıyor ve `1092.5` buluyor (**Yanlış**).
   - `original_text` (1123 tok): `52|` satırını doğru şekilde boş bırakıp 17 veri noktasından medyan=551, mod=542, toplam=**`1093`** buluyor (**Doğru**, `\boxed{}` olmadığı için regex kaçırır).

6. **Vaka 6 — Sadeleşmemiş Doğru Kesir vs. Son Rakamda Kesilme (Q25, `test:4511`, Precalculus L4, Gold: `\frac{29}{15}`):**  
   - `original_direct` (1024 tok, `length`): Tam `\frac{841}{43` karakterinde 1024 sınırına takılıyor (**Sınıra takıldı**).
   - `original_text` (1130 tok, `stop`): `\boxed{\frac{841}{435}}` sonucuna ulaşıyor ($841/435 = 29^2/(29\cdot 15) = 29/15$, **Doğru**, ancak sadeleşmemiş).

### 5.2 Tüm 25 Test Sorusunun Koşul Bazlı Sonuç Matrisi

![25 Soru Sonuç Matrisi](figures/fig6_question_heatmap_and_categories.svg)

| # (`ID`) | Konu (Seviye) | Gold | `original_text` | `original_direct` | `trained_abstract` | `trained_direct` |
|---|---|---|---|---|---|---|
| **Q01** (`test:2960`) | Intermediate Algebra (L4) | `3980025` | ✅ `...* is:  $$ \boxed{1995^2} $$` (1231t, 8.51s) | ✅ `...swer:  $$ \boxed{1995^2} $$` (963t, 6.67s) | ❌ `1995` (abs=0+5t, 0.12s) | ❌ `1995` (5t, 0.10s) |
| **Q02** (`test:4223`) | Prealgebra (L4) | `24` | ✅ `... triangle is **24 meters**.` (514t, 3.58s) | ✅ `...24$ meters.  **Answer: 24**` (260t, 1.82s) | ✅ `24` (abs=0+3t, 0.09s) | ❌ `18` (3t, 0.08s) |
| **Q03** (`test:81`) | Algebra (L4) | `50` | ✅ `...l Answer:  $$ \boxed{50} $$` (936t, 6.44s) | ✅ `...l Answer:  $$ \boxed{50} $$` (486t, 3.37s) | ❌ `1` (abs=0+2t, 0.09s) | ❌ `x=1` (4t, 0.08s) |
| **Q04** (`test:416`) | Algebra (L4) | `0` | ✅ `... s $** is:  $$ \boxed{0} $$` (716t, 4.91s) | ✅ `...he sum is:  $$ \boxed{0} $$` (474t, 3.28s) | ✅ `0` (abs=0+2t, 0.09s) | ❌ `-2` (3t, 0.08s) |
| **Q05** (`test:2521`) | Intermediate Algebra (L5) | `3 + 2 \sqrt{2}` | ✅ `...$$ \boxed{3 + 2\sqrt{2}} $$` (1073t, 7.36s) | ✅ `...$$ \boxed{3 + 2\sqrt{2}} $$` (961t, 7.30s) | ❌ `\frac{3}{2}` (abs=0+8t, 0.13s) | ❌ `3` (2t, 0.07s) |
| **Q06** (`test:1639`) | Counting & Probability (L5) | `\frac{9}{32}` | ✅ `... $$ \boxed{\frac{9}{32}} $$` (684t, 4.71s) | ✅ `... $$ \boxed{\frac{9}{32}} $$` (655t, 4.52s) | ❌ `\frac{1}{4}` (abs=0+8t, 0.13s) | ❌ `\frac{1}{4}` (8t, 0.11s) |
| **Q07** (`test:1936`) | Geometry (L5) | `1:2` | ❌ `...  $$ \boxed{\frac{3}{8}} $$` (2941t, 20.47s) | ⏱️ `...n** is a quadrilateral with` (1024t, 7.09s) | ❌ `1:12` (abs=0+5t, 0.15s) | ❌ `\frac{1}{12}` (9t, 0.14s) |
| **Q08** (`test:2218`) | Intermediate Algebra (L5) | `-4` | ✅ `...eal** complex number $ z $.` (1014t, 6.98s) | ⏱️ `...0) = 5(0)^4 - 10(0)^2 + 1 =` (1024t, 7.04s) | ❌ `-16` (abs=0+4t, 0.10s) | ❌ `-1` (3t, 0.08s) |
| **Q09** (`test:3569`) | Number Theory (L4) | `7` | ✅ `...is a perfect $ n $th power.` (747t, 5.14s) | ✅ `...nal Answer: $$ \boxed{7} $$` (306t, 2.14s) | ❌ `4` (abs=0+2t, 0.09s) | ❌ `4` (2t, 0.07s) |
| **Q10** (`test:270`) | Algebra (L4) | `10` | ✅ `...is is **10 years old** now.` (779t, 5.35s) | ✅ `...-  **Answer:** $\boxed{10}$` (604t, 4.17s) | ✅ `10` (abs=0+3t, 0.09s) | ❌ `12` (3t, 0.08s) |
| **Q11** (`test:3291`) | Number Theory (L5) | `240` | ❌ `...igures** using all of them.` (1358t, 9.33s) | ⏱️ `...imes 3^2 = 64 \times 9 = 57` (1024t, 7.03s) | ❌ `36` (abs=0+3t, 0.10s) | ❌ `36` (3t, 0.08s) |
| **Q12** (`test:2075`) | Geometry (L4) | `\frac{12}{35}` | ✅ `...e area of triangle $ ABC $.` (345t, 2.40s) | ✅ `...$$ \boxed{\frac{12}{35}} $$` (292t, 2.03s) | ✅ `\frac{12}{35}` (abs=0+10t, 0.14s) | ✅ `\frac{12}{35}` (10t, 0.12s) |
| **Q13** (`test:783`) | Algebra (L5) | `(0,1]` | ✅ `...swer:  $$ \boxed{(0, 1]} $$` (353t, 2.47s) | ✅ `... $.  **Answer:** $ (0, 1] $` (149t, 1.06s) | ✅ `(0,1]` (abs=0+6t, 0.12s) | ✅ `\left(0,1\right]` (10t, 0.12s) |
| **Q14** (`test:1923`) | Geometry (L4) | `3.75` | ❌ `...n is **3.00 square units**.` (1565t, 10.71s) | ⚠️ `...} = 4 - 0.25 = 3.75 $$  ---` (1024t, 7.02s) | ❌ `3.00` (abs=0+5t, 0.11s) | ❌ `3.00` (5t, 0.09s) |
| **Q15** (`test:3922`) | Prealgebra (L4) | `10` | ✅ `...l Answer:  $$ \boxed{10} $$` (261t, 1.83s) | ✅ `...l Answer:  $$ \boxed{10} $$` (183t, 1.30s) | ❌ `12` (abs=0+3t, 0.09s) | ❌ `12` (3t, 0.07s) |
| **Q16** (`test:2995`) | Intermediate Algebra (L5) | `-99` | ✅ `... Answer:  $$ \boxed{-99} $$` (1011t, 6.94s) | ✅ `...70 + (-29) = \boxed{-99} $$` (898t, 6.17s) | ❌ `-1` (abs=0+3t, 0.09s) | ❌ `-1` (3t, 0.08s) |
| **Q17** (`test:1328`) | Counting & Probability (L5) | `\frac{781}{1024}` | ✅ `...m **before her sixth try**.` (411t, 2.85s) | ✅ `... $\boxed{\frac{781}{1024}}$` (225t, 1.59s) | ❌ `\frac{15}{16}` (abs=0+10t, 0.14s) | ❌ `\frac{15}{16}` (10t, 0.12s) |
| **Q18** (`test:4363`) | Prealgebra (L4) | `3` | ✅ `...ty in $ n $ years is **3**.` (537t, 3.70s) | ✅ `... $ n $ is:  $$ \boxed{3} $$` (423t, 2.92s) | ❌ `4` (abs=0+2t, 0.09s) | ❌ `4` (2t, 0.08s) |
| **Q19** (`test:1693`) | Geometry (L4) | `28-2\pi` | ❌ `...r:  $$ \boxed{32 - 2\pi} $$` (656t, 4.53s) | ❌ `...r:  $$ \boxed{32 - 2\pi} $$` (421t, 2.92s) | ❌ `32` (abs=0+3t, 0.10s) | ❌ `16` (3t, 0.08s) |
| **Q20** (`test:1402`) | Counting & Probability (L4) | `\frac{1}{3}` | ❌ `... **$\boxed{\frac{1}{6}}$**.` (828t, 5.69s) | ❌ `...  $$ \boxed{\frac{1}{6}} $$` (721t, 4.96s) | ✅ `\frac{1}{3}` (abs=0+8t, 0.13s) | ✅ `\frac{1}{3}` (8t, 0.11s) |
| **Q21** (`test:1182`) | Algebra (L4) | `\$3800` | ✅ `...** when he is 18 years old.` (286t, 2.00s) | ✅ `...800 $$  **Answer: \$3800**.` (189t, 1.34s) | ❌ `2180` (abs=0+5t, 0.11s) | ❌ `\$2180` (6t, 0.10s) |
| **Q22** (`test:3676`) | Prealgebra (L5) | `1093` | ✅ `...## ✅ Final Answer: **1093**` (1123t, 7.72s) | ❌ `... ✅ Final Answer: **1092.5**` (853t, 5.87s) | ❌ `102` (abs=0+4t, 0.11s) | ❌ `101` (4t, 0.09s) |
| **Q23** (`test:692`) | Algebra (L4) | `19` | ✅ `...l Answer:  $$ \boxed{19} $$` (544t, 3.76s) | ✅ `... y = 15 + 4 = \boxed{19} $$` (471t, 3.24s) | ❌ `12` (abs=0+3t, 0.10s) | ❌ `14` (3t, 0.08s) |
| **Q24** (`test:525`) | Algebra (L4) | `1` | ✅ `...al Answer:  $$ \boxed{1} $$` (422t, 2.93s) | ✅ `...(10)) = 1 $$  **Answer: 1**` (253t, 1.77s) | ✅ `1` (abs=0+2t, 0.08s) | ❌ `10` (3t, 0.08s) |
| **Q25** (`test:4511`) | Precalculus (L4) | `\frac{29}{15}` | ✅ `... \boxed{\frac{841}{435}} $$` (1130t, 7.76s) | ⏱️ `...{435}{308}} = \frac{841}{43` (1024t, 7.01s) | ❌ `\frac{1}{7}` (abs=0+8t, 0.12s) | ❌ `\frac{1}{7}` (8t, 0.11s) |

#### Soru Bazlı Hüküm Notları
- **Q01 (`test:2960`, Gold: `3980025`):** `orig_text`: Dogru (1995^2 = 3980025; acilmamis uslu ifade, regex exact_match kacirir) | `orig_dir`: Dogru (1995^2 = 3980025; acilmamis uslu ifade, regex exact_match kacirir) | `tr_abs`: Yanlis (1995; karesi alinmamis) | `tr_dir`: Yanlis (1995; karesi alinmamis)
- **Q02 (`test:4223`, Gold: `24`):** `orig_text`: Dogru (\boxed{24}) | `orig_dir`: Dogru (24; \boxed{} kullanmadigi icin regex kacirir) | `tr_abs`: Dogru (24) | `tr_dir`: Yanlis (18)
- **Q03 (`test:81`, Gold: `50`):** `orig_text`: Dogru (\boxed{50}) | `orig_dir`: Dogru (\boxed{50}) | `tr_abs`: Yanlis (1) | `tr_dir`: Yanlis (x=1)
- **Q04 (`test:416`, Gold: `0`):** `orig_text`: Dogru (\boxed{0}) | `orig_dir`: Dogru (\boxed{0}) | `tr_abs`: Dogru (0) | `tr_dir`: Yanlis (-2)
- **Q05 (`test:2521`, Gold: `3 + 2 \sqrt{2}`):** `orig_text`: Dogru (\boxed{3 + 2\sqrt{2}}) | `orig_dir`: Dogru (\boxed{3 + 2\sqrt{2}}) | `tr_abs`: Yanlis (\frac{3}{2}) | `tr_dir`: Yanlis (3)
- **Q06 (`test:1639`, Gold: `\frac{9}{32}`):** `orig_text`: Dogru (\boxed{\frac{9}{32}}) | `orig_dir`: Dogru (\boxed{\frac{9}{32}}) | `tr_abs`: Yanlis (\frac{1}{4}) | `tr_dir`: Yanlis (\frac{1}{4})
- **Q07 (`test:1936`, Gold: `1:2`):** `orig_text`: Yanlis (\boxed{3/8}; Asymptote koordinatlarinda hata) | `orig_dir`: Yanlis / 1024 token sinirina takildi (kesildi; ayrica yanlis alan 1/2 varsaydi) | `tr_abs`: Yanlis (1:12) | `tr_dir`: Yanlis (\frac{1}{12})
- **Q08 (`test:2218`, Gold: `-4`):** `orig_text`: Dogru (\boxed{-4}) | `orig_dir`: Yanlis / 1024 token sinirina takildi (f(+-1) hesaplanmadan kesildi) | `tr_abs`: Yanlis (-16) | `tr_dir`: Yanlis (-1)
- **Q09 (`test:3569`, Gold: `7`):** `orig_text`: Dogru (\boxed{7}) | `orig_dir`: Dogru (\boxed{7}) | `tr_abs`: Yanlis (4) | `tr_dir`: Yanlis (4)
- **Q10 (`test:270`, Gold: `10`):** `orig_text`: Dogru (\boxed{10}) | `orig_dir`: Dogru (\boxed{10}) | `tr_abs`: Dogru (10) | `tr_dir`: Yanlis (12)
- **Q11 (`test:3291`, Gold: `240`):** `orig_text`: Yanlis (\boxed{3072}; 1xN haric tuttu ve 20 bolenli 240 i atladi) | `orig_dir`: Yanlis / 1024 token sinirina takildi (576 yonunde ilerlerken kesildi) | `tr_abs`: Yanlis (36) | `tr_dir`: Yanlis (36)
- **Q12 (`test:2075`, Gold: `\frac{12}{35}`):** `orig_text`: Dogru (\boxed{\frac{12}{35}}) | `orig_dir`: Dogru (\boxed{\frac{12}{35}}) | `tr_abs`: Dogru (\frac{12}{35}) | `tr_dir`: Dogru (\frac{12}{35})
- **Q13 (`test:783`, Gold: `(0,1]`):** `orig_text`: Dogru (\boxed{(0, 1]}) | `orig_dir`: Dogru ((0,1]; \boxed{} yok, regex kacirir) | `tr_abs`: Dogru ((0,1]) | `tr_dir`: Dogru (\left(0,1\right])
- **Q14 (`test:1923`, Gold: `3.75`):** `orig_text`: Yanlis (\boxed{3.00}; ucgen kosesini (-1,1) yerine (0,-1) aldi) | `orig_dir`: 1024 token sinirina takildi ama kesilmeden hemen once 4 - 0.25 = 3.75 buldu | `tr_abs`: Yanlis (3.00) | `tr_dir`: Yanlis (3.00)
- **Q15 (`test:3922`, Gold: `10`):** `orig_text`: Dogru (\boxed{10}) | `orig_dir`: Dogru (\boxed{10}) | `tr_abs`: Yanlis (12) | `tr_dir`: Yanlis (12)
- **Q16 (`test:2995`, Gold: `-99`):** `orig_text`: Dogru (\boxed{-99}) | `orig_dir`: Dogru (\boxed{-99}) | `tr_abs`: Yanlis (-1) | `tr_dir`: Yanlis (-1)
- **Q17 (`test:1328`, Gold: `\frac{781}{1024}`):** `orig_text`: Dogru (\boxed{\frac{781}{1024}}) | `orig_dir`: Dogru (\boxed{\frac{781}{1024}}) | `tr_abs`: Yanlis (\frac{15}{16}) | `tr_dir`: Yanlis (\frac{15}{16})
- **Q18 (`test:4363`, Gold: `3`):** `orig_text`: Dogru (\boxed{3}) | `orig_dir`: Dogru (\boxed{3}) | `tr_abs`: Yanlis (4) | `tr_dir`: Yanlis (4)
- **Q19 (`test:1693`, Gold: `28-2\pi`):** `orig_text`: Yanlis (\boxed{32 - 2\pi}; 2x2 kesisim alanini cikarmayi unuttu) | `orig_dir`: Yanlis (\boxed{32 - 2\pi}; 2x2 kesisim alanini cikarmayi unuttu) | `tr_abs`: Yanlis (32) | `tr_dir`: Yanlis (16)
- **Q20 (`test:1402`, Gold: `\frac{1}{3}`):** `orig_text`: Yanlis (\boxed{1/6}; Bob torbasindaki 2 ayni rengi 1 saydi) | `orig_dir`: Yanlis (\boxed{1/6}; Bob torbasindaki 2 ayni rengi 1 saydi) | `tr_abs`: Dogru (\frac{1}{3}) | `tr_dir`: Dogru (\frac{1}{3})
- **Q21 (`test:1182`, Gold: `\$3800`):** `orig_text`: Dogru (\boxed{3800}; $ isaretsiz, regex kacirabilir) | `orig_dir`: Dogru ($3800; \boxed{} yok, regex kacirir) | `tr_abs`: Yanlis (2180) | `tr_dir`: Yanlis (\$2180)
- **Q22 (`test:3676`, Gold: `1093`):** `orig_text`: Dogru (1093; \boxed{} yok, regex kacirir) | `orig_dir`: Yanlis (1092.5; bos 52| satirina 520 ekledi) | `tr_abs`: Yanlis (102) | `tr_dir`: Yanlis (101)
- **Q23 (`test:692`, Gold: `19`):** `orig_text`: Dogru (\boxed{19}) | `orig_dir`: Dogru (\boxed{19}) | `tr_abs`: Yanlis (12) | `tr_dir`: Yanlis (14)
- **Q24 (`test:525`, Gold: `1`):** `orig_text`: Dogru (\boxed{1}) | `orig_dir`: Dogru (1; \boxed{} yok, regex kacirir) | `tr_abs`: Dogru (1) | `tr_dir`: Yanlis (10)
- **Q25 (`test:4511`, Gold: `\frac{29}{15}`):** `orig_text`: Dogru (\boxed{841/435} = 29/15; sadelestirilmemis kesir, regex exact_match kacirir) | `orig_dir`: Yanlis / 1024 token sinirina takildi (\frac{841}{43 aninda kesildi) | `tr_abs`: Yanlis (\frac{1}{7}) | `tr_dir`: Yanlis (\frac{1}{7})

---

## 6. Kök Neden Teşhisi ve Bilimsel Sonuç

Bu pilot deney (`pilot-002`) kod/ölçüm altyapısı açısından **kusursuz ve dürüst şekilde yürütülmüştür** (sıfır veri sızıntısı, tam deterministik split, `100/100` tamamlanmış vLLM kaydı, ayrı tanı replay'i). Bilimsel hipotez açısından ise sonuç **net bir negatif bulgudur** ve bunun üç yapısal nedeni vardır:

1. **`supervise_end: true` + RL/GRPO Yokluğunda Erken Kapanış Çöküşü:** Rastgele başlatılan yüksek entropili kod tokenları (`ln(64)=4.16`) yerine tek adımlık `<endabstract>` kapanışı cross-entropy ile ödüllendirildiği için model Faz 1'den itibaren abstract bölümü sıfırlamayı öğrenmiştir.
2. **Yalnızca Bare `gold` Üzerinde SFT Yapılması Akıl Yürütmeyi Silmiştir:** Eğitimde `answer` hedefi 2–15 tokenlık yalın `gold` etiketi olduğu ve `DIRECT` promptu kullanıldığı için LoRA adaptörü, Qwen3-4B'nin önceden bildiği çok adımlı matematiksel CoT yeteneğini bastırıp soruyu görür görmez 2–10 tokenlık sayı tahmini yapmaya koşullandırmıştır (`%80 → %12–%28` doğruluk düşüşü).
3. **`vllm_run.py interventions` Şu Aşama İçin Uygulanabilir Değildir:** `trained_abstract` çıktılarının 25/25'i boş abstract dizi (`[]`) olduğundan, planlanan `shuffled/random/other_question/repeated` müdahaleleri kod gereği etkisiz (`Empty original; no effective intervention`) kalacaktır.

### Sonraki Deney İçin Somut Öneriler
1. **Abstract Üretimini Zorunlu Kılan Hedef / Ödül:** Ya `<endabstract>` üzerindeki erken kapanış teşviki azaltılmalı / minimum abstract uzunluk sınırı (veya `supervise_end: false` + RL/GRPO doğruluk ödülü) kullanılmalı, ya da makaledeki gibi **GRPO** eklenerek yalnızca doğru cevaba götüren abstract diziler ödüllendirilmelidir.
2. **SFT Cevap Formatı ve Kontrol Koşulu:** `trained_direct` ayrımını adil kılmak için aynı bütçeyle eğitilmiş bir **kısa metinsel CoT** kontrolü eklenmeli; veya cevap evresinin saf ezber tahminine düşmesini önlemek için bottleneck SFT + distilasyonda cevabın yanında kısa gerekçe/kontrol adımları korunmalıdır.
3. **Otomatik Değerlendirici İyileştirmesi:** `protocol.py` içindeki `exact_match_hint` yerine `math_verify` / `SymPy` tabanlı sembolik eşdeğerlik (`1995^2 == 3980025`, `841/435 == 29/15`) ve `\boxed{}` dışı son satır çıkarımı eklenmeli; `original_direct` için tavan bütçesi `2048`+ yapılmalıdır.

---
*Referans dosyalar: [manifest.json](../manifest.json), [training.jsonl](../training.jsonl), [validation.jsonl](../validation.jsonl), [vllm/full/comparison.json](../vllm/full/comparison.json), [vllm/full/answers.jsonl](../vllm/full/answers.jsonl).*
