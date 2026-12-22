"""Proje kodunu tek, kendi kendine yeten bir Colab defterine gömer."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ["tjk/__init__.py", "tjk/config.py", "tjk/parse.py", "tjk/layout.py", "tjk/fetch.py", "tjk/db.py", "tjk/features.py", "tjk/model.py", "tjk/predict.py", "tjk/__main__.py"]


def md(s):
    return {"cell_type": "markdown", "metadata": {}, "source": s}


def code(s):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}


cells = [
    md("# TJK Veri Toplayıcı\n\nHücreleri yukarıdan aşağıya sırayla çalıştır (her hücrenin solundaki ▶).\n"
       "Veriler Google Drive'ında **TJK** klasörüne kaydedilir."),
    md("## 1) Google Drive'ı bağla\nİzin penceresi açılır, hesabını seçip onayla."),
    code("from google.colab import drive\n"
         "drive.mount('/content/drive')\n"
         "import os\n"
         "os.environ['TJK_DATA'] = '/content/drive/MyDrive/TJK'\n"
         "os.makedirs(os.environ['TJK_DATA'], exist_ok=True)\n"
         "print('Veri klasörü:', os.environ['TJK_DATA'])"),
    md("## 2) Kurulum (her oturumda bir kez)"),
    code("!pip -q install pdfplumber\n%cd /content"),
]
for f in FILES:
    src = (ROOT / f).read_text(encoding="utf-8")
    cells.append(code(f"%%writefile /content/{f}\n{src}" if f != "tjk/__init__.py"
                      else "import os\nos.makedirs('/content/tjk', exist_ok=True)\nopen('/content/tjk/__init__.py', 'w').close()"))
cells += [
    md("## 3) Tek PDF testi\nBu hücrenin çıktısını kopyalayıp Claude'a gönder. Ayrıştırıcının gerçek PDF'le uyumunu kontrol edeceğiz."),
    code("!cd /content && python -m tjk test-pdf 2024-03-01 Antalya"),
    md("## 4) Geçmiş veriyi çek\nÖnce kısa bir aralıkla dene (1 ay). Sorun yoksa başlangıç tarihini geri çek (ör. 2019-01-01).\n"
       "Oturum kapanırsa aynı hücreyi tekrar çalıştır, kaldığı yerden devam eder."),
    code("!cd /content && python -m tjk gecmis --baslangic 2024-03-01 --bitis 2024-03-31"),
    md("### 4b) İndirilmiş PDF'leri yeniden işle\nKod güncellendiğinde PDF'leri tekrar indirmeden, yeni ayrıştırıcıyla baştan okur. Hızlıdır."),
    code("!cd /content && python -m tjk yeniden-isle"),
    md("## 5) Özet ve ilk bakış"),
    code("!cd /content && python -m tjk ozet\n"
         "import sqlite3, pandas as pd\n"
         "con = sqlite3.connect(os.environ['TJK_DATA'] + '/tjk.sqlite')\n"
         "df = pd.read_sql('''SELECT m.gun, m.sehir, r.race_no, r.breed, r.distance, r.surface, u.*\n"
         "                    FROM runners u JOIN races r ON r.id=u.race_id JOIN meetings m ON m.id=r.meeting_id''', con)\n"
         "print(len(df), 'satır')\n"
         "df.head(20)"),
    md("### Favori ne sıklıkla kazanıyor? (ilk sağlama)"),
    code("fav = df.dropna(subset=['odds']).sort_values('odds').groupby('race_id').head(1)\n"
         "print('Favorinin kazanma oranı: %', round(100 * (fav.finish_pos == 1).mean(), 1))"),
    md("# AŞAMA 2: Model\n"
       "Değişkenleri kurar (atın formu, mesafe/pist uyumu, jokey/antrenör/aygır istatistikleri), "
       "modeli eskiden yeniye eğitir ve **hiç görmediği son dönemde** test eder. 1-2 dakika sürer.\n\n"
       "Çıktıdaki tabloyu Claude'a gönder. Sonuçlar Drive'daki TJK klasörüne `model_raporu.csv` ve "
       "`test_tahminleri.csv` olarak da kaydedilir."),
    code("!cd /content && python -m tjk model"),
    md("# AŞAMA 3: Yarış öncesi tahmin\n"
       "**Her yarış günü:** 1) üstteki kurulum hücrelerini çalıştır, 2) aşağıdaki hücreleri sırayla çalıştır.\n\n"
       "Önce veritabanı dünün sonuçlarıyla güncellenir, sonra model eğitilir (haftada bir yeterli), "
       "sonra bugünün programı için tahmin yapılır."),
    md("### a) Veriyi güncelle (son 3 gün)"),
    code("!cd /content && python -m tjk gunluk"),
    md("### b) Modeli eğit ve kaydet (1-2 dk, haftada bir yeterli)"),
    code("!cd /content && python -m tjk model-egit"),
    md("### c) Bugünün tahmini\nBaşka bir gün için `--gun 2026-12-24` ekleyebilirsin."),
    code("!cd /content && python -m tjk tahmin"),
    md("### d) Tahmin sayfasını göster"),
    code("import glob, os\nfrom IPython.display import HTML, display\n"
         "f = sorted(glob.glob(os.environ['TJK_DATA'] + '/tahmin_*.html'))[-1]\n"
         "print(f)\ndisplay(HTML(open(f, encoding='utf-8').read()))"),
    md("### e) Takip raporu\nŞimdiye kadarki bütün tahminleri gerçek sonuçlarla karşılaştırır (a hücresinden sonra çalıştır)."),
    code("!cd /content && python -m tjk takip"),
]

nb = {"cells": cells, "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3"},
                                   "colab": {"provenance": []}}, "nbformat": 4, "nbformat_minor": 5}
out = ROOT / "notebooks" / "TJK_Veri_Colab.ipynb"
out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print("yazıldı:", out)
