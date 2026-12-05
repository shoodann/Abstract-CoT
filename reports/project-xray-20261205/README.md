# Abstract-CoT proje röntgeni — 5 Aralık 2026

İki PDF, aynı 16 ana bölümün teknik ve sezgisel anlatımlarıdır. Kavram açıklamaları,
sürüm kronolojisi, gerçek cevaplar, grafikler, maliyet ve geçerlilik incelemesi içerir.
PDF kaynakları bu klasörde Markdown olarak da korunur.

## Çıktılar

- [Teknik PDF](../../output/pdf/abstract-cot-proje-rontgeni-teknik-20261205.pdf)
- [Sezgisel PDF](../../output/pdf/abstract-cot-proje-rontgeni-sezgisel-20261205.pdf)
- `audit.json`: 61 koşulun metrikleri, veri kimlikleri, kaynak hash’leri, eşlenmiş karşılaştırmalar ve günlük özetleri.
- `data/metrics.csv`: kalite, token, süre, TTFT, durma/tavan ve kod kullanım ölçümleri.
- `data/answer_label_provenance.csv`: 4.400 vLLM yanıtının hash’i, eski inceleme etiketi ve kaynak yolu.
- `data/masked_answer_label_provenance.csv`: ayrıca 500 maskeli HF yanıtının hash’i ve otomatik etiketi.
- `data/integrity.csv`: koşul başına kayıt, benzersiz soru ve etiket sayıları; 500 maskeli HF kayıt ayrıca sayılır.
- `data/v7_paired_comparisons.csv`: aynı sorularda kazanç/kayıp ve keşifsel exact McNemar sonuçları.
- `data/paired_examples.json`: seçilen dört karşılaştırmanın tam gerçek cevapları ve metadatası; üç farklı soru içerir.
- `data/mask_probe.json`: abstract konum olmadan dolaylı bilgi yolunu gösteren küçük CPU kontrolü.
- `figures/`: altı ortak bilimsel grafik; PDF’ler aynı sayılardan oluşturulur.
- `section-page-map.json`: iki PDF’nin eşleşen bölüm/sayfa haritası.
- `pdf-validation.json`: render ve sınır kontrolleri, sayfa/yer imi sayıları, görsel kontrol kaydı.
- `cpu-tests-local.log`: yerel test denemesi; 59 test, 46 normal tamamlanma, 12 Windows dosya temizleme ERROR, 1 skip.

## Kanıtın sınırı

Bütün yanıtlar bu turda bağımsız olarak elle yeniden notlandırılmadı. V2–v7 vLLM
tabloları kayıtlı `correct_manual` kararlarını kullanır; bu alan adı kararın mutlaka
bu turda insan tarafından verildiğini göstermez. V7 maskeli HF tablosu `auto_ok`
alanındandır. Pilot toplamları, doldurulmamış inceleme CSV’si nedeniyle tarihsel
rapordan alınmıştır. V7’nin ön ablasyon sayıları da kayıtlı ablasyon raporu
düzeyindedir; onu üreten ham scratch dosyaları repoda yoktur. Bu ayrımlar PDF’lerde
açıklanır. Seçilen gerçek örneklerin matematiği ayrıca kontrol edilmiştir.

## Model çalıştırmadan raporları yeniden üretme

Repo kökünden çalıştırın. Üretim/eğitim ortamına dokunmak yerine ayrı bir rapor ortamı kullanın:

```bash
python3 -m venv .venv-reports
source .venv-reports/bin/activate
python -m pip install -r reports/project-xray-20261205/requirements-reports.txt
python reports/project-xray-20261205/audit_evidence.py --root . --output reports/project-xray-20261205
python reports/project-xray-20261205/select_examples.py --root .
python reports/project-xray-20261205/build_reports.py --root . --output reports/project-xray-20261205
```

Windows’ta `.venv-reports/Scripts/python.exe` kullanılabilir; activation zorunlu değildir.
PDF renderer Windows Arial fontlarını, bulunmazsa Matplotlib DejaVu fontlarını kullanır.
`audit_evidence.py` ve örnek seçimi standart kütüphane ile çalışır. Raporu farklı
bir commit’te yeniden üretmek kaynak kimliğini doğal olarak değiştirir; mevcut
PDF’lerin kanıt kesiti `audit.json/git_head` alanıdır.

`probe_mask.py --root .` kontrolü isteğe bağlıdır ve mevcut HF/Torch ortamını ister;
yeni model indirmez, kaydetmez veya eğitmez. Raporların hazırlanmasında yeni GPU
eğitimi/inference koşusu başlatılmadı. Bilimsel kod değiştirilmedi; açık riskler raporlandı.
