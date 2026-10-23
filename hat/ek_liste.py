"""Site taramasının «çok bozuk döküm» listesini (mof-static/site-okuma, 23.10.2026) hatta ek liste olarak kaydeder.

Kullanıcı 23.10.2026: liste Dergâh 1–150'den SONRA dökülür (devam.secilecekler), kapılardan geçen taslak otomatik
yayınlanır (otoyayin), başlık değişmez. Envanterde zaten olan (Dergâh 1–150) yazılar atlanır. Bölüm numaraları
EK_BASLANGIC'tan (1001) başlar, sıra listenin sırasıdır (en çok okunan önce). Tekrar çalıştırmak güvenlidir.
Yalnız yerel JSON dosyalarına yazar; canlı siteye yalnız SELECT atar (slug için).
Kullanım: python ek_liste.py --kuru | python ek_liste.py
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
import sys

from ortak import DURUM, EK_BASLANGIC, KOK, ek_mi, kilit, oku_json, simdi, yaz_json
from yaz import IstekAraligi, sql_sor

LISTE_ADI = "site-124"
TSV = Path("C:/Users/HQ/Documents/mof-static/site-okuma/dokum_onarim_videolu_124.tsv")
TARAMA_ALANLARI = ("sure_dk", "altyazi_kelime", "altyazi_kpm", "yazi_kelime", "oran", "desteksiz", "kopya",
                   "kapsam_son", "jev_anlamli", "baslik_kayik", "baslik_no")


# Listeye sonradan eklenecekler (TSV ile aynı sütunlar). 4090 istendi ama TSV'de zaten var (sıra 120).
EK_SATIRLAR = []


def satirlar():
    with TSV.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f, delimiter="\t") if r.get("ID") and r.get("video")]
    return rows + [r for r in EK_SATIRLAR if r["ID"] not in {x["ID"] for x in rows}]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kuru", action="store_true")
    a = p.parse_args()
    rows = satirlar()
    with kilit():
        envanter, liste, durum = oku_json(KOK / "envanter.json"), oku_json(KOK / "liste.json"), oku_json(DURUM)
        dergah_pid = {int(y["pid"]) for k, e in envanter.items() if not ek_mi(k) for y in e.get("yazilar", [])}
        dergah_video = {e.get("video") for k, e in envanter.items() if not ek_mi(k)}
        ek_pid = {int(e["yazilar"][0]["pid"]): int(k) for k, e in envanter.items() if ek_mi(k) and e.get("yazilar")}
        atla = [r for r in rows if int(r["ID"]) in dergah_pid or r["video"] in dergah_video]
        yeni = [r for r in rows if r not in atla and int(r["ID"]) not in ek_pid]
        print(f"liste {len(rows)} | Dergâh 1–150 hattında zaten var {len(atla)} | önceden kayıtlı ek {len(ek_pid)} | yeni {len(yeni)}")
        for r in atla:
            print(f"  atlandı (Dergâh hattında): {r['ID']} {r['baslik'][:60]}")
        if not yeni:
            return 0
        aralik = IstekAraligi()
        wp = {}
        ids = [int(r["ID"]) for r in yeni]
        for i in range(0, len(ids), 40):
            for s in sql_sor("SELECT ID, post_name, post_title FROM wp_posts WHERE ID IN ("
                             + ",".join(map(str, ids[i:i + 40])) + ")", aralik):
                wp[int(s["ID"])] = s
        eksik = [i for i in ids if i not in wp]
        if eksik:
            raise RuntimeError(f"sitede bulunamayan yazı: {eksik}")
        n = max([EK_BASLANGIC - 1] + list(ek_pid.values())) + 1
        for r in yeni:
            pid, video = int(r["ID"]), r["video"]
            baslik, slug = wp[pid]["post_title"], wp[pid]["post_name"]
            dergah = "Dergah Sohbetleri Serisi" in r.get("kategori", "")
            print(f"  {n}: {pid} {video} {'[Dergâh] ' if dergah else ''}{baslik[:70]}")
            envanter[str(n)] = {"bolum": n, "video": video,
                                "yazilar": [{"pid": pid, "baslik": baslik, "slug": slug, "baglanti": "video"}],
                                "ek": {"liste": LISTE_ADI, "baslik": baslik, "slug": slug, "dergah": dergah,
                                       "v90": r.get("v90"), "kategori_site": r.get("kategori"),
                                       "yt_altyazi": r.get("yt_altyazi"), "soz": r.get("soz")}}
            liste[f"{n}:{pid}"] = dict({k: None for k in TARAMA_ALANLARI}, bolum=n, video=video, pid=pid,
                                       baslik=baslik, slug=slug, post_status="publish", baglanti="video",
                                       kategori="anlamsiz", dokum_gerekli=True, ek=LISTE_ADI)
            durum[str(n)] = {"kategori": "anlamsiz", "dokum_gerekli": True, "ek": LISTE_ADI,
                             "yazilar": [{"pid": pid, "kategori": "anlamsiz"}],
                             "adim": {"tara": "tamam", "dokum": "bekliyor"}, "guncelleme": simdi()}
            n += 1
        if a.kuru:
            print("Kuru çalışma: dosyalara yazılmadı")
            return 0
        yaz_json(KOK / "envanter.json", envanter)
        yaz_json(KOK / "liste.json", liste)
        yaz_json(DURUM, durum)
        print(f"kaydedildi: {len(yeni)} yazı ({EK_BASLANGIC}–{n - 1})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
