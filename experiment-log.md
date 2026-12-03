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
