# Abstract-CoT — Qwen3-4B LoRA pilotu

Bu bağımsız proje, **Abstract-CoT mekanizmasının küçük bir LoRA deneyiyle öğrenilip öğrenilemediğini** sınar. LatentMAS koduna veya ortamına bağlı değildir. Pilot-002’den v7’ye GPU eğitimleri ve değerlendirmeler tamamlanmıştır; v6.5 yeni eğitim içermeyen bir teşhis çalışmasıdır.


## Sonraki deney: V8 / yalnız HF

**[Kurulum, smoke, full ve tanı komutları](docs/experiment-v8.md).** V8 dalında
`run.py full` kullanılır; vLLM komutları bu protokolün ana değerlendirmesi değildir.
Tam hakem girdisi, ödül istek arşivi ve uyumlu HF baseline önbelleği eklendi.
GPU eğitimi kullanıcı tarafından smoke sonrasında başlatılacaktır.

## Güncel araştırma kesiti: v7 ve iki eşlenmiş rapor

`experiment-v7`, sonuç commit’i `63118cc` korunarak `main` dalına birleştirildi.
5 Aralık 2026 tarihli raporlar ilk hazırlık commitlerinden son değerlendirmeye kadar
yöntemleri, matematiği, kod yollarını, gerçek cevap örneklerini ve geçerlilik risklerini inceler.
İki rapor **aynı 16 bölüm numarasını** kullanır:

- [Teknik PDF](output/pdf/abstract-cot-proje-rontgeni-teknik-20261205.pdf)
- [Sezgisel PDF](output/pdf/abstract-cot-proje-rontgeni-sezgisel-20261205.pdf)
- [Kanıt paketi ve yeniden üretim](reports/project-xray-20261205/README.md)

V7’de kayıtlı vLLM doğrulukları: original_text **79/100**, trained_text **71/100**,
trained_direct **70/100**, original_direct **68/100**, trained_abstract **7/100**.
Maskeli HF abstract değerlendirmesi ayrı protokolde **1/100** otomatik puan verir.
Normal metinsel beceri belirgin toparlanmıştır; yararlı ve daha verimli bir abstract kanal henüz gösterilmemiştir.
Puanlama kökeni ve açık uygulama riskleri raporların 1 ve 15. bölümlerindedir.

**Aşağıdaki ilk pilot talimatlarının bazı örnek sayısı/bütçe açıklamaları tarihseldir.**
Güncel `config.json` v7 için 2.600 train / 100 validation / 100 test, beş ana koşul,
128 abstract adımı, 2.048 cevap ve 4.096 text token bütçesi tanımlar; GRPO aktiftir.
Bu raporlama güncellemesi deney algoritmasını veya geçmiş sonuç dosyalarını değiştirmez.
Yeni GPU koşusundan önce özellikle maskeli değerlendirme yolunun ve RL örnekleme/puanlama eşliğinin
teknik raporda belirtilen açık risklerini ele alın.

## Güncel akış: eğitim HF, inference vLLM

**`infer.py` artık varsayılan olarak vLLM kullanır.** Güncel beş koşullu ana değerlendirme `vllm_run.py full` komutudur. `run.py full` ve `infer.py --backend hf` yalnız HF referans yollarıdır. Yerel CPU testleri geçmiştir; gerçek vLLM/CUDA koşusu bu bilgisayarda çalıştırılmamıştır.

Eğitim ortamında önce teknik smoke, warm-up ve birleşik model export yapılır:

```bash
python run.py smoke
python run.py train
python export_model.py
```

Windows'ta bu üç komut `.\.venv\Scripts\python.exe` ile çalıştırılabilir. Eğitim ortamını vLLM paketleriyle değiştirmeyin. Export, adapter ve yeni token satırlarını standart HF ağırlıklarına birleştirir; vLLM yalnız bu birleşik modeli yükler. Orijinal-model koşullarında ise aynı sabit revision'daki orijinal Qwen kullanılır.

### WSL/Linux vLLM ortamı

Repo kökünde, WSL terminalinde Python 3.11 veya 3.12 ile ayrı ortam kurun:

```bash
git pull --ff-only origin main
python3 -m venv .venv-vllm
source .venv-vllm/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-vllm.txt
python -m pip check
python vllm_run.py check
```

Windows PowerShell sanal ortamını WSL'de kullanmayın. `requirements-vllm.txt`, vLLM **0.11.2** ve Transformers **4.57.6** sürümlerini sabitler; vLLM kendi uyumlu Torch/CUDA bağımlılıklarını kurar. Bu API uyumu için seçilmiş bir sürümdür, “en yeni sürüm” iddiası değildir. Sürücü uyumsuzluğunu `check`/engine smoke gösterecektir. Kurulum burada yapılmadı; hedef makinede çalıştırılacak.

WSL'de aynı Windows repo klasörüne `/mnt/c/...` üzerinden erişiyorsanız deney dosyaları da orada görünür. Linux dosya sistemindeki ayrı bir kopyayı kullanıyorsanız **güncel config'i, manifest/data dosyalarını ve exported-model klasörünün tamamını** taşıyın. Model ağırlıkları Git'te değildir; yalnız `git pull` bunları getirmez. Full değerlendirme aynı dondurulmuş `data/test.json` dosyasını kullanır. Özel soruyla standalone kullanımda yalnız export klasörü yeterlidir.

### vLLM smoke → full

```bash
python vllm_run.py smoke
python vllm_run.py full
```

Güncel smoke ilk **3 sabit soruda beş koşulu**, toplam 15 cevabı çalıştırır. Bu bir eğitim değildir. Full aynı 100 test sorusunun beş koşulunu, toplam 500 cevabı çalıştırır. İlk pilotta bunlar dört koşul / 25 soru idi. Full öncesinde aynı kod/model/veri/ortam/engine ayarlarıyla tamamlanmış smoke aranır. Modelin doğru cevap vermesi PASS şartı değildir; beklenen gözlemlerin, token kısıtlarının ve kayıtların tamamlanması şarttır. Her koşul ayrı vLLM sürecinde çalışır; shutdown ve süreç bitişi sonrasında sonraki koşula geçilir. Yarım kalınca aynı komut tamamlanmış soru/koşulları atlar; bitmemiş cevabı baştan üretir.

Varsayılanlar: BF16, tek GPU, CUDA Graph açık, chunked prefill açık, prefill bütçesi 4096, `max_model_len=8192`, eşzamanlı soru sayısı 1 ve GPU bellek oranı 0.8. Bu oran 32 GB kartta yaklaşık 25.6 GB engine bütçesi demektir; toplam sistem VRAM kullanımına kesin üst sınır değildir. Prefix cache, soruların geçmiş sırasına göre cache-hit avantajı almaması için kapalıdır. Yeni sorular eski sorunun semantik KV bağlamını almaz.

İsterseniz aynı anda bağımsız dört soru çalıştırabilirsiniz:

```bash
python vllm_run.py smoke --concurrency 4 --output experiments/vllm-c4-smoke
python vllm_run.py full --concurrency 4 --smoke-output experiments/vllm-c4-smoke --output experiments/vllm-c4-full
```

Bu farklı bir yük profilidir; tek soru gecikmesi ile toplam soru/saat aynı şey değildir. `--smoke-output` eşleşen smoke kaydını seçer. Eski receipt ve sonuçlar sessizce karıştırılmaz; profil değişince yeni çıktı hedefi kullanın. GPU'nun %100 kullanılacağı veya belirli bir hızlanma garanti edilmez. Eşzamanlı koşuda latency istemci semaphore'una kabulden sonra başlar; engine kuyruğu/IPC dahildir. Gerçek toplu throughput için `generation_batch` wall time'ına bakın; soru sürelerini toplamayın.

Diğer engine flag'leri: `--gpu-memory-utilization 0.8`, `--max-model-len 8192`, `--eager` (CUDA Graph yerine eager). Aynı karşılaştırmanın dört koşulunda aynı ayarlar kullanılır. Context bütçesi çalıştırmadan önce kontrol edilir.

### Özel soruyla inference

```bash
python infer.py --question "Find the integer roots of x^2 - 7x + 12 = 0." --mode both
python infer.py --questions questions.json --mode abstract
python infer.py --model-dir /path/to/exported-model --question "Your question" --mode direct
```

`--mode abstract/direct/both`, bizim kod tokenı bölümümüzü yönetir; Qwen native thinking kapalıdır. `--backend hf` açıkça seçilirse HF referans yolu çalışır. HF ve vLLM sonuçları ayrı klasörlerde tutulur; backend/kernel ve LoRA merge yuvarlaması yüzünden greedy cevapların bit düzeyinde aynı olması garanti edilmez. Bir backend'deki süre diğer backend'in koşuluyla tek yöntem kıyasıymış gibi eşleştirilmez.

### Süre, aktivasyon ve çıktı sözleşmesi

- vLLM'de TTFT, engine'e token-ID isteği gönderilmesinden ilk token içeren DELTA streaming çıktısına kadardır; IPC/engine kuyruğu dahildir. Ara boş güncellemeler token sayılmaz. Saf GPU prefill süresi diye adlandırılmaz.
- Soru toplam süresi prompt hazırlığını, abstract üretimini ve cevabı kapsar. Abstract evreden cevap evresine geçerken prefix yeniden işlenir; bu maliyet dahildir. Model yükleme, ısınma, tanı replay'i, RAM aktarımı ve dosya yazımı üretim süresinin dışındadır.
- Default **ilk üç soruda bütün koşulların aktivasyon kaydı açık**. Önce vLLM üretim süreci tamamen çıkar; sonra ayrı bir HF süreç, aynı ağırlıklarla kaydedilmiş token dizisini teacher-forced yeniden işler. Bu, yeni bir cevap üretimi veya ayrı kalite testi değildir. Vektörler **HF post-timing replay** olarak etiketlenir; native vLLM aktivasyonu veya birebir aynı floating-point yürütümü oldukları iddia edilmez. CUDA'da aynı anda ikinci bir HF model kopyası tutulmaz. `--diagnostic-samples 0` bu tanıyı kapatır.
- HF referans yolunda da tanı üretim sayacı kapandıktan sonra yapılır. Token başına ek `cuda.synchronize()` kaldırıldı; başlangıç, ilk token ve bitiş sınırlarında kalır. `.item()` nedeniyle HF döngüsünde host beklemesi hâlâ vardır.
- Genel çalışma wall time'ı tanı ve IO'yu içerir; yöntem gecikmesi olarak kullanılmaz. Tanı süresi ayrı `diagnostic_seconds`/`diagnostics.jsonl` kayıtlarındadır. Soru başına üretim süresine bu işi katmıyoruz; sonradan tahmini süre çıkarma yapmıyoruz.
- vLLM GPU işi child process'tedir. Parent Torch allocated/peak değerleri engine belleği olmadığı için per-question alanlar `null` bırakılır; zaman damgalı gerçek cihaz ölçümleri `gpu.jsonl` içindedir. Token sayısı dönen token ID'lerine dayanır; stop/EOS dahil etme farkları HF kıyasında ayrıca incelenmelidir.

Varsayılan vLLM çıktıları eğitim output'u altında `vllm/smoke`, `vllm/full` ve `vllm/infer` klasörlerindedir. Her koşulda ve ortak kökte `answers.jsonl`, okunur `answers.md`, `manual-review.csv`, `summary.json`, **`outputs.md/json` envanteri** bulunur. Koşul altlarında worker stdout/stderr, GPU/event logları ve tanı dosyaları vardır. `comparison.json` yöntemlerin maliyet özetini, `complete.json` beklenen kayıtların tamamlanmasını gösterir. Accuracy, gold cevaplar ve referans çözümlerle elle değerlendirilene kadar boş kalır. Tekrarlanan çalıştırma, kayıtlı elle kararları korur.

API referansı: [vLLM 0.11.2 streaming AsyncLLM](https://docs.vllm.ai/en/v0.11.2/api/vllm/v1/engine/async_llm/), [SamplingParams token kısıtları](https://docs.vllm.ai/en/v0.11.2/api/vllm/sampling_params/). İncelenen öneriler ve yöntem değişiklikleri: [review-20261203.md](docs/review-20261203.md).


## Ne deniyoruz?

Modelin mevcut ağırlıkları dondurulur. Yedi attention/MLP projeksiyonuna rank-16 LoRA eklenir. Ayrıca **64 kod tokenı ve iki ayıracın toplam 66 embedding/output satırı** eğitilir. Girdi ve çıktı tarafı bu yeni satırları paylaşır. Eski büyük embedding matrisinin tamamını eğitmeyiz.

Akış: `Soru → <beginabstract> → kod tokenları → <endabstract> → normal cevap`.

Warm-up iki bölümü sırayla tekrarlar:

1. **Bottlenecked SFT:** Tek forward içinde soru, referans çözüm, abstract dizi ve gold cevap bulunur. Abstract konumlar çözümü görebilir; cevap konumları çözümü doğrudan göremez. Cevabın çözümden yararlanması abstract konumların bağlamsal temsilleri üzerinden olur. İlk tur kodlar rastgele başlatılır; sonraki SFT turunda mevcut model soru ve referans çözümden kod örnekler.
2. **Self-distillation:** Mevcut model yalnız sorudan abstract dizi üretir. Ardından `soru + abstract dizi + gold cevap` üzerinden supervised güncelleme yapılır. Gold cevap modelin tahmininden alınmaz; veri setinden gelir.

Varsayılan iki tur, her alt aşamada bir epoch, ayrık dört eğitim dilimi ve toplam 1.000 eğitim örneğidir. Loss, abstract kodların ve cevap/EOS hedeflerinin standart kaydırılmış cross-entropy ortalamasıdır; soru ve verbal çözüm loss hedefi değildir. `<beginabstract>` loss dışındadır; `<endabstract>` yeni `supervise_end: true` seçeneğiyle hedef olarak öğretilir. Bu yerel hedef değişikliği inceleme belgesinde açıklanır. İlk cevabı tahmin eden `<endabstract>` konumu da verbal çözümü doğrudan göremez: causal loss kaydırması nedeniyle bu sınırı ayrıca kapatıyoruz.

**Bu, makalenin tam replikasyonu değildir:** Tam fine-tuning yerine LoRA; Dolci yerine MATH çözümleri; azaltılmış warm-up ve veri kullanılır. İlk pilotta GRPO/RL yoktu; v2’den itibaren eklenmiştir. Berty'nin resmî olmayan uygulaması yöntem/kod referansıdır; bu klasör onun fork'u değildir. Kapanış öğretilmesine rağmen model 128 sınırına kadar kod üretebilir; zorunlu kapanış açıkça kaydedilir. Başarılı kod çalışması, abstract dilin faydalı öğrenildiği anlamına gelmez.

## Veri ve dört koşul

[MATH-lighteval](https://huggingface.co/datasets/SevenAIGmbH/MATH-lighteval) içindeki Level 4–5 problemler kullanılır. Referans çözümden son `\\boxed{...}`/`\\fbox{...}` çıkarılır. Uzun örnekler sessizce kesilmez; 2.048 eğitim konumu sınırını aşanlar hazırlıkta sayılarak dışlanır. Bu filtre, değerlendirmeyi uzun çözümü olmayan alt kümeye sınırlar.

Seed 67 ile 1.000 train, 50 validation ve **25 test** sorusu önceden sabitlenir. Train/validation/test arasında aynı soru metni bulunması engellenir. Test soruları modelin başarısına göre seçilmez. Validation içindeki sabit ilk beş örnek her aşama sonunda cevap loss'u için kullanılır; test seti eğitime veya checkpoint seçimine girmez. Level 4–5 seçimi kolay sorulardan kaçınmak içindir; Qwen'in bunları çözemeyeceğini garanti etmez. MATH'ın pretraining'de görülmediğini de iddia etmiyoruz.

`full` aynı 25 soruda dört koşulu sırayla çalıştırır; toplam 100 cevap:

| Koşul | Ağırlıklar | Çıkarım |
|---|---|---|
| `original_direct` | Orijinal model, LoRA kapalı | Gerekçe istemeden doğrudan cevap |
| `original_text` | Orijinal model, LoRA kapalı | Serbest metinsel çözüm ve cevap |
| `trained_abstract` | Eğitilmiş LoRA + 66 satır | En fazla 128 abstract üretim adımı, sonra normal cevap |
| `trained_direct` | Aynı eğitilmiş checkpoint | Abstract bölüm olmadan doğrudan cevap |

Qwen'in yerleşik `<think>` modu bütün koşullarda kapalıdır. `original_text` metinsel reasoning'i **prompt ile**, normal tokenlarla yapar; beş adım gibi bir biçim dayatılmaz. Full çıkarım greedy'dir; eğitim için on-policy kod örnekleme sıcaklığı 1'dir. Birden fazla değerlendirme seed'i yoktur.

Sistem mesajı: `You solve mathematical problems carefully and accurately.` Kullanıcı sorusuna eklenen talimatlar [protocol.py](abstract_cot_pilot/protocol.py) dosyasındadır. Metinsel koşulun toplam üretim tavanı 4.096; diğer koşullarda cevap tavanı 1.024'tür. Abstract koşulda 128 adım kod veya kapanış üretimi içindir; cevap bütçesi ayrıdır. Bu bütçeler eşitlenmiş bir hız/kalite karşılaştırması değildir; maliyeti de raporlarız.

## 5090 üzerinde kurulum

Kaynak kod: https://github.com/shoodann/Abstract-CoT

```bash
git clone https://github.com/shoodann/Abstract-CoT.git
cd Abstract-CoT
```

Ardından aşağıdaki işletim sisteminize uygun kurulum adımlarını uygulayın.

Python **3.11 veya 3.12**, güncel NVIDIA sürücüsü ve CUDA destekli PyTorch gerekir. WSL/Linux veya Windows CUDA kullanılabilir. Eğitim için DirectML ve vLLM gerekmez; varsayılan inference için aşağıdaki ayrı WSL/vLLM ortamı gerekir. Mevcut LatentMAS sanal ortamını değiştirmeyin; yeni klasörde ayrı ortam oluşturun. Sistem çapında execution policy veya CUDA toolkit değişikliği yapılmaz.

### WSL / Linux

Klasöre geçtikten sonra:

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

WSL kullanırken klasörü mümkünse Linux dosya sistemine kopyalayın; Windows ve Linux sanal ortamları paylaşılmaz. `venv` oluşturulamıyorsa terminalin bildirdiği `python3-venv` paketini kurumunuzun izin verdiği yöntemle kurun.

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

Python 3.12 kuruluysa `py -3.12` kullanın. Yolu hedef makinedeki kullanıcı adına göre değiştirin. `Activate.ps1` çalıştırmak gerekmez; imza politikasıyla uğraşmadan doğrudan ortamın Python'u çağrılır. CUDA wheel komutu [PyTorch'un resmî sürüm tablosuna](https://pytorch.org/get-started/previous-versions/) dayanır. Sürücü uyumsuzluğu varsa `check` içindeki BF16/kernel testi FAIL verir; CPU wheel ile eğitime devam etmeyin.

Model ve veri seti ilk `prepare`/`smoke` sırasında Hugging Face'ten indirilir. Varsayılan cache kullanıcı hesabındaki Hugging Face cache'idir; aynı modelin mevcut cache'i kullanılabilir. İsterseniz **ilk çalıştırmadan önce** Windows'ta `$env:HF_HOME='D:\hf-cache'`, Linux'ta `export HF_HOME=/path/to/hf-cache` belirleyin. Bu ayar yalnız o terminali etkiler. İnternet erişimi, disk alanı veya kurum ağ kısıtı nedeniyle indirme başarısız olursa önce onu çözün; kod ağ kısıtlarını aşmaya çalışmaz. Hazırlık tamamlandıktan sonra model/veri commit SHA'ları manifestte sabitlenir.

## Smoke başarılıysa devam

Smoke, 66 tekil tokenı, iki aşamada gerçek backward işlemini, yeni satırların güncellenmesini, eski matrisin donmasını, kısıtlı üretimi, abstract sonrasında normal cevap üretimini, gerçek modelde attention akışını ve checkpoint round-trip'i PASS/FAIL olarak sınar. Smoke'taki iki temel güncelleme ve batch taramasının güncellemeleri **atılır**; eğitim temiz modelden başlar. Smoke batch 1/2/4 için her aşamada bir ısınma ve bir ölçüm update’i de yapar; 1.000 örneği eğitmez. En az %15 VRAM payı bırakan ölçülmüş adayın train komutunu ve batch-profile.json dosyasını üretir. Train bu öneriyi otomatik okur. Tam eğitim veya accuracy sonucu değildir.

WSL/Linux'ta:

```bash
python run.py train
python export_model.py
```

PowerShell'de:

```powershell
.\.venv\Scripts\python.exe run.py train
.\.venv\Scripts\python.exe export_model.py
```

`train` ve `export_model.py` bittikten sonra WSL/vLLM bölümündeki smoke ve full komutlarına geçin. HF referansı için `run.py full` korunmuştur. Burada eğitim ve full değerlendirme otomatik başlatılmadı. Süreyi 5090'daki ilk trace/eğitim ölçümlerinden tahmin edeceğiz; LoRA eğitilen parametreyi azaltır ama büyük modelin forward/backward maliyetini ortadan kaldırmaz. Terminal eğitim update süresini, mevcut aşama için yaklaşık kalan süreyi, soru sırasını ve kayıt yolunu gösterir.

| Komut | Yaptığı |
|---|---|
| `python run.py check` | Paket, CUDA, BF16, gerçek CUDA kernel ve temel config PASS/FAIL |
| `python run.py prepare` | Model/tokenizer ve veriyi indirir, örnekleri ve commit'leri sabitler |
| `python run.py smoke` | Check + prepare + gerçek GPU teknik smoke; bilimsel eğitim yapmaz |
| `python run.py train` | İki turlu warm-up; checkpoint varsa devam |
| `python run.py full` | HF referansında dört koşulun 100 ham cevabı ve maliyet ölçümleri; varsa eksikleri tamamlar |
| `python run.py interventions` | Opsiyonel; aynı checkpoint'te kod dizilerini bozup cevapları yeniden üretir |
| `python run.py export` | Mevcut cevaplardan inceleme CSV'si ve maliyet özetini yeniler |

Tüm komutlar `--config başka-config.json` kabul eder. Çıktı yolu proje köküne göre çözülür. Config, kod veya paket ortamı değişirse eski sonuçlarla karışmaması için yeni smoke gerekir; eğitim checkpoint'i kod/config değişikliğini kabul etmez. Yeni deney için `output` değerini değiştirin. Aynı çıktı klasörüne eşzamanlı iki süreç çalıştırmayın.

## Kayıtlar ve devam etme

Varsayılan çıktı: `experiments/abstract-cot-qwen3-4b-pilot-002/`.

| Dosya/klasör | İçerik |
|---|---|
| `manifest.json`, `data/`, `tokenizer/` | İstenen/çözümlenen config, kaynak SHA'lar, veri hash'i, sabit örnekler ve genişletilmiş tokenizer |
| `check.json`, `smoke.json` | PASS/FAIL kanıtları, ortam sürümleri, smoke eşleşme hash'leri |
| `events.jsonl` | Aşama başlangıç/bitiş/hata, UTC ve wall time, model yükleme süreleri |
| `gpu.jsonl` | İki saniyede bir GPU kullanımı, VRAM, güç ve sıcaklık; örnekleme anlıktır |
| `parameters.json` | Toplam ve eğitilebilir parametreler; LoRA/yeni satırlar ayrı |
| `traces/`, `trace-timing.jsonl` | Eğitimde kullanılan abstract token ID'leri, üretim/süre ve zorunlu kapanış bilgisi |
| `training.jsonl`, `validation.jsonl` | Aşama/update, toplam/abstract/cevap loss, gradient norm, süre, VRAM ve validation ölçümü |
| `checkpoints/`, `latest.json` | LoRA, 66 token satırı, optimizer, CPU/CUDA/Python RNG ve devam imleci |
| `answers.jsonl` | Her soru/koşul için gold, referans çözüm, tam ham cevap, abstract/normal token ID'leri ve metinleri |
| `manual-review.csv` | Her cevabı gold ile değerlendirmek için `correct_manual` ve `review_note`; UTF-8 BOM |
| `summary.json` | Koşul başına tamamlanan sayı, ortalama süre/token, cevap tavanına takılma; accuracy elle incelemeye kadar boş |
| `diagnostics/*.pt` | Her koşulun ilk üç örneğinin zamanlama sonrası replay ile hesaplanan kod/cevap tahmin konumu vektörleri, FP32; KV'nin tamamı kaydedilmez |
| `evaluation-binding.json`, `full-complete.json` | Sonuçların checkpoint/ortam bağlamı ve 100/100 tamamlanma kontrolü |

Cevap başına abstract üretim süresi, cevap üretim süresi, her ikisinin TTFT'si, sorudan ilk **cevap bölümüne** kadar geçen süre, toplam süre, üretim tokenları ve allocated/reserved/peak VRAM bulunur. TTFT ilk normal tokenın örneklenmesine kadardır; bunun anlamlı cevap metni olması garanti edilmez. Native `<think>` modu kapalıdır ama model talimata rağmen açıklama yazarsa ham metinde görünür. `stop` ve `length` ayrıdır; limite takılan cevap otomatik doğru/yanlış ilan edilmez.

Abstract kodlarının üretimi bitince cevap prefix'i yeniden prefill edilir. Bu tekrar hesaplama toplam süreye dahildir; doğrudan KV devamıyla aynı hız iddiasında bulunmayız. Tanı replay'i, RAM kopyası ve tanı dosyası yazımı üretim süresinin dışındadır; tanı süresi ayrı kaydedilir. Token toplamı modelin gerçekten seçtiği kapanış/EOS'u içerir; zorunlu eklenen kapanış tokenı üretilmiş sayılmaz.

Sonuçlar her tamamlanan cevapta `fsync` ile yazılır. `full` aynı komutla tekrar çalıştırıldığında kaydedilmiş soru/koşulları atlar. Yarıda kalan bir cevabı baştan üretir; token ortasından devam etmez. `train` son tamamlanmış checkpoint'ten devam eder; her 25 optimizer update ve aşama sonunda checkpoint alınır. Son checkpoint'ten sonraki işler tekrar edilebilir. Bir trace aşaması ortasında kesilirse o aşamanın trace üretimi yeniden yapılabilir. Loglarda yeniden deneme satırları bulunabilir; analizin checkpoint ve aşama/update kimliğini dikkate alması gerekir. Model dosyaları büyüyebilir; checkpoint ve aktivasyon dosyaları `.gitignore` içindedir. İndirilen model varsayılan HF cache'inde kalır, deney klasörüne kopyalanmaz.

## Sonuçtan ne çıkarabiliriz?

Önce `manual-review.csv` içindeki cevapları **gold ve referans çözümle** tek tek okuyup notlandırın. `exact_match_hint` yalnız metinsel yardımcı eşleşmedir; matematiksel doğruluk değildir. Kod otomatik accuracy basarak başarı iddiasında bulunmaz; CSV'deki elle verilen kararları export sırasında korur. `summary.json` accuracy alanı bu pilotta otomatik doldurulmaz.

`trained_abstract > trained_direct` gözlemi, bu checkpoint'te abstract bağlamın katkısına dair ön kanıttır; tek başına semantik bir dil öğrenildiğini göstermez. Dört koşul, aynı veriyle ayrıca eğitilmiş **kısa metinsel CoT** kontrolünü içermez. Özel alfabenin metne üstünlüğü iddiası için o ek eğitim kontrolü ve eşitlenmiş bütçeler gerekir. 25 soru küçük bir pilottur; her soru dört yüzde puanı oynatır. RL içermeyen LoRA warm-up'ın başarısızlığı makaledeki tam yöntemi çürütmez.

Opsiyonel `interventions`, eğitimden sonra aynı sorunun kodlarını karıştırır, rastgele kodlarla değiştirir, başka sorunun kodlarıyla değiştirir veya tek kodu tekrarlar. Bu, ana dört çıktı arasındaki kıyastan farklı olarak **aynı abstract koşulun bağlamına müdahale** eder. Her müdahalede cevap prefix'i sıfırdan hesaplanır; orijinal kodlara ait KV belleği kullanılmaz. Aksi halde değiştirdiğimiz metne rağmen eski bağlam bilgisi sonucu etkileyebilirdi. Müdahale cevapları `interventions.jsonl` dosyasına yazılır; ana 100 cevap değiştirilmez.

Referanslar: [Abstract-CoT makalesi](https://arxiv.org/abs/2604.22709), [Berty'nin resmî olmayan uygulaması](https://github.com/bertybaums/abstract-cot). Hazırlık ve doğrulama kaydı: [experiment-log.md](experiment-log.md).

Token adları/prompt ve batching değiştiği için önceki manifest/checkpoint kullanılmamalıdır. İlk GPU koşusundan önce güncel kodla smoke çalıştırın.

## Kaydedilmiş modelle inference ve abstract modunu açma/kapatma

Eğitim, LoRA adapter'ını, **öğrenilmiş 66 token satırını** ve tokenizer'ı `latest.json` dosyasının gösterdiği checkpoint'e kaydeder. Eğitimden sonra orijinal Qwen3-4B + bu checkpoint birlikte kullanılabilir. Yalnız adapter dosyasını taşımak yeterli değildir; `token_rows.pt` ve genişletilmiş tokenizer da gereklidir.

Komutlar etkin sanal ortam içindir. PowerShell'de `python` yerine doğrudan `.\.venv\Scripts\python.exe` kullanabilirsiniz; örneğin `.\.venv\Scripts\python.exe infer.py --backend hf --test-limit 3 --mode both`.

vLLM için eğitim ve export_model.py tamamlandıktan sonra WSL/vLLM ortamında küçük inference testi:

```bash
python infer.py --test-limit 3 --mode both
```

Bu komut sabit test kümesinin ilk üç sorusunda eğitilmiş checkpoint'i abstract açık/kapalı karşılaştırır; **altı cevap** üretir. Eğitim veya orijinal model baseline'ı çalıştırmaz. Varsayılan örneklerde gold cevaplar da kaydedilir. Ana dört koşullu karşılaştırma `python vllm_run.py full` ile yapılır; `run.py full` HF referansıdır.

Kendi sorunuzu verin:

```bash
python infer.py --question "Find the integer roots of x^2 - 7x + 12 = 0." --mode abstract
python infer.py --question "Find the integer roots of x^2 - 7x + 12 = 0." --mode direct
```

`--mode abstract`: Kod `<beginabstract>` ekler, yalnız 64 kod tokenı/kapanışa izin vererek en fazla 128 üretim adımı yapar; ardından normal cevap üretir. `--mode direct`: Abstract bölüm eklenmez; aynı eğitilmiş modelden doğrudan cevap istenir. `--mode both`: Aynı sorular iki koşulda sırayla çalıştırılır. Bu seçim Qwen'in yerleşik `<think>` anahtarı değildir; native thinking her iki koşulda da kapalıdır. Direct talimatına rağmen model açıklama yazarsa ham cevap korunur.

Soru dosyası da verebilirsiniz. `questions.json` biçimi:

```json
[
  {"id": "my-001", "problem": "Find the integer roots of x^2 - 7x + 12 = 0.", "gold": "3 and 4"},
  {"id": "my-002", "problem": "Your next question here."}
]
```

```bash
python infer.py --questions questions.json --mode both --output experiments/my-inference-001
```

`gold` ve `solution` opsiyoneldir; varsa yalnız kayıt/inceleme için kullanılır, inference promptuna eklenmez. Gold'u olmayan sorular yanlış sayılmaz. `--test-limit` yalnız soru dosyası/özel soru verilmediğinde kullanılır. `--diagnostic-samples 0` vektör kaydını kapatır; varsayılan ilk üç soruda FP32 predictor vektörleri kaydedilir. `--config` farklı bir eğitim config'i seçer. Model yükleme/ısınma süreleri ayrı kaydedilir; soru süreleri bunları içermez.

### Tek başına taşınabilir Hugging Face modeli

```bash
python export_model.py
```

Bu ayrı komut **tamamlanmış checkpoint'teki LoRA ağırlıklarını temel modele birleştirir; 66 yeni satırı gerçek embedding/output matrisine yerleştirir**. Standart Qwen3 mimarisi, config, tokenizer ve bütün model ağırlıkları `experiments/abstract-cot-qwen3-4b-pilot-002/exported-model/` içine yazılır. Temel model ağırlıkları dahil olduğu için disk maliyeti birkaç GB'dır. Yarım yazılmış çıktı `.exporting` klasöründe kalır; mevcut çıktı üzerine sessizce yazılmaz. Başka hedef için `--output PATH`, başka eğitim için `--config PATH` kullanın.

```bash
python infer.py --model-dir experiments/abstract-cot-qwen3-4b-pilot-002/exported-model --question "Find the integer roots of x^2 - 7x + 12 = 0." --mode both
```

Taşıma için **exported-model klasörünün tamamını**, inference için bu repoyu ve bağımlılıkları alın. Export klasöründe soru veri seti bulunmaz; `--model-dir` kullanırken `--question` veya `--questions` gerekir. Adapter veya HF cache'deki eski temel modele ihtiyaç duyulmaz. Model dosyalarının hash'leri yüklemeden önce doğrulanır.

Birleştirme sonrasında dosya standart `AutoModelForCausalLM` ile yüklenebilir. Ancak sıradan `generate()` çağrısı bizim özel alfabe maskelemesini kendiliğinden uygulamaz; abstract mod için inference scriptinin evre/kısıt mantığı gerekir. BF16 LoRA birleştirmesi küçük yuvarlama farkları yaratabilir; adapter ve birleşik yolun bit düzeyinde aynı olacağını iddia etmiyoruz. CPU küçük-model testi, birleştirme öncesi/sonrası ve HF yeniden yükleme çıktılarının sayısal tutarlılığını sınar. Export, eğitim bitince otomatik başlamaz; disk kullanımını kontrol ederek bu komutu siz çalıştırırsınız.

### Inference ne kaydediyor?

Varsayılan hedef eğitim çıktısı altındaki `inference/<kimlik>/`; birleşik modelde `exported-model/inference/<kimlik>/`. Özel `--output` verilebilir. Aynı komut kayıtlı soru/koşulları atlayarak devam eder. Soru, checkpoint, mod, kod/ortam veya tanı ayarı değişirse ayrı kimlik gerekir; sabit hedefte uyumsuz kayıtlar karıştırılmaz.

| Dosya | İçerik |
|---|---|
| `manifest.json` | Checkpoint/ağırlık hash'leri, model/config, soru listesi, prompt, mod, ortam ve decoding kimliği |
| `answers.jsonl` | Tam ham cevaplar; abstract/normal token ID ve metinleri; varsa gold/referans; iki üretim evresinin süre, TTFT, token ve bitiş bilgileri; VRAM allocated/reserved/peak |
| `answers.md` | Soruyu, gold'u, abstract diziyi ve cevabı kolay okunur biçimde gösterir |
| `manual-review.csv` | Elle doğruluk kararı ve açıklama; tekrar export sırasında bu alanlar korunur |
| `summary.json` | Beklenen/kaydedilmiş cevap sayısı, tamamlanma, cevap token tavanı ve süre özeti; accuracy elle değerlendirmeye kadar boş |
| `events.jsonl`, `gpu.jsonl` | Aşama/hata/model yükleme süreleri ve zaman damgalı GPU ölçümleri |
| `diagnostics/*.pt` | Seçili sorularda abstract/cevap tahmin konumlarının FP32 son katman vektörleri; token embedding'i değildir |
| **`outputs.md`, `outputs.json`** | **Hangi dosyalar kaydedilmiş?** Dosya yolları, boyutlar ve SHA-256 hash'leri; kendilerini hash listesine katmazlar |

Envanter normal tamamlanma ve yakalanabilir hata/kesinti sonrasında yenilenir; elektrik kesintisinde veya zorla öldürülen süreçte güncel olmayabilir. Ham JSONL cevaplar her tamamlanan cevapta kalıcı yazılır. Ara abstract hazırlığı ve cevap için tekrar prefill soru süresine dahildir; tanı replay/kopyalama/yazma maliyeti dahil değildir. Token tavanına takılmak ve yanlış cevap vermek ayrı tutulur. Kaydı olmayan attention ağırlıkları, tüm katmanların KV'si veya enerji integrali gibi ölçümler tutulmuş gibi raporlanmaz.

Export dosyalarının kökeni ve hash listesi `exported-model/abstract_cot_export.json` içindedir. Büyük model/checkpoint dosyaları Git'e eklenmez.

## EEG skill'i

Deney hazırlama yaklaşımı `skills/eren-experiment-generator/` altında **Eren-Experiment-Generator (EEG)** olarak tutulur. Kişisel skill kurulumu bu makinede `~/.codex/skills/eren-experiment-generator/` konumundadır. Kullanım: `$eren-experiment-generator`. Skill; bilimsel kontrolleri, smoke/full/inference ayrımını, ölçüm/kayıt sözleşmesini ve dürüst sonuç raporlamayı yönlendirir; kendiliğinden GPU işi başlatma veya push izni vermez.

## Aynı vLLM full sonucunda içerik müdahaleleri

```bash
python vllm_run.py interventions
```

Kaynak varsayılan .../vllm/full; hedef .../vllm/interventions. Başka kaynak için --full-output PATH kullanılabilir. Aynı model/veri/engine/sürüm kimliği aranır. shuffled, random, other_question, repeated müdahaleleri kayıtlı abstract kodları değiştirir; abstract hazırlığı tekrar üretilmez. Cevap aynı vLLM backend’inde yeniden üretilir. seconds değiştirilmiş cevap yürütmesidir; kaynak hazırlık maliyeti shared_preparation_seconds alanında ayrıdır. Bu süreyi full’ün bütün-soru süresiyle aynı kapsamdaymış gibi kıyaslamayın. Boş/etkisiz müdahaleler işaretlenir. Resume eksik soru/koşulları tamamlar.

Tanı dosyaları orijinal soru indeksini taşır. answers.jsonl içindeki diagnostic_capture=false online hook olmadığı anlamına gelir; sonradan kaydedilen tanıların durumunu diagnostics.jsonl defteri ve hash’leri gösterir.

Çevrimdışı WSL oturumunda bütün sabit model revision’ları cache’deyse export HF_HUB_OFFLINE=1 kullanılabilir. Eksik cache’i indirmez veya ağ kısıtını aşmaz. unset HF_HUB_OFFLINE o terminalde eski davranışı geri getirir.

Donör seçimi sabit test sırasının bir sonraki boş olmayan başka sorusuna döngüsel kaydırmadır; vLLM tamamlanma sırası seçimde kullanılmaz. Bütün diziler doluyken her kaynak bir kez donör olur ve öz-donör yoktur. Boş kaynaklar varsa donör tekrarı oluşabilir; donor_id ve etkisiz müdahale notları kaydedilir. Full ve interventions aynı --diagnostic-samples değerini kullanmalıdır (varsayılan 3); bu alan doğrulama imzasının parçasıdır.
