"""Statik web sitesi (GitHub Pages): docs/index.html + docs/gun/YYYY-MM-DD.html"""
from __future__ import annotations

import contextlib
import html
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from . import config
from .predict import NOTE, evaluate, page, render_races

TR = timezone(timedelta(hours=3))
HEDEF_ILK, HEDEF = 300, 500


def counter_html(n: int) -> str:
    pct = min(100, 100 * n / HEDEF)
    if n >= HEDEF:
        msg = "Hedefe ulaşıldı. Değerlendirme için Claude'a dönebilirsin."
    elif n >= HEDEF_ILK:
        msg = f"İlk değerlendirme için yeterli veri birikti. {HEDEF} koşuda sonuçlar daha güvenilir olacak."
    else:
        msg = f"Değerlendirme için en az {HEDEF_ILK} koşu gerekiyor."
    color = "#1f9d55" if n >= HEDEF_ILK else "#2f6fde"
    return (f"<div class='box'><b>Takip sayacı: {n} / {HEDEF} koşu</b>"
            f"<div style='background:#e8ecf3;border-radius:6px;height:12px;margin:8px 0'>"
            f"<div style='background:{color};width:{pct:.0f}%;height:12px;border-radius:6px'></div></div>"
            f"<span class='note'>{html.escape(msg)}</span></div>")


def build(docs: Path | None = None):
    docs = docs or config.DATA_DIR.parent / "docs"
    (docs / "gun").mkdir(parents=True, exist_ok=True)
    (docs / ".nojekyll").touch()
    files = sorted((config.DATA_DIR / "tahminler").glob("tahmin_*.csv"))
    days = []
    for f in files:
        gun = f.stem.split("_")[1]
        df = pd.read_csv(f)
        days.append((gun, df))
        body = (f"<nav><a href='../index.html'>← Ana sayfa</a></nav>"
                f"<h1>Tahmin · {datetime.fromisoformat(gun).strftime('%d.%m.%Y')}</h1>{NOTE}{render_races(df)}")
        (docs / "gun" / f"{gun}.html").write_text(page(f"Tahmin {gun}", body), encoding="utf-8")

    rep, n_takip = None, 0
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            rep = evaluate()
        except Exception as e:  # rapor bozulursa site yine çıksın
            print(f"Takip raporu oluşturulamadı: {e}")
    if rep:
        n_takip = int(rep["daily"]["kosu"].sum())
        d = rep["daily"].tail(14).iloc[::-1]
        rows = "".join(f"<tr><td>{pd.Timestamp(g).strftime('%d.%m')}</td><td class='n'>{r.kosu}</td>"
                       f"<td class='n'>{r.model_isabet}</td><td class='n'>{r.favori_isabet}</td></tr>"
                       for g, r in d.iterrows())
        takip = (f"<p class='k'>{html.escape(rep['head'])}</p><ul>"
                 + "".join(f"<li>{html.escape(x)}</li>" for x in rep["lines"]) + "</ul>"
                 "<div class='tw'><table><tr><th>Gün</th><th class='n'>Koşu</th><th class='n'>Model kazandı</th>"
                 f"<th class='n'>Favori kazandı</th></tr>{rows}</table></div>")
    else:
        takip = "<p class='k'>Henüz sonucu belli olan tahmin yok. İlk tahmin gününden sonraki sabah dolmaya başlar.</p>"

    now = datetime.now(TR).strftime("%d.%m.%Y %H:%M")
    parts = [f"<h1>TJK Yarış Tahminleri</h1><p class='note'>Son güncelleme: {now} (Türkiye saati). "
             "Her sabah otomatik güncellenir.</p>", counter_html(n_takip)]
    (config.DATA_DIR / "takip_sayac.txt").write_text(str(n_takip))
    if days:
        gun, df = days[-1]
        parts.append(f"<div class='box'><h3>Takip raporu: geçmiş tahminler ve gerçek sonuçlar</h3>{takip}</div>")
        parts.append(f"<h2 style='font-size:19px'>Son tahmin · {datetime.fromisoformat(gun).strftime('%d.%m.%Y')}</h2>"
                     f"{NOTE}{render_races(df)}")
        links = " ".join(f"<a href='gun/{g}.html'>{datetime.fromisoformat(g).strftime('%d.%m.%Y')}</a>"
                         for g, _ in reversed(days[-60:]))
        parts.append(f"<h3>Geçmiş günler</h3><nav>{links}</nav>")
    else:
        parts.append("<p>Henüz tahmin yok.</p>")
    (docs / "index.html").write_text(page("TJK Yarış Tahminleri", "".join(parts)), encoding="utf-8")
    print(f"Site güncellendi: {docs / 'index.html'} ({len(days)} gün)")
