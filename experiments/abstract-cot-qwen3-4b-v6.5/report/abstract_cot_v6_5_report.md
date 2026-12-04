# Abstract-CoT Qwen3-4B `experiment-v6.5`: Teşhis Deneyi Değerlendirme Raporu (`trained_text`, Bütçe `2048`, `presence_penalty=0`)

**Deney Kimliği:** `abstract-cot-qwen3-4b-v6.5` (Dal: `experiment-v6.5` — Yeni eğitim yok; `experiment-v6` `exported-model` ve baz `Qwen/Qwen3-4B` üzerinde `vLLM 0.11.2`, `concurrency=1`, aynı `100` `test.json` sorusu)

**Tarih:** 2026-12-04

**Bağımsız Çapraz Denetim:** `SymPy` + Groq (`openai/gpt-oss-20b` ilk `510` satır + günlük 200k TPD kotası sonrası `openai/gpt-oss-120b` kalan `190` satır = **`700/700`**, mutabakat **`690/700 = %98.57`**, 10 farkın tamamı manuel doğrulandı)

---

## 1. Amaç ve Test Edilen Sorular

`experiment-v6` sonrasında ortaya çıkan üç temel soruyu yeni bir eğitime girmeden doğrudan veriyle yanıtlamak için `7` izole koşul koşturuldu:
1. **`trained_text` (`TEXT` CoT istemi, `budget=4096`):** `trained_direct`'in `%8`'e düşüşü yalnızca `DIRECT`/`ABSTRACT` istem çakışmasından mı kaynaklanıyor, yoksa LoRA + GRPO eğitimi modelin **genel matematiksel akıl yürütme yapısını** gerçekten aşındırıyor mu?
2. **`original_direct_2048` (`DIRECT` istemi, `budget=2048`) ve `*_direct_strict` (`Output ONLY the final answer...`, `budget=2048`):** `original_direct`'te `max_answer_tokens` limitini `1024 → 2048` yapmanın saf etkisi nedir ve daha sıkı bir doğrudan istem baz modelde CoT yazımını durduruyor mu?
3. **`trained_abstract_no_pp` (`presence_penalty=0.0`) + `other_question` / `repeated`:** `v6`'daki `15.65` abstract uzunluğu vLLM `presence_penalty=0.15`'ten mi yoksa eğitilmiş politika dağılımından mı kaynaklanıyor?

---

## 2. Doğrulanmış Sonuçlar Tablosu (`N = 100`)

| Koşul | Model | Doğrulanmış Doğru | %95 Wilson GA | `stop` / `cap` | Ort. Abs (Uniq) | Ort. Ans Token | Ort. Süre (s) | Referans Kıyas (McNemar) |
|---|---|---:|---|---:|---:|---:|---:|---|
| **`v6` `original_text` (ref)** | Baz | **79/100 (%79.0)** | [%70.0, %85.8] | 98 / 2 | 0.00 | 1025.8 | 7.206 | — |
| **`v6.5` `original_direct_2048`** | Baz | **68/100 (%68.0)** | [%58.3, %76.3] | **93 / 7** | 0.00 | 740.6 | 5.223 | vs `OD 1024`: **`(+9, -0), p=0.0039`** |
| **`v6.5` `original_direct_strict`** | Baz | **62/100 (%62.0)** | [%52.2, %70.9] | 95 / 5 | 0.00 | 645.4 | 4.550 | vs `OD 1024`: `(11, 8), p=0.648` |
| **`v6` `original_direct` (ref)** | Baz | **59/100 (%59.0)** | [%49.2, %68.1] | 77 / 23 | 0.00 | 600.9 | 4.245 | — |
| **`v6.5` `trained_text`** | **`v6`** | **36/100 (%36.0)** | [%27.3, %45.8] | 93 / 7 | 0.00 | **506.3** | 3.631 | vs `OT`: **`(+2, -45), p<1e-10`** |
| **`v6.5` `trained_abstract_no_pp`** | **`v6`** | **17/100 (%17.0)** | [%10.9, %25.5] | 100 / 0 | **16.80 (9.18)** | 5.5 | 0.232 | vs `v6 TA`: `(2, 1), p=1.000` |
| **`v6.5` `ta_no_pp_other_question`** | **`v6`** | 15/100 (%15.0) | [%9.3, %23.3] | 100 / 0 | 16.80 (7.72) | 5.6 | 0.098 | `sameTA=77/100`, `p=0.625` |
| **`v6.5` `ta_no_pp_repeated`** | **`v6`** | 14/100 (%14.0) | [%8.5, %22.1] | 100 / 0 | 16.80 (1.00) | 6.0 | 0.100 | `sameTA=54/100`, `p=0.508` |
| **`v6.5` `trained_direct_strict`** | **`v6`** | **12/100 (%12.0)** | [%7.0, %19.8] | 100 / 0 | 0.00 | **8.2** | 0.115 | vs `v6 TD`: `(6, 2), p=0.289` |

![v6.5 Diagnostics Chart](figures/fig1_v6_5_diagnostics.svg)

---

## 3. Kesinleşen 4 Bilimsel Bulgu (Ve `v7` İçin Çıkarımlar)

1. **Kritik Keşif — Eğitim Genel CoT Muhakemesini Ağır Biçimde Bozmaktadır (`%79.0 → %36.0`, `-43` Puan):**
   - `trained_text` sorunun **`21/100`** tanesinde `TEXT` istemine rağmen `≤ 30` tokenlik kısa tahmine çöktü (`1/21` doğru).
   - Uzun CoT yazdığı **`79/100`** soruda dahi doğruluğu yalnızca **`35/79` (`%44.3`)** düzeyinde kaldı (baz `original_text`'te `79/98` idi); ayrıca 4 doğru cevapta `\boxed{}` koymayı bıraktı (`test:4223`, `test:2611`, `test:2096`, `test:265`).
   - **Kök Neden:** SFT'de `cot_anchor_weight = 0.15`, `8` farklı abstract/CF/KL kaybının ve `rank=32` LoRA güncellemesinin karşısında çok zayıf kalmakta; üstelik **`200` adımlık GRPO evresinde hiç CoT/KL-reference anchor bulunmamaktadır.** Yani model sözel akıl yürütme devrelerini ("kendi iç yapısını") unutmaktadır.
2. **`max_answer_tokens = 2048` Limit Aşımını Anlamlı Ölçüde Çözdü (`%59 → %68`, `p = 0.0039`):**
   - Sadece limitin `1024 → 2048` artırılmasıyla limit kesintisi **`23 → 7`** soruya düştü; `0` soru kaybedilip **`+9` net soru kazanıldı**.
   - Baz modelin `STRICT_DIRECT` (*"ara adım yazma"*) isteminde bile `645.4` tok çözmeye devam etmesi, eğitilmiş modelin neden `8.2` tok (`%12`) kaldığının **hem `DIRECT`/`ABSTRACT` istem çakışması hem LoRA muhakeme bozulması** birleşiminden doğduğunu gösterir.
3. **`presence_penalty = 0.0` Uzunluğu Yalnızca `15.65 → 16.80`'e Taşıdı:**
   - Çıkarımdan cezayı silmek `TA`'yı `%16 → %17`, ortalama uzunluğu `15.65 → 16.80` (`47/64` kod, `H = 4.172 bit`), `other_question` eşleşmesini `77/100` yaptı; yani kısa kalma eğilimi çıkarım penaltısından çok SFT+GRPO eğitim dağılımından gelmektedir.
4. **Groq Çapraz Denetim Notu:** `SymPy` ile mutabakat `690/700 (%98.57)`. `trained_text`'teki `4` kutusuz doğru ile `original_direct_strict test:895` (`\boxed{7\ 9\ 12\ 13}`) manuel olarak [manual-review.csv](../vllm/trained_text/manual-review.csv) dosyalarına işlendi.

---

## 4. `experiment-v7` İçin Doğrudan Eylem Planı (Konuşulacak Tasarım)

`v6.5` sayesinde artık tek değil **iki ayrı kök problemi** aynı anda çözmemiz gerektiği netleşti:
1. **Modelin Genel Muhakeme / İç Yapısını Koruma (`%79 → %36` Çöküşünü Önleme):**
   - `cot_anchor_weight`'i güçlendirmek (`0.15 → 0.5–1.0`) VE **GRPO adımlarında da SFT/CoT replay anchor** veya LoRA kapsama sınırlaması (`rank` / yalnız hedef modüller / güçlü `KL` veya `CoT` karma adımları) eklemek; ek olarak **`trained_text`'i kalıcı değerlendirme metriği** olarak izlemek.
   - `max_answer_tokens`'u `2048`'e yükseltmek (baz/trained direct kıyasını temizlemek).
2. **Kopya Çekmeyi (`PROMPT → ANSWER`) Durduran Ama Öğrenmeyi Öldürmeyen Özgün Mekanizma:**
   - Önceki önerilerimiz olan **Sayısal/Sembolik İskelet Maskeleme (`ANSWER`'dan sayı/denklemleri gizleme)** ve **Bozuk Kodda Cezalı Belirsizlik + GRPO Gerçek Müdahale Kapısı** mekanizmalarını `v6.5`'teki bu koruma ayarıyla birleştirip küçük ablasyonla doğrulamak.

---

### Artefakt Envanteri
- **Koşul Çıktıları & Manuel İnceleme:** `experiments/abstract-cot-qwen3-4b-v6.5/vllm/` altındaki `original_direct_2048`, `original_direct_strict`, `trained_text`, `trained_direct_strict`, `trained_abstract_no_pp`, `ta_no_pp_other_question`, `ta_no_pp_repeated`
- **Çapraz Denetim & Grafik:** [groq_eval.jsonl](../vllm/groq_eval.jsonl) · [fig1_v6_5_diagnostics.svg](figures/fig1_v6_5_diagnostics.svg)
