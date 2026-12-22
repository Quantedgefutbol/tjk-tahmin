"""SQLite veritabanı: yarış günleri, koşular, atlar + indirme kaydı."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from . import config
from .parse import Meeting

SCHEMA = """
CREATE TABLE IF NOT EXISTS fetch_log (
    gun TEXT, sehir TEXT, tur TEXT, status INTEGER, url TEXT, fetched_at TEXT,
    PRIMARY KEY (gun, sehir, tur)
);
CREATE TABLE IF NOT EXISTS meetings (
    id INTEGER PRIMARY KEY, gun TEXT, sehir TEXT, day_no INTEGER,
    UNIQUE (gun, sehir)
);
CREATE TABLE IF NOT EXISTS races (
    id INTEGER PRIMARY KEY, meeting_id INTEGER REFERENCES meetings(id) ON DELETE CASCADE,
    race_no INTEGER, post_time TEXT, conditions TEXT, race_type TEXT, breed TEXT,
    distance INTEGER, surface TEXT, prize1 REAL, best_time TEXT, last800 TEXT,
    n_runners INTEGER, UNIQUE (meeting_id, race_no)
);
CREATE TABLE IF NOT EXISTS runners (
    id INTEGER PRIMARY KEY, race_id INTEGER REFERENCES races(id) ON DELETE CASCADE,
    finish_pos INTEGER, silk_no INTEGER, horse TEXT, horse_raw TEXT, equipment TEXT, status TEXT, jockey TEXT, trainer TEXT,
    owner TEXT, age INTEGER, color TEXT, sex TEXT, weight REAL, sire TEXT, dam TEXT, hp INTEGER,
    time_str TEXT, time_sec REAL, odds REAL, margin TEXT
);
CREATE TABLE IF NOT EXISTS parse_warnings (
    gun TEXT, sehir TEXT, race_no INTEGER, message TEXT
);
CREATE INDEX IF NOT EXISTS ix_runners_horse ON runners(horse);
CREATE INDEX IF NOT EXISTS ix_runners_race ON runners(race_id);
"""

RUNNER_COLS = ["finish_pos", "silk_no", "horse", "horse_raw", "equipment", "status", "jockey", "trainer", "owner", "age",
               "color", "sex", "weight", "sire", "dam", "hp", "time_str", "time_sec", "odds", "margin"]


def connect(path: Path = config.DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    # eski sürümle oluşturulmuş veritabanına yeni sütunları ekle
    have = {r[1] for r in con.execute("PRAGMA table_info(runners)")}
    for col in ("equipment", "status"):
        if col not in have:
            con.execute(f"ALTER TABLE runners ADD COLUMN {col} TEXT")
    return con


def logged(con, gun: str, sehir: str, tur: str = "sonuc") -> int | None:
    row = con.execute("SELECT status FROM fetch_log WHERE gun=? AND sehir=? AND tur=?",
                      (gun, sehir, tur)).fetchone()
    return row[0] if row else None


def log_fetch(con, gun: str, sehir: str, status: int, url: str, tur: str = "sonuc"):
    con.execute("INSERT OR REPLACE INTO fetch_log VALUES (?,?,?,?,?,?)",
                (gun, sehir, tur, status, url, datetime.now().isoformat(timespec="seconds")))


def save_meeting(con, gun: str, sehir: str, m: Meeting) -> int:
    """Bir yarış gününü yazar (varsa önce siler). Dönüş: kaydedilen at sayısı."""
    con.execute("DELETE FROM meetings WHERE gun=? AND sehir=?", (gun, sehir))
    con.execute("DELETE FROM parse_warnings WHERE gun=? AND sehir=?", (gun, sehir))
    cur = con.execute("INSERT INTO meetings (gun, sehir, day_no) VALUES (?,?,?)", (gun, sehir, m.day_no))
    mid = cur.lastrowid
    n = 0
    for r in m.races:
        cur = con.execute(
            "INSERT INTO races (meeting_id, race_no, post_time, conditions, race_type, breed, distance,"
            " surface, prize1, best_time, last800, n_runners) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (mid, r.race_no, r.post_time, r.conditions, r.race_type, r.breed, r.distance, r.surface,
             r.prize1, r.best_time, r.last800, len(r.runners)))
        rid = cur.lastrowid
        con.executemany(
            f"INSERT INTO runners (race_id, {', '.join(RUNNER_COLS)}) VALUES (?{', ?' * len(RUNNER_COLS)})",
            [(rid, *[getattr(x, c) for c in RUNNER_COLS]) for x in r.runners])
        n += len(r.runners)
        for w in r.warnings:
            con.execute("INSERT INTO parse_warnings VALUES (?,?,?,?)", (gun, sehir, r.race_no, w))
        if not r.runners:
            con.execute("INSERT INTO parse_warnings VALUES (?,?,?,?)", (gun, sehir, r.race_no, "at bulunamadı"))
    return n
