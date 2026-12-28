"""Aşama 2: veritabanından model değişkenleri.

Altın kural: bir koşunun değişkenleri SADECE o günden ÖNCEKİ yarışlardan hesaplanır (veri sızıntısı yok).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import db as dbm
from .parse import norm_horse

EQUIP = ["B", "H", "TT", "E", "BB", "CP", "SK", "KG", "DB"]
PRIOR_K = 20  # oranları küçük örneklemde ortalamaya çekme gücü


def load(con=None) -> pd.DataFrame:
    con = con or dbm.connect()
    df = pd.read_sql(
        """SELECT m.gun, m.sehir, r.id AS race_id, r.race_no, r.post_time, r.race_type, r.breed, r.distance,
                  r.surface, r.prize1, u.id AS runner_id, u.finish_pos, u.silk_no, u.horse, u.equipment, u.status,
                  u.jockey, u.trainer, u.age, u.sex, u.weight, u.sire, u.hp, u.time_sec, u.odds
           FROM runners u JOIN races r ON r.id = u.race_id JOIN meetings m ON m.id = r.meeting_id""", con)
    df["gun"] = pd.to_datetime(df["gun"])
    df["horse"] = df["horse"].map(norm_horse)  # eski kayıtlardaki 't' / '(Sale)' eklerini temizle
    return df


def _shrunk_rate(wins, n, base):
    return (wins + PRIOR_K * base) / (n + PRIOR_K)


def _prior_entity_stats(df: pd.DataFrame, key: str, prefix: str, base: float) -> pd.DataFrame:
    """Jokey/antrenör/aygır için, o günden önceki tüm koşulardaki binme ve galibiyet sayısı."""
    d = df[df[key].notna()].groupby([key, "gun"]).agg(n=("win", "size"), w=("win", "sum")).reset_index()
    d = d.sort_values([key, "gun"])
    g = d.groupby(key)
    d[f"{prefix}_n"] = g["n"].cumsum() - d["n"]  # o gün hariç
    d[f"{prefix}_w"] = g["w"].cumsum() - d["w"]
    d[f"{prefix}_rate"] = _shrunk_rate(d[f"{prefix}_w"], d[f"{prefix}_n"], base)
    return d[[key, "gun", f"{prefix}_n", f"{prefix}_rate"]]


def build(df: pd.DataFrame) -> pd.DataFrame:
    """Her at-koşu satırı için değişken tablosu. Koşmayan atlar çıkarılır."""
    df = df[df["status"] != "withdrawn"].copy()
    df["win"] = (df["finish_pos"] == 1).astype(int)
    df["top3"] = (df["finish_pos"].fillna(99) <= 3).astype(int)
    df["field"] = df.groupby("race_id")["runner_id"].transform("size")
    df["pos_pct"] = np.where(df["finish_pos"].notna(), (df["finish_pos"] - 1) / (df["field"] - 1).clip(lower=1), 1.0)
    win_t = df[df["finish_pos"] == 1].set_index("race_id")["time_sec"]
    df["beaten_s_km"] = (df["time_sec"] - df["race_id"].map(win_t)) / (df["distance"] / 1000)
    df["beaten_s_km"] = df["beaten_s_km"].clip(upper=15)
    # --- hız puanı: aynı hipodrom/pist/mesafe/cinsteki GEÇMİŞ kazanan derecelerine göre ---
    gk = ["sehir", "surface", "distance", "breed"]
    w = df[df["finish_pos"] == 1].groupby(gk + ["gun"])["time_sec"].agg(["sum", "count"]).reset_index()
    w = w.sort_values("gun")
    gw = w.groupby(gk)
    w["cs"] = gw["sum"].cumsum() - w["sum"]   # o gün hariç
    w["cn"] = gw["count"].cumsum() - w["count"]
    w["std_time"] = np.where(w["cn"] >= 3, w["cs"] / w["cn"].clip(lower=1), np.nan)
    df = df.merge(w[gk + ["gun", "std_time"]], on=gk + ["gun"], how="left")
    df["speed_fig"] = ((df["std_time"] - df["time_sec"]) / (df["distance"] / 1000)).clip(-20, 10)
    # pist o gün hızlı/yavaş mıydı? (kazananların ortalaması, az koşuda sıfıra çekilir)
    wf = df[df["finish_pos"] == 1].groupby(["gun", "sehir", "surface"])["speed_fig"].agg(["sum", "count"])
    wf["variant"] = wf["sum"] / (wf["count"] + 1)
    df = df.merge(wf[["variant"]].reset_index(), on=["gun", "sehir", "surface"], how="left")
    df["afig"] = df["speed_fig"] - df["variant"].fillna(0)

    inv = 1 / df["odds"]
    df["p_market"] = inv / inv.groupby(df["race_id"]).transform("sum")
    df["log_prize"] = np.log1p(df["prize1"].fillna(0))
    base = df.loc[df["finish_pos"].notna(), "win"].mean()  # sadece sonucu belli koşular (tahmin satırları hariç)

    # --- hipodrom seviyesi: o hipodromdaki geçmiş koşuların ortalama ikramiyesi (o gün hariç) ---
    lv = df.drop_duplicates("race_id").groupby(["sehir", "gun"])["log_prize"].agg(["sum", "count"]).reset_index()
    lv = lv.sort_values("gun")
    gl = lv.groupby("sehir")
    lv["cs"], lv["cn"] = gl["sum"].cumsum() - lv["sum"], gl["count"].cumsum() - lv["count"]
    lv["track_level"] = np.where(lv["cn"] >= 5, lv["cs"] / lv["cn"].clip(lower=1), np.nan)
    df = df.merge(lv[["sehir", "gun", "track_level"]], on=["sehir", "gun"], how="left")
    df["race_vs_track"] = df["log_prize"] - df["track_level"]  # koşunun kendi hipodromuna göre sınıfı

    # --- atın geçmişi ---
    df = df.sort_values(["horse", "gun", "post_time"])
    h = df.groupby("horse", sort=False)
    df["h_starts"] = h.cumcount()
    df["h_wins"] = h["win"].cumsum() - df["win"]
    df["h_top3"] = h["top3"].cumsum() - df["top3"]
    df["h_win_rate"] = _shrunk_rate(df["h_wins"], df["h_starts"], base)
    df["h_top3_rate"] = _shrunk_rate(df["h_top3"], df["h_starts"], 3 * base)
    for col, name in [("pos_pct", "pos"), ("beaten_s_km", "beat"), ("p_market", "mkt"), ("speed_fig", "fig"),
                      ("afig", "afig")]:
        prev = h[col].shift(1)
        df[f"h_last_{name}"] = prev
        df[f"h_avg3_{name}"] = prev.groupby(df["horse"]).transform(lambda s: s.rolling(3, min_periods=1).mean())
    df["h_best5_beat"] = h["beaten_s_km"].shift(1).groupby(df["horse"]).transform(
        lambda s: s.rolling(5, min_periods=1).min())
    df["h_best5_fig"] = h["speed_fig"].shift(1).groupby(df["horse"]).transform(
        lambda s: s.rolling(5, min_periods=1).max())
    df["h_best5_afig"] = h["afig"].shift(1).groupby(df["horse"]).transform(
        lambda s: s.rolling(5, min_periods=1).max())
    # takı değişikliği (son koşuya göre)
    eqs = df["equipment"].fillna("").str.split().apply(frozenset)
    prev_eq = eqs.groupby(df["horse"]).shift(1)
    has_prev = prev_eq.notna()
    prev_eq = prev_eq.apply(lambda x: x if isinstance(x, frozenset) else frozenset())
    df["eq_changed"] = np.where(has_prev, (eqs != prev_eq).astype(int), np.nan)
    df["eq_added"] = np.where(has_prev, [len(a - b) for a, b in zip(eqs, prev_eq)], np.nan)
    df["eq_removed"] = np.where(has_prev, [len(b - a) for a, b in zip(eqs, prev_eq)], np.nan)
    df["eq_first_B"] = np.where(has_prev, [int("B" in a and "B" not in b) for a, b in zip(eqs, prev_eq)], np.nan)
    # önceki koşuların hipodrom seviyesi -> bugün daha zayıf bir hipodroma mı iniyor?
    prev_lv = h["track_level"].shift(1)
    df["h_last_track_level"] = prev_lv
    df["h_avg3_track_level"] = prev_lv.groupby(df["horse"]).transform(lambda s: s.rolling(3, min_periods=1).mean())
    df["track_drop"] = df["h_avg3_track_level"] - df["track_level"]
    df["h_days"] = (df["gun"] - h["gun"].shift(1)).dt.days
    df["h_dist_diff"] = df["distance"] - h["distance"].shift(1)
    df["h_prize_diff"] = df["log_prize"] - h["log_prize"].shift(1)
    df["h_weight_diff"] = df["weight"] - h["weight"].shift(1)
    # aynı pist ve benzer mesafedeki geçmiş
    df["dist_band"] = (df["distance"] // 200) * 200
    for key, name in [("surface", "surf"), ("dist_band", "dist")]:
        g2 = df.groupby(["horse", key], sort=False)
        n = g2.cumcount()
        w = g2["win"].cumsum() - df["win"]
        df[f"h_{name}_starts"] = n
        df[f"h_{name}_rate"] = _shrunk_rate(w, n, base)

    # --- jokey / antrenör / aygır ---
    for key, prefix in [("jockey", "j"), ("trainer", "t"), ("sire", "s")]:
        st = _prior_entity_stats(df, key, prefix, base)
        df = df.merge(st, on=[key, "gun"], how="left")

    # antrenör / jokey son 30 gün (o gün hariç)
    for key, prefix in [("trainer", "t30"), ("jockey", "j30")]:
        d = df[df[key].notna()].groupby([key, "gun"]).agg(n=("win", "size"), w=("win", "sum")).reset_index()
        d = d.sort_values([key, "gun"]).set_index("gun")
        r = d.groupby(key)[["n", "w"]].rolling("30D", closed="left").sum().reset_index()
        r[f"{prefix}_n"] = r["n"].fillna(0)
        r[f"{prefix}_rate"] = _shrunk_rate(r["w"].fillna(0), r[f"{prefix}_n"], base)
        df = df.merge(r[[key, "gun", f"{prefix}_n", f"{prefix}_rate"]], on=[key, "gun"], how="left")
    df["jt"] = df["jockey"].fillna("") + "|" + df["trainer"].fillna("")
    st = _prior_entity_stats(df, "jt", "jt", base)
    df = df.merge(st, on=["jt", "gun"], how="left")

    # --- koşu içi göreli değerler ---
    for col in ["h_win_rate", "h_avg3_beat", "h_avg3_fig", "h_best5_fig", "h_avg3_afig", "h_best5_afig",
                "j_rate", "t30_rate", "weight", "hp"]:
        grp = df.groupby("race_id")[col]
        df[f"rel_{col}"] = df[col] - grp.transform("mean")
    df["rank_h_avg3_beat"] = df.groupby("race_id")["h_avg3_beat"].rank(pct=True)
    df["rank_h_avg3_fig"] = df.groupby("race_id")["h_avg3_fig"].rank(pct=True)
    df["rank_h_avg3_afig"] = df.groupby("race_id")["h_avg3_afig"].rank(pct=True)
    df["rank_h_best5_afig"] = df.groupby("race_id")["h_best5_afig"].rank(pct=True)

    # --- kategorik ve takı ---
    eq = df["equipment"].fillna("")
    for e in EQUIP:
        df[f"eq_{e}"] = eq.str.split().apply(lambda t: int(e in t))
    df["eq_n"] = eq.str.split().str.len()
    for c in ["surface", "breed", "sehir", "sex"]:
        df[f"c_{c}"] = df[c].astype("category").cat.codes
    return df.sort_values(["gun", "race_id", "silk_no"]).reset_index(drop=True)


FEATURES = [
    "age", "weight", "hp", "field", "distance", "log_prize", "eq_n", *[f"eq_{e}" for e in EQUIP],
    "c_surface", "c_breed", "c_sehir", "c_sex",
    "h_starts", "h_win_rate", "h_top3_rate", "h_last_pos", "h_avg3_pos", "h_last_beat", "h_avg3_beat",
    "h_best5_beat", "h_last_fig", "h_avg3_fig", "h_best5_fig", "h_last_mkt", "h_avg3_mkt", "h_days", "h_dist_diff", "h_prize_diff", "h_weight_diff",
    "h_surf_starts", "h_surf_rate", "h_dist_starts", "h_dist_rate",
    "j_n", "j_rate", "t_n", "t_rate", "s_n", "s_rate",
    "rel_h_win_rate", "rel_h_avg3_beat", "rel_j_rate", "rel_weight", "rel_hp", "rank_h_avg3_beat",
    "rel_h_avg3_fig", "rel_h_best5_fig", "rank_h_avg3_fig",
    # v3: pist düzeltmeli hız, takı değişikliği, kısa dönem form, jokey-antrenör
    "h_last_afig", "h_avg3_afig", "h_best5_afig", "rel_h_avg3_afig", "rel_h_best5_afig",
    "rank_h_avg3_afig", "rank_h_best5_afig",
    "eq_changed", "eq_added", "eq_removed", "eq_first_B",
    "t30_n", "t30_rate", "j30_n", "j30_rate", "rel_t30_rate", "jt_n", "jt_rate",
    # v4: hipodrom seviyesi (güçlü hipodromdan zayıfa inen at)
    "track_level", "race_vs_track", "h_last_track_level", "h_avg3_track_level", "track_drop",
]
