# Abstract-CoT Qwen3-4B `experiment-v3`: Karşılaştırmalı Bilimsel Deney Değerlendirme Raporu

**Deney Kimliği:** `abstract-cot-qwen3-4b-v3` (Dal: `experiment-v3`, Başlangıç Commit [`c8bf135`](https://github.com/shoodann/Abstract-CoT/commit/c8bf135))  
**Karşılaştırılan Baz Deneyler:** `abstract-cot-qwen3-4b-pilot-002` (`main`) ve `abstract-cot-qwen3-4b-v2` (`main`)  
**Tarih:** 2026-12-04  
**Model & Veri:** `Qwen/Qwen3-4B` (rev `1cfa9a72`) · `SevenAIGmbH/MATH-lighteval` (Level 4–5, Seed 67, 1000 Train / 50 Val / 25 Test)  
**Donanım & Ortam:** NVIDIA GeForce RTX 5090 (32,607 MiB VRAM) · WSL2 Linux · Eğitim: PyTorch `2.9.1+cu128` + PEFT `0.17.1` · Çıkarım: vLLM `0.11.2` (BF16) · Harici GRPO Hakem: Groq `openai/gpt-oss-120b`

---

## Yönetici Özeti (Gerçekçi Bilimsel Değerlendirme)

`experiment-v3`, `experiment-v2`'de gözlemlenen **üç temel patolojiyi** doğrudan hedeflemek için beş mimari ve optimizasyon müdahalesiyle tasarlanmıştır:
1. **Sözlük Çöküşü (Vocabulary Monoculture) Önleme ([modeling.py](../../../abstract_cot_pilot/modeling.py)):** Abstract kaybını tüm 151,735 sözlük yerine yalnızca `65` geçerli abstract hedef tokenı (`64` kod + `</abstract>`) üzerinde hesaplama, `codebook_label_smoothing=0.05` ve batch-marjinal negatif entropi yük dengeleme kaybı (`codebook_balance_weight=0.5`, $\lambda_{\text{lb}} \sum_k \bar{p}_k \log \bar{p}_k$).
2. **Çıkarımda Tekrar Cezası (`abstract_repetition_penalty=1.25`):** Hem PyTorch `decode()`/`decode_batch()` hem de vLLM `SamplingParams` tarafında yalnızca abstract üretim penceresinde repetition penalty uygulanması.
3. **Sözel CoT Çapası (`cot_anchor_weight=0.15`):** `make_cot_batch()` ile her warm-up adımında taban modelin sözel muhakeme yeteneğini korumaya yönelik yardımcı CoT cross-entropy çapası.
4. **Düşük LR + Kararlı GRPO (`lora_lr=3e-5`, `grpo_lora_lr=3e-6`, `grpo_token_lr=1e-4`, `grpo_kl_coef=0.04`):** `v2`'deki Adım 174 `KL=16.79` patlamasını engellemek için 6.7× daha düşük GRPO LoRA LR ve 2× daha yüksek KL cezası.
5. **Groq `openai/gpt-oss-120b` Hibrit 0–10 GRPO Hakemi ([judge.py](../../../abstract_cot_pilot/judge.py)):** İkili `0/1` doğrulayıcının neden olduğu %78.3 `SKIP` seyrekligini azaltmak amacıyla kesin SymPy doğrularını (`8.5–10.6`) yanlış/kısmi denemelerden (`0.0–6.6`) ayıran hibrit ödül + API gecikmelerinin (`judge_seconds`) GPU eğitim ve test çıkarım sürelerinden tamamen izole edilmesi.

**Temel Sonuçlar (Ödünsüz ve Net):**

1. **Test Doğruluğunda 2× Toparlanma ve Tek-Kod Çöküşünün Tam Çözümü:** Tüm `100` full test cevabı hem SymPy (`verifier.py`) hem Groq `openai/gpt-oss-120b` ile çift taraflı doğrulanmıştır (%99 mutabakat; tek ayrılık Q25 `original_text`'te SymPy'nin `\frac{841}{435} == \frac{29}{15}` sadeleştirmesini yakalamasıdır):
   - `original_text`: **%80.0 (20/25)** [`858.60` token, `5.925 s`]
   - `original_direct`: **%68.0 kesin stop (17/25) / %72.0 eşdeğer pre-cap dahil (18/25)** [`596.28` token, `4.121 s`, `5` uzunluk sınırı takılması]
   - `trained_abstract`: **%24.0 (6/25)** [%95 Wilson GA: `%11.5–%43.4`, `118.24` toplam token (`112.96` abstract + `5.00` cevap), **`0.880 s` (`original_text`'ten `6.73×` daha hızlı)**, **`23.24` ortalama benzersiz kod/soru**, global test sözlük kullanımı **`53/64`**; `v2`'deki %12.0'ın (`3/25`) tam **2 katı** ve `v3 trained_direct`'in (%12.0, `3/25`) tam **2 katı**]
   - `trained_direct`: **%12.0 (3/25)** [%95 Wilson GA: `%4.2–%29.9`, `5.48` token, `0.095 s`]
2. **Sözlük Sağlığı ve GRPO Kararlılığı Kökten İyileşti:**
   - Warm-up Faz 5'te `v2`'nin entropisi `0.72/6.00 bit`'e düşüp `<token_33>` tokenı %88.2 tekel kurarken, `v3`'te Faz 5 entropisi **`5.89/6.00 bit`** ve **`64/64` aktif kod** olarak kalmıştır (en sık kod yalnızca `%3.3`). 64 kod vektörünün ortalama pairwise kosinüs benzerliği `0.028`'den **`0.004`**'e (neredeyse ortogonal) inmiştir.
   - `180` GRPO adımının tamamında Groq API **180/180 sıfır retry (`180` çağrı / `180` deneme)** ile çalışmış; güncelleme oranı `v2`'deki `39/180` (`%21.7`)'den **`84/180` (`%46.7`)** seviyesine çıkmış (`2.15×` daha yoğun gradyan), `max_kl` **`16.79`'dan `0.281`'e** (`60×` daha kararlı) düşmüş ve rollout doğruluğu Adım 1–30 (%15.8) → Adım 151–180 (**%27.5**) şeklinde yükselmiştir.
3. **Nedensel Müdahale (`vllm_run.py interventions`) Gerçeği Açığa Çıkardı (Kritik Bilimsel Bulgu):**
   `trained_abstract` (%24.0, `6/25`) `trained_direct` (%12.0, `3/25`) karşısında 2 kat doğruluk sağlamış olsa da ek olarak çalıştırılan `4` nedensel müdahale koşulu şu tabloyu ortaya koymuştur:
   - **`repeated`** (113 token boyunca aynı tek kod tekrarı, `v2`'nin benzeşi): **%12.0 (3/25)** → tek-kod tekrarı `trained_abstract` kazancını **tamamen yok etmekte** ve answer-state kosinüs benzerliğini `0.950`'a bozmaktadır.
   - **`shuffled`** (`%20.0`, `5/25`, `cos=0.992`), **`random`** (`%28.0`, `7/25`, `cos=0.980`), **`other_question`** (`%28.0`, `7/25`, `cos=0.979`): Herhangi bir **çeşitli / yüksek-entropili** abstract kod bloğu `trained_abstract` ile istatistiksel olarak ayırt edilemeyen (`McNemar p = 1.0`) doğruluğa ulaşmaktadır.
   - **Sonuç:** `v3`, **tek-kod tekelciliğini kıran yüksek entropili bir gizli hesaplama tamponunu (compute buffer)** başarıyla inşa etmiştir (tek kod/sıfır kod: `%12`, çeşitli kodlar: `%20–%28`); ancak üretilen kod dizilerinin **soruya özgü bileşimsel/sembolik bir dil** (`random`'ı aşan semantik taşıyıcılık) hâline gelmesi henüz gerçekleşmemiştir. Ayrıca test sırasında greedy üretim geç adımlarda `<token_50><token_23>` 2-kod döngüsüne (%49.2 pay) kaymaktadır.

| Deney & Koşul | N | Kesin Doğru | Eşdeğer Doğru | %95 Wilson GA | Sınır Takılan | Ort. Abstract (Unique) | Ort. Toplam Token | Ort. Süre (s) |
|---|---:|---:|---:|---|---:|---:|---:|---:|
| **`pilot-002` `original_text`** | 25 | 20/25 (%80.0) | 20/25 (%80.0) | [%60.9, %91.1] | 0 | 0.00 (0.0) | 858.60 | 5.923 |
| **`v2` `original_text`** | 25 | 20/25 (%80.0) | 20/25 (%80.0) | [%60.9, %91.1] | 0 | 0.00 (0.0) | 858.60 | 6.056 |
| **`v3` `original_text`** | 25 | 20/25 (%80.0) | 20/25 (%80.0) | [%60.9, %91.1] | 0 | 0.00 (0.0) | 858.60 | 5.925 |
| **`v3` `original_direct`** | 25 | 17/25 (%68.0) | 18/25 (%72.0) | [%52.4, %85.7] | 5 | 0.00 (0.0) | 596.28 | 4.121 |
| **`pilot-002` `trained_abstract`** | 25 | 7/25 (%28.0) | 7/25 (%28.0) | [%14.3, %47.6] | 0 | 0.00 (0.0) | 5.68 | 0.109 |
| **`v2` `trained_abstract`** | 25 | 3/25 (%12.0) | 3/25 (%12.0) | [%4.2, %30.0] | 0 | 127.24 (1.0) | 132.08 | 0.969 |
| **`v3` `trained_abstract`** | 25 | **6/25 (%24.0)** | **6/25 (%24.0)** | [%11.5, %43.4] | 0 | **112.96 (23.24)** | **118.24** | **0.880** |
| **`v2` `trained_direct`** | 25 | 4/25 (%16.0) | 4/25 (%16.0) | [%6.4, %34.7] | 0 | 0.00 (0.0) | 48.84 | 0.391 |
| **`v3` `trained_direct`** | 25 | 3/25 (%12.0) | 3/25 (%12.0) | [%4.2, %30.0] | 0 | 0.00 (0.0) | 5.48 | 0.095 |

![Accuracy Three Versions](figures/fig1_v3_accuracy_three_versions.svg)

---

## 1. Hız – Token – Doğruluk Ödünleşimi ve Süre İzolasyonu

### 1.1 Çıkarım Verimliliği (vLLM `0.11.2`, API Gecikmesi Tamamen Hariç)
`v3` tam testinde (`25 × 4 = 100` yanıt) baz modeller (`original_text` %80.0 / `858.6` token; `original_direct` %72.0 eşdeğer / `596.28` token) `pilot-002` ve `v2` ile soru bazında birebir deterministik uyum sergilemiştir. `v3 trained_abstract`:
- `original_text`'e kıyasla **`6.73×` daha düşük yanıt süresi** (`0.880 s` vs `5.925 s`) ve **`7.26×` daha az toplam token** (`118.24` vs `858.60`) üretmiştir.
- Doğruluğu `v2`'nin %12.0 (`3/25`) seviyesinden **%24.0 (`6/25`)** düzeyine ikiye katlarken, 25 sorunun 7'sinde (`Q04=108, Q06=34, Q07=36, Q11=66, Q19=100, Q22=106, Q23=70`) `128` limitine ulaşmadan `</abstract>` üreterek doğal biçimde kapanmıştır (`v2`'de yalnızca Q20=109 kapanabilmişti).
- İstatistiksel güç açısından `N=25` küçük olduğundan `v3 trained_abstract` ile `trained_direct` (`(b=4, c=1)`, McNemar $p = 0.375$) veya `v2 trained_abstract` (`p = 0.25`) arası fark henüz kesin anlamlılık eşiğine (`p < 0.05`) ulaşmamış; `original_text` ile aradaki fark ise hâlâ anlamlıdır (`(14, 0)`, McNemar $p = 0.000122$).

![Latency Tokens Pareto](figures/fig2_v3_latency_tokens_pareto.svg)

### 1.2 Çift Doğrulama Mutabakatı: SymPy (`verifier.py`) vs Groq `openai/gpt-oss-120b`
Kullanıcı talebi doğrultusunda 100 `v3` test çıktısı ayrıca `openai/gpt-oss-120b` (`reasoning_effort="low"`, `temperature=0.0`, JSON şema) ile yeniden değerlendirilmiştir ([groq_eval.jsonl](../vllm/full/groq_eval.jsonl)):
- **API Maliyeti (test süresine katılmamıştır):** Toplam `23.45 s` API çağrı süresi, `45,351` token.
- **Sonuçlar (%99 Mutabakat):** `99/100` soruda `verify_math_answer` ve `openai/gpt-oss-120b` aynı kararı vermiştir (`original_direct`: `18/25`, `trained_abstract`: `6/25`, `trained_direct`: `3/25`). Tek ayrılık `original_text` Q25'te (`test:4511`, Gold `\frac{29}{15}`) oluşmuş; model `\frac{841}{435}` üretmiş, SymPy `gcd=29` sadeleştirmesiyle kesin doğruluğu yakalarken (`29 × 29 / (15 × 29)`), low-effort LLM hakemi yanlış işaretlemiştir. Tüm `200` (`100` full + `100` interventions) `manual-review.csv` satırı bu doğrulamalarla güncellenmiştir.

---

## 2. Eğitim Dinamikleri: Warm-up Entropi Kurtarması ve GRPO Kararlılığı

### 2.1 Smoke ve Tam Eğitim Zaman Ayrımı
- **`run.py smoke` (`70.71 s`):** Tüm `16/16` kontrol geçti (`smoke.json`); yeni `cot anchor loss` (`loss=0.505`) ve canlı `grpo groq judge api` (`scores=[10.0, 0.0]`, `421` token, `0.556 s`) ilk denemede doğrulandı.
- **`run.py train` (`2494.04 s` = `41.57 dk`):**
  - `6` Warm-up Fazı (`126` güncelleme): `6.84 dk` optimizer/adım + periyodik `traces/` & `validation.jsonl`. GPU ortalama kullanımı `%39.9`, tepe VRAM `14,733 / 32,607 MiB`, maks sıcaklık `64°C`.
  - `180` GRPO Adımı (`1074.63 s` duvar saati): **`583.55 s` (`%54.3`) harici Groq API bekleme/ağ gecikmesi**, **`491.07 s` (`%45.7`) gerçek GPU eğitim/rollout süresi**.

### 2.2 Warm-up Boyunca Sözlük Çöküşünün Önlenmesi (`traces/phase-00..05`)

| Faz | Tür | `v2` Ort. Uzunluk / Unique | `v2` H (bit) / Top-1 | `v3` Ort. Uzunluk / Unique | `v3` Aktif Sözlük | `v3` H (bit) | `v3` Top-1 Kod Payı | `v3` `cot` Kayıp / Max GN |
|---:|---|---:|---:|---:|---:|---:|---|---:|
| P0 | Bottleneck | `24.79 / 18.91` | `5.99` / `<token_50>` %2.1 | `24.79 / 18.91` | 64/64 | **5.99** | `<token_50>` (%2.1) | `0.55→2.13` / 259.6 |
| P1 | Distill | `28.57 / 10.58` | `4.57` / `<token_15>` %14.8 | `42.85 / 21.97` | 63/64 | **5.43** | `<token_15>` (%6.7) | `1.00→0.48` / 83.2 |
| P2 | Bottleneck | `26.99 / 8.31` | `3.94` / `<token_18>` %21.7 | `33.84 / 22.95` | 60/64 | **5.67** | `<token_16>` (%3.9) | `0.51→0.82` / 29.0 |
| P3 | Distill | `60.33 / 5.23` | `1.39` / `<token_33>` **%80.7** | `31.68 / 22.70` | **64/64** | **5.65** | `<token_56>` (%5.2) | `0.91→1.07` / 17.6 |
| P4 | Bottleneck | `26.59 / 5.05` | `2.01` / `<token_33>` %65.6 | `26.63 / 19.98` | **64/64** | **5.79** | `<token_56>` (%5.1) | `0.47→1.06` / 28.8 |
| P5 | Distill | `125.97 / 3.14` | **`0.72`** / `<token_33>` **%88.2** | `41.47 / 28.66` | **64/64** | **5.89** | `<token_45>` (**%3.3**) | `1.15→2.01` / 25.5 |

![Codebook Entropy Rescue](figures/fig3_v3_codebook_entropy_rescue.svg)

`v3` eğitimindeki üç teknik etki net biçimde çalışmıştır:
1. **Kısıtlı 65-Sınıf Cross-Entropy:** Başlangıç `abstract_loss` değeri `v2`'deki `22.633` patlamasından **`7.649`** seviyesine düşmüş ve P0 tepe gradyan normu `405.5 → 259.6` gerilemiştir.
2. **Batch Marjinal Denge Kaybı (`diversity_loss`):** Faz 0–5 boyunca `1.34 → 0.18` bandında akarak hiçbir kodun tekelleşmesine izin vermemiş (`P5` en yoğun kod `%3.3`, tüm `64/64` kod aktif), 64 kod satırının ortalama ikili kosinüs benzerliğini **`0.028 → 0.004`** (ortogonal kod kitabı) ve norm aralığını `[1.312, 1.689]` düzeyine geliştirmiştir (`token_rows.pt`).
3. **`cot_anchor_weight=0.15` Gözlemi:** SFT sırasında `cot_anchor_loss` (`0.47–2.13`) çalışsa da `DIRECT` test isteminde (`trained_direct`) sözel CoT davranışı geri kazanılamamıştır (`v2`'de 3 soru `189–558` tokendi, `v3`'te 25/25 soru `2–13` token; `mean=5.48`). Bunun nedeni GRPO boyunca yalnızca kısa `gold` cevapların ödüllendirilmesi ve `cot_anchor`'ın `TEXT` şablonuyla verilip `DIRECT` şablonundaki kısa-cevap eğilimini kırmamasıdır.

### 2.3 GRPO RL Yörüngesi (`v2` İkili vs `v3` Groq Hibrit Hakem)

| Adım Bloğu | `v3` Güncellenen / 30 | `v3` Doğru Rollout | `v3` Boş | `v3` Ort. Uzunluk (Benzersiz) | `v3` Ort. Ödül | `v3` Maks. KL | `v3` Judge / GPU (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Adım 1–30 | 14 / 30 | 19 / 120 (%15.8) | 0 | `29.3` (`23.3`) | 2.69 | 0.050 | `106.7 / 79.4` |
| Adım 31–60 | 15 / 30 | 26 / 120 (%21.7) | 0 | `31.1` (`24.0`) | 2.94 | 0.129 | `99.4 / 78.8` |
| Adım 61–90 | 13 / 30 | 31 / 120 (%25.8) | 0 | `35.8` (`26.7`) | 3.67 | 0.158 | `93.2 / 83.1` |
| Adım 91–120 | **16 / 30** | 32 / 120 (%26.7) | 0 | `38.8` (`28.4`) | **3.85** | 0.195 | `91.1 / 87.5` |
| Adım 121–150 | 14 / 30 | 20 / 120 (%16.7) | 0 | `38.5` (`28.4`) | 2.69 | **0.281** | `96.0 / 80.4` |
| Adım 151–180 | 12 / 30 | **33 / 120 (%27.5)** | 0 | `42.0` (`30.5`) | **3.85** | 0.240 | `97.2 / 81.9` |
| **`v3` Toplam** | **84 / 180 (%46.7)** | **161 / 720 (%22.4)** | **0** | **`35.9` (`26.9`)** | **3.281** | **0.281** | **`583.6 / 491.1`** |
| **`v2` Toplam** | 39 / 180 (%21.7) | 170 / 720 (%23.6) | 4 | `17.9` (n/a) | 0.235 | **16.786** | `0.0 / 296.9` |

![GRPO Trajectory](figures/fig4_v3_grpo_vs_v2_trajectory.svg)

Groq `openai/gpt-oss-120b` hakemi `180/180` adım boyunca `121,641` prompt + `17,220` completion token harcayarak **sıfır rate-limit hatası/retry (`180/180` ilk denemede)** ile çalışmış; `std=0` SKIP oranını `%78.3`'ten `%53.3`'e düşürmüş ve grup-içi çeşitlilik artışını (`23.3 → 30.5` benzersiz kod) ödül sinyaliyle beslemiştir (`val phase 6: mean_uniq = 26.6`, `v2`'de `1.0`).

---

## 3. Nedensel Müdahaleler, Gizli Durum Geometrisi ve Gerçek Örnekler

### 3.1 `vllm_run.py interventions`: Hesaplama Tamponu vs Semantik Kod Kanıtı

| Koşul | Doğru / 25 | %95 Wilson GA | Ort. Cevap Token | Ort. Cevap Süresi (s) | TA ile Birebir Aynı Cevap | Answer-State `cos(·, TA)` (Ort.) |
|---|---:|---:|---:|---:|---:|---:|
| **`trained_direct` (`0` abs token)** | 3 / 25 (%12.0) | [%4.2, %30.0] | 5.48 | 0.095 | 9 / 25 | `0.8156` |
| **`repeated` (tek kod × 113)** | **3 / 25 (%12.0)** | [%4.2, %30.0] | 4.56 | 0.091 | 12 / 25 | **`0.9496`** |
| **`shuffled` (aynı kodlar karışık)** | 5 / 25 (%20.0) | [%8.9, %39.1] | 4.80 | 0.094 | 16 / 25 | `0.9919` |
| **`trained_abstract` (orijinal)** | **6 / 25 (%24.0)** | [%11.5, %43.4] | 5.00 | 0.880 | 25 / 25 | `1.0000` |
| **`random` (rastgele 113 kod)** | **7 / 25 (%28.0)** | [%14.3, %47.6] | 4.36 | 0.090 | 15 / 25 | `0.9797` |
| **`other_question` (başka soru kodu)** | **7 / 25 (%28.0)** | [%14.3, %47.6] | 4.88 | 0.094 | 17 / 25 | `0.9792` |

![Causal Interventions & Cosines](figures/fig5_v3_causal_interventions_and_cosines.svg)

Bu tablo çalışmanın en öğretici mekanistik bulgusunu sunmaktadır:
1. **Monokültür Neden Öldürücüdür?** `repeated` müdahalesi (`v2`'nin `<token_1>×128` çöküşünü birebir simüle eder) aynı `112.96` token uzunluğunu koruduğu hâlde cevabın doğruluğunu `6/25 → 3/25` (%12.0) düzeyine çökertmekte ve answer-predictor gizli durumunun kosinüs hizalamasını `0.980–0.992` bandından `0.950`'a (özellikle `diag 1`: `0.9297`) bozmaktadır.
2. **Çeşitli Kodlar Neden Yardım Eder, Ama Henüz Semantik Değildir?** `shuffled`, `random` ve `other_question` koşullarının her üçü de `trained_abstract` ile `0.979–0.992` kosinüs benzerliği ve `%20–%28` (`5–7/25`) doğruluk üretmektedir (ör. Q02, Q12, Q24 bu çeşitli dizilerle kolayca çözülürken; Q04 yalnız `TA/shuffled/random` ile, Q05 `TA/shuffled/other_q/TD` ile çözülmüştür). Dolayısıyla `v3`'ün öğrendiği `64` ortogonal kod satırı şu aşamada **"çeşitli rastgele-benzeri latent hesaplama tamponu (Pfau et al. filler compute etkisi)"** olarak çalışmaktadır; henüz kod sırasına veya soru-özel semantiğe sıkıca bağlanmamıştır.

### 3.2 Test Sırasında Kod Kitabı Kullanımı ve 2-Kod Limit Döngüsü
Testte `trained_abstract` global olarak **`53/64`** kod kullanmış (`2,824` token, `H = 3.905 bit`); ancak greedy (`temp=0`) üretim ilk `30–50` tokenı çeşitli bastıktan sonra geç adımlarda `repetition_penalty=1.25`'i atlatan **2–5 tokenlık limit döngülerine** girmektedir: `<token_50>` (`%28.0`, `790` kez) ve `<token_23>` (`%21.2`, `600` kez) toplam tokenların **%49.2**'sini oluşturmuştur.

![Test Codebook Distribution](figures/fig6_v3_test_codebook_distribution.svg)

**Gerçek `v3 trained_abstract` Test Örnekleri:**
- **Q02 (`test:4223`, Level 4, Gold `24`, `trained_abstract` = `24` DOĞRU vs `trained_direct` = `18` YANLIŞ):** `128` abs (`22` unique) · Baş: `<token_50><token_38><token_17><token_50><token_38><token_50><token_38><token_9><token_47><token_39><token_1><token_55>...` · Son: `...<token_39><token_1><token_55><token_50><token_38><token_23>`
- **Q04 (`test:416`, Gold `0`, `trained_abstract` = `0` DOĞRU vs `trained_direct` = `-1` YANLIŞ):** Doğal kapanış `108` abs (`19` unique) · Baş: `<token_50><token_13><token_38><token_50><token_5><token_50><token_42><token_21><token_17>...` · Son: `...<token_50><token_23><token_50><token_23><token_50><token_23>` (2-token döngü sonrası kapanış)
- **Q12 (`test:2075`, Gold `\frac{12}{35}`, `trained_abstract` = `\frac{12}{35}` DOĞRU vs `trained_direct` = `\frac{24}{35}` YANLIŞ):** `128` abs (`25` unique) · Baş: `<token_50><token_13><token_30><token_9><token_47><token_39><token_38><token_58>...`
- **Q13 (`test:783`, Gold `(0,1]`, `trained_abstract` = `\left(0,1\right]` DOĞRU vs `trained_direct` = `[0,1]` YANLIŞ):** `128` abs (`12` unique) · Baş: `<token_50><token_13><token_50><token_5><token_38><token_50><token_5>...`
- **Q11 (`test:3291`, Gold `240`, `trained_abstract` = `12` YANLIŞ):** Doğal kapanış `66` abs (`36` unique!) — şimdiye kadarki en yüksek çeşitlilik oranı, yine de `240` yerine `12` tahmin edilmiştir.

![Question Matrix](figures/fig7_v3_question_matrix.svg)

---

## 4. Kalan Sınırlamalar ve `experiment-v4` İçin Somut Yol Haritası

`experiment-v3` teknik darboğazları (boş-kod çöküşü, tek-kod tekelciliği, GRPO KL patlaması, API izolasyon eksikliği) büyük ölçüde çözmüştür; ancak semantik Abstract-CoT muhakemesine (`> %50` doğruluk ve `random`/`other_question`'ı geride bırakan nedensel üstünlük) geçmek için şu 4 kök sınır aşılmalıdır:

1. **Tek-Adımlı Bilgi Taşıyıcı Hedef Eksikliği (`random ≈ TA` Sorunu):** Şu an `answer_loss` doğrudan `PROMPT` + `ABSTRACT` üzerinden tek final cevabı tahmin ettiği ve GRPO her çeşitliliği ödüllendirdiği için modelin `<token_k>` dizisini sorunun ara adımlarını kodlayacak biçimde kullanma zorunluluğu zayıftır. **Çözüm (`v4`):**
   - **Karşıt-Müdahale Cezası (Counterfactual Sensitivity / Shuffle Penalty) veya Ara-Adım Latent Distillasyonu:** Eğitim sırasında `random`/`shuffled` edilmiş bir abstract blok yerine **yalnız orijinal kod bloğunun** `teacher_cot` son-katman temsiline (`cosine MSE`) hizalanması veya GRPO sırasında aynı grupta ara-adım hizalama ödülü;
   - `ABSTRACT` içinde **no-repeat n-gram blocking (`no_repeat_ngram_size=3`)** ile `<token_50><token_23>` 2-kod döngüsünün fiziksel olarak önlenmesi;
   - **Eğitim Bütçesi Ölçekleme:** Yalnız `1000` eğitim sorusu / `126` SFT + `180` GRPO adımı, 64 yepyeni sembolik dil öğrenmek için çok küçüktür (`4–8×` daha uzun eğitim + `curriculum` ile `max_abstract_tokens` kademeli açılımı).
2. **`trained_direct` CoT Koruması:** `cot_anchor` kaybı `TEXT` istemi yanında `DIRECT` isteminde de uygulanmalı ki `trained_direct` adil bir "CoT yeteneğini koruyan ama abstract kullanmayan" karşılaştırma kolu olarak işlev görebilsin.
3. **Groq Hakem Optimizasyonu:** `reasoning_effort="low"` modunda hakem `\frac{841}{435} == \frac{29}{15}` sadeleştirmesini kaçırabilmektedir; mevcut `verifier.py` ön-denetimi + Groq hibrit birleşimi (`v3`'te GRPO için zaten kullandığımız yapı) bu açığı kapatmıştır.

---

### Artefakt Envanteri
- **Yapılandırma & Kod:** [config.json](../../../config.json) · [judge.py](../../../abstract_cot_pilot/judge.py) · [modeling.py](../../../abstract_cot_pilot/modeling.py) · [grpo.py](../../../abstract_cot_pilot/grpo.py) · [runner.py](../../../abstract_cot_pilot/runner.py)
- **Eğitim & Test Logları:** [smoke.json](../smoke.json) · [grpo.jsonl](../grpo.jsonl) · [comparison.json](../vllm/full/comparison.json) · [interventions/comparison.json](../vllm/interventions/comparison.json) · [groq_eval.jsonl](../vllm/full/groq_eval.jsonl)
- **Manuel Doğrulama Çizelgeleri:** [full/manual-review.csv](../vllm/full/manual-review.csv) · [interventions/manual-review.csv](../vllm/interventions/manual-review.csv)
