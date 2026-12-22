"""Sabit ayarlar: hipodromlar, URL kalıbı, klasörler."""
from __future__ import annotations

SURUM = "2 (çizgi tabanlı okuyucu)"

import os
from datetime import date
from pathlib import Path
from urllib.parse import quote

# TJK'nın PDF'lerde kullandığı şehir adları (URL'de Türkçe karakterli yazılıyor)
HIPODROMLAR = [
    "İstanbul",
    "Ankara",
    "İzmir",
    "Bursa",
    "Adana",
    "Kocaeli",
    "Antalya",
    "Elazığ",
    "Diyarbakır",
    "Şanlıurfa",
]

CDN = "https://medya-cdn.tjk.org/raporftp/TJKPDF"

# Veri klasörü: TJK_DATA ortam değişkeniyle değiştirilebilir (Colab'da Google Drive'a yönlendiriyoruz)
DATA_DIR = Path(os.environ.get("TJK_DATA", Path(__file__).resolve().parent.parent / "data"))
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "tjk.sqlite"

USER_AGENT = "tjk-veri-arastirma/0.1 (kisisel arastirma projesi; saniyede en fazla 1 istek)"
DEFAULT_DELAY = 1.0  # istekler arası bekleme (saniye) - siteyi yormamak için


def sonuc_url(gun: date, sehir: str, dil: str = "EN") -> str:
    """Günlük yarış sonuçları PDF adresi."""
    ymd = gun.strftime("%Y-%m-%d")
    dmy = gun.strftime("%d.%m.%Y")
    yol = f"{gun.year}/{ymd}/PDF/GunlukYarisSonuclari/{dmy}-{sehir}-GunlukYarisSonuclari-{dil}.pdf"
    return f"{CDN}/{quote(yol)}"


def program_url(gun: date, sehir: str, dil: str = "TR") -> str:
    """Günlük yarış programı PDF adresi (ileride tahmin için kullanılacak)."""
    ymd = gun.strftime("%Y-%m-%d")
    dmy = gun.strftime("%d.%m.%Y")
    yol = f"{gun.year}/{ymd}/PDF/GunlukYarisProgrami/{dmy}-{sehir}-GunlukYarisProgrami-{dil}.pdf"
    return f"{CDN}/{quote(yol)}"


def raw_path(gun: date, sehir: str, tur: str = "sonuc") -> Path:
    return RAW_DIR / tur / str(gun.year) / f"{gun.isoformat()}_{sehir}.pdf"
