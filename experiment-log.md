# Deney günlüğü

## 2026-12-03 — Bağımsız pilot hazırlandı

- Amaç: Qwen3-4B'de Abstract-CoT warm-up'ını LoRA ve 66 eğitilebilir token satırıyla sınamak.
- Durum: **GPU smoke, eğitim ve 25 soruluk full henüz çalıştırılmadı. Başarı sonucu yok.**
- Ayrım: Tam paper replikasyonu değil; MATH Level 4–5, azaltılmış warm-up ve LoRA. GRPO yok.
- Plan: 1.000 eğitim / 50 validation / 25 sabit test; dört koşul, toplam 100 cevap. İlk beş validation örneği aşama sonlarında ölçülecek.
- Teknik doğrulama: 13 CPU unit/entegrasyon testi geçti. Gerçek, küçük ve rastgele başlatılmış Qwen3 kullanılarak maskenin ilk cevap sınırı, dolaylı bilgi yolu, future leakage, LoRA/66 satır gradient'leri ve adapter kaydetme/yükleme sınandı. Test için pretrained model indirilmedi.
- Yerel test ortamı: PyTorch 2.4.1+cpu, Transformers 4.57.6, PEFT 0.17.1. Hedef CUDA gereksinimleri farklıdır; hedef ortamı GPU smoke doğrulayacak. Eski yerel PyTorch'tan CPU autocast deprecation uyarısı alındı; test hatası değildi.
- Kayıtlar: JSONL ham cevap/trace/süre/GPU; FP32 sınırlı aktivasyon; manual-review CSV; optimizer/RNG içeren checkpoint; kod/config/veri/ortam kimlikleri.
- Yorum: Token kullanımının çeşitlenmesi veya loss'un düşmesi tek başına işe yarar abstract reasoning kanıtı sayılmayacak. Ana kıyas trained abstract ile trained direct; ek kod müdahaleleri ancak full sonrasında.
- Sonraki adım: Ayrı CUDA ortamını kur, unit test ve `check`, ardından `smoke`. PASS sonrası `train`; eğitim bittiğinde `full`.

Yeni deney sonucu eklendiğinde şu kısa standart kullanılır:

```text
Tarih / Çalışma kimliği:
Amaç ve değişiklik:
Komut ve config:
Kod / model / veri sürümü:
Tamamlanan / beklenen:
Süre, token ve GPU özeti:
Doğruluk değerlendirmesi ve gerekçe:
Sınırlamalar / sonraki adım:
Artefakt yolu:
```

## 2026-12-03 — Prompt ve batch taraması

- Kod tokenları `<token_1>` … `<token_64>` oldu; prompttan abstract mekanizma açıklaması çıkarıldı. Begin ayıracı koddan ekleniyor.
- Smoke: tek örnekte iki temel güncelleme + batch 1/2/4 sentetik maksimum uzunluk taraması. GPU taraması burada çalıştırılmadı.
- Eğitim gerçek padded microbatch destekliyor; örnek başına loss ortalaması ve varsayılan 8 örneklik effective batch korunuyor.
- Öneri: yalnız ölçülmüş ve %15 VRAM payı bırakan adaylar; train komutu batch-profile.json üzerinden seçiyor. Full değerlendirme batch=1 kalıyor.

- Son CPU doğrulaması: 14 test PASS; padded batch loss eşitliği ve OOM/VRAM payına göre öneri seçimi dahil. GPU taraması henüz çalıştırılmadı.

## 2026-12-03 — Inference, birleşik model ve EEG

- Ayrı infer.py: adapter veya birleşik model; abstract/direct/both; özel soru/JSON veya sabit üç soru; resume; ham cevap ve çıktılar envanteri.
- export_model.py: LoRA + 66 satırı standart HF ağırlıklarına birleştirme; geçici hedef, provenance/hash listesi. GPU export bu makinede çalıştırılmadı.
- CPU: 16 test PASS; inference resume/envanter/elle karar koruma ve gerçek küçük Qwen3 modelini birleştirip HF olarak yeniden yükleme dahil.
- EEG skill kaynakları repoya ve kişisel skill klasörüne konuldu. README Türkçe karakterleri onarıldı.

## 2026-12-03 — vLLM varsayılanı ve ölçüm düzeltmeleri

- infer.py varsayılan vLLM; dört koşullu vLLM smoke/full; HF referansı --backend hf ile korunur. Eğitim HF olarak kalır.
- 0.11.2 API sürümü sabitlendi; ayrı WSL ortamı. GPU’da vLLM ve HF model kopyası aynı anda tutulmaz.
- Üretim zamanlayıcısı içinde aktivasyon hook/CPU aktarımı yok. Tanı sonradan ayrı süreçte, kaydedilen dizilerin HF replay’i; native vLLM aktivasyonu değil.
- Seçili konumlarda head loss/gradient eşitliği, stop hedefi, IO/timing ve streaming protokolü test edildi. CPU 24 test PASS; gerçek CUDA/vLLM smoke bu makinede çalıştırılmadı.
- Yeni output pilot-002. Supervise_end true yerel hedef değişikliği; loss ağırlıkları aynı. Gemini kararları docs/review-20261203.md içinde.

## 2026-12-03 — İkinci inceleme

- Eski PowerShell infer örneğine --backend hf eklendi; export/WSL sırası netleştirildi.
- vLLM interventions aynı backend, kaynak full kimliği/hash bağlamı ve ayrı ortak hazırlık maliyetiyle eklendi.
- Görünmeyen durma tokenında geçerli sonlanma; gözlenmeyen TTFT null. Tanı dosya indeksleri sabit.
- CPU 26 test PASS; gerçek GPU/vLLM smoke henüz çalıştırılmadı. Loss ağırlıkları ve eğitim bütçesi aynı.

## 2026-12-03 — Döngüsel donör seçimi

- other_question artık sabit test sırasına göre sonraki boş olmayan başka soruyu kullanır; sözlük/cevap tamamlanma sırasından bağımsızdır.
- Tüm kaynaklar doluyken eşleme öz-donörsüz ve bire birdir; boş kaynaklarda tekrara izin verilir ve donor_id tutulur.
- CPU 28 test PASS: döngüsel eşleme ve boş/yeniden sıralanmış kaynak kontrolü. GPU deneyi çalıştırılmadı.

## 2026-12-03 — İlk eğitim checkpoint hatası

- Hedef GPU koşusunda ilk 25 update sonrası checkpoint() eksik save_adapter import’u nedeniyle durdu. Önceki smoke yalnız adapter helper’ını sınadığı için wrapper hatasını yakalamamıştı.
- Import düzeltildi. Smoke artık izole smoke klasöründe aynı optimizer/RNG/latest checkpoint yolunu çalıştırır. Küçük Qwen3 CPU testi gerçek wrapper ve weights_only optimizer/RNG yüklemesini doğrular.
- CPU 28 test PASS. İlk başarısız kayıttan önceki 200 örneğin güncellemeleri diske ulaşmadı; kaynak veri/trace/loglar korunur. Kod değişikliği nedeniyle smoke yeniden alınmalı.

## 2026-12-03 — Eğitim döngüsü uçtan uca denetlendi

- Rastgele küçük Qwen3 üzerinde gerçek LoRA/token ağırlıkları, forward/backward, dört warm-up aşaması, gerçek trace üretimi, validation ve optimizer/RNG checkpoint yükleme CPU’da çalıştırıldı. Ortam kapısı/veri hazırlığı ve modelin CPU seçimi test fixture ile sağlandı; CUDA veya gerçek benchmark eğitimi yapılmadı.
- İlk checkpoint sonrası bilinçli kesinti oluşturuldu. Resume cursor’dan devam etti; dört aşama ve dört validation tamamlandı. Tamamlanmış eğitim tekrar çağrıldığında model yeniden yüklenmedi.
- 29 CPU test PASS. Yeni runtime değişikliği yok; mevcut eğitim/checkpoint kod hash’i korunuyor.

## 2026-12-03 — `experiment-v2` ve Planlanan `v3` Notları

- `experiment-v2`: `BEGIN` segment izolasyonu, dengeli warm-up kaybı (`balance_losses=true`, `abstract_loss_weight=0.25`), SymPy tabanlı matematiksel eşdeğerlik doğrulayıcısı (`verifier.py`) ve kısıtlı on-policy GRPO RL (`grpo.py`) eklendi.
- **Planlanan `v3` Geliştirmesi (Kullanıcı Talebi):** GRPO ödül fonksiyonunun ikili `0/1` doğrulama (`SKIP` seyrekliği) yerine, kullanıcının sağlayacağı API anahtarıyla harici bir hakem LLM'e (`0–10` arası sürekli rubrik puanı) bağlanması planlanmaktadır. Böylece her adımda grup içi standart sapma (`std > 0`) elde edilip daha yoğun RL gradyan sinyali üretilmesi hedeflenecektir.

## 2026-12-04 — `experiment-v3` Tamamlandı (`abstract-cot-qwen3-4b-v3`)

- Amaç ve değişiklik: Tek-kod tekelciliği ve GRPO KL patlamasına karşı 5 değişiklik uygulandı: (1) 65-token kısıtlı abstract CE + batch marjinal entropi yük dengeleme (`codebook_balance_weight=0.5`, `codebook_label_smoothing=0.05`), (2) abstract üretiminde `abstract_repetition_penalty=1.25`, (3) `cot_anchor_weight=0.15`, (4) düşük LR + yüksek KL (`lora_lr=3e-5`, `grpo_lora_lr=3e-6`, `grpo_kl_coef=0.04`), (5) Groq `openai/gpt-oss-120b` hibrit 0–10 hakem + API sürelerinin GPU/çıkarım süresinden tam izolasyonu.
- Test ve doğrulama: CPU/canlı API (`45/45 PASS`), vLLM (`12/12 PASS`), GPU `smoke` (`70.71 s`, 16/16 kontrol PASS), GPU `train` (`2494.04 s`: warm-up `6.84 dk` + GRPO `1074.63 s` [`583.55 s` judge_seconds / `491.07 s` train_compute_seconds]), `export_model.py`, `vllm_run.py smoke` (`12/12`), `vllm_run.py full` (`100/100`), Groq `openai/gpt-oss-120b` çapraz değerlendirmesi (`99/100` SymPy ile mutabık) ve `vllm_run.py interventions` (`100/100`).
- Bulgular: Warm-up Faz 5 entropisi `v2`'deki `0.72/6.00 bit`'ten `5.89/6.00 bit`'e (`64/64` aktif kod) çıktı; GRPO güncelleme oranı `%21.7`'den `%46.7`'ye (`84/180`, `180/180` sıfır retry), `max_kl` `16.79`'dan `0.281`'e düzeldi. Test doğruluğu: `original_text` `%80.0` (`20/25`), `original_direct` `%68.0` stop / `%72.0` pre-cap (`18/25`), `trained_abstract` `%24.0` (`6/25`, `112.96` abs / `23.24` uniq, `53/64` test sözlüğü, `0.880 s`), `trained_direct` `%12.0` (`3/25`, `5.48` tok, `0.095 s`). Nedensel müdahaleler: `repeated = %12.0 (3/25)`, `shuffled = %20.0 (5/25)`, `random = %28.0 (7/25)`, `other_question = %28.0 (7/25)`. Tek kod tekrarı performansı öldürürken yüksek-entropili kod dizileri latent hesaplama tamponu olarak doğruluğu 2× artırmıştır; ancak sıra-bağımlı semantik kodlama henüz oluşmamıştır.
- Artefakt yolu: `experiments/abstract-cot-qwen3-4b-v3/report/abstract_cot_v3_report.md`, `.html`, `.pdf` ve `report/figures/*.svg`.

## 2026-12-04 — `experiment-v4` Tamamlandı (`abstract-cot-qwen3-4b-v4`)

- Amaç ve değişiklik: 3,800 train / 100 val / 100 test Level 4–5 ölçeğinde `lora_rank=32`, counterfactual margin loss (`0.4`, `margin=0.75`), 8-update GPU mikro-ablasyonu ile seçilmiş Teacher logit KL (`0.2`) + hidden cosine alignment (`0.1`), `abstract_frequency_penalty=0.25`, ve SymPy-öncelikli `qwen/qwen3.8-27b` (`cf_weight=1.0`, `300` GRPO, `group_size=6`) uygulandı.
- Test ve doğrulama: CPU/canlı API (`50/50 PASS`), vLLM (`12/12 PASS`), GPU `smoke` (`73.1 s`, `17/17 PASS`), GPU `train` (`7567.9 s` = `2.10 saat`: 6 warm-up fazı `480` güncelleme + `300` GRPO adımı [`297/300` güncelleme, `104` adım yerel SymPy ile Groq atlandı, `84.8 s` judge / `1509.2 s` GPU, `max_kl=0.2241`]), `export_model.py`, `vllm_run.py smoke` (`12/12`), `full` (`400`), `interventions` (`400`) ve tüm 400 `full` yanıtın Groq `openai/gpt-oss-20b` çapraz denetimi.
- Bulgular (Groq + Tam İnceleme ile Doğrulanmış): `original_text` `%79.0` (`79/100`, `7.100 s`), `original_direct` `%59.0` (`59/100`, `4.165 s`), `trained_abstract` **`%19.0`** (`19/100`, `0.198 s`, `11.96` abs / `10.49` uniq, `35/64` sözlük, `0` boş, `0` 128-taşma), `trained_direct` **`%24.0`** (`24/100`, `1.353 s`, `188.96` tok — `18` tanesi `\boxed{}` koymayan düzyazı CoT cevabı). Nedensel müdahaleler: `shuffled %18.0` (`3-2`), `other_question %17.0` (`2-0`), `random %16.0` (`3-0`), `repeated %14.0` (`5-0`, `p=0.0625`). `v4` boş çökmeyi ve 128-token döngüsünü tamamen bitirip `TA`'nın müdahalelere karşı ilk kez kayıpsız/üstün kalmasını sağlamış; ancak `compute_v4_aux_loss` içindeki asimetrik `bad_batch(..., False)` bug'ı (`cos=0.988–0.998`) ve `freq_pen=0.25` nedeniyle diziler `12`-tokende kesilmiştir.
- Artefakt yolu: `experiments/abstract-cot-qwen3-4b-v4/report/abstract_cot_v4_report.md`, `.html`, `.pdf` ve `report/figures/*.svg`.

## 2026-12-04 — `experiment-v5` Tamamlandı (`abstract-cot-qwen3-4b-v5`)

- Amaç ve değişiklik: `v4`'teki iki kök hata ve regex kaçaklarını gidermek için (1) `verifier.py` derece/şıklı/içi-içe-kök/aralık/düzyazı tamiri (`398/400`), (2) `compute_v4_aux_loss` içinde eşit `CoT`'suz simetrik counterfactual (`0.6`) + donör hidden-state itmesi (`cf_state_repulsion_weight=0.3`), (3) `freq_pen=0.08`, `rep_pen=1.08`, eğitimde `min_warmup=16 / min_grpo=20` (testte serbest) ve `2,600` train / `4` faz / `200` GRPO uygulandı.
- Test ve doğrulama: CPU (`52/52 PASS`), vLLM (`9/9 PASS`), GPU `smoke` (`72.5 s`, `17/17 PASS`), GPU `train` (`8,712.2 s = 2.42 saat`; `199/200` GRPO güncellemesi [`64` SymPy skip / `114` Groq OK / `22` fallback], `max_kl=0.2144`, `judge_sec=3131.3 s` / `gpu_sec=1182.5 s`), `export_model.py`, `vllm smoke/full/interventions` (`400 + 400 = 800` yanıt) ve tamamlanmış denetim.
- Bulgular: `original_text` `%79.0` (`79/100`), `original_direct` `%59.0` (`59/100`), `trained_abstract` **`%19.0`** (`19/100`, `0.263 s`, **`21.55` abs / `9.72` uniq, `52/64` kod, `H=4.055 bit`**, `0` boş / `0` taşma), `trained_direct` **`%12.0`** (`12/100`, `0.184 s`, `18.42` tok; McNemar `p=0.092`). Validation `2–4/10` çözerek ilk kez `0/10`'u kırdı. Ancak müdahalelerde (`other_q %18`, `shuffled %17`, `random %17`, `repeated %16`) ve simetrik SFT ölçümünde (`cf_gap ≈ 0`, `cf_state_cos = 0.94→0.985`) `PROMPT` görünürlüğünün modeli tam semantik ayrıma zorlamaya hâlâ direndiği kanıtlandı.
- Artefakt yolu: `experiments/abstract-cot-qwen3-4b-v5/report/abstract_cot_v5_report.md`, `.html`, `.pdf` ve `report/figures/*.svg`.

## 2026-12-04 — `experiment-v6` Tamamlandı (`abstract-cot-qwen3-4b-v6`)

- Amaç ve değişiklik: `N=480/50` 4-kollu ön-ablasyondan (`Arm A/B/C/B2`) seçilen tek-yönlü (`p_good.detach()`) answer-logit counterfactual KL (`answer_logit_cf_weight=0.5, kl_target=0.6`), `abstract_presence_penalty=0.15`, eğitimde `abstract_no_repeat_ngram_size=3`, `\text{C}, \text{E}` `verifier` tamiri ve sıkıştırılmış (`~360` tok) Pure-LLM GRPO (`openai/gpt-oss-120b`, `grpo_pure_llm_judge=true`) uygulandı.
- Test ve doğrulama: CPU (`54/54 PASS`), vLLM (`9/9 PASS`), GPU `smoke` (`17/17 PASS`), GPU `train` (`4,884.9 s = 1.36 saat`; `200/200 (%100.0)` GRPO güncellemesi [`199/200` canlı Groq judge, `141.4 s` API / `991.6 s` GPU, `max_kl=0.2088`]), `export_model.py`, `vllm smoke/full/interventions` (`400 + 400 = 800` yanıt) ve tamamının bağımsız Groq `openai/gpt-oss-20b` çapraz denetimi (`796/800 = %99.5` mutabık, `0` kaçırılan doğru, `4/4` SymPy=True fark doğrulandı).
- Bulgular: `original_text` `%79.0` (`79/100`), `original_direct` `%59.0` (`59/100`), `trained_abstract` **`%16.0`** (`16/100`, `0.226 s`, `15.65` abs / `10.07` uniq, **`48/64` kod, `H=4.328 bit`** — en dengeli test sözlüğü, top-2 `%27.3`, `0` boş / `0` taşma), `trained_direct` **`%8.0`** (`8/100`, `0.114 s`, `7.95` tok; McNemar `p=0.057`). Müdahaleler: `random %15`, `shuffled %14`, `other_question %14`, `repeated %13` (`73–87/100` aynı cevap, `cos=0.974–0.992`). Pure-LLM GRPO altyapısı tam çözüldü; ancak `presence_penalty=0.15` vLLM dizilerini kısalttı (`21.6 → 15.65`), `vLLM 0.11.2` `3`-gram maskesi almadığından tekrar blokları çıkarımda kaldı ve `PROMPT` açıkken `sym_kl` `0.21 → 0.07`'ye düşerek `v7`'deki stokastik `PROMPT` darboğazının zorunlu olduğunu kanıtladı.
- Artefakt yolu: `experiments/abstract-cot-qwen3-4b-v6/report/abstract_cot_v6_report.md`, `.html`, `.pdf` ve `report/figures/*.svg`.

## 2026-12-04 — `experiment-v6.5` Teşhis Koşusu Tamamlandı (`abstract-cot-qwen3-4b-v6.5`)

- Amaç ve değişiklik: Yeni eğitim yapmadan mevcut `v6/exported-model` ve baz `Qwen/Qwen3-4B` üzerinde `vLLM 0.11.2` (`concurrency=1`) ile `trained_text`, `original_direct_2048` (`budget=2048`), `*_direct_strict`, `trained_abstract_no_pp` (`presence_penalty=0.0`) ve `oq/rp` ölçüldü (`700/700` SymPy + Groq `gpt-oss-20b`/`gpt-oss-120b` %98.57 mutabakat).
- Bulgular: `trained_text` **`36/100 (%36.0)`** (`506.3` tok) ile baz `original_text %79.0`'a göre **`-43` puan** çöktü (`p < 1e-10`; `21/100` soruda kısa cevaba düşüş, uzunlarda `35/79` başarı) — `v6` eğitiminin genel CoT muhakemesini bozduğunu kanıtladı. `original_direct_2048` **`68/100 (%68.0)`** ile `1024` limitindeki `%59.0`'a göre `+9` puan arttı (`cap 23 → 7`, `p = 0.0039`). `trained_abstract_no_pp` `%17.0` (`16.80` abs, `oq %15 [77/100=TA]`, `rp %14 [54/100=TA]`), `trained_direct_strict` `%12.0` (`8.2` tok), `original_direct_strict` `%62.0` (`645.4` tok) oldu.
- Artefakt yolu: `experiments/abstract-cot-qwen3-4b-v6.5/report/abstract_cot_v6_5_report.md`, `.html`, `.pdf` ve `report/figures/fig1_v6_5_diagnostics.svg`.

## 2026-12-04 — `experiment-v7` Tamamlandı (`abstract-cot-qwen3-4b-v7`)

- Amaç ve değişiklik: `5` kollu ön-ablasyon + `2` kollu Seçenek A doğrulaması sonrasında `cot_anchor_mode="self_kl"` (SFT `1.0` + GRPO `0.75`), `answer_prompt_mask_mode="numbers"`, `bad_code_unlikelihood_weight=0.35`, `max_answer_tokens=2048`, `presence_penalty=0.0`, `no_repeat_ngram_size=0`, `grpo_causal_gate_min_gain=0.15` ve standart `5.` koşul `trained_text` ile tam `2,600` train / `200` Pure-LLM GRPO (`openai/gpt-oss-120b`) çalıştırıldı.
- Test ve doğrulama: CPU (`59/59 PASS`), vLLM (`8/8 PASS`), GPU `smoke` (`17/17 PASS`), GPU `train` (`8,931.4 s = 2.48 saat`, `199/200` GRPO, `judge=140.1 s / gpu=1,848.1 s`), `export_model.py`, `vllm full` (`500`) + `interventions` (`400`) + maskeli `HF` (`500`).
- Bulgular: `original_text` `%79.0`, `original_direct` `%68.0`, **`trained_text` `%71.0` (`1,060.2` tok — `v6.5 %36.0`'dan +35 puan kurtuluş)**, **`trained_direct` `%70.0` (`822.6` tok — `v6 %8.0`'dan +62 puan)**, `trained_abstract` `%7.0` (`vLLM`, `123.94` abs, `64/64` sözlük, `H=4.849 bit`) / `%1.0` (`masked HF`). Kopya kırıldı (`same_to_TA: oq=%0, random=%0, repeated=%4, shuffled=%7`, `GRPO cf_gain_mean=+1.4803`); ancak `GRPO max_kl=59.32` sıçraması ve `91/100` soruda `128` taşması (`cap128=91`) `TA` skorunu düşürdü.
- Artefakt yolu: `experiments/abstract-cot-qwen3-4b-v7/report/abstract_cot_v7_report.md`, `.html`, `.pdf` ve `report/figures/*.svg`.





## 2026-12-05 — Proje röntgeni ve v7 main birleşimi

- experiment-v7 (`63118cc`) main ile birleştirildi; genel EEG değişiklikleri ayrı committe korundu.
- Pilot-002 → v7 için teknik/sezgisel, aynı 16 bölümlü PDF raporlar ve denetlenebilir veri paketi oluşturuldu.
- 4.400 vLLM cevabının kayıt/etiket kökeni çıkarıldı; 500 maskeli HF kayıt ayrıca kontrol edildi. Bütün yanıtların bu turda elle yeniden notlandırıldığı iddia edilmedi.
- Günlüklerden metrikler yeniden hesaplandı; gerçek aynı-soru örnekleri ve altı grafik eklendi.
- V7’de metinsel becerinin toparlanması ile abstract kanalın yararlı olması ayrıldı; sayı maskesinin dolaylı yolları ve RL politikası uyumsuzluğu raporlandı.
- Yeni GPU koşusu açılmadı, deney kodu değiştirilmedi. CPU testlerinde Windows açık dosya temizliği ERROR’ları saklandı; bağımsız küçük maske kontrolü geçti.
- Çıktılar: `output/pdf/` ve `reports/project-xray-20261205/`.


## 2026-12-05 — V8 protokol onarımı (henüz GPU sonucu yok)

Tam hakem kanıtı, istek/yanıt arşivi, HF-only ana koşullar, maskeli eval importu,
GRPO örnekleme/puanlama eşliği, referans cache ve kararlılık tanısı eklendi.
V7 kayıp ağırlıkları korunuyor; kararlılık için yeni eğitim kaybı eklenmedi.
GPU eğitimini kullanıcı çalıştıracak. Ayrıntı: docs/experiment-v8.md.

Doğrulama: 6/6 yeni CPU regresyon testi ve Python AST sözdizimi kontrolü geçti; GPU smoke bekleniyor.
