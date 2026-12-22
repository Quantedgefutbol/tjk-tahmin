"""Komut satırı.

  python -m tjk gecmis --baslangic 2024-01-01 --bitis 2024-12-31   # geçmiş verileri çek
  python -m tjk gunluk                                              # dün + bugün
  python -m tjk yeniden-isle                                        # indirilmiş PDF'leri tekrar ayrıştır
  python -m tjk model                                               # değişkenleri kur, modeli eğit, test et
  python -m tjk model-egit                                          # tahmin için modeli eğit ve kaydet
  python -m tjk tahmin --gun 2026-12-23                             # günün programına tahmin
  python -m tjk takip                                               # geçmiş tahminleri sonuçlarla karşılaştır
  python -m tjk ozet                                                # veritabanında ne var?
  python -m tjk test-pdf 2024-03-01 Antalya                        # tek PDF'i indir, metnini ve sonucu göster
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta

from . import config, db
from .fetch import Fetcher
from .parse import parse_results_pdf, pdf_text


def _days(a: date, b: date):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


def _has_runners(con, g, sehir) -> bool:
    return con.execute("SELECT COUNT(*) FROM runners u JOIN races r ON r.id=u.race_id JOIN meetings m "
                       "ON m.id=r.meeting_id WHERE m.gun=? AND m.sehir=?", (g, sehir)).fetchone()[0] > 0


def collect(start: date, end: date, delay: float, cities=None, yeniden=False):
    print("Ayrıştırıcı sürümü:", config.SURUM)
    con = db.connect()
    f = Fetcher(delay)
    cities = cities or config.HIPODROMLAR
    toplam_at = 0
    for gun in _days(start, end):
        gunler = 0
        for sehir in cities:
            g = gun.isoformat()
            onceki = db.logged(con, g, sehir)
            if onceki == 404 and not yeniden and gun < date.today() - timedelta(days=2):
                continue  # daha önce bakıldı, yarış yoktu
            if onceki == 200 and not yeniden and _has_runners(con, g, sehir):
                continue
            status, path, url = f.results(gun, sehir)
            if status == 200:
                try:
                    m = parse_results_pdf(path)
                    if sum(len(r.runners) for r in m.races) == 0:
                        # yarışlar henüz koşulmamış (boş sonuç sayfası): kaydetme, sonra tekrar dene
                        path.unlink(missing_ok=True)
                        db.log_fetch(con, g, sehir, -3, url)
                        con.commit()
                        print(f"{g} {sehir:<11} sonuçlar henüz yok")
                        continue
                    n = db.save_meeting(con, g, sehir, m)
                    toplam_at += n
                    gunler += 1
                    print(f"{g} {sehir:<11} {len(m.races):>2} koşu, {n:>3} at")
                except Exception as e:  # bir PDF bozuksa tüm işi durdurma
                    status = -2
                    print(f"{g} {sehir:<11} AYRIŞTIRMA HATASI: {e}", file=sys.stderr)
            db.log_fetch(con, g, sehir, status, url)
            con.commit()
        if gunler == 0:
            print(f"{gun.isoformat()} yarış yok")
    print(f"Bitti. Bu çalıştırmada {toplam_at} at satırı eklendi.")


def reparse():
    print("Ayrıştırıcı sürümü:", config.SURUM)
    con = db.connect()
    rows = con.execute("SELECT gun, sehir FROM fetch_log WHERE status IN (200, -2) AND tur='sonuc'").fetchall()
    ok = hata = 0
    for g, sehir in rows:
        path = config.raw_path(date.fromisoformat(g), sehir)
        if not path.exists():
            continue
        try:
            m = parse_results_pdf(path)
            n = db.save_meeting(con, g, sehir, m)
            db.log_fetch(con, g, sehir, 200, config.sonuc_url(date.fromisoformat(g), sehir))
            print(f"{g} {sehir:<11} {len(m.races):>2} koşu, {n:>3} at")
            ok += 1
        except Exception as e:
            hata += 1
            print(f"{g} {sehir:<11} HATA: {e}", file=sys.stderr)
        con.commit()
    print(f"{ok} yarış günü yeniden işlendi, {hata} hata.")


def summary():
    print("Ayrıştırıcı sürümü:", config.SURUM)
    con = db.connect()
    q = lambda s: con.execute(s).fetchone()[0]
    print("Yarış günü :", q("SELECT COUNT(*) FROM meetings"))
    print("Koşu       :", q("SELECT COUNT(*) FROM races"))
    print("At satırı  :", q("SELECT COUNT(*) FROM runners"))
    print("Tarih aralığı:", q("SELECT MIN(gun) FROM meetings"), "→", q("SELECT MAX(gun) FROM meetings"))
    print("Koşu/gün   :", round(q("SELECT COUNT(*) FROM races") / max(1, q("SELECT COUNT(*) FROM meetings")), 1), "(normali 6-10)")
    print("Uyarı      :", q("SELECT COUNT(*) FROM parse_warnings"))
    for row in con.execute("SELECT gun, sehir, race_no, message FROM parse_warnings LIMIT 10"):
        print("   ", *row)


def test_pdf(gun: date, sehir: str):
    f = Fetcher()
    status, path, url = f.results(gun, sehir)
    print("URL:", url, "→", status)
    if status != 200:
        return
    txt = pdf_text(path)
    dump = config.DATA_DIR / f"test_{gun.isoformat()}_{sehir}.txt"
    dump.parent.mkdir(parents=True, exist_ok=True)
    dump.write_text(txt, encoding="utf-8")
    print("PDF metninin tamamı şuraya kaydedildi:", dump)
    print("----- SÜTUN 1 (ilk 30 satır) -----")
    print("\n".join(txt.splitlines()[:31]))
    m = parse_results_pdf(path)
    print("----- AYRIŞTIRMA SONUCU -----")
    print(f"{m.date} {m.city} | {len(m.races)} koşu, {sum(len(r.runners) for r in m.races)} at")
    for r in m.races:
        print(f"Koşu {r.race_no}: {r.post_time} {r.breed} {r.distance}m {r.surface} | {r.race_type} | "
              f"{len(r.runners)} at | en iyi {r.best_time}")
        for x in r.runners[:3] if r.race_no > 1 else r.runners:
            print(f"   {x.finish_pos or '-'} #{x.silk_no} {x.horse} [{x.equipment or ''}] | {x.jockey} | "
                  f"{x.trainer} | {x.weight}kg | HP {x.hp} | {x.time_str} | ganyan {x.odds} | {x.status}")
        for w in r.warnings:
            print("   UYARI:", w)


def main(argv=None):
    p = argparse.ArgumentParser(prog="tjk")
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gecmis")
    g.add_argument("--baslangic", required=True, type=date.fromisoformat)
    g.add_argument("--bitis", type=date.fromisoformat, default=date.today() - timedelta(days=1))
    g.add_argument("--bekleme", type=float, default=config.DEFAULT_DELAY)
    g.add_argument("--sehir", nargs="*")
    g.add_argument("--yeniden", action="store_true")
    d = sub.add_parser("gunluk")
    d.add_argument("--bekleme", type=float, default=config.DEFAULT_DELAY)
    sub.add_parser("yeniden-isle")
    sub.add_parser("ozet")
    sub.add_parser("model")
    me = sub.add_parser("model-egit")
    me.add_argument("--bitis", type=date.fromisoformat, default=None, help="bu tarihten önceki veriyle eğit")
    tp = sub.add_parser("tahmin")
    tp.add_argument("--gun", type=date.fromisoformat, default=date.today())
    tp.add_argument("--sehir", nargs="*")
    sub.add_parser("takip")
    sub.add_parser("site")
    t = sub.add_parser("test-pdf")
    t.add_argument("gun", type=date.fromisoformat)
    t.add_argument("sehir")
    a = p.parse_args(argv)

    if a.cmd == "gecmis":
        collect(a.baslangic, a.bitis, a.bekleme, a.sehir, a.yeniden)
    elif a.cmd == "gunluk":
        collect(date.today() - timedelta(days=3), date.today() - timedelta(days=1), a.bekleme)
    elif a.cmd == "yeniden-isle":
        reparse()
    elif a.cmd == "ozet":
        summary()
    elif a.cmd == "model":
        from .model import run
        run()
    elif a.cmd == "model-egit":
        from .model import train_save
        train_save(a.bitis)
    elif a.cmd == "tahmin":
        from .predict import predict_day, print_summary, write_report
        out = predict_day(a.gun, a.sehir)
        if len(out):
            print_summary(out)
            write_report(out, a.gun)
    elif a.cmd == "takip":
        from .predict import evaluate
        evaluate()
    elif a.cmd == "site":
        from .site import build
        build()
    elif a.cmd == "test-pdf":
        test_pdf(a.gun, a.sehir)


if __name__ == "__main__":
    main()
