"""Envanterde yazısı olmayan bölüm için YENİ WordPress yazısı açar (kullanıcı kararıyla).

14.11.2026 kullanıcı (9. bölüm, «üstüne mi yazılsın, yeni mi açılsın?» sorusuna): «Yeni yazı aç».
Kullanım: python hat/yeni_yazi.py <bolum> --onay-notu "<kullanıcının sözü>" [--kuru]
Kategori 173 (Dergâh Sohbetleri Serisi), seri etiketleri; başlık taslağın önerisi; canlıyı doğrular,
envanter + durum kaydını günceller. Var olan hiçbir yazıya dokunmaz.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request

from ortak import DURUM, KOK, kilit, oku_json, simdi, yaz_json
import yaz as Y

KATEGORI = 173
ETIKETLER = [42, 198, 115, 587, 1246, 574]   # Dergâh, dergah sohbeti, mustafa özbağ, edeb, derviş, dervişlik
TR = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")


def slug_yap(baslik):
    s = baslik.translate(TR).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:90].rstrip("-")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("bolum", type=int)
    p.add_argument("--onay-notu", required=True)
    p.add_argument("--kuru", action="store_true")
    a = p.parse_args()
    n = a.bolum
    env = oku_json(KOK / "envanter.json")
    kayit_env = (env.get("bolumler", env) if isinstance(env, dict) else {}).get(str(n)) or {}
    if kayit_env.get("yazilar"):
        raise SystemExit(f"{n}: envanterde yazı var; yeni yazı yerine hat/yaz.py kullanılır")
    veri = oku_json(KOK / "taslak" / f"{n}.json")
    video = kayit_env.get("video")
    alanlar = Y.taslak_yuku(n, True)
    baslik = alanlar["title"]
    govde = alanlar["content"]
    if not video or video not in govde:
        raise SystemExit(f"{n}: taslakta envanterdeki video ({video}) yok")
    alanlar.update(status="publish", slug=slug_yap(baslik), categories=[KATEGORI], tags=ETIKETLER)
    # rank_math_*_image REST'te kayıtlı değil (14.11 ölçüldü: sessizce yok sayıldı; SQL INSERT 403) — gönderilmez.
    print(f"Yeni yazı: {baslik} | slug={alanlar['slug']} | {len(govde)} karakter | video {video}")
    if a.kuru:
        return 0
    aralik = Y.IstekAraligi()
    istek = urllib.request.Request(Y.REST.rstrip("/"), data=json.dumps(alanlar, ensure_ascii=False).encode("utf-8"),
                                   method="POST", headers={"Authorization": Y.kimlik(),
                                                           "Content-Type": "application/json; charset=utf-8"})
    aralik.bekle()
    with urllib.request.urlopen(istek, timeout=120) as c:
        cevap = json.load(c)
    pid = int(cevap["id"])
    print(f"Oluşturuldu: pid={pid} {cevap.get('link')}")
    adres = Y.dogrula(pid, govde, cevap.get("slug") or alanlar["slug"], aralik)
    with kilit():
        durum = oku_json(DURUM)
        k = durum[str(n)]
        k["onay"] = {"karar": "onaylandi", "pid": pid, "zaman": simdi(), "not": a.onay_notu, "yeni_yazi": True}
        k["adim"]["onay"] = "tamam"
        k["adim"]["yazim"] = "tamam"
        k["yazim"] = {"pid": pid, "zaman": simdi(), "yedek": "yok (yeni yazı)"}
        k["yazilar"] = [{"pid": pid, "baslik": baslik}]
        k["guncelleme"] = simdi()
        yaz_json(DURUM, durum)
        bol = env.get("bolumler", env)
        bol.setdefault(str(n), {"bolum": n, "video": video})["yazilar"] = [{"pid": pid, "baslik": baslik, "yeni": True}]
        yaz_json(KOK / "envanter.json", env)
    Y.log_yaz(n, pid, "tamam", "yeni yazı " + adres)
    print("Canlı doğrulandı:", adres)
    return 0


if __name__ == "__main__":
    sys.exit(main())
