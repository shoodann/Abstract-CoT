# Abstract-CoT â€” Qwen3-4B LoRA pilotu

Bu baÄŸÄ±msÄ±z proje, **Abstract-CoT warm-up mekanizmasÄ±nÄ±n kÃ¼Ã§Ã¼k bir LoRA deneyiyle Ã¶ÄŸrenilip Ã¶ÄŸrenilemediÄŸini** sÄ±nar. LatentMAS koduna veya ortamÄ±na baÄŸlÄ± deÄŸildir. HenÃ¼z bu projeyle Qwen3-4B eÄŸitimi ya da baÅŸarÄ± Ã¶lÃ§Ã¼mÃ¼ yapÄ±lmadÄ±; hazÄ±rlanan kod ve CPU testleri, 5090 Ã¼zerinde yapÄ±lacak GPU smoke testinden ayrÄ±dÄ±r.

## Ne deniyoruz?

Modelin mevcut aÄŸÄ±rlÄ±klarÄ± dondurulur. Yedi attention/MLP projeksiyonuna rank-16 LoRA eklenir. AyrÄ±ca **64 kod tokenÄ± ve iki ayÄ±racÄ±n toplam 66 embedding/output satÄ±rÄ±** eÄŸitilir. Girdi ve Ã§Ä±ktÄ± tarafÄ± bu yeni satÄ±rlarÄ± paylaÅŸÄ±r. Eski bÃ¼yÃ¼k embedding matrisinin tamamÄ±nÄ± eÄŸitmeyiz.

AkÄ±ÅŸ: `Soru â†’ <beginabstract> â†’ kod tokenlarÄ± â†’ <endabstract> â†’ normal cevap`.

Warm-up iki bÃ¶lÃ¼mÃ¼ sÄ±rayla tekrarlar:

1. **Bottlenecked SFT:** Tek forward iÃ§inde soru, referans Ã§Ã¶zÃ¼m, abstract dizi ve gold cevap bulunur. Abstract konumlar Ã§Ã¶zÃ¼mÃ¼ gÃ¶rebilir; cevap konumlarÄ± Ã§Ã¶zÃ¼mÃ¼ doÄŸrudan gÃ¶remez. CevabÄ±n Ã§Ã¶zÃ¼mden yararlanmasÄ± abstract konumlarÄ±n baÄŸlamsal temsilleri Ã¼zerinden olur. Ä°lk tur kodlar rastgele baÅŸlatÄ±lÄ±r; sonraki SFT turunda mevcut model soru ve referans Ã§Ã¶zÃ¼mden kod Ã¶rnekler.
2. **Self-distillation:** Mevcut model yalnÄ±z sorudan abstract dizi Ã¼retir. ArdÄ±ndan `soru + abstract dizi + gold cevap` Ã¼zerinden supervised gÃ¼ncelleme yapÄ±lÄ±r. Gold cevap modelin tahmininden alÄ±nmaz; veri setinden gelir.

VarsayÄ±lan iki tur, her alt aÅŸamada bir epoch, ayrÄ±k dÃ¶rt eÄŸitim dilimi ve toplam 1.000 eÄŸitim Ã¶rneÄŸidir. Loss, abstract kodlarÄ±n ve cevap/EOS hedeflerinin standart kaydÄ±rÄ±lmÄ±ÅŸ cross-entropy ortalamasÄ±dÄ±r; soru ve verbal Ã§Ã¶zÃ¼m loss hedefi deÄŸildir. AyÄ±raÃ§lar varsayÄ±lan olarak loss dÄ±ÅŸÄ±nda tutulur. Ä°lk cevabÄ± tahmin eden `<endabstract>` konumu da verbal Ã§Ã¶zÃ¼mÃ¼ doÄŸrudan gÃ¶remez: causal loss kaydÄ±rmasÄ± nedeniyle bu sÄ±nÄ±rÄ± ayrÄ±ca kapatÄ±yoruz.

**Bu, makalenin tam replikasyonu deÄŸildir:** Tam fine-tuning yerine LoRA; Dolci yerine MATH Ã§Ã¶zÃ¼mleri; azaltÄ±lmÄ±ÅŸ warm-up ve veri kullanÄ±lÄ±r. GRPO/RL yoktur. Berty'nin resmÃ® olmayan uygulamasÄ± yÃ¶ntem/kod referansÄ±dÄ±r; bu klasÃ¶r onun fork'u deÄŸildir. AyÄ±raÃ§ sonlandÄ±rmasÄ±nÄ±n ayrÄ±ca gÃ¶zetilmemesi nedeniyle model 128 sÄ±nÄ±rÄ±na kadar kod Ã¼retebilir; zorunlu kapanÄ±ÅŸ aÃ§Ä±kÃ§a kaydedilir. BaÅŸarÄ±lÄ± kod Ã§alÄ±ÅŸmasÄ±, abstract dilin faydalÄ± Ã¶ÄŸrenildiÄŸi anlamÄ±na gelmez.

## Veri ve dÃ¶rt koÅŸul

[MATH-lighteval](https://huggingface.co/datasets/SevenAIGmbH/MATH-lighteval) iÃ§indeki Level 4â€“5 problemler kullanÄ±lÄ±r. Referans Ã§Ã¶zÃ¼mden son `\\boxed{...}`/`\\fbox{...}` Ã§Ä±karÄ±lÄ±r. Uzun Ã¶rnekler sessizce kesilmez; 2.048 eÄŸitim konumu sÄ±nÄ±rÄ±nÄ± aÅŸanlar hazÄ±rlÄ±kta sayÄ±larak dÄ±ÅŸlanÄ±r. Bu filtre, deÄŸerlendirmeyi uzun Ã§Ã¶zÃ¼mÃ¼ olmayan alt kÃ¼meye sÄ±nÄ±rlar.

Seed 67 ile 1.000 train, 50 validation ve **25 test** sorusu Ã¶nceden sabitlenir. Train/validation/test arasÄ±nda aynÄ± soru metni bulunmasÄ± engellenir. Test sorularÄ± modelin baÅŸarÄ±sÄ±na gÃ¶re seÃ§ilmez. Validation iÃ§indeki sabit ilk beÅŸ Ã¶rnek her aÅŸama sonunda cevap loss'u iÃ§in kullanÄ±lÄ±r; test seti eÄŸitime veya checkpoint seÃ§imine girmez. Level 4â€“5 seÃ§imi kolay sorulardan kaÃ§Ä±nmak iÃ§indir; Qwen'in bunlarÄ± Ã§Ã¶zemeyeceÄŸini garanti etmez. MATH'Ä±n pretraining'de gÃ¶rÃ¼lmediÄŸini de iddia etmiyoruz.

`full` aynÄ± 25 soruda dÃ¶rt koÅŸulu sÄ±rayla Ã§alÄ±ÅŸtÄ±rÄ±r; toplam 100 cevap:

| KoÅŸul | AÄŸÄ±rlÄ±klar | Ã‡Ä±karÄ±m |
|---|---|---|
| `original_direct` | Orijinal model, LoRA kapalÄ± | GerekÃ§e istemeden doÄŸrudan cevap |
| `original_text` | Orijinal model, LoRA kapalÄ± | Serbest metinsel Ã§Ã¶zÃ¼m ve cevap |
| `trained_abstract` | EÄŸitilmiÅŸ LoRA + 66 satÄ±r | En fazla 128 abstract Ã¼retim adÄ±mÄ±, sonra normal cevap |
| `trained_direct` | AynÄ± eÄŸitilmiÅŸ checkpoint | Abstract bÃ¶lÃ¼m olmadan doÄŸrudan cevap |

Qwen'in yerleÅŸik `<think>` modu bÃ¼tÃ¼n koÅŸullarda kapalÄ±dÄ±r. `original_text` metinsel reasoning'i **prompt ile**, normal tokenlarla yapar; beÅŸ adÄ±m gibi bir biÃ§im dayatÄ±lmaz. Full Ã§Ä±karÄ±m greedy'dir; eÄŸitim iÃ§in on-policy kod Ã¶rnekleme sÄ±caklÄ±ÄŸÄ± 1'dir. Birden fazla deÄŸerlendirme seed'i yoktur.

Sistem mesajÄ±: `You solve mathematical problems carefully and accurately.` KullanÄ±cÄ± sorusuna eklenen talimatlar [protocol.py](abstract_cot_pilot/protocol.py) dosyasÄ±ndadÄ±r. Metinsel koÅŸulun toplam Ã¼retim tavanÄ± 4.096; diÄŸer koÅŸullarda cevap tavanÄ± 1.024'tÃ¼r. Abstract koÅŸulda 128 adÄ±m kod veya kapanÄ±ÅŸ Ã¼retimi iÃ§indir; cevap bÃ¼tÃ§esi ayrÄ±dÄ±r. Bu bÃ¼tÃ§eler eÅŸitlenmiÅŸ bir hÄ±z/kalite karÅŸÄ±laÅŸtÄ±rmasÄ± deÄŸildir; maliyeti de raporlarÄ±z.

## 5090 Ã¼zerinde kurulum

Kaynak kod: https://github.com/shoodann/Abstract-CoT

```bash
git clone https://github.com/shoodann/Abstract-CoT.git
cd Abstract-CoT
```

ArdÄ±ndan aÅŸaÄŸÄ±daki iÅŸletim sisteminize uygun kurulum adÄ±mlarÄ±nÄ± uygulayÄ±n.

Python **3.11 veya 3.12**, gÃ¼ncel NVIDIA sÃ¼rÃ¼cÃ¼sÃ¼ ve CUDA destekli PyTorch gerekir. WSL/Linux veya Windows CUDA kullanÄ±labilir. DirectML ve vLLM gerekmez. Mevcut LatentMAS sanal ortamÄ±nÄ± deÄŸiÅŸtirmeyin; yeni klasÃ¶rde ayrÄ± ortam oluÅŸturun. Sistem Ã§apÄ±nda execution policy veya CUDA toolkit deÄŸiÅŸikliÄŸi yapÄ±lmaz.

### WSL / Linux

KlasÃ¶re geÃ§tikten sonra:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
python run.py check
python run.py smoke
```

WSL kullanÄ±rken klasÃ¶rÃ¼ mÃ¼mkÃ¼nse Linux dosya sistemine kopyalayÄ±n; Windows ve Linux sanal ortamlarÄ± paylaÅŸÄ±lmaz. `venv` oluÅŸturulamÄ±yorsa terminalin bildirdiÄŸi `python3-venv` paketini kurumunuzun izin verdiÄŸi yÃ¶ntemle kurun.

### Windows / PowerShell

```powershell
cd C:\Users\PC_4218_GD26\Desktop\codex\AbstractCoT
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe run.py check
.\.venv\Scripts\python.exe run.py smoke
```

Python 3.12 kuruluysa `py -3.12` kullanÄ±n. Yolu hedef makinedeki kullanÄ±cÄ± adÄ±na gÃ¶re deÄŸiÅŸtirin. `Activate.ps1` Ã§alÄ±ÅŸtÄ±rmak gerekmez; imza politikasÄ±yla uÄŸraÅŸmadan doÄŸrudan ortamÄ±n Python'u Ã§aÄŸrÄ±lÄ±r. CUDA wheel komutu [PyTorch'un resmÃ® sÃ¼rÃ¼m tablosuna](https://pytorch.org/get-started/previous-versions/) dayanÄ±r. SÃ¼rÃ¼cÃ¼ uyumsuzluÄŸu varsa `check` iÃ§indeki BF16/kernel testi FAIL verir; CPU wheel ile eÄŸitime devam etmeyin.

Model ve veri seti ilk `prepare`/`smoke` sÄ±rasÄ±nda Hugging Face'ten indirilir. VarsayÄ±lan cache kullanÄ±cÄ± hesabÄ±ndaki Hugging Face cache'idir; aynÄ± modelin mevcut cache'i kullanÄ±labilir. Ä°sterseniz **ilk Ã§alÄ±ÅŸtÄ±rmadan Ã¶nce** Windows'ta `$env:HF_HOME='D:\hf-cache'`, Linux'ta `export HF_HOME=/path/to/hf-cache` belirleyin. Bu ayar yalnÄ±z o terminali etkiler. Ä°nternet eriÅŸimi, disk alanÄ± veya kurum aÄŸ kÄ±sÄ±tÄ± nedeniyle indirme baÅŸarÄ±sÄ±z olursa Ã¶nce onu Ã§Ã¶zÃ¼n; kod aÄŸ kÄ±sÄ±tlarÄ±nÄ± aÅŸmaya Ã§alÄ±ÅŸmaz. HazÄ±rlÄ±k tamamlandÄ±ktan sonra model/veri commit SHA'larÄ± manifestte sabitlenir.

## Smoke baÅŸarÄ±lÄ±ysa devam

Smoke, 66 tekil tokenÄ±, iki aÅŸamada gerÃ§ek backward iÅŸlemini, yeni satÄ±rlarÄ±n gÃ¼ncellenmesini, eski matrisin donmasÄ±nÄ±, kÄ±sÄ±tlÄ± Ã¼retimi, abstract sonrasÄ±nda normal cevap Ã¼retimini, gerÃ§ek modelde attention akÄ±ÅŸÄ±nÄ± ve checkpoint round-trip'i PASS/FAIL olarak sÄ±nar. Smoke'taki iki gÃ¼ncelleme **atÄ±lÄ±r**; eÄŸitim temiz modelden baÅŸlar. Smoke kÄ±sa bir testtir, tam eÄŸitim veya accuracy sonucu deÄŸildir.

WSL/Linux'ta:

```bash
python run.py train
python run.py full
```

PowerShell'de:

```powershell
.\.venv\Scripts\python.exe run.py train
.\.venv\Scripts\python.exe run.py full
```

`train` bittikten sonra `full` dÃ¶rt koÅŸulu tek komutta Ã§alÄ±ÅŸtÄ±rÄ±r. Burada eÄŸitim ve full deÄŸerlendirme otomatik baÅŸlatÄ±lmadÄ±. SÃ¼reyi 5090'daki ilk trace/eÄŸitim Ã¶lÃ§Ã¼mlerinden tahmin edeceÄŸiz; LoRA eÄŸitilen parametreyi azaltÄ±r ama bÃ¼yÃ¼k modelin forward/backward maliyetini ortadan kaldÄ±rmaz. Terminal eÄŸitim update sÃ¼resini, mevcut aÅŸama iÃ§in yaklaÅŸÄ±k kalan sÃ¼reyi, soru sÄ±rasÄ±nÄ± ve kayÄ±t yolunu gÃ¶sterir.

| Komut | YaptÄ±ÄŸÄ± |
|---|---|
| `python run.py check` | Paket, CUDA, BF16, gerÃ§ek CUDA kernel ve temel config PASS/FAIL |
| `python run.py prepare` | Model/tokenizer ve veriyi indirir, Ã¶rnekleri ve commit'leri sabitler |
| `python run.py smoke` | Check + prepare + gerÃ§ek GPU teknik smoke; bilimsel eÄŸitim yapmaz |
| `python run.py train` | Ä°ki turlu warm-up; checkpoint varsa devam |
| `python run.py full` | DÃ¶rt koÅŸulun 100 ham cevabÄ± ve maliyet Ã¶lÃ§Ã¼mleri; varsa eksikleri tamamlar |
| `python run.py interventions` | Opsiyonel; aynÄ± checkpoint'te kod dizilerini bozup cevaplarÄ± yeniden Ã¼retir |
| `python run.py export` | Mevcut cevaplardan inceleme CSV'si ve maliyet Ã¶zetini yeniler |

TÃ¼m komutlar `--config baÅŸka-config.json` kabul eder. Ã‡Ä±ktÄ± yolu proje kÃ¶kÃ¼ne gÃ¶re Ã§Ã¶zÃ¼lÃ¼r. Config, kod veya paket ortamÄ± deÄŸiÅŸirse eski sonuÃ§larla karÄ±ÅŸmamasÄ± iÃ§in yeni smoke gerekir; eÄŸitim checkpoint'i kod/config deÄŸiÅŸikliÄŸini kabul etmez. Yeni deney iÃ§in `output` deÄŸerini deÄŸiÅŸtirin. AynÄ± Ã§Ä±ktÄ± klasÃ¶rÃ¼ne eÅŸzamanlÄ± iki sÃ¼reÃ§ Ã§alÄ±ÅŸtÄ±rmayÄ±n.

## KayÄ±tlar ve devam etme

VarsayÄ±lan Ã§Ä±ktÄ±: `experiments/abstract-cot-qwen3-4b-pilot-001/`.

| Dosya/klasÃ¶r | Ä°Ã§erik |
|---|---|
| `manifest.json`, `data/`, `tokenizer/` | Ä°stenen/Ã§Ã¶zÃ¼mlenen config, kaynak SHA'lar, veri hash'i, sabit Ã¶rnekler ve geniÅŸletilmiÅŸ tokenizer |
| `check.json`, `smoke.json` | PASS/FAIL kanÄ±tlarÄ±, ortam sÃ¼rÃ¼mleri, smoke eÅŸleÅŸme hash'leri |
| `events.jsonl` | AÅŸama baÅŸlangÄ±Ã§/bitiÅŸ/hata, UTC ve wall time, model yÃ¼kleme sÃ¼releri |
| `gpu.jsonl` | Ä°ki saniyede bir GPU kullanÄ±mÄ±, VRAM, gÃ¼Ã§ ve sÄ±caklÄ±k; Ã¶rnekleme anlÄ±ktÄ±r |
| `parameters.json` | Toplam ve eÄŸitilebilir parametreler; LoRA/yeni satÄ±rlar ayrÄ± |
| `traces/`, `trace-timing.jsonl` | EÄŸitimde kullanÄ±lan abstract token ID'leri, Ã¼retim/sÃ¼re ve zorunlu kapanÄ±ÅŸ bilgisi |
| `training.jsonl`, `validation.jsonl` | AÅŸama/update, toplam/abstract/cevap loss, gradient norm, sÃ¼re, VRAM ve validation Ã¶lÃ§Ã¼mÃ¼ |
| `checkpoints/`, `latest.json` | LoRA, 66 token satÄ±rÄ±, optimizer, CPU/CUDA/Python RNG ve devam imleci |
| `answers.jsonl` | Her soru/koÅŸul iÃ§in gold, referans Ã§Ã¶zÃ¼m, tam ham cevap, abstract/normal token ID'leri ve metinleri |
| `manual-review.csv` | Her cevabÄ± gold ile deÄŸerlendirmek iÃ§in `correct_manual` ve `review_note`; UTF-8 BOM |
| `summary.json` | KoÅŸul baÅŸÄ±na tamamlanan sayÄ±, ortalama sÃ¼re/token, cevap tavanÄ±na takÄ±lma; accuracy elle incelemeye kadar boÅŸ |
| `diagnostics/*.pt` | Ä°lk Ã¼Ã§ abstract Ã¶rneÄŸinin son katman kod/cevap tahmin konumu vektÃ¶rleri, FP32; KV'nin tamamÄ± kaydedilmez |
| `evaluation-binding.json`, `full-complete.json` | SonuÃ§larÄ±n checkpoint/ortam baÄŸlamÄ± ve 100/100 tamamlanma kontrolÃ¼ |

Cevap baÅŸÄ±na abstract Ã¼retim sÃ¼resi, cevap Ã¼retim sÃ¼resi, her ikisinin TTFT'si, sorudan ilk **cevap bÃ¶lÃ¼mÃ¼ne** kadar geÃ§en sÃ¼re, toplam sÃ¼re, Ã¼retim tokenlarÄ± ve allocated/reserved/peak VRAM bulunur. TTFT ilk normal tokenÄ±n Ã¶rneklenmesine kadardÄ±r; bunun anlamlÄ± cevap metni olmasÄ± garanti edilmez. Native `<think>` modu kapalÄ±dÄ±r ama model talimata raÄŸmen aÃ§Ä±klama yazarsa ham metinde gÃ¶rÃ¼nÃ¼r. `stop` ve `length` ayrÄ±dÄ±r; limite takÄ±lan cevap otomatik doÄŸru/yanlÄ±ÅŸ ilan edilmez.

Abstract kodlarÄ±nÄ±n Ã¼retimi bitince cevap prefix'i yeniden prefill edilir. Bu tekrar hesaplama toplam sÃ¼reye dahildir; doÄŸrudan KV devamÄ±yla aynÄ± hÄ±z iddiasÄ±nda bulunmayÄ±z. Ä°lk Ã¼Ã§ abstract Ã¶rnekte vektÃ¶rleri CPU'ya kopyalamanÄ±n ek maliyeti de Ã¶lÃ§Ã¼me dahildir; hÄ±z analizinde bu Ã¶rnekleri ayrÄ±ca iÅŸaretleyin. Token toplamÄ± modelin gerÃ§ekten seÃ§tiÄŸi kapanÄ±ÅŸ/EOS'u iÃ§erir; zorunlu eklenen kapanÄ±ÅŸ tokenÄ± Ã¼retilmiÅŸ sayÄ±lmaz.

SonuÃ§lar her tamamlanan cevapta `fsync` ile yazÄ±lÄ±r. `full` aynÄ± komutla tekrar Ã§alÄ±ÅŸtÄ±rÄ±ldÄ±ÄŸÄ±nda kaydedilmiÅŸ soru/koÅŸullarÄ± atlar. YarÄ±da kalan bir cevabÄ± baÅŸtan Ã¼retir; token ortasÄ±ndan devam etmez. `train` son tamamlanmÄ±ÅŸ checkpoint'ten devam eder; her 25 optimizer update ve aÅŸama sonunda checkpoint alÄ±nÄ±r. Son checkpoint'ten sonraki iÅŸler tekrar edilebilir. Bir trace aÅŸamasÄ± ortasÄ±nda kesilirse o aÅŸamanÄ±n trace Ã¼retimi yeniden yapÄ±labilir. Loglarda yeniden deneme satÄ±rlarÄ± bulunabilir; analizin checkpoint ve aÅŸama/update kimliÄŸini dikkate almasÄ± gerekir. Model dosyalarÄ± bÃ¼yÃ¼yebilir; checkpoint ve aktivasyon dosyalarÄ± `.gitignore` iÃ§indedir. Ä°ndirilen model varsayÄ±lan HF cache'inde kalÄ±r, deney klasÃ¶rÃ¼ne kopyalanmaz.

## SonuÃ§tan ne Ã§Ä±karabiliriz?

Ã–nce `manual-review.csv` iÃ§indeki cevaplarÄ± **gold ve referans Ã§Ã¶zÃ¼mle** tek tek okuyup notlandÄ±rÄ±n. `exact_match_hint` yalnÄ±z metinsel yardÄ±mcÄ± eÅŸleÅŸmedir; matematiksel doÄŸruluk deÄŸildir. Kod otomatik accuracy basarak baÅŸarÄ± iddiasÄ±nda bulunmaz; CSV'deki elle verilen kararlarÄ± export sÄ±rasÄ±nda korur. `summary.json` accuracy alanÄ± bu pilotta otomatik doldurulmaz.

`trained_abstract > trained_direct` gÃ¶zlemi, bu checkpoint'te abstract baÄŸlamÄ±n katkÄ±sÄ±na dair Ã¶n kanÄ±ttÄ±r; tek baÅŸÄ±na semantik bir dil Ã¶ÄŸrenildiÄŸini gÃ¶stermez. DÃ¶rt koÅŸul, aynÄ± veriyle ayrÄ±ca eÄŸitilmiÅŸ **kÄ±sa metinsel CoT** kontrolÃ¼nÃ¼ iÃ§ermez. Ã–zel alfabenin metne Ã¼stÃ¼nlÃ¼ÄŸÃ¼ iddiasÄ± iÃ§in o ek eÄŸitim kontrolÃ¼ ve eÅŸitlenmiÅŸ bÃ¼tÃ§eler gerekir. 25 soru kÃ¼Ã§Ã¼k bir pilottur; her soru dÃ¶rt yÃ¼zde puanÄ± oynatÄ±r. RL iÃ§ermeyen LoRA warm-up'Ä±n baÅŸarÄ±sÄ±zlÄ±ÄŸÄ± makaledeki tam yÃ¶ntemi Ã§Ã¼rÃ¼tmez.

Opsiyonel `interventions`, eÄŸitimden sonra aynÄ± sorunun kodlarÄ±nÄ± karÄ±ÅŸtÄ±rÄ±r, rastgele kodlarla deÄŸiÅŸtirir, baÅŸka sorunun kodlarÄ±yla deÄŸiÅŸtirir veya tek kodu tekrarlar. Bu, ana dÃ¶rt Ã§Ä±ktÄ± arasÄ±ndaki kÄ±yastan farklÄ± olarak **aynÄ± abstract koÅŸulun baÄŸlamÄ±na mÃ¼dahale** eder. Her mÃ¼dahalede cevap prefix'i sÄ±fÄ±rdan hesaplanÄ±r; orijinal kodlara ait KV belleÄŸi kullanÄ±lmaz. Aksi halde deÄŸiÅŸtirdiÄŸimiz metne raÄŸmen eski baÄŸlam bilgisi sonucu etkileyebilirdi. MÃ¼dahale cevaplarÄ± `interventions.jsonl` dosyasÄ±na yazÄ±lÄ±r; ana 100 cevap deÄŸiÅŸtirilmez.

Referanslar: [Abstract-CoT makalesi](https://arxiv.org/abs/2604.22709), [Berty'nin resmÃ® olmayan uygulamasÄ±](https://github.com/bertybaums/abstract-cot). HazÄ±rlÄ±k ve doÄŸrulama kaydÄ±: [experiment-log.md](experiment-log.md).

Token adları/prompt ve batching değiştiği için önceki manifest/checkpoint kullanılmamalıdır. İlk GPU koşusundan önce güncel kodla smoke çalıştırın.
