"""Kurulu taslakları yedi güvenlik kapısından geçirip onaylı olarak yayımla."""

from __future__ import annotations

import argparse
from datetime import datetime
import html
import json
import math
import re
import sys
import unicodedata

from ortak import DURUM, KOK, ek_mi, kilit, oku_json, simdi, yaz_json, yaz_metin
from onay import onay_kaydet
from yaz import yaz


HATIME = ("hediye eyle", "vasıl ve hissedar", "vâsıl ve hissedar",
          "fatiha", "fâtiha", "ihlas", "ihlâs")


def adaylar(durum):
    return sorted((int(n) for n, kayit in durum.items()
                   if kayit.get("adim", {}).get("kur") == "tamam"
                   and kayit["adim"].get("yazim") != "tamam"
                   and kayit["adim"].get("onay") != "reddedildi"
                   and kayit["adim"].get("dokum") == "tamam"), reverse=True)


def sayi(deger):
    try:
        sonuc = float(deger)
        return sonuc if math.isfinite(sonuc) else float("nan")
    except (TypeError, ValueError):
        return float("nan")


def guvenli_json(yol):
    try:
        veri = oku_json(yol)
        return veri if isinstance(veri, dict) else {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}


def isaret_norm(metin):
    metin = unicodedata.normalize("NFKD", metin.replace("ı", "i").casefold())
    return "".join(c for c in metin if not unicodedata.combining(c))


def paragraflar(govde):
    metinler = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip()
                for x in re.findall(r"<p\b[^>]*>(.*?)</p>", govde, re.I | re.S)]
    return [x for x in metinler if x and not x.startswith("Kaynak:")]


def kapilari_dene(n, envanter, kayit):
    """Yalnız yerel dosyaları okur; (pid, sebepler) döndürür."""
    sebepler = []
    taslak = guvenli_json(KOK / "taslak" / f"{n}.json")
    rapor = taslak.get("rapor", {})
    if not isinstance(rapor, dict):
        rapor = {}
    govde_yolu = KOK / "taslak" / f"{n}.html"
    try:
        govde = govde_yolu.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        govde = ""
    dokum = guvenli_json(KOK / "veri" / str(n) / "dokum_rapor.json")

    if not sayi(rapor.get("sadakat_yuzde")) >= 99:
        sebepler.append("sadakat %99 altında veya rapor yok")

    env_kayit = envanter.get(str(n), {})
    yazilar = env_kayit.get("yazilar", []) if isinstance(env_kayit, dict) else []
    if not isinstance(yazilar, list):
        yazilar = []
    pid = None
    if len(yazilar) != 1:
        sebepler.append(f"envanterde tek yazı yok ({len(yazilar)})")
    else:
        try:
            pid = int(yazilar[0]["pid"])
            if pid <= 0:
                raise ValueError("pid pozitif olmalı")
        except (KeyError, TypeError, ValueError):
            sebepler.append("envanter pid geçersiz")

    # 04.12.2026 kullanıcı: «belirsiz yerleri ... koyarak devam et.» — taslakta belirsiz yerler zaten «…»; sayı artık yayını
    # durdurmaz. Yalnız okunamaz taslağı tutan geniş bir akıl sınırı kalır (50 kelimede 1'den sık «…»; eski sınır 5 ve kelime/400).
    belirsiz, kelime = sayi(rapor.get("belirsiz")), sayi(rapor.get("kelime"))
    if not (0 <= belirsiz and kelime > 0 and belirsiz <= kelime / 50):
        sebepler.append("belirsiz yer 50 kelimede 1'den sık (okunamaz)")

    if not (sayi(dokum.get("ortusme_AB_yuzde")) >= 85 and
            sayi(dokum.get("ortusme_AC_yuzde")) >= 85):
        sebepler.append("A/B veya A/C örtüşmesi %85 altında veya rapor yok")

    metinler = paragraflar(govde)
    son_iki = isaret_norm(" ".join(metinler[-2:]))
    if not govde or len(metinler) < 2:
        sebepler.append("taslak HTML veya son iki paragraf eksik")
    elif any(isaret_norm(isaret) in son_iki for isaret in HATIME):
        sebepler.append("son iki paragrafta hâtime işareti var")

    bolumler = taslak.get("bolumler", [])
    if not isinstance(bolumler, list):
        bolumler = []
    basliklar = [b[0] for b in bolumler if isinstance(b, list) and b and isinstance(b[0], str)]
    html_basliklar = [html.unescape(re.sub(r"<[^>]+>", "", b)).strip()
                     for b in re.findall(r"<h3\b[^>]*>(.*?)</h3>", govde, re.I | re.S)]
    bolum_sayisi = sayi(rapor.get("bolum_sayisi"))
    if not (5 <= bolum_sayisi <= 20 and len(basliklar) == bolum_sayisi
            and len(html_basliklar) == bolum_sayisi
            and all(0 < len(b) <= 60 for b in basliklar + html_basliklar)):
        sebepler.append("bölüm sayısı 5–20 dışında, başlık eksik veya 60 karakteri aşıyor")

    if "⟦" in govde:
        sebepler.append("taslak HTML'de ⟦ işareti kaldı")
    oto_kayit = kayit.get("otoyayin") or {}
    if kayit.get("adim", {}).get("yazim") == "hata":
        sebepler.append("önceki yazım/doğrulama hatası; elle inceleme gerekli")
    elif (oto_kayit.get("karar") == "elle" and
          any(s.startswith(("yazım/doğrulama hatası", "önceki otomatik yazım hatası")) for s in
              oto_kayit.get("sebepler", []))):
        sebepler.append("önceki otomatik yazım hatası; elle inceleme gerekli")
    return pid, sebepler


def karar_yaz(n, karar, sebepler=None):
    durum = oku_json(DURUM)
    kayit = durum[str(n)]
    kayit["otoyayin"] = {"karar": karar, "sebepler": sebepler or [], "zaman": simdi()}
    kayit["guncelleme"] = simdi()
    yaz_json(DURUM, durum)


def ozet(result):
    elle = [f"{n}:{'; '.join(sebepler)}" for n, sebepler in result["elle"]]
    metin = f"yayınlanan={result['yayinlanan']} elle=[{', '.join(elle)}]"
    if result["hata"]:
        metin += f" hata={result['hata']}"
    return metin


def ozet_kaydet(metin, liste_yaz=True):
    yol = KOK / "logs" / "otoyayin.log"
    yol.parent.mkdir(parents=True, exist_ok=True)
    with yol.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | {metin}\n")
    if liste_yaz:
        liste_yolu = KOK / "LISTE.md"
        icerik = liste_yolu.read_text(encoding="utf-8") if liste_yolu.exists() else "# Öncelikli liste\n"
        satirlar = icerik.splitlines()
        for i, satir in enumerate(satirlar):
            if satir.startswith("Son çalıştırma:"):
                satirlar[i] = satir + " | " + metin
                break
        else:
            satirlar[1:1] = ["", "Son çalıştırma: " + metin]
        yaz_metin(liste_yolu, "\n".join(satirlar).rstrip() + "\n")


def calistir(adet=6, kuru=False, liste_yaz=True):
    """Çağıran normal çalışmada durum kilidini tutmalıdır."""
    durum = oku_json(DURUM)
    envanter = oku_json(KOK / "envanter.json")
    secim = adaylar(durum)
    sonuc = {"yayinlanan": [], "elle": [], "hata": None}
    if kuru:
        if not secim:
            print("Otoyayın: aday yok")
        else:
            print("Otoyayın kuru çalışma | Bölüm | PID | Karar | Sebepler")
            for n in secim:
                pid, sebepler = kapilari_dene(n, envanter, durum[str(n)])
                print(f"{n} | {pid or '—'} | {'elle' if sebepler else 'geçti'} | {', '.join(sebepler) or '—'}")
        return sonuc
    for n in secim:
        pid, sebepler = kapilari_dene(n, envanter, durum[str(n)])
        if sebepler:
            karar_yaz(n, "elle", sebepler)
            sonuc["elle"].append((n, sebepler))
            continue
        if len(sonuc["yayinlanan"]) >= adet:
            continue
        try:
            if ek_mi(n):
                # Ek liste: başlık değişmez; kullanıcı 23.10.2026 «Hepsi otomatik».
                onay_kaydet(n, pid, False, "otomatik — ek liste, kullanıcı izni 23.10.2026")
            else:
                onay_kaydet(n, pid, True, "otomatik — kullanıcı izni 29.09.2026")
            if yaz(n) != 0:
                raise RuntimeError("yaz() başarısız döndü; yazım veya doğrulama hatası")
            karar_yaz(n, "yayinlandi")
            sonuc["yayinlanan"].append(n)
        except Exception as e:
            sebep = f"yazım/doğrulama hatası: {e}"
            karar_yaz(n, "elle", [sebep])
            sonuc["elle"].append((n, [sebep]))
            sonuc["hata"] = f"{n}: {e}"
            break
    metin = ozet(sonuc)
    ozet_kaydet(metin, liste_yaz)
    print(metin)
    return sonuc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kuru", action="store_true")
    p.add_argument("--adet", type=int, default=6)
    a = p.parse_args()
    if a.adet < 0:
        p.error("--adet sıfır veya pozitif olmalı")
    if a.kuru:
        calistir(a.adet, True)
        return 0
    with kilit():
        sonuc = calistir(a.adet)
    return 1 if sonuc["hata"] else 0


if __name__ == "__main__":
    sys.exit(main())
