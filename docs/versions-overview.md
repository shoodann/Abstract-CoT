# Abstract-CoT Qwen3-4B: Sürümler Arası Özet ve Bilimsel İlerleme Notları

Bu belge, `Qwen/Qwen3-4B` üzerinde `MATH-lighteval` (Level 4–5) veri setiyle yürütülen ardışık deney sürümlerinin temel farklarını, hipotezlerini ve ölçülen sonuçlarını kısa ve öz biçimde takip etmek için tutulmaktadır.

| Sürüm / Dal | Eğitim Verisi / Test | Temel Değişiklikler | `trained_abstract` Doğruluk & Token | `trained_direct` Doğruluk | Başlıca Bilimsel Bulgu |
|---|---|---|---:|---:|---|
| **`pilot-002`** (`main`) | 1000 / 25 | İlk baseline warm-up (`4` faz, `lora_rank=16`, `lr=1e-4`), GRPO yok | `7/25 (%28.0)` · `0.00 abs` / `5.68 tok` (`0.109 s`) | `3/25 (%12.0)` · `4.92 tok` | **Boş-abstract çökmesi:** Model `25/25` soruda `<token_k>` atlayıp doğrudan tahmin üretti. |
| **`experiment-v2`** (`main` merge) | 1000 / 25 | `BEGIN` segment izolasyonu, `balance_losses` (`0.25`), `SymPy verifier`, 180 GRPO (ikili `0/1` ödül, `kl_coef=0.02`, `grpo_lora_lr=2e-5`) | `3/25 (%12.0)` · `127.24 abs` (`1.0` uniq) (`0.969 s`) | `4/25 (%16.0)` · `48.84 tok` (3 CoT sızıntısı) | **Tek-kod tekelciliği:** Boş çökme %100 çözüldü ama tüm sorular `<token_1> × 128` kilitlendi; GRPO %78.3 `SKIP` + Adım 174 `KL=16.79` patlaması. |
| **`experiment-v3`** (`main` merge `8256b85`) | 1000 / 25 | 65-token kısıtlı CE + batch-entropi yük dengeleme (`0.5`), `rep_penalty=1.25`, `cot_anchor=0.15`, `grpo_lora_lr=3e-6`, `kl_coef=0.04`, Groq `openai/gpt-oss-120b` hibrit 0–10 hakem | **`6/25 (%24.0)`** · **`112.96 abs` (`23.24` uniq, `53/64` kod)** (`0.880 s`) | `3/25 (%12.0)` · `5.48 tok` (`0.095 s`) | **Çöküş kırıldı ama filler-compute kaldı:** Faz 5 `H=5.89 bit`, GRPO `%46.7` update / `max_kl=0.281`. Ancak `interventions`: `repeated=%12`, `shuffled=%20`, `random=%28`, `other_question=%28`. Çeşitlilik 2× artırdı ama diziler henüz sıraya/soruya özgü semantik değil. |
| **`experiment-v4`** *(tasarlanıyor)* | `3800` / `100` (Level 4–5) | **Bilgi-taşıma zorlaması:** Counterfactual (`shuffled/donor`) marj kaybı, Teacher-CoT cevap lojit KL (ve smoke ile ölçülen opsiyonel hidden-state testi), `no_repeat_ngram_size=4`, GRPO `max_abs=96` + `lora_rank=32` + SymPy-öncelikli akıllı Groq (`qwen/qwen3.8-27b`) | *Çalıştırılacak* | *Çalıştırılacak* | Hedef: `trained_abstract` doğruluğunun **`random` ve `other_question` müdahalelerini istatistiksel olarak ($p < 0.05$) geçmesi** ve soruya özgü semantik kodlamanın başlaması. |
| **`experiment-v5`** *(v4 sonrası)* | `v4` analizine göre | `v4` tam test + müdahale + hata otopsisi sonrası belirlenecek ikinci gece iterasyonu | *Planlanıyor* | *Planlanıyor* | — |

---

## Sürüm Geçiş Kuralları
- Her deney kendi dalında (`experiment-vN`) yürütülür, tüm testler + full/interventions + rapor tamamlanıp push edildikten sonra `main`'e merge edilip bir sonraki dal `main`'den açılır.
- API doğrulama ve hakem süreleri (`judge_seconds`) her zaman eğitim/çıkarım GPU sürelerinden ayrı raporlanır.
- Yeni deneylerde her eklenen loss / ödül mekanizması önce CPU unit testleri ve GPU `smoke` üzerinde test edilir, ardından tam koşu başlatılır.
