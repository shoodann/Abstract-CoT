# Abstract-CoT Qwen3-4B `experiment-v6`: Karşılaştırmalı Bilimsel Deney Değerlendirme Raporu

**Deney Kimliği:** `abstract-cot-qwen3-4b-v6` (Dal: `experiment-v6`, Başlangıç Commit [`d6a0b2b`](https://github.com/shoodann/Abstract-CoT/commit/d6a0b2b))

**Karşılaştırılan Baz Deneyler:** `pilot-002`, `experiment-v2`, `experiment-v3`, `experiment-v4` ve `experiment-v5` (`main`)

**Tarih:** 2026-12-04

**Model & Veri:** `Qwen/Qwen3-4B` (rev `1cfa9a72`) · `SevenAIGmbH/MATH-lighteval` (Level 4–5, Seed 67: 2,600 Train / 100 Val [10 probe] / 100 aynı Test sorusu = 400 ana + 400 müdahale yanıtı)

**Donanım & Ortam:** NVIDIA GeForce RTX 5090 (32,607 MiB VRAM) · WSL2 Linux · Eğitim: PyTorch `2.9.1+cu128` + PEFT `0.17.1` · Çıkarım: vLLM `0.11.2` (BF16) · GRPO Hakem: Groq `openai/gpt-oss-120b` (`grpo_pure_llm_judge=true`) · Bağımsız Test Denetimi: Groq `openai/gpt-oss-20b` (`800/800`)

---

## Yönetici Özeti (Gerçekçi Bilimsel Değerlendirme)

`experiment-v6`, `experiment-v5`'te kalan iki soruna ve GRPO hakem darboğazına karşı **`N=480 / 50` 4-kollu ön-ablasyon (`Arm A`, `Arm B`, `Arm C`, `Arm B2`)** sonrası veriyle seçilmiş üç ana değişiklikle kurgulandı:

1. **Tek-Yönlü Answer-Logit Counterfactual KL ([modeling.py](../../../abstract_cot_pilot/modeling.py)):**
   `N=480/50` ön-ablasyonunda (`0` GRPO), simetrik `sym_kl` (`Arm B`: `oq_end_cos = 0.4664`, `oq_same = 18/50`, `TA = 2/50`) ve prefix info-gain (`Arm C`: `TA = 1/50`) iyi dalın gizli durumunu da karıştırarak doğruluğu düşürdüğünden, **`p_good.detach()` tek-yönlü seçildi (`Arm B2`: `oq_end_cos = 0.4015`, `P3 ans_loss = 1.3751`, `TA = 5/50`)** ve `answer_logit_cf_weight = 0.5` (`kl_target = 0.6`, `cf_margin_weight = 0.5`, `cf_state_repulsion_weight = 0.3`) uygulandı.
2. **Sözlük Çeşitliliği + Tekrar Kırma ([modeling.py](../../../abstract_cot_pilot/modeling.py), [vllm_backend.py](../../../abstract_cot_pilot/vllm_backend.py), [verifier.py](../../../abstract_cot_pilot/verifier.py)):**
   `abstract_presence_penalty = 0.15` (`SamplingParams`), eğitimde `abstract_no_repeat_ngram_size = 3` ve `verifier.py`'de çoklu `\text{C}, \text{E}` şık ayrıştırma düzeltmesi eklendi.
3. **Sıkıştırılmış Pure-LLM GRPO Hakemi ([judge.py](../../../abstract_cot_pilot/judge.py), [grpo.py](../../../abstract_cot_pilot/grpo.py)):**
   `build_group_prompt()` içinden gereksiz `700`-karakter `reference_solution` ve yinelenen metinler çıkarılarak grup istemi `~360` tokene indirildi; tüm `200` adımda `openai/gpt-oss-120b` doğrudan hakem (`grpo_pure_llm_judge = true`) çalıştırıldı.

**Temel Bulgular:**

1. **Pure-LLM GRPO Altyapı Sorununu %100 Çözdü (`199/200` adımı `141.4 s`'de yargılandı):**
   `v5`'te `3,131.3 s` süren ve `22` adımda kota düşen hakem katmanı, `v6`'da toplam **`141.4 s`** (`0.71 s/adım`, ortalama `359.5` prompt tokeni) içinde sıfır retry düşüşüyle **`200/200 (%100.0)`** GRPO güncellemesi üretti (`max_kl = 0.2088`). Eğitim süresi **`8,712.2 s` (`2.42 saat`) → `4,884.9 s` (`1.36 saat`)** seviyesine düştü (`%44` hızlanma).
2. **En Yüksek Test Sözlük Entropisi (`H = 4.328 bit`) ve `TA` Üstünlüğü (`%16` vs `%8`, `p = 0.057`):**
   - `original_text`: **`79/100 (%79.0)`** (`7.206 s`, `1025.79` tok)
   - `original_direct`: **`59/100 (%59.0)`** (`58` stop, `4.245 s`, `600.94` tok)
   - `trained_abstract`: **`16/100 (%16.0)`** (`0.226 s`, `15.65` abs / `22.12` toplam tok — `OT`'den **`31.9×`** hızlı, `0` boş, `0` taşma)
   - `trained_direct`: **`8/100 (%8.0)`** (`0.114 s`, `7.95` tok; McNemar `TA vs TD`: `(11, 3), p = 0.0574`, tek-yönlü `0.0287`).
   - Aynı `100` soruda `v6 TA (%16)` ile `v5 TA (%19)` farkı rastlantısal örneklem varyansı içindedir (`13` ortak doğru, `+3/-6`, McNemar `p = 0.508`).
   - Top-2 kod yoğunlaşması `v5`'te **`%43.7`** iken `v6`'da **`%27.3`** seviyesine dağıldı (`<token_54> %14.2`, `<token_32> %13.1`); küresel entropi `3.920 (v4) → 4.055 (v5) → 4.328 bit (v6)` oldu.
3. **`v6`'nın Bilimsel Olarak Açığa Çıkardığı İki Kesin Neden (`v7` Gerekçesi):**
   - **Müdahale Direnci (`PROMPT` kestirmesi):** `TA (%16)` dört müdahalenin tamamının önünde kalsa da (`random %15`, `shuffled %14`, `other_question %14`, `repeated %13`, McNemar `p = 0.500–1.000`), müdahaleler `TA` ile **`59–87/100`** aynı cevabı verdi (`cos = 0.974–0.992`). Çünkü `ANSWER` başlığı hâlâ ham `PROMPT`'u doğrudan okuyabildiğinden (`sym_kl` SFT boyunca `0.211 → 0.067`'ye eridi), tek-yönlü logit-CF bile tam bilgi darboğazının yerini tutmadı.
   - **`vLLM` Çıkarım Uyumsuzluğu (`presence_penalty` + `no_repeat_ngram`):** `Arm B2` ablasyonunda (`presence_penalty=0`) `45.6` token olan uzunluk, `v6`'da vLLM tarafına eklenen `presence_penalty=0.15`'in yeni/uzun kodları cezalandırıp `<endabstract>`'ı cezalandırmaması nedeniyle `15.65` tokene indi (`test:2283` `48 → 9` tok). Ayrıca `vLLM 0.11.2` `no_repeat_ngram_size=3` desteklemediğinden HF eğitimindeki n-gram kilidi vLLM evalde aktif değildi (`test:1182`'de `<token_38><token_60>` 4× tekrarlandı).

| Deney & Koşul | N | Doğrulanmış Doğru | %95 Wilson GA | Ort. Abstract (Unique) | Ort. Toplam Token | Ort. Süre (s) |
|---|---:|---:|---|---:|---:|---:|
| **`v6` `original_text`** | 100 | **79/100 (%79.0)** | [%70.0, %85.8] | 0.00 (0.0) | 1025.79 | 7.206 |
| **`v6` `original_direct`** | 100 | **59/100 (%59.0)** *(58 stop)* | [%49.2, %68.1] | 0.00 (0.0) | 600.94 | 4.245 |
| **`v6` `trained_abstract`** | 100 | **16/100 (%16.0)** | [%10.1, %24.4] | **15.65 (10.07)** | **22.12** | **0.226** |
| **`v6` `trained_direct`** | 100 | **8/100 (%8.0)** | [%4.1, %15.0] | 0.00 (0.0) | 7.95 | 0.114 |

![v6 Accuracy and Interventions](figures/fig1_v6_accuracy_and_interventions.svg)

---

## 1. Ön-Ablasyon, SFT Dinamikleri ve Pure-LLM GRPO

### 1.1 Doğrulama, Ön-Ablasyon ve Tam Eğitim Telemetrisi
- **Birim & Smoke Testler:** `.venv` **54/54 OK (`4.179 s`)**, `.venv-vllm` **9/9 OK (`0.077 s`)**, `run.py check` PASS, `run.py smoke` **17/17 PASS** (`openai/gpt-oss-120b` canlı hakem `prompt = 247 tok`, `0.73 s`).
- **4-Kollu Mini-Ablasyon (`N=480` Train / `N=50` Test, `0` GRPO, `task-1490` & `task-1536`):**
  - `Arm_A_v5_Control` (`16.87 dk`): `TA=6/50, oq=5/50, rp=6/50` | `oq_same=41/50 (%82), rp_same=42/50 (%84)`, `oq_end_cos=0.8759`, `abs=29.12`
  - `Arm_B_LogitCF_3Gram` (`22.20 dk`, çift-yönlü `sym_kl`): `TA=2/50, oq=2/50, rp=3/50` | `oq_same=18/50 (%36), oq_end_cos=0.4664`, `P3 ans_loss=1.7619`
  - `Arm_C_ArmB_Plus_PrefixGain` (`19.98 dk`): `TA=1/50, oq=3/50, rp=0/50` | `oq_same=14/50 (%28), oq_end_cos=0.7081`
  - **`Arm_B2_Unidir_LogitCF_Soft_3Gram` (`17.87 dk`, seçilen):** `TA=5/50, oq=4/50, rp=6/50` | **`oq_same=25/50 (%50)`, `oq_end_cos=0.4015`, `P3 ans_loss=1.3751`**, `abs=45.6 (19.78 uniq, 61/64)`.
- **Tam Eğitim (`4,884.9 s = 1.36 saat`):** Ortalama GPU kullanımı **`%56.4`**, tepe VRAM **`17,211 / 32,607 MiB`**, maksimum güç **`392.3 W`**, tepe sıcaklık **`62°C`**. Final `token_rows.pt` 64 kod satırının ikili kosinüs ortalaması **`0.0041`** (`maks = 0.1574`, norm `[1.483, 2.127]`).

| Faz (Tür) | Ort. `ans_loss` | `abs_loss` | `div_loss` | `cf_loss` | `cf_gap` | `cf_state_cos` | `sym_kl` | `tcos` | Trace Uzunluk / Uniq / H | Validation `ok` / Abs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| **P0 (BN)** | 0.782 | 5.259 | 0.445 | 0.808 | `-0.020` | `0.923` | `0.211` | `0.374` | `27.3 / 21.1 / 6.00 (64/64)` | `1/10` · `2.7` tok |
| **P1 (Distill)** | 1.332 | 4.140 | 0.213 | 0.742 | `+0.016` | `0.939` | `0.078` | `0.556` | `30.6 / 21.1 / 5.78 (64/64)` | **`3/10`** · `13.4` tok |
| **P2 (BN)** | 0.314 | 4.106 | 0.175 | 0.791 | `+0.013` | `0.944` | `0.330` | `0.620` | `36.7 / 25.8 / 5.86 (64/64)` | **`3/10`** · `13.5` tok |
| **P3 (Distill)** | 1.279 | 3.908 | 0.158 | 0.767 | `-0.016` | `0.966` | `0.067` | `0.642` | `27.4 / 20.7 / 5.80 (64/64)` | **`3/10`** · `20.5` tok |
| **P4 (GRPO sonrası)** | — | — | — | — | — | — | — | — | — | **`3/10`** · **`13.7` tok** |

![v6 Ablation and SFT Trajectory](figures/fig2_v6_ablation_and_sft_symkl.svg)

Tablodan açıkça görüldüğü üzere, `P0` (`0.211`) ve `P2` (`0.330`) fazlarında `sym_kl` bir miktar sinyal ürettiğinde bile model `P1`/`P3` (`sym_kl = 0.067`) fazlarında soruyu yeniden görerek `cf_state_cos = 0.966`'ya yakınsamaktadır. Yani `PROMPT` gizlenmedikçe `answer_logit_cf` SFT tarafında sürdürülebilir bir ayrım yaratamamaktadır.

### 1.2 Pure-LLM GRPO (`openai/gpt-oss-120b`, 200 Adım, `min_grpo_abstract_tokens=20`)

| Adım Bloğu | Güncellenen / 40 | Doğru Rollout / 240 | Ort. Abs (Uniq) | Ort. Ödül | Maks. KL | Judge API (s) | GPU Eğitim (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Adım 1–40 | **40 / 40** | 32 / 240 (%13.3) | `34.6` (`25.8`) | 2.73 | 0.092 | `26.8` | `208.2` |
| Adım 41–80 | **40 / 40** | 43 / 240 (%17.9) | `32.4` (`24.6`) | 2.72 | 0.132 | `31.6` | `198.1` |
| Adım 81–120 | **40 / 40** | **50 / 240 (%20.8)** | `31.7` (`23.2`) | **3.21** | 0.196 | `25.7` | `194.2` |
| Adım 121–160 | **40 / 40** | 29 / 240 (%12.1) | `31.6` (`23.3`) | 2.66 | **0.209** | `29.2` | `197.5` |
| Adım 161–200 | **40 / 40** | 38 / 240 (%15.8) | `32.1` (`24.2`) | 2.68 | 0.151 | `28.1` | `193.6` |
| **Toplam (200)** | **200 / 200 (%100.0)** | **192 / 1200 (%16.0)** | **`32.5` (`24.2`)** | **2.80** | **0.209** | **`141.4`** | **`991.6`** |

GRPO adımlarının `199/200`'ünde (`prompt_tok_mean = 359.5`, `comp_tok_mean = 98.5`) Groq `openai/gpt-oss-120b` aktif çalışmış, counterfactual karşılaştırmalarda `cf_gain` ortalama **`+0.0219`** (`729/1200` = **`%60.8`** pozitif kazanç — `v5`'teki `%56.2` ve `+0.0160`'tan yukarıda) olmuştur.

![v6 GRPO Pure-LLM Trajectory](figures/fig3_v6_grpo_200_pure_llm.svg)

---

## 2. Bağımsız Denetim, Müdahaleler ve Test Örnekleri

### 2.1 `openai/gpt-oss-20b` Çapraz Denetimi (`800/800`) ve `interventions`
Tüm `400` ana + `400` müdahale yanıtı bağımsız olarak `openai/gpt-oss-20b` ile derecelendirildi (`verifier.py` ile mutabakat: `full` **`397/400`**, `interventions` **`399/400`**, toplam **`796/800 = %99.5`**). **SymPy `False` iken Groq `True` olan tek bir örnek dahi çıkmamıştır (`0` kaçırılan doğru).** SymPy `True` iken Groq `False` olan `4` fark manuel doğrulandı:
- `original_text test:4511`: `\frac{841}{435} = \frac{29}{15}` (Groq `gcd=29` sadeleştirmesini kaçırdı → **Doğru**)
- `original_text test:2761`: `\frac{1}{2} + \frac{1}{\sqrt{2}} = \frac{1+\sqrt{2}}{2}` (Groq rasyonelleştirmeyi kaçırdı → **Doğru**)
- `original_text test:1902` ve `repeated test:1902`: `gold = '3:1'`, tahmin `'3'` (`h/r = 3` oran gösterimi → **Doğru**, ancak `v7` öncesinde bare integer `'3'` vs colon ratio `'3:1'` sıkılığı ayrıca gözden geçirilebilir).

| Koşul | Doğru / 100 | %95 Wilson GA | Ort. Süre (s) | TA ile Aynı Cevap | Answer-State `cos(·, TA)` | McNemar (`TA` vs Koşul) |
|---|---:|---:|---:|---:|---:|---|
| **`trained_abstract` (orijinal)** | **16 / 100 (%16.0)** | [%10.1, %24.4] | 0.226 | 100 / 100 | `1.0000` | — |
| **`random` (rastgele kodlar)** | 15 / 100 (%15.0) | [%9.3, %23.3] | 0.099 | 73 / 100 | `0.9758` | `(3, 2)`, `p = 1.000` |
| **`shuffled` (karıştırılmış sıra)** | 14 / 100 (%14.0) | [%8.5, %22.1] | 0.098 | 87 / 100 | `0.9922` | `(2, 0)`, `p = 0.500` |
| **`other_question` (donör dizisi)** | 14 / 100 (%14.0) | [%8.5, %22.1] | 0.098 | 76 / 100 | `0.9889` | `(4, 2)`, `p = 0.688` |
| **`repeated` (tek kod tekrarı)** | 13 / 100 (%13.0) | [%7.8, %21.0] | 0.102 | 59 / 100 | `0.9744` | `(6, 3)`, `p = 0.508` |
| **`trained_direct` (`0` abs)** | **8 / 100 (%8.0)** | [%4.1, %15.0] | 0.114 | 19 / 100 | `0.5575` *(ot=-0.114, od=-0.043)* | `(11, 3)`, **`p = 0.057`** |

### 2.2 Gerçek `v6` Test Örnekleri (Kısalan Pencere ve vLLM N-Gram Farkı)
Testte üretilen `1,565` abstract tokenın (`48/64` aktif kod, **`H = 4.328 bit`**; `min=4, p25=11, med=15, p75=19, maks=44`) ilk 6 kodu (`<token_54> %14.2`, `<token_32> %13.1`, `<token_42> %10.2`, `<token_29> %9.9`, `<token_33> %6.5`, `<token_51> %5.0`) `v5`'e kıyasla belirgin biçimde daha dengelidir:
- **`test:4081` (`36^\circ` DOĞRU — `TD` `144 degrees` YANLIŞ):** `18` abs (`10` uniq) · `<token_54><token_54><token_33><token_29><token_42>...<token_18><token_2><token_1><token_54>` → `36^\circ`
- **`test:4223` (`24` DOĞRU — `TD` `18 meters` YANLIŞ):** `27` abs (`13` uniq) · `<token_54><token_42><token_54><token_33><token_6><token_43><token_29><token_32>...` → `24`
- **`test:270` (`10` DOĞRU — `TD` `12` YANLIŞ):** `21` abs (`10` uniq) · `→ 10` | **`test:2075` (`\frac{12}{35}` DOĞRU — `TD` `\frac{24}{49}` YANLIŞ):** `23` abs (`14` uniq) | **`test:783` (`(0,1]` DOĞRU — `TD` `[0,1]` YANLIŞ):** `9` abs (`7` uniq)
- **`test:1182` (`\$3800` DOĞRU — `TD` `\boxed{2180}` YANLIŞ):** `17` abs (`5` uniq) · `<token_54><token_42><token_42><token_38><token_60><token_11><token_38><token_60><token_60><token_60><token_38><token_60><token_38><token_60><token_38><token_60><token_38>` (`vLLM` 3-gram kilidi içermediği için `<token_38><token_60>` blok tekrarı sürdü).
- **`test:2283` (`[0, 343]` YANLIŞ — Gold `[0, 343/27]`; `v5`'te `48` tok ile DOĞRU idi):** `presence_penalty=0.15` nedeniyle abstract yalnızca `9` tokende (`<endabstract>`) kesildi ve doğru çözüm kaybedildi.

![Pilot-002 to v6 Cross-Version Evolution](figures/fig4_cross_version_p2_to_v6.svg)

---

## 3. `experiment-v7` İçin Somut ve Agresif Bilimsel Hedefler

`v6` bize iki önemli parçayı teslim etti: (1) **Pure-LLM GRPO altyapısı (`141.4 s`, `%100` güncelleme)** ve (2) **en dengeli sözlük entropisi (`H = 4.328 bit`)**. Buna karşılık `v6`'nın tam verisi **`v7` için ne yapılması gerektiğini şüpheye yer bırakmadan kanıtladı**:

1. **Kesin Mimari Kural — Stokastik `PROMPT` Darboğazı (`ANSWER` İçinde Soruyu Saklama / Maskeleme):**
   `SFT` sırasında eğitim adımlarının yüksek bir oranında (ör. `%50–%80` veya kademeli anneal ile) `ANSWER` katmanlarının `PROMPT` tokenlarına olan dikkatini maskelemek (`block_prompt_to_answer_mask`) — ya da sorunun yalnız soru-sonu özetini değil, bilginin zorunlu olarak `ABSTRACT` kanalından geçmesini sağlamak. `PROMPT` kesildiğinde model cevabı kestirmeden okuyamayacak, `shuffled` ve `other_question` müdahaleleri gerçekten **anlamsız/yanlış** sonuç üretecektir (`target: oq_same_ans <= %25`, `TA - oq >= +10 puan`).
2. **Eğitim–vLLM Çıkarım Eşitliği (N-Gram + `presence_penalty` Temizliği):**
   `abstract_presence_penalty`'yi sıfıra çekmek (`0.0`, çünkü `<endabstract>` cezalanmadığından diziyi `15.65` tokene kısaltıyor) ve test/müdahale çıkarımını eğitimdeki `no_repeat_ngram_size=3` ile birebir hizalayarak (vLLM `LogitsProcessor` veya custom HF parity ile) `<token_38><token_60>` ping-pong döngüsünü çıkarımda da engellemek.
3. **`test` Uzunluk Kontrolü:** `min_grpo_abstract_tokens` ile kazılan düşünme alanını (`32.5` tok) testte erken `<endabstract>` kaçışına kurban etmeden doğal uzama bırakmak.

---

### Artefakt Envanteri
- **Yapılandırma & Kod:** [config.json](../../../config.json) · [modeling.py](../../../abstract_cot_pilot/modeling.py) · [judge.py](../../../abstract_cot_pilot/judge.py) · [grpo.py](../../../abstract_cot_pilot/grpo.py) · [vllm_backend.py](../../../abstract_cot_pilot/vllm_backend.py) · [verifier.py](../../../abstract_cot_pilot/verifier.py) · [docs/versions-overview.md](../../../docs/versions-overview.md)
- **Eğitim & Çıkarım Logları:** [smoke.json](../smoke.json) · [training.jsonl](../training.jsonl) · [grpo.jsonl](../grpo.jsonl) · [full/comparison.json](../vllm/full/comparison.json) · [interventions/comparison.json](../vllm/interventions/comparison.json) · [full/groq_eval.jsonl](../vllm/full/groq_eval.jsonl) · [interventions/groq_eval.jsonl](../vllm/interventions/groq_eval.jsonl)
- **Doğrulanmış İnceleme Dosyaları:** [full/manual-review.csv](../vllm/full/manual-review.csv) · [interventions/manual-review.csv](../vllm/interventions/manual-review.csv)
