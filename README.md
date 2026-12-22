# TJK Yarış Tahmini

Türkiye Jokey Kulübü yarışları için veri toplama, model ve günlük tahmin. Her şey GitHub üzerinde ücretsiz ve otomatik çalışır.

## Nasıl çalışır?

Her sabah 07:41'de (Türkiye saati) `.github/workflows/gunluk.yml` şunları yapar:

1. `veri` dalındaki veritabanını (`tjk.sqlite.gz`) alır.
2. TJK'dan son günlerin sonuç PDF'lerini indirip ekler (`python -m tjk gunluk`).
3. Modeli tüm geçmişle yeniden eğitir (`model-egit`).
4. Günün program PDF'lerini indirip her at için kazanma olasılığını hesaplar (`tahmin`).
5. Geçmiş tahminleri gerçek sonuçlarla karşılaştırır (`takip`) ve siteyi `docs/` klasörüne yazar (`site`).
6. Veritabanını `veri` dalına (tek commit, depo şişmez), tahminleri ve siteyi `main` dalına kaydeder.

Site GitHub Pages ile yayınlanır (Settings → Pages → Branch: `main`, klasör: `/docs`).

## Klasörler

| Yol | İçerik |
|---|---|
| `tjk/` | kod: indirme, PDF okuma (`layout.py`), veritabanı, değişkenler, model, tahmin, site |
| `data/tahminler/` | günlük tahmin CSV'leri (takip raporunun kaynağı) |
| `docs/` | yayınlanan site |
| `tests/` | testler (gerçek TJK PDF örnekleriyle) |
| `notebooks/` | Colab defteri (elle çalıştırmak için, artık şart değil) |

## Elle komutlar

```bash
pip install -r requirements.txt
python -m tjk gecmis --baslangic 2022-01-01   # geçmiş veri
python -m tjk model                            # modeli zaman sıralı test et (rapor)
python -m tjk model-egit                       # tahmin modelini eğit
python -m tjk tahmin --gun 2026-12-23          # tahmin
python -m tjk takip                            # tahmin performansı
python -m tjk site                             # siteyi üret
python -m pytest -q                            # testler
```

## Uyarı

Bu bir istatistik çalışmasıdır. Geçmiş testlerde model, piyasa oranlarına küçük ama anlamlı bilgi katıyor; ancak bu avantaj müşterek bahisteki kesintiyi (%25–30) aşacak büyüklükte değil.
