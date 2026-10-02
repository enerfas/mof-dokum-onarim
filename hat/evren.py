"""Evren metin geçidi; bölümleme için model yedeği ve kalıcı hız sınırı."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.request

from ortak import KOK, yaz_json

ENV_YOLU = Path("C:/Users/HQ/Documents/evren-api/.env")
SON_YOLU = KOK / "logs" / "evren_son.json"
KULLANIM_LOG = KOK / "logs" / "evren_kullanim.log"
KILIT_YOLU = KOK / "logs" / "evren_son.lock"
ARALIK = 62
ZAMAN_ASIMI = 180
SAAT = time.time
UYU = time.sleep
_son_istek = 0.0
_istek_sayisi = 0


def istek_sayisi() -> int:
    """Bu Python sürecinde Evren'e açılan toplam istek sayısı."""
    return _istek_sayisi


def _env_oku() -> tuple[str, str]:
    try:
        satirlar = ENV_YOLU.read_text(encoding="utf-8").splitlines()
    except OSError as e:
        raise RuntimeError("Evren yapılandırması okunamadı") from e
    degerler = {}
    for satir in satirlar:
        satir = satir.strip()
        if satir.startswith("export "):
            satir = satir[7:].strip()
        if "=" not in satir or satir.startswith("#"):
            continue
        ad, deger = satir.split("=", 1)
        if ad.strip() in ("EVREN_HOST", "EVREN_API_KEY"):
            degerler[ad.strip()] = deger.strip().strip("\"'")
    host = degerler.get("EVREN_HOST", "")
    anahtar = degerler.get("EVREN_API_KEY", "")
    if not host or not anahtar:
        raise RuntimeError("Evren yapılandırması eksik")
    host = re.sub(r"^https?://", "", host).rstrip("/")
    return host, anahtar


class _DosyaKilidi:
    """Birden fazla betiğin son istek zamanını birlikte ayırması için dosya kilidi."""

    def __enter__(self):
        KILIT_YOLU.parent.mkdir(parents=True, exist_ok=True)
        self.dosya = KILIT_YOLU.open("a+b")
        if self.dosya.tell() == 0:
            self.dosya.write(b"0")
            self.dosya.flush()
        self.dosya.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.dosya.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(self.dosya, fcntl.LOCK_EX)
        except BaseException:
            self.dosya.close()
            raise
        return self

    def __exit__(self, *_):
        self.dosya.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(self.dosya.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.dosya, fcntl.LOCK_UN)
        self.dosya.close()


def _istek_zamani_ayir(tekrar: bool = False) -> None:
    global _son_istek
    with _DosyaKilidi():
        try:
            son = json.loads(SON_YOLU.read_text(encoding="utf-8")).get("son_istek", 0)
            son = float(son)
        except (OSError, ValueError, TypeError, AttributeError):
            son = 0.0
        if not tekrar and max(son, _son_istek) > 0:
            kalan = max(0.0, ARALIK - (SAAT() - max(son, _son_istek)))
            if kalan:
                UYU(kalan)
        _son_istek = SAAT()
        yaz_json(SON_YOLU, {"son_istek": _son_istek})


def _gunluge_yaz(model: str, adim: str, sure: float, kalan: str, hata: str) -> None:
    KULLANIM_LOG.parent.mkdir(parents=True, exist_ok=True)
    kayit = {"tarih": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "model": model, "adim": adim, "sure_sn": round(sure, 2),
             "gunluk_kalan_token": kalan, "hata": hata}
    with KULLANIM_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")


def _json_ayristir(icerik):
    if not isinstance(icerik, str) or not icerik.strip():
        raise ValueError("boş içerik")
    metin = icerik.strip()
    cit = re.fullmatch(r"```(?:json)?\s*\n?(.*?)\s*```", metin, flags=re.I | re.S)
    if cit:
        metin = cit.group(1).strip()
    return json.loads(metin)


class EvrenIstemci:
    def __init__(self):
        host, self._anahtar = _env_oku()
        self._adres = f"https://{host}/v1/chat/completions"

    def sohbet(self, istem, modeller, dogrula=None, max_tokens=8000):
        """İlk geçerli JSON yanıtını (model, nesne) olarak döndürür."""
        global _istek_sayisi
        for model in modeller:
            for deneme in range(2):
                _istek_zamani_ayir(tekrar=deneme == 1)
                govde = json.dumps({"model": model,
                                    "messages": [{"role": "user", "content": istem}],
                                    "temperature": 0.2, "max_tokens": max_tokens},
                                   ensure_ascii=False).encode("utf-8")
                istek = urllib.request.Request(
                    self._adres, data=govde,
                    headers={"X-API-Key": self._anahtar, "Content-Type": "application/json"},
                    method="POST")
                bas = SAAT()
                _istek_sayisi += 1
                kalan, hata, yeniden = "", "", False
                try:
                    with urllib.request.urlopen(istek, timeout=ZAMAN_ASIMI) as yanit:
                        kalan = yanit.headers.get("X-Evren-Daily-Remaining-Tokens", "")
                        veri = json.load(yanit)
                    icerik = veri["choices"][0]["message"]["content"]
                    cevap = _json_ayristir(icerik)
                    if dogrula is not None and not dogrula(cevap):
                        raise ValueError("doğrulama başarısız")
                    return model, cevap
                except urllib.error.HTTPError as e:
                    kalan = e.headers.get("X-Evren-Daily-Remaining-Tokens", "")
                    hata = f"HTTP {e.code}"
                    if e.code == 429 and deneme == 0:
                        try:
                            bekleme = max(0.0, float(e.headers.get("Retry-After", "65")))
                        except (TypeError, ValueError):
                            bekleme = 65.0
                        yeniden = True
                except (urllib.error.URLError, TimeoutError, OSError) as e:
                    hata = type(e).__name__
                except (ValueError, KeyError, IndexError, TypeError) as e:
                    hata = type(e).__name__
                finally:
                    _gunluge_yaz(model, "bolumleme", SAAT() - bas, str(kalan), hata)
                if yeniden:
                    UYU(bekleme)
                    continue
                break
        raise RuntimeError("Evren modellerinden geçerli bölümleme yanıtı alınamadı")
