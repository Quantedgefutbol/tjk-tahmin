"""TJK CDN'inden PDF indirir. Kibar davranır: bekleme, önbellek, tekrar denemesiz 404."""
from __future__ import annotations

import time
from datetime import date
from pathlib import Path

import requests

from . import config


class Fetcher:
    def __init__(self, delay: float = config.DEFAULT_DELAY):
        self.delay = delay
        self.s = requests.Session()
        self.s.headers["User-Agent"] = config.USER_AGENT
        self._last = 0.0

    def _wait(self):
        dt = time.time() - self._last
        if dt < self.delay:
            time.sleep(self.delay - dt)
        self._last = time.time()

    def get_pdf(self, url: str, dest: Path) -> int:
        """PDF'i indirir. Dönüş: HTTP durum kodu (200 = indirildi / zaten vardı)."""
        if dest.exists() and dest.stat().st_size > 0:
            return 200
        for attempt in range(3):
            self._wait()
            try:
                r = self.s.get(url, timeout=30)
            except requests.RequestException:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code == 200 and r.content[:4] == b"%PDF":
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(r.content)
                return 200
            if r.status_code in (403, 404) or (r.status_code == 200 and r.content[:4] != b"%PDF"):
                return 404  # o gün o hipodromda yarış yok
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(30 * (attempt + 1))  # yavaşla
                continue
            return r.status_code
        return -1

    def results(self, gun: date, sehir: str) -> tuple[int, Path, str]:
        url = config.sonuc_url(gun, sehir)
        dest = config.raw_path(gun, sehir, "sonuc")
        return self.get_pdf(url, dest), dest, url
