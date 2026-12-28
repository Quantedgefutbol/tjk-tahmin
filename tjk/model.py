"""Aşama 2: ilk model ve değerlendirme.

Üç tahmin karşılaştırılır (hepsi koşu içinde olasılıklar toplamı 1 olacak şekilde):
  1. PİYASA  : sadece ganyan oranlarından çıkan olasılık
  2. MODEL   : sadece atın/jokeyin/antrenörün GEÇMİŞİNDEN (bu koşunun oranı kullanılmadan)
  3. BİRLEŞİK: model + piyasa (Benter yöntemi: koşu içi lojit ile ağırlıklandırma)

Zaman sırasıyla bölünür: eğitim (%65) → ayar (%15) → test (%20). Test hiç görülmemiş gelecektir.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingClassifier

from . import config
from .features import FEATURES, build, load


def _new_clf():
    return HistGradientBoostingClassifier(max_iter=400, learning_rate=0.04, max_leaf_nodes=31,
                                          min_samples_leaf=80, l2_regularization=1.0,
                                          early_stopping=True, validation_fraction=0.15, random_state=0)


def eligible(df, min_field=4):
    ok = df.groupby("race_id").agg(field=("runner_id", "size"), w=("win", "sum"), od=("odds", "count"))
    good = ok[(ok.field >= min_field) & (ok.w == 1) & (ok.od == ok.field)].index
    return df[df["race_id"].isin(good)].copy()


def train_save(until=None):
    """Tahmin için modeli 'until' tarihinden ÖNCEKİ tüm veriyle eğitip kaydeder."""
    import joblib

    df = eligible(build(load()))
    if until is not None:
        df = df[df["gun"] < pd.Timestamp(until)]
    days = np.sort(df["gun"].unique())
    cut = days[int(len(days) * 0.85)]
    a, b_ = df[df.gun < cut].copy(), df[df.gun >= cut].copy()
    feats = [f for f in FEATURES if a[f].astype(float).nunique() > 1]
    clf = _new_clf().fit(a[feats].astype(float), a["win"])
    b_["p_model"] = race_norm(b_.assign(s=clf.predict_proba(b_[feats].astype(float))[:, 1]), "s")
    w = fit_combine(b_, ["p_model", "p_market"])          # ganyan girilirse birleştirme ağırlıkları
    clf = _new_clf().fit(df[feats].astype(float), df["win"])  # son model: tüm veri
    obj = dict(clf=clf, feats=feats, weights=w, trained_until=str(pd.Timestamp(days[-1]).date()),
               n_races=int(df.race_id.nunique()))
    path = config.DATA_DIR / "model.joblib"
    joblib.dump(obj, path)
    print(f"Model kaydedildi: {path} | {obj['n_races']} koşu, son gün {obj['trained_until']}")
    return obj


def race_norm(df, col):
    return df[col] / df.groupby("race_id")[col].transform("sum")


def race_logloss(df, pcol) -> float:
    """Kazananlara verilen olasılığın ortalama -log'u (küçük = iyi)."""
    w = df[df["win"] == 1]
    return float(-np.log(w[pcol].clip(1e-6)).mean())


def top_pick_hit(df, pcol) -> float:
    idx = df.groupby("race_id")[pcol].idxmax()
    return float(df.loc[idx, "win"].mean())


def fit_combine(df, cols):
    """Koşu içi softmax: p ∝ exp(Σ b_i * log p_i). Ağırlıkları çoklu-sınıf olabilirlikle bulur."""
    X = np.log(df[cols].clip(1e-6).to_numpy())
    rid = df["race_id"].to_numpy()
    _, inv = np.unique(rid, return_inverse=True)
    y = df["win"].to_numpy()

    def nll(b):
        s = X @ b
        s = s - s.max()
        e = np.exp(s)
        den = np.bincount(inv, weights=e)
        return -(s[y == 1].sum() - np.log(den[inv[y == 1]]).sum()) / max(1, (y == 1).sum())

    res = minimize(nll, np.ones(len(cols)), method="L-BFGS-B")
    return res.x


def apply_combine(df, cols, b):
    s = np.exp(np.log(df[cols].clip(1e-6)).to_numpy() @ b)
    return s / pd.Series(s, index=df.index).groupby(df["race_id"]).transform("sum")


def gain_ci(df, base_col, new_col, n_boot=2000, seed=0):
    """Koşu bazında logloss farkının (base - new) ortalaması ve %95 güven aralığı (bootstrap)."""
    w = df[df["win"] == 1]
    d = (-np.log(w[base_col].clip(1e-6)) + np.log(w[new_col].clip(1e-6))).to_numpy()
    rng = np.random.default_rng(seed)
    boots = rng.choice(d, size=(n_boot, len(d)), replace=True).mean(axis=1)
    return float(d.mean()), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def bet_sim(df, pcol, edge=1.10, min_p=0.03):
    """Model olasılığı × ganyan > edge olan her ata 1 TL ganyan. Ganyan = 1 TL'nin getirisi."""
    b = df[(df[pcol] * df["odds"] > edge) & (df[pcol] >= min_p) & df["odds"].notna()]
    if b.empty:
        return dict(bahis=0, isabet=0.0, getiri_yuzde=0.0)
    ret = (b["win"] * b["odds"]).sum() - len(b)
    return dict(bahis=len(b), isabet=round(100 * b["win"].mean(), 1), getiri_yuzde=round(100 * ret / len(b), 1))


def run(min_field=4) -> dict:
    df = eligible(build(load()), min_field)

    days = np.sort(df["gun"].unique())
    c1, c2 = days[int(len(days) * 0.65)], days[int(len(days) * 0.80)]
    tr = df[df.gun < c1].copy()
    va = df[(df.gun >= c1) & (df.gun < c2)].copy()
    te = df[df.gun >= c2].copy()
    print(f"Eğitim {tr.race_id.nunique()} koşu | Ayar {va.race_id.nunique()} | Test {te.race_id.nunique()} "
          f"({pd.Timestamp(c2).date()} sonrası)")

    clf = _new_clf()
    # tamamen boş ya da sabit sütunları at (ör. bazı yıllarda HP hiç yazılmamış olabilir)
    feats = [f for f in FEATURES if tr[f].astype(float).nunique() > 1]
    clf.fit(tr[feats].astype(float), tr["win"])
    for part in (va, te):
        part["s_model"] = clf.predict_proba(part[feats].astype(float))[:, 1]
        part["p_model"] = race_norm(part, "s_model")

    b = fit_combine(va, ["p_model", "p_market"])
    te["p_comb"] = apply_combine(te, ["p_model", "p_market"], b)
    a = fit_combine(va, ["p_model"])  # aşırı güven düzeltmesi: p ∝ p_model^a
    te["p_mcal_model"] = apply_combine(te, ["p_model"], a)
    bm = fit_combine(va, ["p_market"])  # sadece piyasayı ölçekleyen adil rakip
    te["p_mcal"] = apply_combine(te, ["p_market"], bm)
    n_te = te.groupby("race_id")["runner_id"].size()
    te["p_unif"] = 1 / te["race_id"].map(n_te)

    rows = []
    for name, col in [("Rastgele (eşit)", "p_unif"), ("Piyasa (ganyan)", "p_market"),
                      ("Piyasa (kalibre)", "p_mcal"), ("Model (oransız)", "p_model"),
                      ("Model (kalibre)", "p_mcal_model"), ("Birleşik", "p_comb")]:
        rows.append(dict(tahmin=name, logloss=round(race_logloss(te, col), 4),
                         favori_isabet=round(100 * top_pick_hit(te, col), 1), **bet_sim(te, col)))
    rep = pd.DataFrame(rows)
    out = config.DATA_DIR / "model_raporu.csv"
    rep.to_csv(out, index=False)
    te[["gun", "sehir", "race_no", "horse", "finish_pos", "odds", "p_market", "p_model", "p_comb"]].to_csv(
        config.DATA_DIR / "test_tahminleri.csv", index=False)

    print("\nTEST SONUÇLARI (görülmemiş dönem)")
    print(rep.to_string(index=False))
    print(f"\nBirleşik ağırlıklar: model={b[0]:.2f}, piyasa={b[1]:.2f} | model kalibrasyon üssü: {a[0]:.2f}")
    t1 = te.loc[te.groupby("race_id")["p_model"].idxmax()].copy()
    t1["dilim"] = pd.cut(t1["p_model"], [0, .2, .3, .4, 1], labels=["<%20", "%20-30", "%30-40", ">%40"])
    cal = t1.groupby("dilim", observed=True).agg(kosu=("win", "size"), tahmin=("p_model", "mean"),
                                                 gercek=("win", "mean"))
    print("Kalibrasyon (modelin 1 numaraları):")
    print((cal.assign(tahmin=lambda d: (100 * d.tahmin).round(1), gercek=lambda d: (100 * d.gercek).round(1))).to_string())
    gain, lo, hi = gain_ci(te, "p_mcal", "p_comb")
    comb = rep.set_index("tahmin").loc["Birleşik"]
    if lo > 0:
        verdict = "aralık tamamen sıfırın üstünde: model piyasaya GERÇEK bilgi katıyor"
    elif gain > 0:
        verdict = "aralık sıfırı içeriyor: iyileşme şans eseri olabilir, daha fazla veri gerek"
    else:
        verdict = "model piyasaya bilgi katmıyor"
    print("Yorum (logloss: küçük = iyi):")
    print(f"  - Birleşik, kalibre edilmiş piyasaya göre iyileşme: {gain:+.4f} "
          f"(%95 güven aralığı {lo:+.4f} … {hi:+.4f})")
    print(f"    → {verdict}.")
    if comb["bahis"] < 500:
        print(f"  - Sadece {int(comb['bahis'])} bahis var; getiri sonucu büyük ölçüde şans olabilir.")
    print("  - 'getiri_yuzde' kesinti dahil kâr/zarardır. Bahisler koşu sonu ganyanıyla hesaplandı;"
          " gerçekte bahis anındaki oran farklı olur.")
    return dict(report=rep, weights=b)
