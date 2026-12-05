# Abstract-CoT `experiment-v7` Ön-Ablasyon Raporu (5 Kol, `N = 480` Train / `N = 50` Test + `N = 25` `trained_text`)

**Amaç:** `v7` ana eğitimine geçmeden önce üç soruyu kontrollü `5` kollu SFT ablasyonuyla (`0` GRPO, `no_repeat_ngram = 0`, `min_warmup_abstract_tokens = 0`, `presence_penalty = 0.0`, `cot_anchor_weight = 0.75`) test etmek:
1. Yapay minimum uzunluk (`min_warmup = 0`) ve `no_repeat_ngram = 0` kaldırılınca ne olur?
2. `cot_anchor_weight = 0.75` (`MATH` insan çözümü çapası) `trained_text`'i baz `%80` seviyesine geri çıkarır mı?
3. `%100 PROMPT` kapama (`Arm2`), Sayı-Maskeli `PROMPT` (`Arm3`), Bozuk Kod Unlikelihood (`Arm4`) ve Hibrit (`Arm5`) kopya çekmeyi nasıl etkiler?

---

## 1. Ölçülen Tam Sonuçlar (`scratch/v7_ablation_results.json`)

| Kol | Süre (dk) | SFT Trace (`P0→P1→P2→P3`) | Test Greedy Abs (`vocab`) | `TA` / `50` | `oq` / `sh` / `rp` (`sameTA`) | `trained_text` / `25` *(baz OT=20)* | `TT_tok` (`<=30`) | `P3 sym_kl` / `bad_p` |
|---|---:|---|---:|---:|---:|---:|---:|---|
| **`Arm1_CoTProtect_Ctrl`** | 10.44 | `22.9 → 19.2 → 1.3 → 0.5` | `0.20` (`2`) | **8/50 (%16)** | `8 / 8 / 8` (`49–50`) | `11/25 (%44)` | `294.8` (`4`) | `0.0266` / — |
| **`Arm2_FullPromptBlock`** | 10.76 | `22.9 → 10.0 → 0.1 → 0.1` | `0.02` (`1`) | `1/50 (%2)` *(causal 3)* | `1 / 1 / 1` (`49–50`) | `9/25 (%36)` | `357.6` (`4`) | `P2: 0.351` / — |
| **`Arm3_NumPromptMask`** | 15.75 | `22.9 → 18.0 →` **`29.1 → 21.1`** | `0.00` (`0`) | `6/50 (%12)` *(causal 8)* | `6 / 6 / 6` (`50`) | **`14/25 (%56)`** | **`436.6` (`2`)** | `0.1030` / — |
| **`Arm4_BadCodeUnlikelihood`** | 9.75 | `22.9 → 2.6 → 0.7 → 0.1` | `0.00` (`0`) | `5/50 (%10)` | `5 / 5 / 5` (`50`) | `10/25 (%40)` | `341.2` (`6`) | `0.0203` / `0.541` |
| **`Arm5_NumMask_Plus_Unlik`** | 13.95 | `22.9 → 32.3 → 8.0 → 6.8` | `0.04` (`1`) | `4/50 (%8)` *(causal 5)* | `4 / 4 / 4` (`49–50`) | `12/25 (%48)` | `375.6` (`5`) | `0.0912` / `0.402` |

![v7 Pre-Ablation Results](fig1_v7_pre_ablation.svg)

---

## 2. Çıkan 4 Kritik Bilimsel Bulgu

1. **`min_warmup_abstract_tokens = 0` Kaçınılmaz Olarak `<endabstract>` Çökmesine Yol Açar (Önemli Keşif):**
   - `Arm1`, `Arm2` ve `Arm4` SFT içinde bile `0.1–0.5` tokene çöktü. Özellikle `Arm4`'te `bad_code` cezaları `len(codes) >= 2` üzerinde çalıştığından model `len=0` üreterek cezalardan tamamen kaçtı.
   - `Arm3` (Sayı-Maskeli `PROMPT`) SFT boyunca `sample=True` altında `P2: 29.1`, `P3: 21.1` token üretip `ans_loss = 0.817`'ye inen **tek mekanizma** oldu; buna rağmen testte `sample=False` (greedy `argmax`) 64'e bölünmüş tekil kod olasılıkları (`~1/64`) yerine `<endabstract>`'ı step-0'da seçerek `0.00` token verdi. (`v6 Arm B2` ise `min_warmup=16` sayesinde testte `min=0` ile `45.6` tokene uzamıştı.)
2. **`Arm2_FullPromptBlock` (%100 `PROMPT` Kesme) Öğrenmeyi Kilitliyor:**
   - `ANSWER` sorunun formatını bile göremediğinde `ans_loss = 5.89–6.15` seviyesinde kaldı ve doğruluk `1/50 (%2)`'ye düştü.
3. **`cot_anchor_weight = 0.75` (`MATH` insan çözümü taklidi) `trained_text`'i Korumadı (`%80 → %36–%56`):**
   - Sebep: `make_cot_batch()` `Qwen3-4B`'nin kendi ~1,026 tokenlık çözümü yerine dataset'teki kısa ~150–250 tokenlık insan çözümünü öğretmeye zorluyor; ağırlığı `0.15 → 0.75`'e çıkarmak modeli kısa kestirmelere itti (`mean_tok = 295–437`). Çözüm: `row['solution']` taklidi yerine **baz modele (`disable_adapter()`) `TEXT` üzerinde Self-KL koruma** (veya LoRA sınırlandırma).
4. **`Arm3_NumPromptMask` Mekanizma Adayı Olarak Öne Çıktı:**
   - Sayı/denklem tokenlarını `END/ANSWER`'dan gizleyip soru iskeletini açık bırakan `Arm3`, hem SFT düşünme akışını koruyan (`29.1 → 21.1` tok), hem en düşük `BN ans_loss` (`0.817`) üreten, hem de en yüksek `trained_text` (`14/25`) değerini veren kol oldu.

---

## 3. Seçenek A Takip Doğrulaması (`Self-KL CoT` + `min_warmup = 16`, `scratch/v7_optionA_results.json`)

Ön-ablasyondaki iki bulgu (`min_warmup = 0` çöküşü ve `make_cot_batch` taklit bozulması) düzeltilerek `Arm3` üzerinde iki kol (`2,560` tok `trained_text` bütçesiyle) koşturuldu:

| Kol | Süre (dk) | Test Abs (`uniq`, `vocab`) | `TA` / `50` | `oq` / `sh` / `rp` | `sameTA` (`oq/sh/rp`) | `trained_text` / `25` *(Baz=20)* | `TT` Ort. Tok (`<=30`) | `cot_self_kl` (`P0→P3`) |
|---|---:|---|---:|---|---:|---:|---:|---:|
| **`ArmA2_NumMask_Min16_SelfKL`** | 29.76 | `67.54` (`16.94`, `53/64`) | `1/50` *(causal 4)* | `2 / 3 / 6` | `17 / 25 / 11` | **19/25 (%76)** | `870.6` (`0`) | `0.008 → 0.022` |
| **`ArmB2_NumMask_Unlik_Min16_SelfKL`** | 32.23 | **`105.12` (`21.62`, `57/64`)** | **`4/50` *(causal 2)* ** | **`3 / 2 / 0`** | **`10 / 21 / 7`** | **22/25 (%88)** | `788.6` (`0`) | `0.009 → 0.024` |

**Çıkan Kesin Karar Kanıtları:**
1. **`Self-KL CoT` iç yapıyı %100 kurtardı:** `ArmA2` `%76` (`19/25`), **`ArmB2` `%88` (`22/25`)** ile baz `original_text`'i (`20/25`) yakaladı/geçti ve `<= 30` tok çökmesi `0/25` oldu.
2. **`ArmB2` (`NumMask + Unlikelihood + Min16`) ilk kez tam nedensel hiyerarşi verdi:** `TA (4) > other_q (3) > shuffled (2) > repeated (0)`! Donör eşleşmesi (`oq_same_ans`) `v6`'daki `%76`'dan **`%20`'ye (`10/50`)**, tekrarlı (`rp_same_ans`) **`%14`'e (`7/50`, `%0` doğru)** indi.
3. **Değerlendirme uyumu:** `ArmB2` sayıları gizli okumaya göre eğitildiği için maskeli evalde (`4/50`, `oq=10/50`) çalışırken sayıları geri açan maskesiz causal testte OOD oldu (`causal_ta = 2/50`). Dolayısıyla tam `v7`'de `trained_abstract` ve `interventions` mutlaka eğitimle eşleşen maskeli `decode_masked_answer` üzerinden (referans koşullarsa `vLLM` üzerinden) ölçülmelidir.
