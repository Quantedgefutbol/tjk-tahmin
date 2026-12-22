"""Konum tabanlı PDF okuyucu.

TJK sonuç PDF'lerinde her at satırı ince yatay şeritlerle çizilmiş bir kutudur:
  - genişliği ~233 olan şeritler: at satırları (her sütun için aynı x0: 65 ve 330)
  - genişliği ~235 olan şerit çiftleri: koşu başlık kutusu
Her at satırı iki parçadır: üstte isim/jokey/antrenör/sahip, altta (şerit içinde) yaş/orijin/derece.
Kelimeleri bu kutulara ve sabit x bölgelerine yerleştirerek okuruz; satır sırası karışsa bile sonuç doğru olur.
"""
from __future__ import annotations

import re

from .parse import (Meeting, Race, Runner, SURFACES, breed_of, norm_horse, parse_detail, split_equipment,
                    time_to_sec, tr_float, RE_PERSON)

ROW_W = (232.0, 234.0)   # at satırı şerit genişliği
BOX_W = (234.3, 236.0)   # koşu başlık kutusu şerit genişliği

# sütun başlangıcına (x0) göre bölge sınırları
JOCKEY_DX, TRAINER_DX, OWNER_DX = 88, 136, 184
NUMBERS_DX = 150          # alt satırda HP/derece/ganyan/fark bölgesi
EQUIP_SIZE = 6.2          # takı kodları daha küçük puntoda


def _merge(vals, tol=0.35):
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


RE_EQUIP = re.compile(r"SGKR|GKR|TT|BB|CP|SK|KG|DB|ÖG|XB|EP|B|H|E|V|P|S|K|T")


def _equip_codes(text: str) -> list[str]:
    """'BTT E' -> ['B', 'E', 'TT'] (bitişik yazılmış takı kodlarını ayırır)"""
    codes = []
    for tok in text.split():
        codes += RE_EQUIP.findall(tok.upper())
    return sorted(set(codes))


def _join_chars(chars) -> str:
    """Karakterleri satırlara ayırıp metne çevirir (bitişik/örtüşen satırları ayırır)."""
    if not chars:
        return ""
    lines = []
    for c in sorted(chars, key=lambda c: c["top"]):
        for ln in lines:
            if abs(ln[0] - c["top"]) < 1.2:
                ln[1].append(c)
                break
        else:
            lines.append([c["top"], [c]])
    parts = []
    for _, cs in sorted(lines, key=lambda l: l[0]):
        cs.sort(key=lambda c: c["x0"])
        txt, prev = "", None
        for c in cs:
            if prev is not None and c["x0"] - prev["x1"] > 0.2 * min(c["size"], prev["size"]):
                txt += " "
            txt += c["text"]
            prev = c
        parts.append(re.sub(r"\s+", " ", txt).strip())
    return " ".join(p for p in parts if p)


def _words_text(words, by="line") -> str:
    if by == "x":
        ws = sorted(words, key=lambda w: (round(w["x0"]), w["top"]))
    else:
        ws = sorted(words, key=lambda w: (round(w["top"] / 2.5), w["x0"]))
    return " ".join(w["text"] for w in ws)


def _parse_header(blob: str, race: Race):
    m = re.search(r"(\d{1,2})\.\s*Race", blob)
    if m:
        race.race_no = int(m.group(1))
    clean = re.sub(r"\d{1,2}\.\s*Race", " ", blob)
    clean = re.sub(r"\s+", " ", clean).strip()
    mc = re.search(r"^(.*?\bYears?\s+Old\b.*?(?:Thoroughbreds?|Purebred Arabians?|Arabians?))", clean)
    if mc:
        cond = mc.group(1).strip(" ,")
        race.conditions = cond
        race.race_type = re.split(r",\s*\d", cond)[0].strip(" ,")
        race.breed = breed_of(cond)
    if (mt := re.search(r"(?<![\d.])([01]?\d|2[0-3])[:.]([0-5]\d)(?![\d.])(?!\s*kg)", clean)):
        race.post_time = f"{int(mt.group(1)):02d}:{mt.group(2)}"
    if (md := re.search(r"(\d{3,4})\s*m\.", clean)):
        race.distance = int(md.group(1))
    if (ms := re.search(r"(Dirt|Turf|Polytrack|Synthetic|Sand)", clean, re.I)):
        race.surface = SURFACES[ms.group(1).lower()]
    if (mp := re.search(r"Prize:\s*(?:1\.\)\s*)?([\d.]+)\s*(?:TL|€)", clean)):
        race.prize1 = tr_float(mp.group(1))
    bts = re.findall(r"(\d\.\d{2}\.\d{2})", clean)
    if bts:
        race.best_time = bts[-1]


# program PDF'inde alt satırın sayı bölgeleri (sütun x0'ına göre)
# (handikap | koşmadığı gün | son 20 | son 6) - sağ kenar sınırları
PROG_NUM_X1, PROG_DAYS_X1, PROG_S20_X1, PROG_LAST6_X0 = 150, 170, 188, 205


def _parse_row(x0, words, chars, dtop, program=False) -> dict | None:
    top_chars = [c for c in chars if (c["top"] + c["bottom"]) / 2 < dtop - 0.2 and c["x0"] >= x0 - 1]
    silk = next((w["text"] for w in words if w["x0"] < x0 - 3 and w["text"].isdigit()), None)
    start = next((w["text"].strip("()") for w in words if w["x0"] < x0 - 3 and re.fullmatch(r"\(\d+\)", w["text"])), None)
    name_c = [c for c in top_chars if c["x0"] < x0 + JOCKEY_DX]
    name = _join_chars([c for c in name_c if c["size"] >= EQUIP_SIZE])
    equip = _join_chars([c for c in name_c if c["size"] < EQUIP_SIZE])
    jockey = _join_chars([c for c in top_chars if x0 + JOCKEY_DX <= c["x0"] < x0 + TRAINER_DX])
    trainer = _join_chars([c for c in top_chars if x0 + TRAINER_DX <= c["x0"] < x0 + OWNER_DX])
    owner = _join_chars([c for c in top_chars if c["x0"] >= x0 + OWNER_DX])

    withdrawn = bool(re.search(r"Withdrawn", name + " " + equip, re.I))
    name = re.sub(r"\(?\s*Withdrawn\s*\)?", " ", name, flags=re.I).strip()
    equip = re.sub(r"\(?\s*Withdrawn\s*\)?", " ", equip, flags=re.I)
    name, eq_tail = split_equipment(name)
    name = norm_horse(name)
    eq = _equip_codes(equip + " " + " ".join(eq_tail))

    bot = [w for w in words if (w["top"] + w["bottom"]) / 2 >= dtop - 0.2 and w["x0"] >= x0 - 1]
    extra = {}
    if program:
        # sayı sütunları sağa yaslı: sağ kenarlarına (x1) göre ayır
        isnum = lambda w: re.fullmatch(r"[\d-]+", w["text"]) and w["x1"] - x0 >= PROG_NUM_X1
        nums = [w for w in bot if isnum(w)]
        origin = _words_text([w for w in bot if not isnum(w)])
        pick = lambda f: " ".join(w["text"] for w in sorted(nums, key=lambda w: w["x0"]) if f(w))
        hp = pick(lambda w: w["x1"] - x0 < PROG_DAYS_X1)
        days = pick(lambda w: PROG_DAYS_X1 <= w["x1"] - x0 < PROG_S20_X1 and w["x0"] - x0 < PROG_LAST6_X0)
        s20 = pick(lambda w: PROG_S20_X1 <= w["x1"] - x0 and w["x0"] - x0 < PROG_LAST6_X0)
        last6 = pick(lambda w: w["x0"] - x0 >= PROG_LAST6_X0).replace(" ", "")
    else:
        origin = _words_text([w for w in bot if w["x0"] < x0 + NUMBERS_DX])
        numbers = _words_text([w for w in bot if w["x0"] >= x0 + NUMBERS_DX], by="x")
    origin = re.sub(r"^(\d{1,2}y\s+\S+\s+\S+\s+\d+(?:,\d+)?)(?=[^\s\d,+])", r"\1 ", origin)  # "54GÜLBEŞİR"
    if program:
        det = parse_detail(origin)
        if det is not None:
            det["hp"] = int(hp) if hp.isdigit() else None
        extra = dict(days_off=int(days) if days.isdigit() else None, last6=last6 or None)
    else:
        det = parse_detail(f"{origin} {numbers}")
    if det is None:
        return None
    det_wd = det.pop("withdrawn")
    jm = RE_PERSON.search(jockey)
    tm = RE_PERSON.search(trainer)
    return dict(silk=silk, name=name, eq=eq, jockey=jm.group(0) if jm else (jockey or None),
                trainer=tm.group(0) if tm else (trainer or None), owner=owner or None,
                withdrawn=withdrawn or det_wd, det=det, start=start, extra=extra)


def parse_layout(path, program=False) -> Meeting | None:
    import pdfplumber

    meeting = Meeting()
    races: list[Race] = []
    current: Race | None = None
    with pdfplumber.open(path) as pdf:
        first = pdf.pages[0].extract_text() or ""
        if (m := re.search(r"(\d{2})\.(\d{2})\.(\d{4})", first)):
            meeting.date = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        if (m := re.search(r"([^\s\d][^\n]*?)\s+Racecourse", first)):
            meeting.city = m.group(1).split()[-1]
        if (m := re.search(r"\(Day\s*(\d+)\)", first)):
            meeting.day_no = int(m.group(1))

        found_any = False
        for page in pdf.pages:
            rects = [r for r in page.rects if r["height"] < 2]
            col_x = _merge([r["x0"] for r in rects if ROW_W[0] <= r["width"] <= ROW_W[1]], tol=2)
            if not col_x:
                continue
            found_any = True
            words = page.extract_words(extra_attrs=["size"])
            for ci, x0 in enumerate(col_x):
                # sütun sınırı: sonraki sütunun koşu no hücresinin hemen solu
                lo = col_x[ci - 1] - 30.5 if ci > 0 else 0
                hi = col_x[ci + 1] - 30.5 if ci + 1 < len(col_x) else float(page.width)
                lo = max(lo, x0 - 35)
                rows = _merge([r["top"] for r in rects if ROW_W[0] <= r["width"] <= ROW_W[1] and abs(r["x0"] - x0) < 2])
                boxes = _merge([r["top"] for r in rects if BOX_W[0] <= r["width"] <= BOX_W[1] and abs(r["x0"] - (x0 - 3)) < 3])
                cw = [w for w in words if lo <= w["x0"] < hi]
                cc = [c for c in page.chars if lo <= c["x0"] < hi]
                used = set()

                events = []  # (y, tür, veri)
                for k in range(0, len(boxes) - 1, 2):
                    events.append((boxes[k], "box", (boxes[k], boxes[k + 1])))
                for w in cw:
                    if re.match(r"^\d{1,2}y$", w["text"]) and abs(w["x0"] - (x0 + 2)) < 4:
                        events.append((w["top"], "row", w))
                events.sort(key=lambda e: e[0])

                for y, kind, data in events:
                    if kind == "box":
                        t0, t1 = data
                        hw = [w for w in cw if t0 + 0.3 <= (w["top"] + w["bottom"]) / 2 <= t1 + 1]
                        used.update(id(w) for w in hw)
                        current = Race(race_no=len(races) + 1)
                        _parse_header(_words_text(hw), current)
                        races.append(current)
                        continue
                    a = data
                    dtop = max([l for l in rows if l <= a["top"] + 1.0], default=a["top"] - 0.3)
                    dbot = min([l for l in rows if l >= a["bottom"] - 0.5], default=a["bottom"] + 0.5)
                    start = max([l for l in rows if l < dtop - 2], default=dtop - 18)
                    start = max(start, dtop - 40)
                    rw = [w for w in cw if start - 0.3 <= (w["top"] + w["bottom"]) / 2 <= dbot + 0.3]
                    rc = [c for c in cc if start - 0.3 <= (c["top"] + c["bottom"]) / 2 <= dbot + 0.3]
                    used.update(id(w) for w in rw)
                    if current is None:
                        current = Race(race_no=1)
                        races.append(current)
                    r = _parse_row(x0, rw, rc, dtop, program)
                    if r is None:
                        current.warnings.append(f"satır okunamadı: {_words_text(rw)[:80]!r}")
                        continue
                    det = r["det"]
                    det.pop("prefix", None)
                    nofinish = det.pop("nofinish", False)
                    if program:
                        status, pos = ("withdrawn" if r["withdrawn"] else "declared"), None
                    elif r["withdrawn"]:
                        status, pos = "withdrawn", None
                    elif det["time_str"]:
                        status = "finished"
                        pos = sum(1 for x in current.runners if x.status == "finished") + 1
                    else:
                        status, pos = ("dnf" if nofinish or det["odds"] else "dnf"), None
                    horse_raw = " ".join([r["name"]] + r["eq"]).strip()
                    current.runners.append(Runner(
                        finish_pos=pos, silk_no=int(r["silk"]) if r["silk"] else None, horse=r["name"],
                        horse_raw=horse_raw, equipment=" ".join(r["eq"]) or None, status=status,
                        jockey=r["jockey"], trainer=r["trainer"], owner=r["owner"],
                        time_sec=time_to_sec(det["time_str"]), start_no=int(r["start"]) if r["start"] else None,
                        **r["extra"], **det))
                    if not r["name"] or not r["jockey"]:
                        current.warnings.append(f"eksik alan: #{r['silk']} {r['name']!r} {r['jockey']!r}")

                # kalan kelimeler (koşu altı bilgileri): son 800 vb.
                # Her serbest kelime, kendisinden önceki son koşuya aittir.
                free = sorted((w for w in cw if id(w) not in used), key=lambda w: (round(w["top"] / 2.5), w["x0"]))
                box_tops = [b for b in boxes[0::2]]
                col_races = races[-(len(box_tops)):] if box_tops else []
                for w in free:
                    idx = sum(1 for b in box_tops if b <= w["top"]) - 1
                    tgt = col_races[idx] if idx >= 0 and col_races else (
                        races[-len(box_tops) - 1] if len(races) > len(box_tops) else None)
                    if tgt is not None:
                        tgt._footer = getattr(tgt, "_footer", "") + " " + w["text"]

    if not found_any:
        return None
    for r in races:
        foot = getattr(r, "_footer", "")
        if (m := re.search(r"last\s*800\s*:\s*(\d\.\d{2}\.\d{2})", foot)):
            r.last800 = m.group(1)
        if hasattr(r, "_footer"):
            del r._footer
    meeting.races = races
    return meeting
