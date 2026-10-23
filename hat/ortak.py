"""Tarama hattının dosya, kilit ve Türkçe metin yardımcıları."""

from __future__ import annotations

import contextlib
from datetime import datetime, timezone
import html
import json
import logging
import os
from pathlib import Path
import re
import time
import unicodedata


KOK = Path(__file__).resolve().parent.parent
VERI = KOK / "veri"
DURUM = KOK / "durum.json"
KILIT = KOK / "durum.lock"
GUNLUK = KOK / "logs" / "hat.log"
# Ek liste (site taraması 23.10.2026, hat/ek_liste.py): Dergâh 1–150 dışındaki yazılar 1001'den numaralanır.
EK_BASLANGIC = 1001


def ek_mi(n) -> bool:
    return int(n) >= EK_BASLANGIC


def gunluk() -> logging.Logger:
    GUNLUK.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("hat")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        handler = logging.FileHandler(GUNLUK, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger


def oku_json(yol: Path, varsayilan=None):
    if not yol.exists():
        return {} if varsayilan is None else varsayilan
    with yol.open(encoding="utf-8") as f:
        return json.load(f)


def yaz_json(yol: Path, veri) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + f".{os.getpid()}.tmp")
    try:
        with gecici.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(veri, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(gecici, yol)
    finally:
        gecici.unlink(missing_ok=True)


def yaz_metin(yol: Path, metin: str) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + f".{os.getpid()}.tmp")
    try:
        gecici.write_text(metin, encoding="utf-8")
        os.replace(gecici, yol)
    finally:
        gecici.unlink(missing_ok=True)


@contextlib.contextmanager
def kilit():
    KILIT.parent.mkdir(parents=True, exist_ok=True)
    if KILIT.exists() and time.time() - KILIT.stat().st_mtime > 6 * 3600:
        KILIT.unlink(missing_ok=True)
    try:
        fd = os.open(KILIT, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as e:
        raise RuntimeError(f"Başka bir tarama çalışıyor: {KILIT}") from e
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        yield
    finally:
        KILIT.unlink(missing_ok=True)


def simdi() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def duz_html(kaynak: str) -> str:
    kaynak = re.sub(r"<!--.*?-->", " ", kaynak, flags=re.S)
    kaynak = re.sub(r"<script\b[^>]*>.*?</script>", " ", kaynak, flags=re.I | re.S)
    kaynak = re.sub(r"<style\b[^>]*>.*?</style>", " ", kaynak, flags=re.I | re.S)
    kaynak = re.sub(r"<[^>]+>", " ", kaynak)
    return re.sub(r"\s+", " ", html.unescape(kaynak)).strip()


def govde_html(kaynak: str) -> str:
    """Ek kaynaklar başlığından sonrasını ölçüm dışında bırak."""
    return re.split(r"Ek\s+kaynaklar", kaynak, maxsplit=1, flags=re.I)[0]


def kelimeler(metin: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)*", metin, flags=re.UNICODE)


def norm_kelime(kelime: str) -> str:
    kelime = kelime.replace("ı", "i").replace("İ", "I").casefold()
    kelime = unicodedata.normalize("NFKD", kelime)
    return "".join(c for c in kelime if not unicodedata.combining(c) and c.isalnum())


def norm_kelimeler(metin: str) -> list[str]:
    return [n for w in kelimeler(metin) if (n := norm_kelime(w))]
