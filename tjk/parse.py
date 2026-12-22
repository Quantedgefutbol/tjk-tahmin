"""TJK 'Günlük Yarış Sonuçları' (EN) PDF'ini yapılandırılmış veriye çevirir.

PDF sayfaları İKİ SÜTUNLUDUR. Önce her sayfa sütunlara bölünür (aradaki boşluk bulunarak),
sonra her sütunun metni satır satır okunur:

  koşul satırı :  "Maiden/DHÖW, 4 Years Old Purebred Arabians, 58.00 kg"
  koşu satırı  :  "1. Race1200m. Prize: 1.)217.000TL ... B.T:"
  saat/pist    :  "14:00 Dirt Breeder Premium: ... 1.20.28"
  her at       :  "<no> <AT ADI> [takılar] <J.OKEY> <A.NTRENÖR> <SAHİP>"   (birkaç satıra bölünebilir)
                  "4y k a 58 BABA-ANNE [HP] 1.24.36 3,15 [fark]"
Atlar bitiriş sırasına göre yazılır; sıra = derece. "(Withdrawn)" = koşmadı.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

TR_UP = "A-ZÇĞİÖŞÜÂÎÛ"
TR_LO = "a-zçğıöşüâîû"

RE_DAY = re.compile(r"(\d{2}\.\d{2}\.\d{4})\s+(.+?)\s+Racecourse\s*-\s*Results\s*\(Day\s*(\d+)\)", re.I)
RE_RACE = re.compile(r"^(\d{1,2})\.\s*Race\s*(?:(\d{3,4})\s*m\.?)?", re.I)
RE_TIME = re.compile(r"^(\d{1,2})[:.](\d{2})$")
RE_TIME_SURF = re.compile(r"^(\d{1,2}:\d{2})\s*(Dirt|Turf|Polytrack|Synthetic|Sand)?", re.I)
RE_DIST = re.compile(r"^(\d{3,4})\s*m\.?$")
SURFACES = {"dirt": "kum", "turf": "çim", "polytrack": "sentetik", "synthetic": "sentetik", "sand": "kum"}
RE_COND = re.compile(r"Years?\s+Old", re.I)
RE_PRIZE = re.compile(r"Prize:\s*1\.\)\s*([\d.]+)\s*(TL|€|EUR)?", re.I)
RE_BEST = re.compile(r"B\.T:\s*(\d\.\d{2}\.\d{2})")
RE_BEST_EOL = re.compile(r"(\d\.\d{2}\.\d{2})\s*$")
RE_LAST800 = re.compile(r"last\s*800\s*:\s*(\d\.\d{2}\.\d{2})", re.I)

# Detay satırı (başında kayan bir takı kodu olabilir: "E 4y d a 56 ...")
RE_DETAIL_START = re.compile(
    rf"^(?:([{TR_UP}]{{1,3}})\s+)?(\d{{1,2}})y\s+([{TR_LO}]+)\s+([{TR_LO}]+)\s+(\d+(?:,\d+)?(?:\+\d+(?:,\d+)?)?)\s+(.*)$")
RE_DETAIL_TAIL = re.compile(r"^(.*?)(?:\s+(\d{1,3}))?\s+(\d\.\d{2}\.\d{2}|NOFT)\s*(\d{1,3}(?:\.\d{3})*,\d{1,2})?\s*(.*)$")

RE_PERSON = re.compile(rf"(?<![\w.])(?:[{TR_UP}]\.)+[{TR_UP}][{TR_UP}{TR_LO}'-]+")
RE_HEADER_START = re.compile(r"^(\d{1,2})(?:\s+(.*))?$")
RE_WITHDRAWN = re.compile(r"\(?\s*Withdrawn\s*\)?", re.I)

RE_JUNK = re.compile(
    r"(Prize:|Breeder Premium|B\.T:|^\d\.\)|Stable Mates|Pick\(|Exacta\(|Quinella\(|Trifecta\(|Place\(|Place Quinella|double\(|"
    r"Quintet\(|Superfecta|Quartet|Pick \w+ \(|last\s*800|Çıkan|Atla:|^\(?\d+\)\s*$|Racecourse)", re.I)

# Takı kodları (EN PDF): B=blinkers, H=hood, TT=dil bağı, BB, E ... (gerektikçe eklenir)
EKIPMAN = {"B", "H", "TT", "BB", "E", "V", "P", "CP", "EP", "XB", "SK", "KG", "DB", "ÖG", "K", "GKR", "YP", "DS", "S", "T"}


@dataclass
class Runner:
    finish_pos: int | None
    silk_no: int | None
    horse: str
    horse_raw: str
    equipment: str | None
    status: str  # "finished" | "withdrawn" | "dnf"
    jockey: str | None
    trainer: str | None
    owner: str | None
    age: int | None
    color: str | None
    sex: str | None
    weight: float | None
    sire: str | None
    dam: str | None
    hp: int | None
    time_str: str | None
    time_sec: float | None
    odds: float | None
    margin: str | None
    # sadece program PDF'lerinde
    start_no: int | None = None
    days_off: int | None = None
    last6: str | None = None


@dataclass
class Race:
    race_no: int
    post_time: str | None = None
    conditions: str | None = None
    race_type: str | None = None
    breed: str | None = None
    distance: int | None = None
    surface: str | None = None
    prize1: float | None = None
    best_time: str | None = None
    last800: str | None = None
    runners: list[Runner] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Meeting:
    date: str | None = None
    city: str | None = None
    day_no: int | None = None
    races: list[Race] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def tr_float(s: str | None) -> float | None:
    """'1.234,50' -> 1234.5 ; '55,5' -> 55.5"""
    if not s:
        return None
    s = s.strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def time_to_sec(s: str | None) -> float | None:
    """'1.24.36' -> 84.36 saniye"""
    if not s:
        return None
    m = re.match(r"^(\d)\.(\d{2})\.(\d{2})$", s)
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 100


def breed_of(conditions: str) -> str | None:
    c = conditions.lower()
    if "arabian" in c:
        return "arap"
    if "thoroughbred" in c:
        return "ingiliz"
    return None


def norm_horse(name: str | None) -> str | None:
    """At ismini tek biçime getirir: sondaki küçük 't' işaretini ve '(Sale)' ekini atar."""
    if not name:
        return name
    n = re.sub(r"\s*\(Sale\)?\s*$", "", name, flags=re.I)
    n = re.sub(r"(\s+t)+$", "", n)
    return re.sub(r"\s+", " ", n).strip()


def split_equipment(raw: str) -> tuple[str, list[str]]:
    toks = raw.split()
    eq = []
    while len(toks) > 1 and toks[-1] in EKIPMAN:
        eq.insert(0, toks.pop())
    return " ".join(toks), eq


def parse_header(text: str) -> dict:
    """'3 CÜREKLİBALA B H TT İ.DİNAR M.AKALIN BAT. ŞOLPAN' -> no, at, takılar, jokey, antrenör, sahip"""
    text = re.sub(r"\s+", " ", text).strip()
    withdrawn = bool(RE_WITHDRAWN.search(text))
    text = RE_WITHDRAWN.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    m = RE_HEADER_START.match(text)
    silk = int(m.group(1)) if m else None
    rest = (m.group(2) or "") if m else text
    people = list(RE_PERSON.finditer(rest))
    if len(people) >= 2:
        horse_raw = rest[: people[0].start()].strip()
        jockey, trainer = people[0].group(0), people[1].group(0)
        owner = rest[people[1].end():].strip() or None
    elif len(people) == 1:
        horse_raw = rest[: people[0].start()].strip()
        jockey, trainer = people[0].group(0), None
        owner = rest[people[0].end():].strip() or None
    else:
        horse_raw, jockey, trainer, owner = rest, None, None, None
    horse, eq = split_equipment(horse_raw)
    return dict(silk_no=silk, horse_raw=horse_raw, horse=horse, equipment=eq,
                jockey=jockey, trainer=trainer, owner=owner, withdrawn=withdrawn)


def parse_detail(line: str) -> dict | None:
    m = RE_DETAIL_START.match(line.strip())
    if not m:
        return None
    pre, age, color, sex, weight, rest = m.groups()
    withdrawn = bool(re.search(r"\bWithdrawn\b", rest, re.I))
    rest = re.sub(r"\bWithdrawn\b", "", rest, flags=re.I).strip()
    d = dict(nofinish=False, prefix=pre, age=int(age), color=color, sex=sex, weight=tr_float(weight.split("+")[0]),
             hp=None, time_str=None, odds=None, margin=None, withdrawn=withdrawn)
    rest = re.sub(r"\bNo\s+FT\b", "NOFT", rest)
    rest = re.sub(r"\)(\d{1,3})(?=\s)", r") \1", rest)  # "(USA)42" -> "(USA) 42"
    t = RE_DETAIL_TAIL.match(rest)
    if t:
        pedigree, hp, tstr, odds, margin = t.groups()
        d["nofinish"] = tstr == "NOFT"
        tstr = None if tstr == "NOFT" else tstr
        d.update(hp=int(hp) if hp else None, time_str=tstr, odds=tr_float(odds),
                 margin=(margin.strip() or None) if margin else None)
    else:
        pedigree = rest
    pedigree = pedigree.strip()
    sire, dam = (pedigree.split("-", 1) + [None])[:2] if "-" in pedigree else (pedigree, None)
    d.update(sire=(sire or "").strip() or None, dam=(dam.strip() or None) if dam else None)
    return d


def parse_columns(columns: list[str], day_text: str = "") -> Meeting:
    """columns: okuma sırasına göre sütun metinleri (sayfa1-sol, sayfa1-sağ, sayfa2-sol, ...)."""
    meeting = Meeting()
    md = RE_DAY.search(day_text or "\n".join(columns[:1]))
    if md:
        dd, mm, yy = md.group(1).split(".")
        meeting.date, meeting.city, meeting.day_no = f"{yy}-{mm}-{dd}", md.group(2).strip(), int(md.group(3))

    lines = [ln.strip() for col in columns for ln in col.replace("\r", "").split("\n")]
    race: Race | None = None
    pending_cond: str | None = None
    header_buf: list[str] = []
    need_time = False
    i = 0
    while i < len(lines):
        ln = lines[i]
        i += 1
        if not ln or RE_DAY.search(ln):
            continue

        # koşul satırı koşu satırından ÖNCE gelir
        if RE_COND.search(ln) and "," in ln and not RE_DETAIL_START.match(ln):
            pending_cond = ln
            continue

        mr = RE_RACE.match(ln)
        if mr:
            race = Race(race_no=int(mr.group(1)))
            meeting.races.append(race)
            if mr.group(2):
                race.distance = int(mr.group(2))
            if pending_cond:
                race.conditions = pending_cond
                race.race_type = pending_cond.split(",")[0].strip()
                race.breed = breed_of(pending_cond)
                pending_cond = None
            header_buf, need_time = [], True
            mp = RE_PRIZE.search(ln)
            if mp:
                race.prize1 = tr_float(mp.group(1))
            continue
        if race is None:
            continue

        # saat + pist (+ satır sonunda en iyi derece)
        if need_time:
            mt = RE_TIME_SURF.match(ln)
            if mt:
                race.post_time = mt.group(1)
                if mt.group(2):
                    race.surface = SURFACES[mt.group(2).lower()]
                mb = RE_BEST_EOL.search(ln)
                if mb:
                    race.best_time = mb.group(1)
                need_time = False
                continue
            # eski/alternatif düzen: ayrı satırlar
            if RE_TIME.match(ln):
                race.post_time = ln.replace(".", ":")
                continue
            dm = RE_DIST.match(ln)
            if dm:
                race.distance = int(dm.group(1))
                continue
            if ln.lower() in SURFACES:
                race.surface = SURFACES[ln.lower()]
                need_time = False
                continue

        mp = RE_PRIZE.search(ln)
        if mp and race.prize1 is None:
            race.prize1 = tr_float(mp.group(1))
        mb = RE_BEST.search(ln)
        if mb:
            race.best_time = mb.group(1)
        ml = RE_LAST800.search(ln)
        if ml:
            race.last800 = ml.group(1)

        # --- at detay satırı ---
        det = parse_detail(ln)
        if det:
            # orijin iki satıra bölündüyse sonraki satırı ekleyip dene
            if det["time_str"] is None and not det["withdrawn"] and i < len(lines) and lines[i] \
                    and not RE_HEADER_START.match(lines[i]) and not RE_DETAIL_START.match(lines[i]):
                cand = parse_detail(ln + " " + lines[i])
                if cand and cand["time_str"]:
                    det = cand
                    i += 1
            head = parse_header(" ".join(header_buf))
            header_buf = []
            eq = head.pop("equipment") + ([det["prefix"]] if det["prefix"] else [])
            withdrawn = head.pop("withdrawn") or det.pop("withdrawn")
            det.pop("prefix")
            det.pop("withdrawn", None)
            det.pop("nofinish", None)
            if withdrawn:
                status, pos = "withdrawn", None
            elif det["time_str"]:
                status = "finished"
                pos = len([r for r in race.runners if r.status == "finished"]) + 1
            else:
                status, pos = "dnf", None
            race.runners.append(Runner(finish_pos=pos, status=status, equipment=" ".join(eq) or None,
                                       time_sec=time_to_sec(det["time_str"]), **head, **det))
            if not head["jockey"]:
                race.warnings.append(f"jokey bulunamadı: {head['horse_raw']!r}")
            continue

        # --- at üst kısmı ---
        if RE_JUNK.search(ln):
            continue
        if RE_HEADER_START.match(ln) and not header_buf:
            header_buf = [ln]
        elif header_buf:
            header_buf.append(ln)
    return meeting


def parse_results_text(text: str) -> Meeting:
    """Tek sütunlu metin (test ve eski düzen için)."""
    return parse_columns([text], text)


# ---------------- PDF okuma ----------------

def _gutter(page) -> float | None:
    """Sayfadaki iki sütunu ayıran dikey boşluğun x konumu (yoksa None)."""
    w, h = float(page.width), float(page.height)
    chars = [c for c in page.chars if c["top"] > h * 0.06]  # sayfa başlığını sayma
    if not chars:
        return None
    lo, hi = int(w * 0.3), int(w * 0.7)
    cover = [0] * (int(w) + 2)
    for c in chars:
        for x in range(max(lo, int(c["x0"])), min(hi, int(c["x1"])) + 1):
            cover[x] += 1
    best, run_start, best_len = None, None, 0
    for x in range(lo, hi + 1):
        if cover[x] == 0:
            run_start = x if run_start is None else run_start
            if x - run_start + 1 > best_len:
                best_len, best = x - run_start + 1, (run_start + x) / 2
        else:
            run_start = None
    return best if best_len >= 3 else None


def pdf_columns(path) -> tuple[list[str], str]:
    """(sütun metinleri okuma sırasıyla, ilk sayfanın tam metni)"""
    import pdfplumber

    cols, first = [], ""
    with pdfplumber.open(path) as pdf:
        for n, page in enumerate(pdf.pages):
            if n == 0:
                first = page.extract_text() or ""
            g = _gutter(page)
            if g is None:
                cols.append(page.extract_text() or "")
                continue
            w, h = float(page.width), float(page.height)
            cols.append(page.crop((0, 0, g, h)).extract_text() or "")
            cols.append(page.crop((g, 0, w, h)).extract_text() or "")
    return cols, first


def parse_results_pdf(path) -> Meeting:
    from .layout import parse_layout

    m = parse_layout(path)
    if m is not None and m.races:
        return m
    cols, first = pdf_columns(path)  # yedek: eski metin tabanlı okuma
    return parse_columns(cols, first)


def pdf_text(path) -> str:
    cols, _ = pdf_columns(path)
    return "\n".join(f"===== SÜTUN {k + 1} =====\n{c}" for k, c in enumerate(cols))
