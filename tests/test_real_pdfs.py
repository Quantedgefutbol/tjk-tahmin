"""Gerçek TJK PDF'leriyle testler (tests/data)."""
from pathlib import Path

import pytest

from tjk.parse import parse_results_pdf

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="module")
def pdfs():
    return {p.stem: parse_results_pdf(p) for p in sorted(DATA.glob("*.pdf")) if not p.stem.startswith("program")}


def find(m, horse):
    for r in m.races:
        for x in r.runners:
            if x.horse == horse:
                return r, x
    raise AssertionError(horse)


def test_counts(pdfs):
    got = {k: (m.date, m.city, len(m.races), sum(len(r.runners) for r in m.races)) for k, m in pdfs.items()}
    assert got == {
        "adana_2022-05-15": ("2022-05-15", "Adana", 9, 80),
        "antalya_2024-03-01": ("2024-03-01", "Antalya", 9, 93),
        "istanbul_2022-11-30": ("2022-11-30", "İstanbul", 9, 91),
    }


def test_consistency(pdfs):
    """Her koşuda: dereceler 1..n, süreler artan, bitirenlerin ganyanı var, zorunlu alanlar dolu."""
    for m in pdfs.values():
        for r in m.races:
            assert r.race_no and r.distance and r.surface and r.breed and r.post_time and r.prize1, r
            fin = [x for x in r.runners if x.status == "finished"]
            assert [x.finish_pos for x in fin] == list(range(1, len(fin) + 1))
            assert [x.time_sec for x in fin] == sorted(x.time_sec for x in fin)
            for x in r.runners:
                assert x.horse and x.jockey and x.trainer and x.silk_no and x.weight and x.sire, x
                if x.status == "finished":
                    assert x.odds, x
            assert not r.warnings


def test_antalya(pdfs):
    m = pdfs["antalya_2024-03-01"]
    assert [x.horse for x in m.races[0].runners] == [
        "BARINBEY", "CÜREKLİBALA", "YEŞİL VADİ", "BEŞİRAĞA", "ÇAĞRI BEYİ",
        "ARYAMAVİ", "HIÇGIDIK", "GÖZÜMÜN NURU", "KINGKAYA"]
    r6 = m.races[5]
    assert (r6.distance, r6.surface, r6.breed, r6.prize1, r6.best_time) == (1700, "sentetik", "ingiliz", 384000, "1.41.46")
    r, x = find(m, "FEELING GOOD")
    assert (r.race_no, x.finish_pos, x.silk_no, x.jockey, x.odds) == (8, 1, 7, "V.ABİŞ", 1.9)
    assert x.dam == "FABULOUSLYSPIRITED (GB)" and x.equipment == "CP TT"
    r, x = find(m, "FLYING MACHINE")
    assert x.status == "withdrawn" and x.finish_pos is None
    assert find(m, "ARYAMAVİ")[1].owner == "MEH. KARATOPRAK"


def test_istanbul(pdfs):
    m = pdfs["istanbul_2022-11-30"]
    x = find(m, "ATLI AHMET")[1]
    assert (x.status, x.odds, x.time_str) == ("dnf", 20.45, None)
    x = find(m, "MERİDYEN")[1]
    assert (x.trainer, x.owner, x.equipment) == ("E.KARAKÖLEOĞLU", "B. BOR. AKARSU", "B BB")
    assert find(m, "DUMAN")[1].trainer == "İ.Ş.ÜÇÜNCÜOĞLU"
    x = find(m, "DOĞU YILDIZI")[1]
    assert (x.finish_pos, x.silk_no, x.equipment) == (1, 4, "E")
    assert [x.status for x in m.races[7].runners].count("withdrawn") == 2


def test_adana(pdfs):
    m = pdfs["adana_2022-05-15"]
    x = find(m, "ZALDIR")[1]
    assert (x.hp, x.dam, x.finish_pos) == (42, "PRINCESS DERYA (USA)", 6)
    assert find(m, "MY SWETY BOY")[1].status == "dnf"
    assert find(m, "STARBİR")[1].hp == 71
    assert m.races[7].race_type == "Maiden" and m.races[0].surface == "çim"


def test_program_pdf():
    from tjk.layout import parse_layout

    m = parse_layout(DATA / "program_istanbul_2025-12-31_EN.pdf", program=True)
    assert (m.date, m.city, m.day_no, len(m.races)) == ("2025-12-31", "İstanbul", 13, 8)
    assert sum(len(r.runners) for r in m.races) == 65
    assert [r.post_time for r in m.races] == ["14:30", "15:00", "15:30", "16:00", "16:30", "17:00", "17:30", "18:00"]
    r1 = m.races[0]
    assert (r1.distance, r1.surface, r1.breed, r1.race_type, r1.prize1) == (2100, "kum", "ingiliz", "Handicap 15", 350000)
    x = r1.runners[0]
    assert (x.silk_no, x.start_no, x.horse, x.jockey, x.trainer, x.weight) == (1, 5, "MIDNIGHT BOURBON", "U.LEVENT", "F.İÇSEL", 59.5)
    assert (x.days_off, x.last6, x.sire, x.dam, x.status) == (51, "675011", "GRAYSTORM", "SALLY OBELISK", "declared")
    d = m.races[2].runners[7]
    assert (d.horse, d.last6, d.days_off) == ("ŞAH DRAGON", "0-00464", 6)
    assert m.races[5].runners[1].horse == "DESESPERADOS"  # sondaki 't' işareti temizlendi
    assert all(x.jockey and x.trainer and x.age for r in m.races for x in r.runners)
