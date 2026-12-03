# Abstract-CoT Qwen3-4B `experiment-v2`: Karşılaştırmalı Bilimsel Deney Değerlendirme Raporu

**Deney Kimliği:** `abstract-cot-qwen3-4b-v2` (Dal: `experiment-v2`, Commit [`7844c98`](https://github.com/shoodann/Abstract-CoT/commit/7844c98))  
**Karşılaştırılan Baz Deney:** `abstract-cot-qwen3-4b-pilot-002` (`main` dalı)  
**Tarih:** 2026-12-03  
**Model & Veri:** `Qwen/Qwen3-4B` (rev `1cfa9a72`) · `SevenAIGmbH/MATH-lighteval` (Level 4–5, Seed 67, 1000 Train / 50 Val / 25 Test)  
**Donanım & Ortam:** NVIDIA GeForce RTX 5090 (32,607 MiB VRAM) · WSL2 Linux · Eğitim: PyTorch `2.9.1+cu128` + PEFT `0.17.1` · Çıkarım: vLLM `0.11.2` (BF16)

---

## Yönetici Özeti (Gerçekçi Değerlendirme)

`experiment-v2`, ilk pilotta (`pilot-002`) tespit edilen **"0 abstract token üretip doğrudan tahmin yürütme (boş abstract çökmesi)"** problemini çözmek üzere 5 yapısal müdahale ile tasarlanmıştır:
1. `<beginabstract>` tokenının ayrı bir `BEGIN` segmentine alınarak `bottleneck=True` iken `END`/`ANSWER` tarafından doğrudan okunmasının engellenmesi (`empty_final_end_delta: 0.0`),
2. Warm-up sırasında dengeli kayıp (`answer_loss + 0.25 * abstract_loss`), daha düşük LoRA LR (`1e-4 → 5e-5`), daha yüksek token LR (`1e-3 → 2e-3`), `random_code_divisor=3` ve `min_warmup_abstract_tokens=8`,
3. Basit regex yerine SymPy destekli matematiksel eşdeğerlik doğrulayıcısı ([verifier.py](file:///C:/Users/PC_7467/Desktop/LatCom/abstract-cot/Abstract-CoT/abstract_cot_pilot/verifier.py)),
4. Kısıtlı iki fazlı on-policy GRPO RL aşaması (`180` adım, `group_size=4`, boş abstract için `-0.25` ceza).

**Ana bilimsel bulgu nettir: `experiment-v2` boş-abstract çökmesini %100 çözmüş (`0 → 127.24` token) ve `trained_direct` temsil korunumunu iyileştirmiş olsa da, gerçek anlamda işlevsel Abstract-CoT muhakemesine henüz ulaşamamıştır. Boş-abstract çökmesinin yerini bu kez "tek-kod tekelciliği (vocabulary monoculture collapse)" almıştır:**

1. **Boş-Abstract Çökmesi Tamamen Giderildi, Ancak Tek-Kod Tekrarı Oluştu:** `trained_abstract` koşulunda 25 test sorusunun **0/25'inde** boş dizi görülmüştür (pilot-002'de 25/25 boştu). Ancak model 25 sorunun **24/25'inde `<token_1>` kodunu 128 kez**, kalan **1/25 soruda (Q20) yine yalnızca `<token_1>`'i 109 kez** art arda basmıştır (`unique_codes = 1.0`).
2. **Test Doğruluğu (`trained_abstract`):** Tüm 100 v2 test cevabının gold çözümlerle tek tek doğrulanması (ve SymPy `verifier.py`'nin 100/100 uyumu) sonucunda:
   - `original_text`: **%80.0 (20/25)** [`858.60` token, `6.056 s`]
   - `original_direct`: **%68.0 kesin (17/25) / %72.0 kesilme öncesi eşdeğer (18/25)** [`596.28` token, `4.154 s`, 5 sınır takılması]
   - `trained_abstract`: **%12.0 (3/25)** [%95 Wilson GA: `%4.2–%30.0`, `132.08` toplam token (`127.24` abstract + `4.80` cevap), `0.969 s`; `original_text`'e göre McNemar $p = 1.53 \times 10^{-5}$]
   - `trained_direct`: **%16.0 (4/25)** [%95 Wilson GA: `%6.4–%34.7`, `48.84` token, `0.391 s`; `trained_abstract` ile fark anlamsız $p = 1.0$]
3. **Neden `pilot-002` (%28) → `v2` (%12) Geriledi ve `trained_direct` (%16) Hâlâ Düşük?**
   - **Warm-up Tek-Kod Tekelciliği:** `traces/` analizi, warm-up boyunca çeşitliliğin monolitik biçimde çöktüğünü göstermektedir (`mean_uniq`: `18.91 → 10.58 → 8.31 → 5.23 → 5.05 → 3.14`; Faz 5'te `<token_33>` tek başına tüm tokenların **%88.2**'sini ele geçirmiştir).
   - **GRPO'da Seyrek Gradyan ve KL Sıçraması:** İkili `0/1` doğrulayıcı nedeniyle 180 adımın **141'i (`%78.3`)** grup içi `std=0` sebebiyle `SKIP` edilmiş; yalnızca **39 güncelleme** yapılmıştır. Yüksek `grpo_lora_lr=2e-5` altında 174. adımda `KL = 16.79` sıçraması yaşanmış ve baskın attractor `<token_33>`'ten `<token_1>`'e (%100) devrilmiştir.
   - **CoT Amputasyonu Devam Ediyor:** Tüm warm-up SFT güncellemeleri yalnızca kısa `gold` cevapları hedeflediği için LoRA adaptörü sorudan hemen sonra 2–13 tokenlık tahmin basmayı öğrenmiştir. `trained_direct` koşulunda tahmin basan **22 sorunun sadece 1/22'si (%4.5)** doğru iken, taban sözel CoT refleksini koruyabilen **3 sorunun (Q15, Q22, Q23; `189–558` token) 3/3'ü (%100)** doğru çıkmıştır.

| Deney & Koşul | N | Kesin Doğru | Eşdeğer Doğru | %95 Wilson GA | Sınır Takılan | Ort. Abstract Token | Ort. Normal Token | Ort. Toplam Token | Ort. Süre (s) |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| **`pilot-002` `original_text`** | 25 | 20/25 (%80.0) | 20/25 (%80.0) | [%60.9, %91.1] | 0 | 0.00 | 858.60 | 858.60 | 5.923 |
| **`v2` `original_text`** | 25 | 20/25 (%80.0) | 20/25 (%80.0) | [%60.9, %91.1] | 0 | 0.00 | 858.60 | 858.60 | 6.056 |
| **`pilot-002` `original_direct`** | 25 | 17/25 (%68.0) | 18/25 (%72.0) | [%52.4, %85.7] | 5 | 0.00 | 596.28 | 596.28 | 4.146 |
| **`v2` `original_direct`** | 25 | 17/25 (%68.0) | 18/25 (%72.0) | [%52.4, %85.7] | 5 | 0.00 | 596.28 | 596.28 | 4.154 |
| **`pilot-002` `trained_abstract`** | 25 | 7/25 (%28.0) | 7/25 (%28.0) | [%14.3, %47.6] | 0 | **0.00** | 4.68 | 5.68 | 0.109 |
| **`v2` `trained_abstract`** | 25 | 3/25 (%12.0) | 3/25 (%12.0) | [%4.2, %30.0] | 0 | **127.24** | 4.80 | 132.08 | 0.969 |
| **`pilot-002` `trained_direct`** | 25 | 3/25 (%12.0) | 3/25 (%12.0) | [%4.2, %30.0] | 0 | 0.00 | 4.92 | 4.92 | 0.092 |
| **`v2` `trained_direct`** | 25 | 4/25 (%16.0) | 4/25 (%16.0) | [%6.4, %34.7] | 0 | 0.00 | 48.84 | 48.84 | 0.391 |

![Accuracy Comparison](figures/fig1_pilot_vs_v2_accuracy.svg)

---

## 1. Hız – Token – Doğruluk Ödünleşimi ve Ölçüm Sözleşmesi

`v2` koşusunda vLLM `0.11.2` motoru aynı Seed 67 veri bölütlemesi (1000/50/25) ve aynı dondurulmuş 25 test sorusu üzerinde çalıştırılmıştır. `original_text` (%80.0) ve `original_direct` (%72.0 eşdeğer) sonuçları `pilot-002` ile **25/25 soru düzeyinde birebir aynıdır**; bu durum değerlendirme altyapısının tam deterministik ve tekrar üretilebilir olduğunu kanıtlamaktadır.

![Latency Tokens Pareto](figures/fig2_latency_tokens_pareto.svg)

Hız açısından `trained_abstract`, `original_text`'e kıyasla `6.25×` daha hızlı (`0.969 s` vs `6.056 s`) ve `6.5×` daha az token (`132.08` vs `858.60`) üretmiş olsa da, ürettiği `127.24` abstract tokenın bilgi taşıma kapasitesi tek koda kilitlenme nedeniyle neredeyse sıfırlanmıştır. Bu nedenle elde edilen hız artışı, başarılı latent muhakemeden değil sabit uzunluklu dolgu tokenlarından kaynaklanmaktadır.

---

## 2. Eğitim Dinamikleri: Warm-up Tek-Kod Tekelciliği ve GRPO Analizi

### 2.1 Smoke ve Eğitim Süreleri
- **`run.py smoke` (`73.80 s`):** Yeni `empty abstract blocks CoT leak through begin: empty_final_end_delta = 0.0` kontrolü dahil tüm kontroller ve `grpo smoke step` (`kl=0.0`, sonlu gradyanlar) `PASS` vermiştir.
- **`run.py train` (`1862.94 s` = `31.05 dk`):** 6 warm-up fazı (`126` güncelleme, `2.18 dk` optimizer adım süresi + iz örnekleme) ve ardından `180` on-policy GRPO adımı kesintisiz tamamlanmıştır.

### 2.2 Warm-up Fazlarında Sözlük Çöküşünün Anatomisi

Aşağıdaki tablo ve grafik, `pilot-002` ile `v2` arasındaki temel farkı ortaya koymaktadır: `pilot-002` uzunluk olarak sıfıra çökerken (`61.48 → 2.84`), `v2` uzunluğu koruyabilmiş (`24.79 → 125.97`) fakat **sözlük entropisini tamamen kaybetmiştir**:

| Faz | `v2` Tür | Ort. Uzunluk | Ort. Benzersiz Kod/İz | Aktif Sözlük | En Baskın Kod ve Payı | Warm-up Sonu Kayıp (`ans` / `abs`) | Max Grad Norm |
|---:|---|---:|---:|---:|---|---|---:|
| P0 | Bottleneck (Rastgele) | 24.79 | **18.91** | 64/64 | `<token_50>` (%2.1) | `2.782` / `6.585` | **405.52** |
| P1 | Distill | 28.57 | 10.58 | 58/64 | `<token_15>` (%14.8) | `0.491` / `3.267` | 33.45 |
| P2 | Bottleneck | 26.99 | 8.31 | 55/64 | `<token_18>` (%21.7) | `0.345` / `3.513` | 35.34 |
| P3 | Distill | 60.33 | 5.23 | 34/64 | `<token_33>` (**%80.7**) | `0.956` / `1.115` | 12.33 |
| P4 | Bottleneck | 26.59 | 5.05 | 36/64 | `<token_33>` (%65.6) | `0.024` / `0.679` | 9.68 |
| P5 | Distill | **125.97** | **3.14** | 24/64 | `<token_33>` (**%88.2**) | `1.032` / `0.104` | 13.08 |

![Codebook Collapse Dynamics](figures/fig3_codebook_collapse_dynamics.svg)

**Kök Neden (Matematiksel Mekanizma):**
1. **Faz 0 Gradyan Patlaması (`max_gn = 405.52`, `abstract_loss = 22.633`):** `make_batch()` / `loss_many()` içinde abstract token kaybı tüm 151,735 sözlük üzerinden alınmaktadır. Rastgele başlatılmış `TokenRows` satırlarının lojitleri normal tokenların altında kaldığı için başlangıç `abstract_loss` değeri teorik `ln(65) = 4.17` yerine `22.63` çıkmakta, ilk 21 adımda dev gradyanlar ağırlıkları itmektedir.
2. **Zengin-Daha-Zengin (Rich-Get-Richer) Öz-Damıtma Döngüsü:** Faz 0'daki i.i.d. uniform rastgele dizilerden sonra hangi kod küçük bir marjinal olasılık avantajı yakalarsa (`t15 → t18 → t33`), bir sonraki fazın kendi örneklemesinde (`codes_for`) daha çok basılmakta, ardından `Distill` fazı bu çarpık dağılımı pekiştirerek entropiyi sıfıra indirmektedir (`%2.1 → %14.8 → %21.7 → %80.7 → %88.2`). Batch düzeyinde marjinal kod dengeleme veya tekrar cezası yoktur.
3. **Kısa Cevap Kestirmesi:** `ANSWER` segmenti `PROMPT`a tam dikkat atabildiği için LoRA modeli doğrudan `PROMPT → ANSWER` ezberini güçlendirmiş, abstract bloğunu ise tahmin etmesi en kolay tek bir sabit token (`abstract_loss = 0.104`) hâline getirmiştir.

### 2.3 GRPO RL Yörüngesi (180 Adım)

| Adım Bloğu | Güncellenen / Toplam | Rollout Başarısı (`ok`) | Boş Abstract (`empty`) | Ort. Abstract Uzunluğu | Maks. KL (`grpo_kl_coef=0.02`) |
|---|---:|---:|---:|---:|---:|
| Adım 1–30 | 5 / 30 | 23 / 120 (%19.2) | 0 / 120 | 45.8 | 0.09 |
| Adım 31–60 | 6 / 30 | 33 / 120 (%27.5) | 0 / 120 | 23.4 | 0.71 |
| Adım 61–90 | 6 / 30 | 25 / 120 (%20.8) | 0 / 120 | 6.4 | 1.13 |
| Adım 91–120 | **10 / 30** | 33 / 120 (%27.5) | 4 / 120 | **3.0** | 1.75 |
| Adım 121–150 | 6 / 30 | 21 / 120 (%17.5) | 0 / 120 | 5.0 | 2.13 |
| Adım 151–180 | 6 / 30 | **35 / 120 (%29.2)** | 0 / 120 | 23.7 | **16.79** (Adım 174) |
| **Toplam** | **39 / 180 (%21.7)** | **170 / 720 (%23.6)** | **4 / 720 (%0.6)** | — | **16.79** |

![GRPO RL Trajectory](figures/fig4_grpo_rl_trajectory.svg)

GRPO telemetry verileri iki kritik olguyu belgelemektedir:
- **Anti-Çökme Mekanizması Çalıştı:** Adım 91'de 1 rollout boş abstract ürettiğinde `-0.25` cezası pozitif kontrast oluşturarak modeli hemen boş abstract'tan uzaklaştırmıştır (`empty=4/720`). Ayrıca Adım 61–150 arasında GRPO modelin 48 tokenlık anlamsız uzatmayı `3.0–6.4` tokene budadığını göstermektedir.
- **Yüksek LR + Seyrek Sinyal Patlaması:** Ancak `grpo_lora_lr = 2e-5` (orijinal makaledeki `1e-6` değerinin **20×**'i) ve 141/180 `SKIP` seyrekliği nedeniyle Adım 174'te `KL = 16.79` sıçraması gerçekleşmiş; model hem tekrar uzunluğu `23.7 → 128` sınırına çekmiş hem de tüm kod olasılıklarını tek token olan `<token_1>` üzerine kilitlemiştir (`val phase 6: mean_uniq = 1.0`).

---

## 3. Gizli Temsiller, Kod Defteri Geometrisi ve `trained_direct` CoT Amputasyonu

### 3.1 İlk Cevap Predictor Durumları (`diagnostics/*.pt`) ve Embedding Geometrisi
- **`trained_direct` vs `original_direct` kosinüs benzerliği iyileşti:** `lora_lr`'nin `1e-4 → 5e-5` düşürülmesi sayesinde taban cevaba yakınlık `pilot-002`'deki **`0.265–0.470`** (ort. `0.416`) bandından **`0.648–0.697`** (ort. `0.668`) bandına yükselmiştir.
- **Ancak `trained_abstract` vs `original_direct` sabit kaldı (`0.276–0.325`, ort. `0.294`):** 128 kez tekrar eden `<token_1>`, son cevap başlangıcını doğru çözüm durumuna yaklaştıramamıştır. Abstract katmanındaki ilk ve son konum durumları arası benzerlik `0.493–0.513` (yalnızca RoPE konum farkından kaynaklanan kayma) ve 64 kod tokenının çiftli embedding kosinüs ortalaması `0.028`'dir (`norm = 1.284–1.614`, `<token_1> = 1.543`).

### 3.2 `trained_direct` İçindeki Smoking-Gun Kanıtı

![Diagnostics and CoT Amputation](figures/fig5_diagnostics_and_cot_amputation.svg)

`v2` testindeki `trained_direct` çıktıları, başarısızlığın modelin bilgi kaybından değil **format/davranışsal CoT bastırmasından** kaynaklandığını kesinleştirir:
- **22/25 soruda** model hiç akıl yürütmeden `2–13` tokenlık tek atımlık sayı/ifade tahmin etmiştir (`1995`, `18`, `$$x = 1$$`, `-4`, `64`). Bunların **yalnızca 1/22'si (%4.5)** (Q13: `(0,1]`) doğrudur.
- Modelin eski sözel CoT alışkanlığını tesadüfen koruduğu **3 soruda** — **Q15** (`189` token), **Q22** (`558` token) ve **Q23** (`330` token) — başarısı **3/3 (%100.0)** olmuştur!

---

## 4. Soru Bazlı Karşılaştırma ve Örnek Çıktılar

![Question Matrix](figures/fig6_question_matrix_v2_vs_p2.svg)

| Soru | Gold | `original_text` (Tok / Süre) | `pilot-002` `trained_abstract` (Abs) | `v2` `trained_abstract` (Abs) | `v2` `trained_direct` (Tok) |
|---|---|---|---|---|---|
| **Q02 (`test:4223`)** | `24` | `24` ✓ (514 tok / 3.56s) | `24` ✓ (0 abs) | **`24` ✓** (`128×<token_1>`) | `18` ✗ (3 tok) |
| **Q12 (`test:2075`)** | `\frac{12}{35}` | `\frac{12}{35}` ✓ (345 tok / 2.49s) | `\frac{12}{35}` ✓ (0 abs) | **`\frac{12}{35}` ✓** (`128×<token_1>`) | `\frac{24}{35}` ✗ (13 tok) |
| **Q13 (`test:783`)** | `(0,1]` | `(0,1]` ✓ (353 tok / 2.46s) | `(0,1]` ✓ (0 abs) | **`(0,1]` ✓** (`128×<token_1>`) | `(0,1]` ✓ (8 tok) |
| **Q15 (`test:3922`)** | `10` | `10` ✓ (261 tok / 1.84s) | `1` ✗ (0 abs) | `1` ✗ (`128×<token_1>`) | **`10` ✓** (**189 tok CoT!**) |
| **Q22 (`test:3676`)** | `1093` | `1093` ✓ (1123 tok / 7.78s) | `56` ✗ (0 abs) | `56` ✗ (`128×<token_1>`) | **`1093` ✓** (**558 tok CoT!**) |
| **Q01 (`test:2960`)** | `3980025` | `1995^2` ✓ (1231 tok / 8.96s) | `1995` ✗ (0 abs) | `1995` ✗ (`128×<token_1>`) | `1995` ✗ (5 tok) |
| **Q17 (`test:1328`)** | `\frac{781}{1024}` | `\frac{781}{1024}` ✓ (411 tok / 2.87s) | `\frac{1}{2}` ✗ (0 abs) | `1 - (3/4)^6` ✗ (`128×<token_1>`) | `\frac{1}{2}` ✗ (10 tok) |

---

## 5. `verifier.py` Doğrulaması ve `experiment-v3` İçin Çözüm Mimarisi

1. **Sembolik Doğrulayıcı Başarısı:** `v2` testindeki tüm 100 çıktıda SymPy tabanlı `verifier.py`, tek tek doğrulama ile **100/100 (%100.0)** uyum sağlamıştır (Q01 `1995^2 == 3980025` ve Q25 `841/435 == 29/15` dahil).
2. **`experiment-v3` İçin Çıkarılan 5 Teknik Çözüm:**
   1. **Warm-up'ta Kısıtlı Kod Defteri Cross-Entropy + Batch Marjinal Entropi (Load-Balancing) Kaybı:** Abstract pozisyonlarında softmax'ı tüm `151,735` sözlük yerine yalnızca `code_ids + [end]` (65 token) üzerinden hesaplayarak Faz 0 gradyan patlamasını (`405 → <10`) önlemek; ve batch ortalamalı kod kullanım dağılımı $\bar{p}$ için Switch-Transformer tarzı yük dengeleme / negatif entropi düzenleyicisi ($\lambda_{\text{lb}} \sum_k \bar{p}_k \log \bar{p}_k$) ekleyerek `<token_33>` / `<token_1>` tekelciliğini yapısal olarak engellemek.
   2. **Örnekleme Sırasında Repetition Penalty & Sıcaklık:** Warm-up iz örnekleme (`codes_for`) ve GRPO `decode_batch` içinde tekrar cezası (`repetition_penalty`) uygulayarak aynı tokenın `128` kez kopyalanmasını engellemek.
   3. **Sözel CoT Çapası (Verbal CoT Replay / Anchor):** Warm-up sırasında her adımda veya ayrılmış oranda tam sözel CoT dizileri (`TEXT` modu) üzerinde küçük bir koruma kaybı uygulayarak Qwen3-4B'nin matematiksel akıl yürütme yeteneğinin (`trained_direct`) silinmesini önlemek.
   4. **Harici Groq LLM Hakemi (`0–10` Sürekli Hibrit Ödül):** Kullanıcı tarafından sağlanacak Groq API anahtarıyla GRPO ödülünü ikili `0/1` yerine **hibrit sürekli `0–10` puana** (`SymPy exact` kesin doğruluğu + Groq LLM kısmi akıl yürütme/format/yakınlık puanı + çeşitlilik ödülü / boş abstract cezası) taşımak; böylece %78.3 `SKIP` oranını ~%0'a düşürmek.
   5. **Güvenli GRPO Öğrenme Oranı ve KL Kısıtlaması:** Orijinal makale doğrultusunda `grpo_lora_lr = 3e-6` (~7× daha düşük), `grpo_token_lr = 1e-4` ve daha sıkı `grpo_kl_coef = 0.04` kullanarak Adım 174 benzeri `KL=16.79` devrilmesini engellemek.
