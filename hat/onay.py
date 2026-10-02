"""Taslak için kullanıcı kararını yerel duruma kaydet; canlı siteye dokunmaz.

Bu komutu yalnız ana oturum, kullanıcı sohbette açıkça onay verdikten sonra çalıştırır.
"""

from __future__ import annotations

import argparse
import sys

from ortak import DURUM, KOK, kilit, oku_json, simdi, yaz_json


def onay_kaydet(bolum, pid, baslik_degissin=False, notu=""):
    """Kilit altındaki çağıran için onayı duruma kaydet."""
    durum = oku_json(DURUM)
    kayit = durum.get(str(bolum))
    if not kayit or kayit.get("adim", {}).get("kur") != "tamam":
        raise ValueError("taslak kurulumu tamamlanmamış")
    kayit["adim"]["onay"] = "onaylandi"
    kayit["onay"] = {"pid": pid, "baslik_degissin": bool(baslik_degissin),
                     "not": notu, "zaman": simdi()}
    kayit["guncelleme"] = simdi()
    yaz_json(DURUM, durum)
    return kayit


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bolum", nargs="?", type=int)
    p.add_argument("--pid", type=int)
    karar = p.add_mutually_exclusive_group(required=True)
    karar.add_argument("--onayla", action="store_true")
    karar.add_argument("--reddet", action="store_true")
    karar.add_argument("--durum", action="store_true")
    p.add_argument("--baslik", action="store_true", help="Önerilen başlığı da yayımla")
    p.add_argument("--not", dest="notu", default="")
    a = p.parse_args()
    if a.durum:
        if a.bolum is not None or a.pid is not None or a.baslik or a.notu:
            p.error("--durum başka seçenek almaz")
        durum = oku_json(DURUM)
        for etiket, deger in (("Onay bekleyen", "bekliyor"), ("Onaylanan", "onaylandi"),
                              ("Reddedilen", "reddedildi")):
            sayilar = sorted(int(n) for n, v in durum.items()
                             if v.get("adim", {}).get("kur") == "tamam"
                             and v.get("adim", {}).get("onay") == deger)
            print(f"{etiket} ({len(sayilar)}): {sayilar}")
        return 0
    if a.bolum is None:
        p.error("bölüm gerekli")
    if a.baslik and not a.onayla:
        p.error("--baslik yalnız --onayla ile kullanılır")
    if a.reddet and not a.notu.strip():
        p.error("--reddet için --not gerekli")
    if a.onayla and a.pid is None:
        p.error("--onayla için --pid gerekli")
    env = oku_json(KOK / "envanter.json").get(str(a.bolum))
    if not env:
        p.error("bölüm envanterde yok")
    pidler = {int(y["pid"]) for y in env.get("yazilar", [])}
    if a.pid is not None and a.pid not in pidler:
        p.error(f"{a.pid}, {a.bolum}. bölümün envanterindeki yazılardan biri değil")
    with kilit():
        durum = oku_json(DURUM)
        kayit = durum.get(str(a.bolum))
        if not kayit or kayit.get("adim", {}).get("kur") != "tamam":
            p.error("taslak kurulumu tamamlanmamış")
        if a.onayla:
            kayit = onay_kaydet(a.bolum, a.pid, a.baslik, a.notu)
        else:
            kayit["adim"]["onay"] = "reddedildi"
            kayit["onay"] = {"pid": a.pid, "baslik_degissin": bool(a.baslik),
                             "not": a.notu, "zaman": simdi()}
            kayit["guncelleme"] = simdi()
            yaz_json(DURUM, durum)
    print(f"{a.bolum}: {kayit['adim']['onay']}" + (f" (pid {a.pid})" if a.pid else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
