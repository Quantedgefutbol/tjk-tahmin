"""Değişkenler sadece geçmişten mi hesaplanıyor? (sızıntı testi)"""
import pandas as pd

from tjk.features import build, FEATURES


def _df():
    rows = []
    # A atı: 3 koşu (1., 3., 1.), B atı hep aynı koşularda
    for k, (gun, pa, pb, oa) in enumerate([("2025-01-01", 1, 2, 2.0), ("2025-01-08", 2, 1, 3.0), ("2025-01-15", 1, 2, 1.5)]):
        for horse, pos, jk, odds in [("A", pa, "J.X", oa), ("B", pb, "J.Y", 2.5)]:
            rows.append(dict(gun=pd.Timestamp(gun), sehir="Ankara", race_id=k, race_no=1, post_time="14:00",
                             race_type="H", breed="arap", distance=1400, surface="kum", prize1=1e5,
                             runner_id=len(rows), finish_pos=pos, silk_no=1 if horse == "A" else 2, horse=horse,
                             equipment="B TT" if horse == "A" else None, status="finished", jockey=jk, trainer="T.Z",
                             age=4, sex="e", weight=55.0, sire="S", hp=None, time_sec=90.0 + pos, odds=odds))
    return pd.DataFrame(rows)


def test_no_leakage():
    f = build(_df())
    a = f[f.horse == "A"].sort_values("gun").reset_index(drop=True)
    assert list(a.h_starts) == [0, 1, 2]
    assert list(a.h_wins) == [0, 1, 1]           # o koşunun sonucu dahil değil
    assert pd.isna(a.h_last_pos[0]) and a.h_last_pos[1] == 0.0 and a.h_last_pos[2] == 1.0
    assert list(a.j_n.fillna(0)) == [0, 1, 2]    # jokey sayacı da sadece önceki günler
    assert a.h_days[1] == 7
    assert a.eq_TT[0] == 1 and a.eq_n[0] == 2
    assert set(FEATURES) <= set(f.columns)
    # v3 değişkenleri de sadece geçmişe bakıyor
    assert pd.isna(a.eq_changed[0]) and list(a.eq_changed[1:]) == [0, 0]
    assert list(a.t30_n) == [0, 2, 4]            # antrenörün önceki 30 gündeki koşu sayısı (o gün hariç)
    assert list(a.jt_n.fillna(0)) == [0, 1, 2]   # jokey-antrenör ikilisi


def test_speed_figure_uses_only_past():
    df = _df()
    f = build(df)
    # 3 koşudan önce standart derece oluşmaz (en az 3 geçmiş kazanan gerekir)
    assert f["speed_fig"].isna().all()
    big = pd.concat([df.assign(race_id=df.race_id + 10 * k, runner_id=df.runner_id + 100 * k,
                               gun=df.gun + pd.Timedelta(days=30 * k), horse=df.horse + str(k)) for k in range(3)])
    f2 = build(big)
    days = sorted(f2.gun.unique())
    last_day = f2[f2.gun == days[-1]]
    # ilk 3 günde geçmiş kazanan < 3 -> puan yok; 4. günden itibaren var
    assert f2[f2.gun.isin(days[:3])]["speed_fig"].isna().all()
    assert f2[f2.gun.isin(days[3:])]["speed_fig"].notna().all()
    # standart = önceki 8 kazananın ortalaması (91.0) -> kazanan 0, ikinci -1 s / 1.4 km
    assert sorted(last_day["speed_fig"].round(3).unique()) == [round(-1 / 1.4, 3), 0.0]
