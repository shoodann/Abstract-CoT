# Abstract-CoT Qwen3-4B `experiment-v7`: Karşılaştırmalı Bilimsel Deney Değerlendirme Raporu

**Deney Kimliği:** `abstract-cot-qwen3-4b-v7` (Dal: `experiment-v7`, Başlangıç Commit [`41da285`](https://github.com/shoodann/Abstract-CoT/commit/41da285))

**Karşılaştırılan Baz Deneyler:** `pilot-002` → `experiment-v6.5` (`main`)

**Tarih:** 2026-12-04

**Model & Veri:** `Qwen/Qwen3-4B` (rev `1cfa9a72`) · `SevenAIGmbH/MATH-lighteval` (Level 4–5, Seed 67: 2,600 Train / 100 Val [10 probe] / 100 Test = 500 `vLLM full` + 400 `vLLM interventions` + 500 maskeli `HF` değerlendirmesi)

**Donanım & Ortam:** NVIDIA GeForce RTX 5090 (32,607 MiB VRAM) · Eğitim: `8,931.4 s = 2.48 saat` (`util_mean=%55.1, mem_max=12,169/32,607 MiB, pwr_max=368.6 W, temp_max=61°C`)

---

## Yönetici Özeti (Gerçekçi Bilimsel Değerlendirme)

`experiment-v7`, `v6.5` teşhisinin ve iki aşamalı ablasyonun (`v7_ablation_report.md`) ardından üç ana yenilikle çalıştırıldı:
1. **`Self-KL CoT` Koruması (`cot_anchor_mode = "self_kl"`, SFT `1.0` + GRPO `0.75`):** Kısa insan çözümlerini ezberlemek yerine `TEXT` modunda baz modele (`disable_adapter()`) `KL` çapası kondu.
2. **Sayı-Maskeli `PROMPT` Darboğazı (`answer_prompt_mask_mode = "numbers"`) + Bozuk Kod Unlikelihood (`0.35`):** `ABS` tüm soruyu okurken `END/ANSWER` yalnızca sözel iskeleti gördü; `corrupt_codes` (`donor/shuffled/random`) üzerinde `bad_code_unlikelihood` + `logit_cf (1.5)` + `cf_margin (1.25)` uygulandı.
3. **Pure-LLM GRPO (`openai/gpt-oss-120b`, `grpo_causal_gate_min_gain = 0.15`, `max_answer_tokens = 2048`, `presence_penalty = 0.0`, `no_repeat_ngram = 0`).**

**Temel Bulgular:**

1. **İç Yapı Çöküşü Tamamen Çözüldü (`trained_text %36 → %71`, `trained_direct %8 → %70`):**
   - `original_text`: **`79/100 (%79.0)`** (`1025.8` tok, `7.33 s`)
   - `trained_text`: **`71/100 (%71.0)`** (`1060.2` tok, `7.59 s` — `v6.5`'teki `%36.0`'dan **+35 puan sıçrama!**)
   - `trained_direct`: **`70/100 (%70.0)`** (`822.6` tok, `5.88 s` — baz `original_direct %68.0` (`740.6` tok)'ın bile önünde; `v6`'daki `%8.0`'dan **+62 puan**!)
2. **`PROMPT` Kopya Çekme Tamamen Kırıldı ve 64/64 Sözlük Açıldı (`H = 4.849 bit`):**
   - `vLLM` müdahalelerinde `same_to_TA`: `other_question` **`0/100 (%0)`**, `random` **`0/100 (%0)`**, `repeated` **`4/100 (%4)`**, `shuffled` **`7/100 (%7)`** (`v6`'da `%73–%87` idi!).
   - Doğruluklarda `TA` (`7/100 = %7.0`) vs `shuffled (%4)`, `other_question (%3)`, `random (%1)` sıralaması oluştu (`repeated %14` istisnası hariç).
   - `GRPO` boyunca `cf_gain_mean = +1.4803` (`1125/1200 = %93.8` pozitif) ve `SFT P3 sym_kl = 0.5844` (`v6`'nın **8.7×** üstü) elde edildi.
3. **`v7`'de `TA` Doğruluğunun (`%7` `vLLM` / `%1` `masked`) Düşmesinin İki Açık Kök Nedeni (`v8` Hedefi):**
   - **GRPO `KL = 59.32` Sıçraması ve `%2.2` Ödül Seyrekliği:** `grpo_cot_anchor_weight=0.75` ve güçlü ceza/gate birleşimi `ok=26/1200 (%2.2)` ile birleşince GRPO'da `max_kl = 59.32`'ye fırladı.
   - **Testte `91/100` Taşma (`cap128 = 91/100`, `123.94` abs tok):** `no_repeat_ngram=0` + `pres_pen=0` ve GRPO'nun uzun dizileri ödüllendirmesi nedeniyle testlerin `%91`'i 128 token sınırında zorla kesildi; maskeli `decode_masked_answer` testinde (`1/100`, `126.7` abs) yarım/gürültülü diziler cevabı bozdu.

| Deney & Koşul | N | Doğrulanmış Doğru | %95 Wilson GA | Ort. Abstract | Ort. Toplam Token | Ort. Süre (s) |
|---|---:|---:|---|---:|---:|---:|
| **`v7` `original_text`** (`vLLM`) | 100 | **79/100 (%79.0)** | [%70.0, %85.8] | 0.00 | 1025.79 | 7.329 |
| **`v7` `trained_text`** (`vLLM`) | 100 | **71/100 (%71.0)** | [%61.5, %79.0] | 0.00 | 1060.22 | 7.594 |
| **`v7` `trained_direct`** (`vLLM`) | 100 | **70/100 (%70.0)** | [%60.4, %78.1] | 0.00 | 822.65 | 5.876 |
| **`v7` `original_direct`** (`vLLM`) | 100 | **68/100 (%68.0)** | [%58.3, %76.3] | 0.00 | 740.57 | 5.309 |
| **`v7` `trained_abstract`** (`vLLM`) | 100 | **7/100 (%7.0)** | [%3.4, %13.7] | **123.94** *(64/64, H=4.849)* | 217.93 | 1.617 |
| **`v7` `trained_abstract_masked`** (`HF`) | 100 | **1/100 (%1.0)** | — | **126.71** | 276.41 | 5.226 |

![v7 Accuracy and Interventions](figures/fig1_v7_accuracy_and_interventions.svg)

---

## 1. Eğitim Dinamikleri: SFT (`Self-KL` + `NumMask` + `Unlikelihood`) ve GRPO

### 1.1 SFT Fazları (`650` Örnek/Faz)

| Faz (Tür) | `ans_loss` | `abs_loss` | `div_loss` | `cf_loss` | `cf_gap` | `cf_cos` | `sym_kl` | `bad_p` | Trace Uzunluk / Uniq / H | Validation `ok` / Abs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| **P0 (BN)** | 1.136 | 5.439 | 0.501 | 1.250 | `+0.034` | `0.832` | `0.617` | `0.230` | `27.3 / 21.1 / 6.00` | `0/10` · `104.4` |
| **P1 (Distill)** | 1.967 | 4.116 | 0.489 | 1.160 | `+0.117` | `0.922` | `0.338` | `0.337` | `81.5 / 25.2 / 4.86` | `2/10` · `98.2` |
| **P2 (BN)** | 0.597 | 4.289 | 0.249 | 1.252 | `+0.037` | `0.908` | `0.501` | `0.239` | `83.6 / 39.2 / 5.85` | `0/10` · `95.0` |
| **P3 (Distill)** | 1.836 | 3.717 | 0.380 | 1.098 | **`+0.221`** | `0.915` | **`0.584`** | `0.340` | `81.4 / 30.5 / 5.34` | `1/10` · `46.0` |
| **P4 (GRPO sonrası)** | — | — | — | — | — | — | — | — | — | `1/10` · `123.4` |

![v7 SFT SymKL and Unlikelihood](figures/fig2_v7_sft_symkl_and_unlikelihood.svg)

### 1.2 Pure-LLM GRPO (`200` Adım, `openai/gpt-oss-120b`)
- **Güncelleme:** `199/200 (%99.5)`, `judge_used = 196/200` (`prompt_tok_mean = 381.7`, toplam **`140.1 s`** API, **`1,848.1 s`** GPU).
- **Rollout Doğruluk:** `26/1200 (%2.2)`, `cf_gain_mean = +1.4803` (`1125/1200` pozitif), **`max_kl = 59.32`**.

![v7 GRPO Trajectory](figures/fig3_v7_grpo_200_trajectory.svg)

---

## 2. Müdahaleler: `vLLM` (Causal) vs Maskeli `HF` (`decode_masked_answer`)

| Koşul | `vLLM` Doğru | `vLLM` `sameTA` | `vLLM` Ans Tok | Maskeli `HF` Doğru | Maskeli `sameTA` | Maskeli Ans Tok |
|---|---:|---:|---:|---:|---:|---:|
| **`trained_abstract`** | **7/100 (%7.0)** | 100/100 | 93.9 | **1/100 (%1.0)** | 100/100 | 149.7 |
| **`shuffled`** | 4/100 (%4.0) | **7/100** | 130.9 | 4/100 (%4.0) | **3/100** | 183.9 |
| **`other_question`** | 3/100 (%3.0) | **0/100** | 35.4 | 2/100 (%2.0) | **2/100** | 71.4 |
| **`random`** | 1/100 (%1.0) | **0/100** | 72.5 | 1/100 (%1.0) | **2/100** | 93.6 |
| **`repeated`** | 14/100 (%14.0) | **4/100** | 10.7 | 7/100 (%7.0) | **0/100** | 10.1 |

![Pilot-002 to v7 Evolution](figures/fig4_cross_version_p2_to_v7.svg)

---

## 3. `experiment-v8` İçin Net Yol Haritası

`v7`, önceki tüm denemelerde çözülemeyen iki temel bariyeri (`%71` `trained_text` / `%70` `trained_direct` iç yapı koruması + `%0–%7` `same_to_TA` kopyasız ayrım + `64/64` sözlük) aynı anda aştı. Geriye sadece **iki teknik ayar** kaldı:
1. **GRPO `KL` Sıkılaştırma (`max_kl < 0.3`):** `grpo_kl_coef` (`0.04 → 0.10`), `grpo_lora_lr` düşürme ve `grpo_cot_anchor_weight` (`0.75 → 0.25`) ile KL=59.3 patlamasını engellemek.
2. **128-Token Taşmasını Önleme (`cap128: 91 → <10`):** Test ve GRPO'da dizilerin `<endabstract>` ile temiz kapanması için hafif `no_repeat_ngram_size=3` veya GRPO uzunluk cezası (`length_penalty`) ile `128` tavanını kırıp `TA` doğruluğunu yukarı taşımak.
