"""Gemini model başına Pasifik gününe göre yerel istek sayacı."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import os

from ortak import KOK, VERI, oku_json, yaz_json

YOL = KOK / "logs" / "kota.json"
GIRDI_TOKEN_DK = {"gemini-3.5-transcribe": 10000}
TOKEN_LIMITLERI_ALANI = "_girdi_token_dk"


def girdi_token_dk(model: str) -> int | None:
    """Bilinen dakikalık girdi token sınırını döndür."""
    kayit = oku_json(YOL).get(TOKEN_LIMITLERI_ALANI, {})
    return kayit.get(model, GIRDI_TOKEN_DK.get(model))


def token_ihlallerini_kaydet(model: str, ihlaller: list[dict]) -> None:
    """429 yanıtında bildirilen girdi token/dakika sınırını sakla."""
    for ihlal in ihlaller:
        kimlik = str(ihlal.get("quotaId") or "")
        if "InputTokensPerModelPerMinute" not in kimlik:
            continue
        try:
            sinir = int(float(ihlal["quotaValue"]))
        except (KeyError, TypeError, ValueError):
            continue
        if sinir <= 0:
            continue
        veri = oku_json(YOL)
        veri.setdefault(TOKEN_LIMITLERI_ALANI, {})[model] = sinir
        yaz_json(YOL, veri)


def pasifik():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("America/Los_Angeles")
    except (ImportError, KeyError):
        return timezone(timedelta(hours=-7))


def gun() -> str:
    return datetime.now(pasifik()).date().isoformat()


def tavan() -> int:
    return max(0, int(os.environ.get("KOTA_TAVAN", "18")))


def sayilar() -> dict:
    return oku_json(YOL).get(gun(), {})


def izin(model: str, teyit: bool = False) -> bool:
    """İsteği göndermeden hemen önce yer ayır; başarısız istek de kotadan sayılır."""
    veri = oku_json(YOL)
    bugun = veri.setdefault(gun(), {})
    if not teyit and bugun.get(model, 0) >= tavan():
        return False
    bugun[model] = bugun.get(model, 0) + 1
    yaz_json(YOL, veri)
    return True


def doldur(model: str) -> None:
    veri = oku_json(YOL)
    bugun = veri.setdefault(gun(), {})
    bugun[model] = max(bugun.get(model, 0), tavan())
    yaz_json(YOL, veri)


def gercek_istek_sayisi(model: str, tarih: str) -> int:
    adet = 0
    for yol in VERI.glob("*/istekler.json"):
        for satir in oku_json(yol, []):
            if satir.get("model") != model:
                continue
            try:
                zaman = datetime.fromisoformat(satir["tarih"])
                if zaman.tzinfo is None:
                    zaman = zaman.replace(tzinfo=timezone.utc)
            except (KeyError, TypeError, ValueError):
                continue
            adet += zaman.astimezone(pasifik()).date().isoformat() == tarih
    return adet


def sifirla_bugun(model: str) -> tuple[int, int, int]:
    tarih = gun()
    gercek = gercek_istek_sayisi(model, tarih)
    veri = oku_json(YOL)
    bugun = veri.setdefault(tarih, {})
    onceki = bugun.get(model, 0)
    bugun[model] = min(onceki, gercek)
    yaz_json(YOL, veri)
    return onceki, gercek, bugun[model]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    secim = p.add_mutually_exclusive_group(required=True)
    secim.add_argument("--durum", action="store_true")
    secim.add_argument("--sifirla-bugun", metavar="MODEL")
    args = p.parse_args()
    if args.sifirla_bugun:
        onceki, gercek, yeni = sifirla_bugun(args.sifirla_bugun)
        print(f"Pasifik günü: {gun()} | {args.sifirla_bugun}: {onceki} -> {yeni} "
              f"(istekler.json kayıtları: {gercek})")
        return
    print(f"Pasifik günü: {gun()} | tavan: {tavan()}")
    for model, adet in sorted(sayilar().items()):
        print(f"{model}: {adet}/{tavan()}")


if __name__ == "__main__":
    main()
