# Abstract-CoT Qwen3-4B `experiment-v5`: Karşılaştırmalı Bilimsel Deney Değerlendirme Raporu

**Deney Kimliği:** `abstract-cot-qwen3-4b-v5` (Dal: `experiment-v5`, Başlangıç Commit [`6a0b8ac`](https://github.com/shoodann/Abstract-CoT/commit/6a0b8ac))

**Karşılaştırılan Baz Deneyler:** `pilot-002`, `experiment-v2`, `experiment-v3` ve `experiment-v4` (`main`)

**Tarih:** 2026-12-04

**Model & Veri:** `Qwen/Qwen3-4B` (rev `1cfa9a72`) · `SevenAIGmbH/MATH-lighteval` (Level 4–5, Seed 67: 2,600 Train / 100 Val [10 probe] / 100 aynı Test sorusu = 400 ana + 400 müdahale yanıtı)

**Donanım & Ortam:** NVIDIA GeForce RTX 5090 (32,607 MiB VRAM) · WSL2 Linux · Eğitim: PyTorch `2.9.1+cu128` + PEFT `0.17.1` · Çıkarım: vLLM `0.11.2` (BF16) · GRPO Hakem: SymPy + Groq `qwen/qwen3.8-27b`

---

## Yönetici Özeti (Gerçekçi Bilimsel Değerlendirme)

`experiment-v5`, `experiment-v4`'te keşfedilen iki kök hata ve bir doğrulama kör noktasını doğrudan hedeflemek için üç değişiklikle kurulmuştur:

1. **Simetrik Counterfactual + Donör Gizli Durum İtmesi ([modeling.py](../../../abstract_cot_pilot/modeling.py), [runner.py](../../../abstract_cot_pilot/runner.py)):**
   `v4`'teki `bad_batch = make_batch(..., False)` asimetrisi düzeltildi (`bottleneck=True` fazlarında da hem iyi hem bozuk dal `CoT` erişimi olmadan eşit koşullarda kıyaslandı; `counterfactual_margin_weight: 0.4 → 0.6`), `corrupt_codes()` içine donör (`%50`) + rastgele (`%25`) + shuffle (`%25`) eklendi ve cevap başlangıcında donör gizli durum kosinüsünü `0.85` altına iten **`cf_state_repulsion_weight = 0.3`** eklendi.
2. **Düşünme Alanı Açma (Kısa-Şablon Kilidini Kırma):**
   `abstract_frequency_penalty: 0.25 → 0.08`, `abstract_repetition_penalty: 1.15 → 1.08`, eğitimde `<endabstract>` alt sınırı yükseltildi (`min_warmup_abstract_tokens=16`, `min_grpo_abstract_tokens=20`); **ancak validation ve test sırasında kısıtlama tamamen serbest (`min_tokens=0`)** tutuldu.
3. **`verifier.py` Tamiri ([verifier.py](../../../abstract_cot_pilot/verifier.py)):**
   `v4` verisinde `26` gerçek doğruyu kaçıran `^\circ`/`degrees`, `\frac{1}{\sqrt{2}}` içi içe kök/kesir, boşluklu şık `**C, E**`, `0 <= f <= 343/27` aralık ve düzyazı sonu eşitlik zinciri çıkarımı tamir edildi (`v4` setinde Groq `gpt-oss-20b` mutabakatı `374/400 → 398/400`, sıfır yanlış pozitif).

**Temel Bulgular:**

1. **Doğal Abstract Uzunluk ve Sözlük Sağlığı Belirgin Biçimde Genişledi:**
   Testte hiçbir minimum uzunluk zorlaması yokken `trained_abstract`:
   - Ortalama abstract uzunluğu **`11.96 → 21.55` tokene (`1.80×`)** çıktı (`min=7, p25=15, medyan=18, p75=25, maks=101`; `test:2283`'te 48 kodla karmaşık aralık çözümü).
   - Testte aktif kullanılan kod çeşitliliği **`35/64 → 52/64`** kod düzeyine, global sözlük entropisi **`3.920 → 4.055 bit`** seviyesine yükseldi; `0/100` boş ve `0/100` taşma korundu.
   - Validation probe doğruluğu eğitim tarihinde **ilk kez `0/10` sınırını kırdı**: `P0: 2/10`, `P1: 2/10`, `P2: 2/10`, `P3: 4/10`, final `P4: 2/10`.
2. **Ana Test Performansı: `trained_abstract` Yeniden `trained_direct` Önünde (`%19` vs `%12`, `0.263 s`):**
   - `original_text`: **`79/100 (%79.0)`** (`7.089 s`, `1025.79` tok — yenilenmiş `verifier.py` tüm `79`'u otomatik yakaladı)
   - `original_direct`: **`59/100 (%59.0)`** (`58` stop, `4.158 s`, `600.94` tok)
   - `trained_abstract`: **`19/100 (%19.0)`** (`0.263 s`, `21.55` abs / `28.11` toplam tok — `OT`'den **`27.0×`** hızlı)
   - `trained_direct`: **`12/100 (%12.0)`** (`11` auto + `test:3123` `\text{C}, \text{E}` düzeltmesi, `0.184 s`, `18.42` tok; McNemar `TA vs TD`: `(10, 3), p = 0.0923`, tek-yönlü `0.046`).
   - Aynı 100 test sorusunda `v5 TA` (`19%`) ile `v4 TA` (`19%`) toplam skoru eşittir (`(+3, -3)` soru değişimi, `p = 1.000`).
3. **Kök Darboğaz Netleşti (Simetrik Ölçümün Açığa Çıkardığı Gerçek):**
   - `TA (%19)` bütün `4` nedensel müdahalenin üzerinde yer aldı (`other_question %18`, `shuffled %17`, `random %17`, `repeated %16`), ancak **`McNemar p = 0.375–1.000`** ile ayrım hâlâ zayıf ve müdahaleler `TA` ile **`75–82/100`** birebir aynı cevabı verdi (`cos(shuffled/donor/random, TA) = 0.985–0.995`).
   - Eğitim logları bunun kesin nedenini kanıtladı: Simetrik `bad_batch` konduğunda SFT boyunca **`cf_margin_gap ≈ -0.009..+0.026`** ve **`cf_state_cos = 0.938 → 0.985`** olarak kaldı. Çünkü **`ANSWER` başlığı hâlâ ham `PROMPT`'u doğrudan okuyabildiğinden** (`PROMPT` kesilmedikçe), `0.3` katsayılı yumuşak itme cezası ana cevap yolunu `abstract` kanala bağımlı hâle getirmeye tek başına yetmemektedir.

| Deney & Koşul | N | Doğrulanmış Doğru | %95 Wilson GA | Ort. Abstract (Unique) | Ort. Toplam Token | Ort. Süre (s) |
|---|---:|---:|---|---:|---:|---:|
| **`v5` `original_text`** | 100 | **79/100 (%79.0)** | [%70.0, %85.8] | 0.00 (0.0) | 1025.79 | 7.089 |
| **`v5` `original_direct`** | 100 | **59/100 (%59.0)** *(58 stop)* | [%49.2, %68.1] | 0.00 (0.0) | 600.94 | 4.158 |
| **`v5` `trained_abstract`** | 100 | **19/100 (%19.0)** | [%12.5, %27.8] | **21.55 (9.72)** | **28.11** | **0.263** |
| **`v5` `trained_direct`** | 100 | **12/100 (%12.0)** | [%7.0, %19.8] | 0.00 (0.0) | 18.42 | 0.184 |

![v5 Accuracy and Interventions](figures/fig1_v5_accuracy_and_interventions.svg)

---

## 1. Eğitim Dinamikleri: Simetrik Counterfactual, Validation ve GRPO

### 1.1 Doğrulama, Smoke ve Tam Eğitim Telemetrisi
- **Birim Testler:** `.venv` **52/52 OK (`4.063 s`)**, `.venv-vllm` **9/9 OK (`0.082 s`)**, `run.py check` PASS, `run.py smoke` **17/17 PASS (`72.5 s`)** (`cf_margin_gap = -0.181`, `cf_state_cos = 0.942`, `cf_state_repulsion = 0.092`, `qwen/qwen3.8-27b` canlı hakem `[10.0, 0.0]` `0.330 s`).
- **Tam Eğitim (`8,712.2 s = 2.42 saat`):** Ortalama GPU kullanımı `%35.3`, tepe VRAM `16,631 / 32,607 MiB`, maksimum güç `484.8 W`, tepe sıcaklık `65°C`. Final `token_rows.pt` 64 kod satırının ikili kosinüs ortalaması **`0.0020`** (`maks = 0.1688`, norm `[1.481, 2.241]`).

| Faz (Tür) | Ort. `ans_loss` | `abs_loss` | `div_loss` | `cf_loss` | `cf_gap` | `cf_state_cos` | `rep_loss` | `tkl` / `tcos` | Trace Uzunluk / Uniq / H | Validation `ok` / Abs |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| **P0 (BN)** | 0.765 | 5.332 | 0.419 | 0.784 | `-0.009` | `0.938` | `0.095` | `2.775 / 0.381` | `27.3 / 21.1 / 6.00 (64/64)` | **`2/10`** · `70.3` tok |
| **P1 (Distill)** | 1.494 | 4.220 | 0.222 | 0.799 | `+0.026` | `0.975` | `0.125` | `3.564 / 0.562` | `70.1 / 35.0 / 5.71 (64/64)` | **`2/10`** · `34.4` tok |
| **P2 (BN)** | 0.292 | 4.226 | 0.167 | 0.745 | `+0.024` | `0.977` | `0.130` | `1.210 / 0.640` | `33.2 / 24.3 / 5.92 (64/64)` | **`2/10`** · `7.9` tok |
| **P3 (Distill)** | 1.253 | 4.016 | 0.137 | 0.753 | `+0.001` | `0.985` | `0.135` | `2.911 / 0.689` | `28.7 / 22.1 / 5.85 (64/64)` | **`4/10`** · `12.7` tok |
| **P4 (GRPO sonrası)** | — | — | — | — | — | — | — | — | — | **`2/10`** · **`17.8` tok** |

![v5 SFT Symmetric CF and Repulsion](figures/fig2_v5_sft_symmetric_cf_and_repulsion.svg)

Tablo iki kritik gerçeği göstermektedir: (1) `v4`'teki `P0/P2` yapay `cf_loss ≈ 0.06` yanılsaması tamamen simetrik ölçümle düzeltildiğinde gerçek `cf_gap ≈ 0.00–0.03` olduğu ortaya çıkmıştır; (2) `cf_state_cos` azaltılmak istenirken eğitim ilerledikçe `0.938 → 0.985`'e yükselmiş, yani `ANSWER`'ın sorudan kestirme okumasını engelleyen ek bir yapısal darboğaz olmadığı sürece yumuşak kosinüs itmesi tek başına ayrımı sağlayamamıştır.

### 1.2 GRPO 200 Adım Yörüngesi (`min_grpo_abstract_tokens=20`, `qwen/qwen3.8-27b`)

| Adım Bloğu | Güncellenen / 40 | Doğru Rollout / 240 | Ort. Abs (Uniq) | Ort. Ödül | Maks. KL | SymPy Skip / Groq OK / Fallback | Judge / GPU (s) |
|---|---:|---:|---:|---:|---:|---|---:|
| Adım 1–40 | **40 / 40** | 36 / 240 (%15.0) | `46.5` (`29.4`) | 2.66 | 0.144 | `12 / 28 / 0` | `11.1 / 235.8` |
| Adım 41–80 | **40 / 40** | 40 / 240 (%16.7) | `46.7` (`29.0`) | 2.51 | 0.153 | `13 / 27 / 0` | `10.4 / 237.5` |
| Adım 81–120 | **40 / 40** | **57 / 240 (%23.8)** | `48.3` (`29.7`) | **3.29** | 0.159 | `17 / 23 / 0` | `8.9 / 242.4` |
| Adım 121–160 | 39 / 40 | 24 / 240 (%10.0) | `46.1` (`29.1`) | 1.96 | **0.214** | `9 / 26 / 5` | `613.9 / 238.8` |
| Adım 161–200 | **40 / 40** | 48 / 240 (%20.0) | `42.6` (`28.0`) | 2.81 | 0.161 | `13 / 10 / 17` | `2486.9 / 227.9` |
| **Toplam (200)** | **199 / 200 (%99.5)** | **205 / 1200 (%17.1)** | **`46.0` (`29.0`)** | **2.65** | **0.214** | **`64 / 114 / 22`** | **`3131.3 / 1182.5`** |

Adım `1–120` boyunca Groq gecikmesi yalnızca **`30.4 s`** (`0.25 s/adım`) iken Adım `150` sonrasında `qwen/qwen3.8-27b` hız/kota sınırına (`4` retry × `30 s`) girildiği için `22` adımda yerel SymPy + diversity + counterfactual (`cf_gain mean = +0.0160`, `%56.2` pozitif) ödülüne düşülerek eğitim kesintisiz ve `199/200` güncellemeyle tamamlanmıştır.

![v5 GRPO 200-Step Trajectory](figures/fig3_v5_grpo_200_trajectory.svg)

---

## 2. Müdahaleler, Gizli Durum Geometrisi ve Gerçek Örnekler

### 2.1 `vllm/interventions`: Sıra/İçerik Hassasiyeti

| Koşul | Doğru / 100 | %95 Wilson GA | Ort. Süre (s) | TA ile Aynı Cevap | Answer-State `cos(·, TA)` | McNemar (`TA` vs Koşul) |
|---|---:|---:|---:|---:|---:|---|
| **`trained_abstract` (orijinal)** | **19 / 100 (%19.0)** | [%12.5, %27.8] | 0.263 | 100 / 100 | `1.0000` | — |
| **`other_question` (donör dizisi)** | 18 / 100 (%18.0) | [%11.7, %26.7] | 0.096 | 78 / 100 | `0.9920` | `(3, 2)`, `p = 1.000` |
| **`shuffled` (karıştırılmış sıra)** | 17 / 100 (%17.0) | [%10.9, %25.5] | 0.096 | 82 / 100 | `0.9946` | `(3, 1)`, `p = 0.625` |
| **`random` (rastgele kodlar)** | 17 / 100 (%17.0) | [%10.9, %25.5] | 0.097 | 79 / 100 | `0.9848` | `(2, 0)`, `p = 0.500` |
| **`repeated` (tek kod tekrarı)** | 16 / 100 (%16.0) | [%10.1, %24.4] | 0.094 | 75 / 100 | `0.9846` | `(4, 1)`, `p = 0.375` |
| **`trained_direct` (`0` abs)** | **12 / 100 (%12.0)** | [%7.0, %19.8] | 0.184 | 27 / 100 | `0.6781` *(ot=-0.110, od=-0.034)* | `(10, 3)`, `p = 0.092` |

Dikkat çekici geometri farkı: `v4`'te `cos(trained_direct, TA) = -0.067` iken `v5`'te `0.6781`'e yükselmiş (`27/100` aynı cevap), ancak müdahale kolları hâlâ `0.985–0.995` bandında toplanmaktadır.

### 2.2 Gerçek `v5` Test Örnekleri (Genişleyen Uzunluk ve Kalıp Alışkanlığı)
Testte kullanılan `2,155` abstract tokenın (`52/64` aktif kod, `H = 4.055 bit`) ilk 6 kodu (`<token_23>` %25.3, `<token_44>` %18.4, `<token_12>` %5.9, `<token_42>` %5.8, `<token_19>` %5.3, `<token_27>` %4.5) özellikle **`<token_23><token_44>`** ikilisi etrafında ritmik düşünme blokları oluşturmaktadır:
- **`test:2283` (`[0, 343/27]` DOĞRU — `TD` `[0, 343]` YANLIŞ):** `48` abs (`18` uniq) · `<token_1><token_58><token_14><token_58><token_12><token_23><token_44><token_29>...<token_14><token_43><token_12><token_3><token_2><token_16><token_60>` → `[0, \frac{343}{27}]`
- **`test:4081` (`36^\circ` DOĞRU — `TD` DOĞRU):** `27` abs (`16` uniq) · `<token_1><token_1><token_14><token_42><token_31><token_20><token_43><token_61><token_2><token_23>...` → `36^\circ`
- **`test:4223` (`24` DOĞRU — `TD` `18` YANLIŞ):** `17` abs (`9` uniq) · `<token_23><token_44><token_23><token_38><token_23><token_37><token_23><token_34>...` → `24`
- **`test:270` (`12` YANLIŞ, Gold `10`):** `38` abs (`14` uniq) · **`test:1182` (`2900` YANLIŞ, Gold `\$3800`):** `37` abs (`13` uniq).

![v4 vs v5 Cross-Version Evolution](figures/fig4_v4_vs_v5_and_cross_version_evolution.svg)

---

## 3. `experiment-v6` İçin Görüşülecek Bilimsel Sonuç

`pilot-002` → `v5` hattında sırasıyla boş-kod çöküşü (`v2`), tek-kod tekelciliği (`v3`), 128-token ping-pong döngüsü (`v4`), simetri/ölçüm kör noktaları ve 12-token şablon sıkışması (`v5`) tek tek çözülüp izole edildi. Geriye **tek bir ana bilimsel soru** kalmıştır:

> *`ANSWER` başlığı soruyu (`PROMPT`) doğrudan gördüğü sürece (`bottleneck=False/True` fark etmeksizin), model cevabı `PROMPT → ANSWER` kestirmesinden türetip `ABSTRACT` bloğunu yalnızca hafif bir yardımcı önyargı (`bias/buffer`) olarak tutabilmektedir (`cf_state_cos = 0.985`, `75–82%` aynı müdahale cevabı).*

Dolayısıyla `v6`'da konuşulacak ana mimari kararlar şunlardır:
1. **`ANSWER` tarafında `PROMPT` görünürlüğünü kısmen/tamamen daraltan bilgi darboğazı** (veya eğitimde `random/other_question` kodlarında yanlış cevaba zorlama / güçlü gizli durum itmesi),
2. **`<token_23><token_44>` tekrar ritmini kıran n-gram cezası ve `verifier.py`'de `\text{C}, \text{E}` düzeltmesi**,
3. **Groq limitine takılmayan GRPO hakem stratejisi**.

---

### Artefakt Envanteri
- **Yapılandırma & Kod:** [config.json](../../../config.json) · [modeling.py](../../../abstract_cot_pilot/modeling.py) · [verifier.py](../../../abstract_cot_pilot/verifier.py) · [runner.py](../../../abstract_cot_pilot/runner.py) · [docs/versions-overview.md](../../../docs/versions-overview.md)
- **Eğitim & Çıkarım Logları:** [smoke.json](../smoke.json) · [training.jsonl](../training.jsonl) · [grpo.jsonl](../grpo.jsonl) · [full/comparison.json](../vllm/full/comparison.json) · [interventions/comparison.json](../vllm/interventions/comparison.json)
- **Doğrulanmış İnceleme Dosyaları:** [full/manual-review.csv](../vllm/full/manual-review.csv) · [interventions/manual-review.csv](../vllm/interventions/manual-review.csv)
