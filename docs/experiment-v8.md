# V8 — HF üzerinde protokol onarımı

Bu deney yeni bir kayıp icat etmez. V7'nin Self-KL, sayı maskesi, CF ve unlikelihood
ağırlıkları korunur. Model Qwen3-4B; 2600 train / 100 validation / 100 test; dört
SFT fazı + 200 GRPO grubu; 128 abstract adımı; 2048 cevap / 4096 text token.
Aynı 100 soru **geliştirme setidir**; yeni holdout üzerinde doğrulama değildir.

## Değişenler ve nedeni

- Hakem tam soru, tam referans çözüm, gold ve her adayın tam cevabını görür. 450/100
  karakter kesmesi kaldırıldı. API bağlam/kota hatasında eğitim sessizce başka
  ödüle geçmez; başarısız grup güncellenmeden durur. Bu nedenle API token maliyeti artabilir.
- `judge-audit.jsonl`, başlık/anahtar bilgisi olmadan tam istek payload'ını ve yanıtını
  request_id ile saklar; GRPO metadata'sı aynı kimliği taşır. Kaynak API anahtarı kaydedilmez.
- Ana beş koşul ve dört müdahale HF'dedir. Sayı maskesi için vLLM kullanılmaz.
  HF değerlendirmesindeki eksik import onarıldı. Sayı maskesi **dolaylı bilgi yollarını
  tamamen kapatmaz**; bu deney strict bilgi darboğazı kanıtı değildir.
- GRPO örneklemesi sıcaklık 1, tekrar cezası 1, frekans cezası 0 ve n-gram engeli 0
  kullanır. Böylece rollout dağılımı puanlanan ham izinli-token politikasına uyar.
  Bu ayarlar SFT trace veya greedy final üretimin tekrar ayarlarını değiştirmez.
- Uyumlu baz HF yanıtları deneyler arasında önbellekten alınır. İlk HF koşusu yeniden
  hesaplanır; eski vLLM referanslarıyla karıştırılmaz. Kimlik, soru/gold, prompt,
  model revision, bütçe, ortam ve üretim kaynak koduna bağlıdır. Eksik/bozuk arşiv reddedilir.
  Cache hit kaydındaki süre **önceki referans koşusunun** süresidir; yeni ölçüm değildir.
- HF full sonrasında gereksiz export yapılmaz. İstenirse `python export_model.py`
  ayrıca çalıştırılabilir. Eski v7 dosyaları ve modelleri değiştirilmez.
- Aktivasyon tanısı üretim sayacından sonra causal replay'dir; maskeli cevabın
  gerçek online durumları değildir. Kayıtta bu sınır açıkça yazılır.

## Çalıştırma — repo kökü, mevcut HF CUDA ortamı

```bash
git fetch origin
git switch experiment-v8
git pull --ff-only origin experiment-v8
source .venv/bin/activate  # hedef makinedeki mevcut HF ortamının adı farklıysa onu kullan
python -m pip check
python -m unittest discover -s tests -p test_v8_protocol.py -v
python run.py check
python run.py smoke
```

Smoke tamamlanıp PASS sonuçları görüldükten sonra:

```bash
python run.py train
python run.py full
python run.py interventions
```

Her adımı ayrıca çalıştır; başarısız adımdan sonra sonraki komuta geçme. Eğitim ve
değerlendirme, aynı config/kaynaklar altında yeniden aynı komut verilerek devam eder.
Eski checkpoint'i v8 output'una kopyalama. HF koşusu vLLM'den daha yavaş olabilir;
smoke ölçümü olmadan tamamlanma süresi vaat edilmiyor. GPU koşusu burada yapılmadı.

## Kod kararlılığı: eğitim hedefi değil, ayrı tanı

```bash
python -m abstract_cot_pilot.stability --root experiments/abstract-cot-qwen3-4b-v8 --questions 5 --repeats 3
```

Aynı beş soruda üç seed ile sıcaklık-1 kod üretimi, ardından greedy cevap yapılır.
Her tekrar yeni prefix/cache ile başlar. `stability/answers.jsonl` tam dizileri,
gold, cevap ve süreleri; `pairs.csv` sıra benzerliği ve cevap aynılığını kaydeder.
Bu gözlemlerden yüksek sıra benzerliği = doğru düşünce sonucu çıkarılmaz.
Doğruluk sonradan gold ile kontrol edilir. Tanı ana skor ve süre ortalamasına katılmaz.

## Karşılaştırma ve karar

Beş ana koşul: original_direct, original_text, trained_abstract, trained_direct,
trained_text. Müdahaleler: shuffled, random, other_question, repeated. Ham yanıt,
gold, code/answer tokenları, TTFT, kapanış nedeni, zorunlu kapanış, GPU sayaçları ve
mevcut checkpoint/log kayıtları saklanır. Hakem istek/yanıt arşivi yenidir.

V7→V8 farkı birden fazla protokol onarımı içerdiğinden tek bileşenin etkisi değildir.
Öncelik: tam kanıtlı ödül, aynı HF mekanizması ve korunmuş metinsel beceri.
Abstract başarısını random/repeated ve trained_text ile birlikte değerlendir.
Bu koşudan önce yeni bir tutarlılık kaybı veya daha büyük model eklenmemiştir.

## Yerel doğrulama

Altı yeni CPU regresyon testi geçti: tam hakem içeriği, gerçek istemci payload/arşivi,
anahtarın kaydedilmemesi, HF maske importları, beş koşullu uçtan uca mock + cache
yeniden kullanımı, bozuk cache reddi ve exact-policy sözleşmesi. Sayılar test
metotlarını değil doğrulanan davranışları listeler; altı test metodudur. CUDA/GPU
koşusu henüz yapılmadı. Günlük: `verification/v8-cpu-tests.log`. Cache
aktivasyon dosyalarını yeni run’a kopyalamaz; kaynak run ve eski tanı yolu metadata’da korunur.

Ek eski hakem kontrollerinde istemci/retry ve JSON parse testleri geçti; canlı API testi anahtar yokluğunda atlandı. Küçük-model GRPO testinde Windows memory-mapped model.safetensors dosyasını temizlerken WinError 5 oluştu. Bu nedenle bütün eski test takımının geçtiği iddia edilmiyor.
