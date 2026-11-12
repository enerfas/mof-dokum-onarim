"""Önce tarayan, sonra öncelik sırasıyla günlük döküm yapan sürdürücü."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import sys

from ortak import KOK, DURUM, ek_mi, gunluk, kilit, oku_json, yaz_metin
from tara import ONCELIK, tara_bolumler
from dokum import KotaDoldu, bolum_isle
from kur import bolum_kur
from evren import istek_sayisi
from otoyayin import calistir as otoyayin_calistir, ozet as otoyayin_ozet
from dizin import dizin_uret


def secilecekler(durum, liste, adet):
    bolumler = {}
    gerekli_bolumler = set()
    for r in liste.values():
        n = r["bolum"]
        if r.get("dokum_gerekli"):
            gerekli_bolumler.add(n)
        if n not in bolumler or ONCELIK[r["kategori"]] < ONCELIK[bolumler[n]["kategori"]]:
            bolumler[n] = r
    sirali = sorted(bolumler.values(), key=lambda r: (ONCELIK[r["kategori"]], -r["bolum"]))
    gruplar = ([], [])
    ek = []
    for r in sirali:
        kayit = durum.get(str(r["bolum"]), {})
        adim = kayit.get("adim", {}).get("dokum", "bekliyor")
        if (r["kategori"] != "saglam" and adim != "pilot" and
            (adim in ("bekliyor", "gereksiz", "kota") or
             (adim == "hata" and kayit.get("hata_sayisi", 0) < 3))):
            if ek_mi(r["bolum"]):
                ek.append(r["bolum"])
            else:
                gruplar[0 if r["bolum"] in gerekli_bolumler else 1].append(r["bolum"])
    # Ek liste (site taraması, kullanıcı 23.10.2026): Dergâh 1–150'den SONRA, en çok okunan önce.
    gruplar[1].extend(sorted(ek))
    return gruplar


def ozeti_yaz(metin):
    tarih = datetime.now().strftime("%Y-%m-%d")
    log = KOK / "logs" / f"devam_{tarih}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(metin + "\n")
    gunluk().info(metin)
    yol = KOK / "LISTE.md"
    icerik = yol.read_text(encoding="utf-8") if yol.exists() else "# Öncelikli liste\n"
    satir = f"Son çalıştırma: {metin}"
    satirlar = [s for s in icerik.splitlines() if not s.startswith("Son çalıştırma:")]
    satirlar.insert(1, "")
    satirlar.insert(2, satir)
    yaz_metin(yol, "\n".join(satirlar).rstrip() + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--adet", type=int, default=4)
    p.add_argument("--kuru", action="store_true")
    a = p.parse_args()
    if a.adet < 0:
        p.error("--adet sıfır veya pozitif olmalı")
    with kilit():
        evren_baslangic = istek_sayisi()
        envanter = oku_json(KOK / "envanter.json")
        durum = oku_json(DURUM)
        taranacak = [int(n) for n in envanter if durum.get(n, {}).get("adim", {}).get("tara") != "tamam"][:20]
        if a.kuru:
            gerekli, diger = secilecekler(durum, oku_json(KOK / "liste.json"), a.adet)
            secim = (gerekli + diger)[:a.adet]
            print(f"Kuru çalışma: taranacak (en çok 20): {taranacak}")
            print(f"Döküm gerekli ({len(gerekli)}): {gerekli}")
            print(f"Diğer sağlam olmayanlar ({len(diger)}): {diger}")
            print(f"Bu çalıştırmada seçilen ({a.adet}): {secim}")
            otoyayin_calistir(kuru=True)
            dizin_uret()
            return 0
        if taranacak:
            tara_bolumler(taranacak)
        durum = oku_json(DURUM)
        gerekli, diger = secilecekler(durum, oku_json(KOK / "liste.json"), a.adet)
        secim = (gerekli + diger)[:a.adet]
        tamam, hata, kota = [], [], None
        for n in secim:
            try:
                bolum_isle(n)
                tamam.append(n)
            except KotaDoldu as e:
                kota = f"{n}: {e}"
                break
            except Exception as e:
                hata.append(f"{n}: {e}")
                gunluk().exception("Günlük döküm: %s", n)
        # Taslak: dökümü bitmiş, taslağı olmayan her bölüm.
        durum = oku_json(DURUM)
        kurulan = []
        for n in sorted((int(k) for k, v in durum.items()
                         if v.get("adim", {}).get("dokum") == "tamam" and v.get("adim", {}).get("kur") != "tamam"),
                        key=lambda n: (ek_mi(n), -n if not ek_mi(n) else n)):
            try:
                bolum_kur(n)
                kurulan.append(n)
            except KotaDoldu as e:
                kota = (kota or "") + f" | taslak {n}: {e}"
                break
            except Exception as e:
                hata.append(f"taslak {n}: {e}")
                gunluk().exception("Günlük taslak: %s", n)
        oto_sonuc = otoyayin_calistir(liste_yaz=False)
        if oto_sonuc["hata"]:
            hata.append(f"otoyayın {oto_sonuc['hata']}")
        durum = oku_json(DURUM)
        say = lambda adim, deger: sum(1 for k, v in durum.items()
                                      if not ek_mi(int(k)) and v.get("adim", {}).get(adim) == deger)
        # 12.11.2026 sef: yalniz taslagi kurulmus olanlar onay bekler (dokulmemisler sayilmaz; 86 yaniltiyordu)
        onay_bekleyen = sum(1 for k, v in durum.items() if not ek_mi(int(k))
                            and v.get("adim", {}).get("kur") == "tamam" and v.get("adim", {}).get("onay") == "bekliyor")
        ek_say = lambda adim: sum(1 for k, v in durum.items() if ek_mi(int(k)) and v.get("adim", {}).get(adim) == "tamam")
        ek_toplam = sum(1 for k in durum if ek_mi(int(k)))
        metin = (f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | tarandı={taranacak} "
                 f"| döküm_tamam={tamam} | taslak={kurulan} | hata={hata} | kota={kota} "
                 f"| {otoyayin_ozet(oto_sonuc)} "
                 f"| evren_istek={istek_sayisi() - evren_baslangic} "
                 f"| TOPLAM döküm {say('dokum', 'tamam')}/150, taslak {say('kur', 'tamam')}, onay bekleyen {onay_bekleyen}"
                 + (f" | EK LİSTE döküm {ek_say('dokum')}/{ek_toplam}, yayında {ek_say('yazim')}" if ek_toplam else ""))
        ozeti_yaz(metin)
        dizin_uret()
        print(metin)
        return 0 if not hata else 1


if __name__ == "__main__":
    sys.exit(main())
