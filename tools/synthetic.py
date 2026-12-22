"""Modeli test etmek için gerçek şemayla sahte veritabanı üretir (gizli 'yetenek' + gürültülü piyasa)."""
import os, sys, random
from datetime import date, timedelta
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tjk import db
from tjk.parse import Meeting, Race, Runner

rng = np.random.default_rng(1); random.seed(1)
H = 1500
horses = [dict(name=f"AT{i}", ab=rng.normal(0, 1), breed=random.choice(["arap", "ingiliz"]),
               sire=f"AYGIR{rng.integers(60)}", age=int(rng.integers(2, 7)), sex=random.choice("eda"))
          for i in range(H)]
jock = {f"J.{i}": rng.normal(0, 0.4) for i in range(80)}
trn = {f"T.{i}": rng.normal(0, 0.3) for i in range(60)}
for h in horses:
    h["tr"] = random.choice(list(trn))
con = db.connect()
d0 = date(2024, 1, 1)
for day in range(int(sys.argv[1]) if len(sys.argv) > 1 else 300):
    gun = d0 + timedelta(days=day)
    for sehir in random.sample(["İstanbul", "Ankara", "İzmir", "Bursa", "Adana"], 2):
        m = Meeting(date=gun.isoformat(), city=sehir, day_no=day)
        for rn in range(1, 9):
            breed = random.choice(["arap", "ingiliz"])
            dist = int(random.choice([1200, 1400, 1600, 1900, 2100]))
            surf = random.choice(["kum", "çim", "sentetik"])
            pool = [h for h in horses if h["breed"] == breed]
            field = random.sample(pool, int(rng.integers(6, 14)))
            js = random.sample(list(jock), len(field))
            perf = np.array([h["ab"] + jock[j] + trn[h["tr"]] + rng.normal(0, 0.9) for h, j in zip(field, js)])
            # piyasa: gerçeğin gürültülü tahmini + %25 kesinti
            est = np.array([h["ab"] + jock[j] + (trn[h["tr"]] if os.environ.get("PERFECT") else 0) for h, j in zip(field, js)]) + rng.normal(0, 0.05 if os.environ.get("PERFECT") else 0.5, len(field))
            pm = np.exp((1.0/0.9*1.7 if os.environ.get("PERFECT") else 1.2) * est); pm /= pm.sum()
            odds = np.maximum(1.05, 0.75 / pm)
            order = np.argsort(-perf)
            race = Race(race_no=rn, post_time=f"{12 + rn}:00", conditions=f"Handicap, 4 Years Old {breed}",
                        race_type="Handicap", breed=breed, distance=dist, surface=surf, prize1=float(rng.integers(5, 50)) * 1e4)
            base = dist / 16.0
            for pos, k in enumerate(order, 1):
                h = field[k]
                race.runners.append(Runner(finish_pos=pos, silk_no=int(k) + 1, horse=h["name"], horse_raw=h["name"],
                    equipment=random.choice([None, "B", "B TT", "TT"]), status="finished", jockey=js[k], trainer=h["tr"],
                    owner="X", age=h["age"], color="d", sex=h["sex"], weight=float(rng.integers(50, 62)), sire=h["sire"],
                    dam="Y", hp=None, time_str="x", time_sec=base - perf[k], odds=round(float(odds[k]), 2), margin=None))
            m.races.append(race)
        db.save_meeting(con, gun.isoformat(), sehir, m)
    con.commit()
print("sahte veri hazır")
