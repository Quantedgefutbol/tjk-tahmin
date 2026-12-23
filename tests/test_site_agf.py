import pandas as pd

from tjk.predict import AGF_W_AGF, AGF_W_MODEL, page, render_races


def test_agf_alanlari():
    df = pd.DataFrame([dict(sehir="Adana", race_no=1, post_time="14:30", conditions="x", distance=1400, surface="kum",
                            sira=i + 1, silk_no=i + 1, horse=f"AT {i}", jockey="A.B", last6="123", gecmis_kosu=3,
                            olasilik=p, adil_ganyan=1 / p) for i, p in enumerate([0.6, 0.4])])
    h = page("t", render_races(df))
    assert h.count("data-p=") == 2 and "table class='kosu'" in h
    assert "__A__" not in h and f",{AGF_W_MODEL})" in h and f",{AGF_W_AGF})" in h
