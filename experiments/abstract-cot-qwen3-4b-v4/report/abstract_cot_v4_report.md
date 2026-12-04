# Abstract-CoT Qwen3-4B `experiment-v4`: Karşılaştırmalı Bilimsel Deney Değerlendirme Raporu

**Deney Kimliği:** `abstract-cot-qwen3-4b-v4` (Dal: `experiment-v4`, Commit [`c7df3dc`](https://github.com/shoodann/Abstract-CoT/commit/c7df3dc))

**Karşılaştırılan Baz Deneyler:** `abstract-cot-qwen3-4b-pilot-002`, `abstract-cot-qwen3-4b-v2` ve `abstract-cot-qwen3-4b-v3` (`main`)

**Tarih:** 2026-12-04

**Model & Veri:** `Qwen/Qwen3-4B` (rev `1cfa9a72`) · `SevenAIGmbH/MATH-lighteval` (Level 4–5, Seed 67: 3,800 Train / 100 Val [10 probe] / 100 Test = 400 ana + 400 müdahale yanıtı)

**Donanım & Ortam:** NVIDIA GeForce RTX 5090 (32,607 MiB VRAM) · WSL2 Linux · Eğitim: PyTorch `2.9.1+cu128` + PEFT `0.17.1` · Çıkarım: vLLM `0.11.2` (BF16) · GRPO Hakem: SymPy-öncelikli + Groq `qwen/qwen3.8-27b` · Çapraz Doğrulama: Groq `openai/gpt-oss-20b`

---

## Yönetici Özeti (Gerçekçi Bilimsel Değerlendirme)

`experiment-v4`, `experiment-v3`'te ortaya çıkan **veri/parametre ölçek darlığı** ve **çeşitli-ama-semantik-olmayan filler-compute (`random ≈ TA`)** sorununu hedefleyerek altı değişiklikle kurulmuştur:

1. **Veri ve Kapasite Ölçeği (~3.8×–4× artış):** Eğitim verisi `1000 → 3,800`, doğrulama `50 → 100` (`10` probe), kör test `25 → 100` Level 4–5 soruya (`N=100`, %95 güven aralığı daraltıldı); `lora_rank: 16 → 32`, `lora_alpha: 32 → 64`; `policy_iterations: 2 → 3` (`6` faz, `480` warm-up güncellemesi); `grpo_steps: 180 → 300`, `grpo_group_size: 4 → 6` (`1,800` rollout).
2. **Bilgi-Taşıma ve Teacher Hizalama Amaçları ([modeling.py](../../../abstract_cot_pilot/modeling.py)):** SFT sırasında dondurulmuş temel modelin (`model.disable_adapter()`) `TEXT` CoT gizli durumları ve lojitleri hedeflenerek **Teacher Answer-Logit KL** (`teacher_logit_kl_weight=0.2`), **8-update GPU mikro-ablasyonuyla seçilen Teacher Hidden Cosine Alignment** (`teacher_hidden_align_weight=0.1`) ve **Counterfactual Margin Loss** (`counterfactual_margin_weight=0.4`, `margin=0.75`) eklendi.
3. **N-gram/Tekrar Bastırma Ayarı:** `abstract_repetition_penalty=1.15` yanında hem PyTorch eğitim/GRPO rollout hem de vLLM `SamplingParams` tarafına **`abstract_frequency_penalty=0.25`** eklendi (vLLM `0.11.2` `frequency_penalty`'yi desteklerken `logits_processors` desteklemediği doğrulandı).
4. **SymPy-Öncelikli Hibrit Groq GRPO (`grpo_judge_only_when_uncertain=true` + `grpo_counterfactual_weight=1.0`):** SymPy kesin eşleşme bulamadığı adımlarda `qwen/qwen3.8-27b` çağrılarak hem token/API maliyeti azaltıldı hem de adım ödülüne gerçek vs karıştırılmış kod log-olasılık farkı (`cf_gain`) eklendi.

**Temel Bulgular (Groq `openai/gpt-oss-20b` + Tam İnceleme ile Doğrulanmış):**

1. **Çift Doğrulama (`verifier.py` vs Groq) Sayesinde `trained_direct` Gerçeği Ortaya Çıktı:**
   Ham `verifier.py` skorları `trained_abstract` `%18` vs `trained_direct` `%6` görünürken, `400` tam test cevabının tamamının Groq `openai/gpt-oss-20b` + birebir satır incelemesi sonucunda **`26` adet gerçek doğru cevabın regex tarafından kaçırıldığı** saptandı (`18` tanesi `trained_direct`'in `\boxed{}` koymadığı düzyazı CoT cevapları, `1` tanesi `TA`'daki `0 <= f(x,y,z) <= 343/27` aralık gösterimi, `7` tanesi `OT/OD` derece ve boşluklu şık formatları):
   - `original_text`: **`79/100 (%79.0)`** (`7.100 s`, `1025.79` token; ham `75/100`)
   - `original_direct`: **`59/100 (%59.0)`** eşdeğer / `%58.0` stop (`4.165 s`, `600.94` token, `23` limit; ham `56/100`)
   - `trained_abstract`: **`19/100 (%19.0)`** (`0.198 s`, `11.96` abstract + `5.72` cevap = `18.68` toplam token, `10.49` uniq, `35/64` sözlük, `0` boş, `0` taşma)
   - `trained_direct`: **`24/100 (%24.0)`** (`1.353 s`, `188.96` token, `9` taşma; McNemar `TA vs TD`: `(9, 14), p = 0.405`, istatistiksel olarak farksız, **`TA` hızda `6.83×`, `OT`'ye göre `35.9×` hızlı**).
2. **İki Büyük Teknik Kazanım:**
   - **Sıfır Boş Çökme ve Sıfır 128-Token Döngüsü:** `v2` (`127.2 tok / 1 uniq`) ve `v3` (`113.0 tok / 2-kod döngü`) patolojilerinin ikisi de %100 ortadan kalktı (`0/100` boş, `0/100` limit taşması).
   - **GRPO Verimliliği Rekor Seviyede:** `300` adımın **`297/300` (%99.0)** güncelleme üretti; `104/300` (%34.7) adım yerel SymPy ile Groq çağrısı atlandı; toplam API beklemesi **`84.8 s` (%5.3)** ile sınırlı kalırken GPU hesaplaması `1509.2 s` (%94.7) sürdü (`max_kl = 0.2241`, sıfır patlama).
   - **Nedensel Müdahalede İlk Tek Yönlü Üstünlük:** `TA (%19)` bütün müdahalelere karşı diskordant çiftlerde kayıpsız/üstündü (`repeated %14` karşısında **`5-0`**, `p = 0.0625` iki-yönlü / `0.0313` tek-yönlü; `random %16` karşısında `3-0`; `other_question %17` karşısında `2-0`; `shuffled %18` karşısında `3-2`).
3. **Tespit Edilen İki Kök Sınırlama (`v5` İyileştirmesinin Doğrudan Nedeni):**
   - **Asimetrik Counterfactual Bug'ı ([modeling.py](../../../abstract_cot_pilot/modeling.py)):** `compute_v4_aux_loss` içinde `bad_batch = make_batch(..., bottleneck=False)` sabitlendiği için `bottleneck=True` fazlarında (`P0, P2, P4`) iyi dal CoT gördüğü hâlde kötü dal görmemiş (`cf_loss = 0.06–0.11` zahmetsizce sönümlenmiş) ve müdahalelerle paylaşılan cevap oranı **`78–85/100` (`cos = 0.988–0.998`)** düzeyinde kalmıştır.
   - **Aşırı Sıkı `frequency_penalty=0.25` Kesmesi:** Aynı sabit şablon başlangıcı (`<token_32><token_48><token_15><token_24><token_16><token_40><token_31>...`) yaklaşık `9–13` koddan sonra cezalanınca cezalandırılmayan `<endabstract>` erken devreye girerek latent alanı `11.96` tokenla sınırlamıştır.

| Deney & Koşul | N | Ham SymPy | Doğrulanmış (Groq + Manuel) | %95 Wilson GA | Ort. Abstract (Unique) | Ort. Toplam Token | Ort. Süre (s) |
|---|---:|---:|---:|---|---:|---:|---:|
| **`v4` `original_text`** | 100 | 75/100 (%75.0) | **79/100 (%79.0)** | [%70.0, %85.8] | 0.00 (0.0) | 1025.79 | 7.100 |
| **`v4` `original_direct`** | 100 | 56/100 (%56.0) | **59/100 (%59.0)** *(58 stop)* | [%49.2, %68.1] | 0.00 (0.0) | 600.94 | 4.165 |
| **`v4` `trained_abstract`** | 100 | 18/100 (%18.0) | **19/100 (%19.0)** | [%12.5, %27.8] | **11.96 (10.49)** | **18.68** | **0.198** |
| **`v4` `trained_direct`** | 100 | 6/100 (%6.0) | **24/100 (%24.0)** | [%16.7, %33.2] | 0.00 (0.0) | 188.96 | 1.353 |

![v4 Accuracy and Interventions](figures/fig1_v4_accuracy_and_interventions.svg)

---

## 1. Veri, Mikro-Ablasyon ve Eğitim Dinamikleri

### 1.1 `Qwen3-4B` Üzerinde 8-Güncelleme Objective Mikro-Ablasyonu
`teacher_hidden_align_weight` parametresini tahmine dayalı seçmemek için tam `v4` eğitiminden önce RTX 5090 üzerinde gerçek `Qwen/Qwen3-4B` ile 8-update mikro-ablasyon (`scratch/ablate_v4_objectives.py`) koşulmuştur:
- `Option A (hidden_align = 0.00)`: `gn = 43.39`, `teacher_kl = 5.47`, `teacher_hidden_cos = 0.258`, `gap(shuf-real) = -0.072`
- **`Option B (hidden_align = 0.10)` (Seçilen):** En düşük gradyan normu (**`38.35`**), en düşük Teacher KL (**`5.36`**), yükselmiş gizli kosinüs (`0.332`) ve tek pozitif `gap(shuf-real) = +0.2881`
- `Option C (hidden_align = 0.25)`: Aşırı temsil sıkıştırması nedeniyle daha zayıf ayrım ve yüksek gradyan salınımı (`teacher_hidden_cos = 0.422` ancak görev kaybında dengesizlik).

### 1.2 Smoke (`73.1 s`) ve Tam Eğitim (`7567.9 s = 2.10 saat`)
- **`run.py smoke`:** `17/17` kontrol geçti (`smoke.json`); counterfactual marj kaybı, Teacher KL/hidden hizalaması ve SymPy/Groq (`qwen/qwen3.8-27b`) GRPO adımı doğrulandı.
- **`run.py train --microbatch-size 2` (`2.10 saat`):** Ortalama GPU kullanımı `%53.8`, tepe VRAM `18,735 / 32,607 MiB`, maksimum güç `479.7 W`, tepe sıcaklık `65°C`. Eğitim sonu `token_rows.pt` 64 kod vektörünün ortalama ikili kosinüs benzerliği **`0.003`** (tamamen ortogonal sözlük) ölçüldü.

| Warm-up Fazı (Tür) | Örnek | Ort. `ans_loss` | `abs_loss` | `div_loss` | `cf_loss` | `tkl_loss` | `teacher_cos` | Trace Uzunluk / Uniq / H (bit) | Validation `ans_loss` / Abs |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| **P0 (Bottleneck)** | 633 | 0.916 | 5.330 | 0.484 | 0.060 | 3.140 | 0.372 | `24.5 / 18.8 / 6.00 (64/64)` | `3.483` / `126.9` tok |
| **P1 (Distill)** | 633 | 1.547 | 4.105 | 0.285 | **0.787** | 3.706 | 0.554 | `90.3 / 35.4 / 5.42 (64/64)` | `1.145` / `30.5` tok |
| **P2 (Bottleneck)** | 634 | 0.305 | 4.257 | 0.196 | 0.115 | 1.253 | 0.642 | `24.6 / 19.4 / 5.87 (64/64)` | `1.952` / `10.7` tok |
| **P3 (Distill)** | 633 | 1.277 | 3.935 | 0.136 | **0.750** | 3.018 | 0.690 | `21.2 / 17.4 / 5.72 (64/64)` | `1.091` / `5.3` tok |
| **P4 (Bottleneck)** | 633 | 0.209 | 3.997 | 0.103 | 0.074 | 0.911 | **0.731** | `18.3 / 15.7 / 5.91 (64/64)` | `2.122` / `3.5` tok |
| **P5 (Distill)** | 634 | 1.280 | 3.962 | 0.071 | **0.748** | 2.944 | 0.724 | `17.3 / 15.2 / 5.86 (64/64)` | `1.114` / `6.2` tok |

![v4 SFT Losses Trajectory](figures/fig2_v4_sft_losses_trajectory.svg)

Tablodaki belirgin asimetri kök teşhisi açıkça göstermektedir: Bottleneck fazlarında (`P0, P2, P4`) `cf_loss` `0.060–0.115` bandına düşerken, Distill fazlarında (`P1, P3, P5`) `0.748–0.787` sınırına çarpmaktadır; çünkü `bad_batch` hep `bottleneck=False` ile oluşturulmuş ve `BN` fazlarında kötü daldan `CoT` esirgendiği için model kodlara başvurmadan kolay marj yakalamıştır. Ayrıca validation uzunluğu `frequency_penalty=0.25` altında `P0: 126.9 → P4: 3.5` düzeyine sıkışıp GRPO sonrasında (`P6`) `12.9` tokene toparlanmıştır (`val_ans_loss = 1.097`).

### 1.3 GRPO 300 Adım Yörüngesi ve Süre İzolasyonu (`qwen/qwen3.8-27b`)

| Adım Bloğu | Güncellenen / 60 | Doğru Rollout / 360 | Boş | Ort. Uzunluk (Uniq) | Ort. Ödül | Maks. KL | Groq Çağrılan | Judge / GPU (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Adım 1–60 | **60 / 60** | 79 / 360 (%21.9) | 0 | `29.8` (`23.5`) | 3.19 | 0.151 | 37 / 60 | `15.0 / 307.0` |
| Adım 61–120 | 59 / 60 | 64 / 360 (%17.8) | 0 | `33.3` (`25.6`) | 2.79 | 0.210 | 37 / 60 | `15.6 / 303.1` |
| Adım 121–180 | 59 / 60 | 71 / 360 (%19.7) | 0 | `25.6` (`21.1`) | 2.97 | 0.193 | 38 / 60 | `18.5 / 291.9` |
| Adım 181–240 | **60 / 60** | 79 / 360 (%21.9) | 0 | `30.2` (`23.8`) | 3.10 | **0.224** | 40 / 60 | `16.2 / 306.4` |
| Adım 241–300 | 59 / 60 | 55 / 360 (%15.3) | 1 | `28.5` (`22.8`) | 2.37 | 0.201 | 44 / 60 | `19.5 / 300.7` |
| **Toplam (300)** | **297 / 300 (%99.0)** | **348 / 1800 (%19.3)** | **1** | **`29.5` (`23.4`)** | **2.88** | **0.224** | **196 / 300** | **`84.8 / 1509.2`** |

SymPy-öncelikli geçit (`grpo_judge_only_when_uncertain=true`) sayesinde 104 adımda harici API çağrısına hiç ihtiyaç duyulmamış, `judge_seconds` toplam GRPO duvar saatinin yalnızca **%5.3**'ünde kalmıştır (`mean_kl_upd = 0.0987`).

![v4 GRPO 300-Step Trajectory](figures/fig3_v4_grpo_300_trajectory.svg)

---

## 2. Çift Doğrulama (`verifier.py` vs Groq) ve Nedensel Müdahale Analizi

### 2.1 Groq `openai/gpt-oss-20b` Çapraz Doğrulaması ve `verifier.py` Körü Noktaları
400 tam test çıktısı ([groq_eval.jsonl](../vllm/full/groq_eval.jsonl)) bağımsız olarak değerlendirildiğinde **26 farklılık** ortaya çıkmış ve tüm 26 satır manuel incelendiğinde istisnasız tamamının gerçek doğru cevap olduğu teyit edilmiştir:
- **`trained_direct` (18 kaçak: `6 → 24/100`):** `cot_anchor_weight=0.15` etkisiyle `trained_direct` sorularda yeniden `188.96` tokenlık sözel akıl yürütme üretmeye başlamış, ancak `\boxed{}` koymadan `Thus, Chris is 10 years old.`, `$3800`, `a = -\frac{1}{4}`, `36 degrees`, `162 minutes`, `5 repeating digits` gibi düzyazı cümleleriyle bitirmiştir.
- **Format kaçakları (8 kaçak):** `36^\circ` vs `36`/`36 degrees` (`4` kez, müdahalelerde `3` kez daha), `**C, E**` boşluklu şık (`2` kez), `\frac{1}{2}+\frac{1}{\sqrt{2}}` / `\frac{\sqrt{5}+1}{4}` (`2` kez), `0 \le f(x,y,z) \le \frac{343}{27}` vs `[0, 343/27]` (`TA test:2283`). **Doğrudan aksiyon:** `v5` öncesinde `verifier.py` bu kanıtlanmış formatları kapsayacak biçimde güncellenmelidir.

### 2.2 `vllm/interventions`: Sıra/İçerik Hassasiyeti ve Gizli Durum Kosinüsü

| Müdahale Koşulu | Doğru / 100 | %95 Wilson GA | Ort. Süre (s) | TA ile Aynı Cevap | Answer-State `cos(·, TA)` | McNemar (`TA` vs Koşul) |
|---|---:|---:|---:|---:|---:|---|
| **`trained_abstract` (orijinal)** | **19 / 100 (%19.0)** | [%12.5, %27.8] | 0.198 | 100 / 100 | `1.0000` | — |
| **`shuffled` (karıştırılmış sıra)** | 18 / 100 (%18.0) | [%11.7, %26.7] | 0.095 | 79 / 100 | `0.9979` | `(3, 2)`, `p = 1.000` |
| **`other_question` (donör dizisi)** | 17 / 100 (%17.0) | [%10.9, %25.5] | 0.096 | 82 / 100 | `0.9957` | `(2, 0)`, `p = 0.500` |
| **`random` (rastgele 12 kod)** | 16 / 100 (%16.0) | [%10.1, %24.4] | 0.096 | 85 / 100 | `0.9933` | `(3, 0)`, `p = 0.250` |
| **`repeated` (tek kod × 12)** | 14 / 100 (%14.0) | [%8.5, %22.1] | 0.098 | 78 / 100 | `0.9875` | **`(5, 0)`**, `p = 0.0625` *(tek-yön 0.031)* |
| **`trained_direct` (`0` abs)** | 24 / 100 (%24.0) | [%16.7, %33.2] | 1.353 | 2 / 100 | `-0.067` *(ot=-0.163)* | `(9, 14)`, `p = 0.405` |

### 2.3 Gerçek `v4` Test Çıktı Örnekleri ve Kısa-Şablon Fenomeni
Test sırasında kullanılan toplam `1,196` abstract tokenın (`mean = 11.96`, `H = 3.920 bit`, `35/64` kod) ilk 6 kodu (`<token_16>` %13.4, `<token_40>` %11.0, `<token_31>` %10.6, `<token_44>` %8.8, `<token_32>` %8.4, `<token_48>` %7.7) neredeyse sabit bir önek oluşturmaktadır:
- **`test:2283` (`[0, 343/27]` DOĞRU):** `<token_32><token_15><token_24><token_39><token_40><token_31><token_40><token_31><token_54><token_44><token_16><token_37>` → `0 \le f(x,y,z) \le \frac{343}{27}` (`TD` düzyazı 96 tok doğru)
- **`test:4081` (`36^\circ` DOĞRU):** `<token_32><token_48><token_15><token_24><token_16><token_40><token_31><token_18><token_44><token_39><token_16><token_37>` → `36^\circ` (`TD` 12 tok `36 degrees` doğru)
- **`test:270` (`10` DOĞRU):** `<token_32><token_48><token_15><token_24><token_16><token_40><token_31><token_16><token_18><token_44>` → `10` (`TD` 271 tok doğru)
- **`test:4223` (`24` DOĞRU):** `<token_32><token_48><token_15><token_24><token_16><token_40><token_31><token_16><token_37><token_44><token_43><token_39><token_16>` → `24` (`TD` 69 tok doğru)
- **`test:1182` (`2900` YANLIŞ, Gold `\$3800`):** `<token_32><token_48><token_16><token_44><token_39><token_47><token_16><token_37><token_18>` → yalnızca `9` abstract kod üreterek erken kapanmış ve yanlış tahminde kalmıştır (`TD` 100 tok `$3800` doğru).

![v4 Cross-Version Evolution](figures/fig4_v4_cross_version_evolution.svg)

---

## 3. `experiment-v5` İçin Kesinleşen Mimari ve Deney Tasarımı

`v4` verileri bize **`v5` için tahmine değil doğrudan ölçülmüş hata mekanizmasına dayanan üç net müdahale** vermektedir:

1. **Simetrik Counterfactual Loss + Donör Gizli Durum İtmesi ([modeling.py](../../../abstract_cot_pilot/modeling.py)):**
   - `bad_batch` aynı `bottleneck` flag'iyle üretilecek (ve `other_question` donör karıştırması yanında **donör gizli durum kosinüs itmesi** `cf_state_repulsion_weight * relu(cos(h_good, h_bad) - 0.85)` eklenecek). Böylece model `cos(other_question, TA) = 0.996` ile aynı cevabı veremeyecek; gerçekten soruya bağlı farklı ara-temsiller taşımak zorunda kalacaktır.
2. **Dengeli Frekans Cezası + Minimum Hesaplama Penceresi:**
   - `abstract_frequency_penalty: 0.25 → 0.08`, `abstract_repetition_penalty: 1.15 → 1.08` ve SFT/GRPO abstract üretiminde `<endabstract>` tokenının ilk **`16–24`** token içinde baskılanması (`min_abstract_tokens=20`), böylece dizilerin 12-token şablona sıkışmadan `24–64` token bandında nefes alması sağlanacaktır.
3. **`verifier.py` İyileştirmesi ve Bütçe Optimizasyonu:**
   - `^\circ`/`degrees`, `\text{minutes}`, boşluklu şık `C, E`, aralık `a <= f <= b` ve düzyazı sonu eşitlik zincirleri (`verifier.py` + `tests/test_verifier.py`) doğrudan tamir edilecektir. Gece kalan zaman ve Groq kotası gözetilerek `2,800` eğitim / `100` val / `100` test, `2` iterasyon (`4` faz) ve `200` GRPO adımı (`qwen/qwen3.8-27b` + yerel SymPy fallback) hedeflenecektir.

---

### Artefakt Envanteri
- **Yapılandırma & Kod:** [config.json](../../../config.json) · [modeling.py](../../../abstract_cot_pilot/modeling.py) · [grpo.py](../../../abstract_cot_pilot/grpo.py) · [judge.py](../../../abstract_cot_pilot/judge.py) · [runner.py](../../../abstract_cot_pilot/runner.py) · [docs/versions-overview.md](../../../docs/versions-overview.md)
- **Eğitim & Çıkarım Logları:** [smoke.json](../smoke.json) · [training.jsonl](../training.jsonl) · [grpo.jsonl](../grpo.jsonl) · [full/comparison.json](../vllm/full/comparison.json) · [interventions/comparison.json](../vllm/interventions/comparison.json) · [groq_eval.jsonl](../vllm/full/groq_eval.jsonl)
- **Doğrulanmış İnceleme Dosyaları:** [full/manual-review.csv](../vllm/full/manual-review.csv) · [interventions/manual-review.csv](../vllm/interventions/manual-review.csv)
