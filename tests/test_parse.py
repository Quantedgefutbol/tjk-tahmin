from tjk.parse import parse_columns, parse_header, parse_detail, time_to_sec

# Gerçek PDF'in (01.03.2024 Antalya) sütunlara bölünmüş metnine benzer örnek
TITLE = "01.03.2024 Antalya Racecourse - Results (Day 18)"

LEFT = """01.03.2024 Antalya Rac
Maiden/DHÖW, 4 Years Old Purebred Arabians, 58.00 kg
1. Race1200m. Prize: 1.)217.000TL 2.)86.800TL 3.)43.400TL 4.)21.700TL 5.)10.850TL B.T:
14:00 Dirt Breeder Premium: 1.)49.910TL 2.)19.964TL 3.)9.982TL 4.)4.991TL 1.20.28
5.)2.496TL
1 BARINBEY B U.TEMUR M.AYDOĞDİ ÜMİ. AKIN
4y k a 58 YÜREKKAYA-ALHABER 1.24.36 3,15 3 Lengths
3 CÜREKLİBALA B H TT İ.DİNAR M.AKALIN BAT. ŞOLPAN
4y k a 58 YÜREKKAYA-SELAYATLI 1.24.84 2,20 5 Lengths
9 YEŞİL VADİ B M.KAYA H.KAYA SEL. KAYA
4y k k 56 TAMERİNOĞLU-ÖZBEYZA 1.25.69 5,05 Half Length
4 ÇAĞRI BEYİ B TT E.D.ÖKTEN A.E.BAŞ FER. TOPCU
4y a a 54 EMBİR HAN-SHAMU 1.28.10 60,40
6 ARYAMAVİ TT V.DEMİR H.KAYA MEH.
KARATOPRAK
4y k k 56 SAADIN GÜCÜ-ÖZERMİŞ 1.28.29 13,55
[(8)HIÇGIDIK, (5)KINGKAYA], are Stable Mates .
Pick(1) :3,15 TL, Quinella(1/3) :4,60 TL, Exacta(1/3) :10,55 TLlast 800 :0.57.04
Condition 4/Y2, 4 Years Old And Up Thoroughbreds, 58.00 59.00 kg
2. Race1400m. Prize: 1.)192.000TL 2.)76.800TL 3.)38.400TL 4.)19.200TL 5.)9.600TL B.T:
14:30 PolytrackBreeder Premium: 1.)33.120TL 2.)13.248TL 3.)6.624TL 4.)3.312TL 1.23.31
5.)1.656TL
7 SPAS TT F.S.M.SANSAR Y.DEMİR HAY. KARAMAZI
4y d a 51 YILDIRIMBEY-ALAYSIEH (IRE) 1.24.03 8,00 2,5 Lengths
1 BLACK BIRD B TT E.AVŞAR O.BULUT M. ÖME. NAU. MA
4y d a 53 ECTOT (GB)-LA BELLIERE (IRE) 81 1.27.88 1.046,35
3 FLYING MACHINE B (Withdrawn) C.YILDIRIM Ş.ÖZGÜR BÜL. BENZER
4y d a 54 TOROK (IRE)-SENSIBLE Withdrawn
Pick(7) :1,85 TL, Quinella(4/7) :7,45 TL, Exacta(7/4) :8,55 TL, Trifecta(7/4/5) :32,83 TL Çıkan
Atla: 5,21, Place(4) :1,05 TL, Place(7) :1,05 TL, Place Quinella(4/5) :16,50 TL, Place
Double(1/7) :7,20 TLlast 800 :0.46.96-0.48.00
"""

RIGHT = """ecourse - Results (Day 18)
Condition 3, 4 Years Old And Up Thoroughbreds, 58.00 60.00 kg
3. Race2000m. Prize: 1.)163.000TL 2.)65.200TL 3.)32.600TL 4.)16.300TL 5.)8.150TL B.T:
15:00 Dirt Breeder Premium: 1.)28.118TL 2.)11.247TL 3.)5.624TL 4.)2.812TL 2.07.62
5.)1.406TL
2 RAINBOW STORM H TT V.ABİŞ O.BULUT SEM. ERKUŞ
4y d a 61 EXAGGERATOR (USA)-SENECA THEATRE (USA) 2.12.52 9,05 1,5 Lengths
7 SURPRISE STORM TT B.AKÇAY K.KORKMAZ MEH. KORKMAZ
E 4y d a 56 PERFECT STORM-MISS DREAM 2.13.35 22,95 3 Lengths
3
YAHYABEY GÜLÜ
TT
O.ATMACA G.ŞEN GIY. ŞEN
8y k k 57 KARADENİZ-HIZEL TO HIZEL 2.26.93 32,50 Neck
11 GENERAL BRIELLA M.AKYAVUZ M.Y.KILINÇ M. ALİ
4y k e 57 GENERAL QUARTERS (USA)-SMART ANGEL
(IRE) 2.28.07 1,45
"""


def meeting():
    return parse_columns([LEFT, RIGHT], TITLE)


def test_meeting_header():
    m = meeting()
    assert (m.date, m.city, m.day_no) == ("2024-03-01", "Antalya", 18)
    assert [r.race_no for r in m.races] == [1, 2, 3]


def test_race_fields():
    r1, r2, r3 = meeting().races
    assert (r1.post_time, r1.distance, r1.surface, r1.breed) == ("14:00", 1200, "kum", "arap")
    assert (r1.race_type, r1.prize1, r1.best_time, r1.last800) == ("Maiden/DHÖW", 217000, "1.20.28", "0.57.04")
    assert (r2.post_time, r2.distance, r2.surface, r2.breed) == ("14:30", 1400, "sentetik", "ingiliz")
    assert (r2.race_type, r2.best_time, r2.last800) == ("Condition 4/Y2", "1.23.31", "0.46.96")
    assert (r3.distance, r3.best_time, r3.race_type) == (2000, "2.07.62", "Condition 3")


def test_runners_race1():
    r = meeting().races[0]
    assert [x.horse for x in r.runners] == ["BARINBEY", "CÜREKLİBALA", "YEŞİL VADİ", "ÇAĞRI BEYİ", "ARYAMAVİ"]
    assert [x.finish_pos for x in r.runners] == [1, 2, 3, 4, 5]
    a = r.runners[0]
    assert (a.silk_no, a.equipment, a.jockey, a.trainer, a.owner) == (1, "B", "U.TEMUR", "M.AYDOĞDİ", "ÜMİ. AKIN")
    assert (a.age, a.color, a.sex, a.weight, a.sire, a.dam) == (4, "k", "a", 58.0, "YÜREKKAYA", "ALHABER")
    assert (a.time_sec, a.odds, a.margin) == (84.36, 3.15, "3 Lengths")
    assert r.runners[1].equipment == "B H TT"
    assert r.runners[4].owner == "MEH. KARATOPRAK" and r.runners[4].margin is None
    assert not r.warnings


def test_withdrawn_and_thousands():
    r = meeting().races[1]
    bb, fm = r.runners[1], r.runners[2]
    assert bb.hp == 81 and bb.odds == 1046.35
    assert fm.horse == "FLYING MACHINE" and fm.status == "withdrawn" and fm.finish_pos is None
    assert fm.jockey == "C.YILDIRIM" and fm.sire == "TOROK (IRE)" and fm.dam == "SENSIBLE"


def test_race3_edge_cases():
    r = meeting().races[2]
    ss = r.runners[1]
    assert ss.horse == "SURPRISE STORM" and ss.equipment == "TT E" and ss.finish_pos == 2
    yg = r.runners[2]
    assert (yg.silk_no, yg.horse, yg.equipment, yg.jockey) == (3, "YAHYABEY GÜLÜ", "TT", "O.ATMACA")
    gb = r.runners[3]
    assert gb.dam == "SMART ANGEL (IRE)" and gb.time_str == "2.28.07" and gb.finish_pos == 4


def test_helpers():
    assert time_to_sec("1.24.36") == 84.36
    h = parse_header("12 KING OF CARTHAGE H TT E.ÇANKAYA H.ERGİN BUR. TOPALGÖKÇELİ")
    assert h["horse"] == "KING OF CARTHAGE" and h["equipment"] == ["H", "TT"]
    d = parse_detail("4y a a 54 EMBİR HAN-SHAMU 1.28.10  60,40")
    assert d["sire"] == "EMBİR HAN" and d["odds"] == 60.4 and d["margin"] is None
