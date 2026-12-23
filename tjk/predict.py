"""Aşama 3: yarış öncesi tahmin.

Günün program PDF'lerini indirir, her at için kazanma olasılığını hesaplar ve
Drive'a okunması kolay bir HTML sayfası + CSV yazar.

Olasılık   : modelin bu atın kazanma ihtimali (koşu içinde toplam %100)
Adil ganyan: 1 / olasılık. Bahis anındaki ganyan bundan belirgin YÜKSEKSE at "değerli" sayılabilir.
"""
from __future__ import annotations

import html
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .features import build, load
from .fetch import Fetcher
from .layout import parse_layout
from .model import race_norm


def _program_rows(m, gun: date, sehir: str, rid0: int) -> pd.DataFrame:
    rows = []
    for k, r in enumerate(m.races):
        for x in r.runners:
            if x.status == "withdrawn":
                continue
            rows.append(dict(
                gun=pd.Timestamp(gun), sehir=sehir, race_id=rid0 - k, race_no=r.race_no, post_time=r.post_time,
                race_type=r.race_type, breed=r.breed, distance=r.distance, surface=r.surface, prize1=r.prize1,
                runner_id=-(len(rows) + 1) + rid0 * 100, finish_pos=np.nan, silk_no=x.silk_no, horse=x.horse,
                equipment=x.equipment, status="declared", jockey=x.jockey, trainer=x.trainer, age=x.age,
                sex=x.sex, weight=x.weight, sire=x.sire, hp=x.hp, time_sec=np.nan, odds=np.nan,
                start_no=x.start_no, last6=x.last6, days_off=x.days_off, conditions=r.conditions))
    return pd.DataFrame(rows)


def predict_day(gun: date, cities=None, pdfs: dict | None = None, model_obj=None) -> pd.DataFrame:
    """pdfs: {şehir: pdf_yolu} verilirse indirmez (test için)."""
    import joblib

    obj = model_obj or joblib.load(config.DATA_DIR / "model.joblib")
    if pd.Timestamp(obj["trained_until"]) >= pd.Timestamp(gun):
        print(f"UYARI: model {obj['trained_until']} tarihine kadar eğitilmiş; {gun} için sonuçlar iyimser olur.")

    progs = []
    f = Fetcher()
    for i, sehir in enumerate(cities or (list(pdfs) if pdfs else config.HIPODROMLAR)):
        if pdfs and sehir in pdfs:
            path = Path(pdfs[sehir])
        else:
            url = config.program_url(gun, sehir, "EN")
            path = config.raw_path(gun, sehir, "program")
            if f.get_pdf(url, path) != 200:
                continue
        m = parse_layout(path, program=True)
        if m and m.races:
            progs.append(_program_rows(m, gun, sehir, rid0=-(i + 1) * 1000))
            print(f"{sehir}: {len(m.races)} koşu, {sum(len(r.runners) for r in m.races)} at")
    if not progs:
        print("Bu tarihte program bulunamadı.")
        return pd.DataFrame()
    prog = pd.concat(progs, ignore_index=True)

    hist = load()
    last = hist["gun"].max()
    hist = hist[hist["gun"] < pd.Timestamp(gun)]
    gap = (pd.Timestamp(gun) - hist["gun"].max()).days
    if gap > 7:
        print(f"UYARI: veritabanının son günü {hist['gun'].max().date()} ({gap} gün önce). "
              f"Atların son formu eksik; önce 'gecmis' ile veriyi güncelle.")
    extra = prog[["runner_id", "start_no", "last6", "days_off", "conditions"]]
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        full = build(pd.concat([hist, prog.drop(columns=["start_no", "last6", "days_off", "conditions"])],
                               ignore_index=True))
    out = full[full["race_id"] < 0].merge(extra, on="runner_id", how="left")
    out["s"] = obj["clf"].predict_proba(out[obj["feats"]].astype(float))[:, 1]
    out["olasilik"] = race_norm(out, "s")
    out["adil_ganyan"] = (1 / out["olasilik"]).round(2)
    out["sira"] = out.groupby("race_id")["olasilik"].rank(ascending=False, method="first").astype(int)
    out["gecmis_kosu"] = out["h_starts"].astype(int)
    return out.sort_values(["sehir", "race_no", "sira"])


REPORT_COLS = ["sehir", "race_no", "post_time", "conditions", "distance", "surface", "sira", "silk_no",
               "start_no", "horse", "jockey", "trainer", "weight", "last6", "gecmis_kosu", "olasilik", "adil_ganyan"]

CSS = """body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;margin:0 auto;max-width:860px;padding:12px;color:#1a1a1a;background:#fafafa}
h1{font-size:21px;margin:6px 0}h2{font-size:17px;margin:22px 0 4px}h3{font-size:15px;margin:18px 0 6px}
p.k{color:#555;font-size:13px;margin:0 0 6px}.note{font-size:12.5px;color:#666;line-height:1.45}
table{border-collapse:collapse;width:100%;font-size:14px;background:#fff}th,td{padding:5px 6px;border-bottom:1px solid #e5e5e5;text-align:left}
th{font-size:12px;color:#666;font-weight:600}td.n{text-align:right;font-variant-numeric:tabular-nums}
.bar{height:8px;background:#2f6fde;border-radius:4px}.top td{font-weight:600}
nav a{margin-right:10px;font-size:14px}pre{background:#fff;border:1px solid #e5e5e5;padding:10px;font-size:12.5px;overflow-x:auto;white-space:pre-wrap}
.box{background:#fff;border:1px solid #e5e5e5;border-radius:8px;padding:10px 12px;margin:10px 0}
.box ul{margin:6px 0;padding-left:18px;font-size:14px;line-height:1.5}.tw{overflow-x:auto}
.agfb{margin:6px 0;padding:6px 12px;font-size:13px;border:1px solid #2f6fde;border-radius:6px;background:#fff;color:#2f6fde}
input.agf{width:46px;font-size:16px;text-align:right;border:1px solid #bbb;border-radius:4px;padding:3px}
@media (max-width:560px){body{padding:8px}table{font-size:13px}th,td{padding:4px 3px}td.bc,th.bc,.agfm :is(td,th):is(:nth-child(3),:nth-child(4)){display:none}}"""


# Model + yarış öncesi AGF birleşimi: p ∝ model^A · (AGF + 0.5)^B, koşu içinde toplam %100.
# Ağırlıklar 15.09–24.11.2026 arası, AGF'si yarıştan önce kaydedilmiş 207 koşudan (modelin görmediği dönem).
# 5 parçalı çapraz test, logloss: AGF 1.857 · model 1.850 · birleşik 1.817. Örnek küçük; takip hesabına katılmaz.
AGF_W_MODEL, AGF_W_AGF = 0.71, 0.49

AGF_JS = """<script>
document.querySelectorAll('table.kosu').forEach(function(t){
  var rows=[].slice.call(t.querySelectorAll('tr[data-p]')),b=document.createElement('button'),m=document.createElement('span');
  b.type='button';b.className='agfb';b.textContent='AGF gir';m.className='note';
  t.parentNode.after(b,m);
  b.onclick=function(){
    b.remove();t.classList.add('agfm');
    m.textContent=' Her atın AGF yüzdesini yaz. Koşmayan atı boş bırak.';
    t.rows[0].insertAdjacentHTML('beforeend',"<th class='n'>AGF %</th>");
    rows.forEach(function(r){
      var c=r.insertCell(),i=document.createElement('input');
      c.className='n';i.className='agf';i.inputMode='decimal';
      i.setAttribute('aria-label','AGF: '+r.cells[1].textContent);
      i.oninput=hesapla;c.appendChild(i);
    });
    rows[0].querySelector('input').focus();
  };
  function goster(r,p,mx){
    r.querySelector('.po').textContent=p===null?'–':'%'+(100*p).toFixed(1);
    r.querySelector('.pa').textContent=p===null?'–':(1/p).toFixed(2);
    r.querySelector('.bar').style.width=(p===null?0:100*p/mx).toFixed(0)+'%';
  }
  function hesapla(){
    var top=0,bad=false,v=rows.map(function(r){
      var x=r.querySelector('input').value.trim().replace('%','').replace(',','.');
      if(x==='')return null;
      x=Number(x);if(!(x>=0&&x<=100)){bad=true;return null;}
      top+=x;return x;});
    var ok=!bad&&top>=85&&top<=115,ps;
    if(ok){
      ps=rows.map(function(r,i){return v[i]===null?null:Math.pow(+r.dataset.p,__A__)*Math.pow(v[i]+0.5,__B__);});
      var s=ps.reduce(function(a,x){return a+(x||0);},0);
      ps=ps.map(function(x){return x===null?null:x/s;});
      m.textContent=' Olasılık ve Adil artık model + AGF birleşimini gösteriyor.';
    }else{
      ps=rows.map(function(r){return +r.dataset.p;});
      m.textContent=bad?' AGF 0 ile 100 arasında bir sayı olmalı.':' AGF toplamı %'+top.toFixed(0)+'. Toplam 100 civarına gelince hesaplanır.';
    }
    var mx=Math.max.apply(null,ps.map(function(x){return x||0;}));
    rows.forEach(function(r,i){goster(r,ps[i],mx);r.className=ps[i]===mx?'top':'';});
  }
});
</script>""".replace("__A__", str(AGF_W_MODEL)).replace("__B__", str(AGF_W_AGF))


def page(title: str, body: str) -> str:
    return (f"<!DOCTYPE html><html lang='tr'><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width,initial-scale=1'><title>{html.escape(title)}</title><style>{CSS}</style>"
            f"</head><body>{body}{AGF_JS}</body></html>")


def render_races(out: pd.DataFrame) -> str:
    parts = []
    for (sehir, rno), g in out.sort_values(["sehir", "race_no", "sira"]).groupby(["sehir", "race_no"], sort=True):
        r0 = g.iloc[0]
        cond = "" if pd.isna(r0.get("conditions")) else str(r0.get("conditions"))
        dist = "" if pd.isna(r0.get("distance")) else f"{int(r0.distance)} m"
        surf = "" if pd.isna(r0.get("surface")) else str(r0.surface)
        pt = "" if pd.isna(r0.get("post_time")) else str(r0.post_time)
        parts.append(f"<h2>{html.escape(sehir)} · {rno}. koşu · {pt}</h2>"
                     f"<p class='k'>{html.escape(cond)} · {dist} {html.escape(surf)}</p>"
                     "<div class='tw'><table class='kosu'><tr><th>#</th><th>At</th><th>Jokey</th><th>Son 6</th>"
                     "<th class='n'>Olasılık</th><th class='bc'></th><th class='n'>Adil</th></tr>")
        mx = g["olasilik"].max()
        for _, x in g.iterrows():
            yeni = " <span class='note'>(geçmişi yok)</span>" if x.gecmis_kosu == 0 else ""
            last6 = "" if pd.isna(x.last6) else str(x.last6)
            parts.append(
                f"<tr data-p='{x.olasilik:.6f}' class='{'top' if x.sira == 1 else ''}'><td>{int(x.silk_no)}</td>"
                f"<td>{html.escape(str(x.horse))}{yeni}</td><td>{html.escape(str(x.jockey or ''))}</td>"
                f"<td>{html.escape(last6)}</td><td class='n po'>%{100 * x.olasilik:.1f}</td>"
                f"<td class='bc' style='width:18%'><div class='bar' style='width:{100 * x.olasilik / mx:.0f}%'></div></td>"
                f"<td class='n pa'>{x.adil_ganyan:.2f}</td></tr>")
        parts.append("</table></div>")
    return "\n".join(parts)


NOTE = ("<p class='note'>Olasılık: modelin kazanma tahmini (koşu içinde toplam %100). Adil = 1 / olasılık. "
        "Bahis anındaki ganyan adil değerden belirgin yüksekse at piyasada değerinin altında oynanıyor olabilir. "
        "İstersen 'AGF gir' ile yarış öncesi AGF'leri yaz; olasılıklar model + AGF birleşimine göre yenilenir. "
        "Bu bir istatistik çalışmasıdır; kesin sonuç değildir.</p>")


def write_report(out: pd.DataFrame, gun: date) -> Path:
    tdir = config.DATA_DIR / "tahminler"
    tdir.mkdir(parents=True, exist_ok=True)
    csv = tdir / f"tahmin_{gun.isoformat()}.csv"
    out[REPORT_COLS].to_csv(csv, index=False)
    path = config.DATA_DIR / f"tahmin_{gun.isoformat()}.html"
    path.write_text(page(f"Tahmin {gun}", f"<h1>Yarış öncesi tahmin · {gun.strftime('%d.%m.%Y')}</h1>{NOTE}"
                                          f"{render_races(out)}"), encoding="utf-8")
    print(f"Rapor: {path}\nCSV  : {csv}")
    return path


def print_summary(out: pd.DataFrame):
    for (sehir, rno), g in out.groupby(["sehir", "race_no"], sort=True):
        top = g.head(3)
        s = ", ".join(f"#{int(x.silk_no)} {x.horse} %{100 * x.olasilik:.0f} (adil {x.adil_ganyan:.2f})"
                      for _, x in top.iterrows())
        print(f"{sehir} {rno}. koşu {g.iloc[0].post_time or ''}: {s}")


def evaluate(edge=1.2):
    """Kaydedilmiş tüm tahminleri (tahmin_*.csv) gerçek sonuçlarla karşılaştırır."""
    import joblib
    from .parse import norm_horse

    files = sorted((config.DATA_DIR / "tahminler").glob("tahmin_*.csv")) or sorted(config.DATA_DIR.glob("tahmin_*.csv"))
    if not files:
        print("Henüz kaydedilmiş tahmin yok.")
        return None
    pr = pd.concat([pd.read_csv(f).assign(gun=pd.Timestamp(f.stem.split("_")[1])) for f in files], ignore_index=True)
    pr["horse"] = pr["horse"].map(norm_horse)
    res = load()
    res = res[res["gun"].isin(pr["gun"].unique()) & (res["status"] != "withdrawn")]
    j = pr.merge(res[["gun", "sehir", "race_no", "horse", "finish_pos", "odds", "status"]],
                 on=["gun", "sehir", "race_no", "horse"], how="inner")
    if j.empty:
        print("Tahmin edilen günlerin sonuçları henüz veritabanında yok. Önce 'gunluk' çalıştır.")
        return None
    j["kosu"] = j["gun"].dt.strftime("%Y-%m-%d") + " " + j["sehir"] + " " + j["race_no"].astype(str)
    g = j.groupby("kosu")
    ok = g["finish_pos"].transform(lambda s: (s == 1).sum() == 1) & g["odds"].transform(lambda s: s.notna().all())
    j = j[ok].copy()
    j["win"] = (j["finish_pos"] == 1).astype(int)
    j["p_model"] = j["olasilik"] / j.groupby("kosu")["olasilik"].transform("sum")  # koşmayanlar çıkınca yeniden ölçekle
    inv = 1 / j["odds"]
    j["p_mkt"] = inv / inv.groupby(j["kosu"]).transform("sum")
    try:
        w = joblib.load(config.DATA_DIR / "model.joblib")["weights"]
        sc = np.exp(w[0] * np.log(j["p_model"].clip(1e-6)) + w[1] * np.log(j["p_mkt"].clip(1e-6)))
        j["p_comb"] = sc / sc.groupby(j["kosu"]).transform("sum")
    except Exception:
        j["p_comb"] = j["p_mkt"]

    wins = j[j["win"] == 1]
    top = lambda col: j.loc[j.groupby("kosu")[col].idxmax(), "win"].mean()
    ll = lambda col: -np.log(wins[col].clip(1e-6)).mean()
    vb = j[j["p_model"] * j["odds"] > edge]
    roi = 100 * ((vb["win"] * vb["odds"]).sum() - len(vb)) / max(1, len(vb))
    n = j["kosu"].nunique()
    head = f"{j.gun.min().strftime('%d.%m.%Y')} – {j.gun.max().strftime('%d.%m.%Y')} · {n} koşu, {j.gun.nunique()} gün"
    lines = [f"Modelin 1 numaralı seçimi kazandı: %{100 * top('p_model'):.1f} (piyasa favorisi: %{100 * top('p_mkt'):.1f})",
             f"İsabet skoru (logloss, küçük = iyi): model {ll('p_model'):.3f} · piyasa {ll('p_mkt'):.3f} · "
             f"birleşik {ll('p_comb'):.3f}",
             f"'Değerli' atlar (ganyan > adil × {edge}): {len(vb)} at, {int(vb['win'].sum())} kazandı; "
             f"1'er TL oynansaydı getiri %{roi:+.1f}"]
    if n < 300:
        lines.append(f"{n} koşu henüz az; en az 300–500 koşu birikmeden sonuçlara güvenme.")
    lines.append("Getiri koşu sonu ganyanıyla hesaplandı; bahis anındaki oran farklı olabilir.")
    print("TAKİP RAPORU · " + head)
    for ln in lines:
        print("  - " + ln)
    daily = j.groupby(j["gun"].dt.date).apply(
        lambda d: pd.Series(dict(kosu=d["kosu"].nunique(),
                                 model_isabet=int(d.loc[d.groupby("kosu")["p_model"].idxmax(), "win"].sum()),
                                 favori_isabet=int(d.loc[d.groupby("kosu")["p_mkt"].idxmax(), "win"].sum()))),
        include_groups=False)
    print("\nGünlük:")
    print(daily.to_string())
    return dict(head=head, lines=lines, daily=daily)
