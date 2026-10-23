"""Yalnız açıkça onaylanmış tek bölüm taslağını yedekleyip WordPress'e yazar."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import time
import urllib.parse
import urllib.request

from ortak import DURUM, KOK, kilit, oku_json, simdi, yaz_json


SQL_DIZIN = Path("C:/Users/HQ/Documents/mof-bozuk-kume-yedek/calisma")
WP_ENV = Path("C:/Users/HQ/Documents/tasavvuf-qa/.env")
META_ALANLARI = ("rank_math_title", "rank_math_description", "rank_math_focus_keyword")
REST = "https://mustafaozbag.com/wp-json/wp/v2/posts/"


class IstekAraligi:
    def __init__(self):
        self.son = 0.0

    def bekle(self):
        fark = time.monotonic() - self.son
        if fark < 1:
            time.sleep(1 - fark)
        self.son = time.monotonic()


def sql_sor(sorgu, aralik):
    if str(SQL_DIZIN) not in sys.path:
        sys.path.insert(0, str(SQL_DIZIN))
    from sql import q
    aralik.bekle()
    cevap = q(sorgu)
    if not isinstance(cevap, dict) or not isinstance(cevap.get("rows"), list):
        raise RuntimeError("SQL yanıtında rows yok")
    return cevap["rows"]


def kimlik():
    degerler = {}
    for satir in WP_ENV.read_text(encoding="utf-8").splitlines():
        if "=" in satir and not satir.lstrip().startswith("#"):
            anahtar, deger = satir.split("=", 1)
            degerler[anahtar.strip()] = deger.strip().strip('"\'')
    return "Basic " + base64.b64encode(
        f"{degerler['WP_USER']}:{degerler['WP_APP_PASSWORD']}".encode()).decode()


def rest_post(pid, govde, aralik):
    veri = json.dumps(govde, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(REST + str(pid), data=veri, method="POST",
                                 headers={"Authorization": kimlik(),
                                          "Content-Type": "application/json; charset=utf-8"})
    aralik.bekle()
    with urllib.request.urlopen(req, timeout=120) as cevap:
        if cevap.status < 200 or cevap.status >= 300:
            raise RuntimeError(f"REST HTTP {cevap.status}")
        return json.load(cevap)


def yedek_verisi(pid, aralik):
    satirlar = sql_sor("SELECT ID, post_title, post_content, post_excerpt, post_name, "
                      f"post_modified FROM wp_posts WHERE ID={pid} AND post_type='post'", aralik)
    if len(satirlar) != 1:
        raise RuntimeError(f"{pid}: wp_posts kaydı bulunamadı veya tekil değil")
    meta = sql_sor("SELECT meta_key, meta_value FROM wp_postmeta "
                   f"WHERE post_id={pid} AND meta_key IN ("
                   + ",".join(f"'{alan}'" for alan in META_ALANLARI) + ")", aralik)
    meta_degerleri = {alan: None for alan in META_ALANLARI}
    for satir in meta:
        meta_degerleri[satir["meta_key"]] = satir["meta_value"]
    return {"wp_posts": satirlar[0], "wp_postmeta": meta_degerleri}


def kisalt(metin, sinir, uc_nokta=False):
    metin = re.sub(r"\s+", " ", metin).strip()
    if len(metin) <= sinir:
        return metin
    govde = metin[:sinir - (1 if uc_nokta else 0)]
    kesim = govde.rfind(" ")
    if kesim > 0:
        govde = govde[:kesim]
    return govde.rstrip(" ,;:") + ("…" if uc_nokta else "")


def taslak_yuku(n, baslik_degissin):
    govde = (KOK / "taslak" / f"{n}.html").read_text(encoding="utf-8")
    veri = oku_json(KOK / "taslak" / f"{n}.json")
    giris = veri["giris"]
    alanlar = {"content": govde, "excerpt": kisalt(giris, 250, True),
               "meta": {"rank_math_description": kisalt(giris, 155)}}
    if baslik_degissin:
        baslik = veri["rapor"]["baslik_onerisi"]
        if not baslik:
            raise RuntimeError("Önerilen başlık boş")
        alanlar["title"] = baslik
        alanlar["meta"]["rank_math_title"] = baslik
    return alanlar


SOZLUK_KUTUSU = re.compile(r"<!-- mof:glossary-related -->\s*<!-- wp:paragraph -->.*?<!-- /wp:paragraph -->", re.S)


def ek_uygula(alanlar, yedek):
    """Ek liste yazısı: mevcut sözlük kutusu korunur, dolu Rank Math açıklamasına dokunulmaz."""
    kutu = SOZLUK_KUTUSU.search(yedek["wp_posts"].get("post_content") or "")
    if kutu:
        govde = alanlar["content"]
        i = govde.find("<!-- mof:videoobject-schema -->")
        alanlar["content"] = (govde[:i] + kutu.group(0) + "\n\n" + govde[i:]) if i >= 0 else (govde.rstrip() + "\n\n" + kutu.group(0) + "\n")
    if (yedek["wp_postmeta"].get("rank_math_description") or "").strip():
        alanlar["meta"].pop("rank_math_description", None)
    return alanlar


def ozet_yaz(pid, yedek, alanlar, baslik_degissin):
    eski = yedek["wp_posts"]
    print(f"pid={pid}; mevcut başlık={eski['post_title']}; slug={eski['post_name']}")
    print("Yedek: wp_posts post_title, post_content, post_excerpt, post_name, post_modified "
          "+ wp_postmeta rank_math_title, rank_math_description, rank_math_focus_keyword")
    print("Yedek karakterleri: " + ", ".join(
        f"{k}={len(str(eski.get(k) or ''))}" for k in
        ("post_title", "post_content", "post_excerpt", "post_name", "post_modified")))
    print("Meta yedek karakterleri: " + ", ".join(
        f"{k}={len(str(v or ''))}" for k, v in yedek["wp_postmeta"].items()))
    print("Gönderim: " + ", ".join(
        f"{k}={len(str(v))} karakter" for k, v in alanlar.items() if k != "meta")
          + "; " + ", ".join(f"meta.{k}={len(v)} karakter" for k, v in alanlar["meta"].items()))
    print(f"Başlık değişecek: {'evet' if baslik_degissin else 'hayır'}")


def bosluk_norm(metin):
    return re.sub(r"\s+", " ", metin).strip()


def tipografi_norm(metin):
    """WordPress canlı sayfada düz kesmeyi/tırnağı kıvrık yapar (wptexturize): Allâh'a → Allâh’a.
    Canlı sayfa karşılaştırmasından önce iki taraf da düz biçime çekilir. (04.10.2026: 32. sohbet doğru
    yazıldığı hâlde ilk başlığındaki kesme yüzünden «Canlı adreste ilk h3 bulunamadı» diye hata sayıldı.)"""
    for kivrik, duz in (("’", "'"), ("‘", "'"), ("′", "'"), ("“", '"'), ("”", '"'), ("″", '"'),
                        ("–", "-"), ("—", "-"), ("…", "...")):
        metin = metin.replace(kivrik, duz)
    return bosluk_norm(metin)


def dogrula(pid, govde, slug, aralik):
    satirlar = sql_sor(f"SELECT post_content FROM wp_posts WHERE ID={pid}", aralik)
    if len(satirlar) != 1 or bosluk_norm(satirlar[0]["post_content"]) != bosluk_norm(govde):
        raise RuntimeError("SQL post_content taslak HTML ile eşleşmiyor")
    basliklar = re.findall(r"<h3\b[^>]*>(.*?)</h3>", govde, re.I | re.S)
    if not basliklar:
        raise RuntimeError("Taslakta ilk h3 bulunamadı")
    ilk_h3 = html.unescape(re.sub(r"<[^>]+>", "", basliklar[0])).strip()
    adres = "https://mustafaozbag.com/" + urllib.parse.quote(slug.strip("/")) + "/"
    aralik.bekle()
    with urllib.request.urlopen(adres, timeout=120) as cevap:
        if cevap.status != 200:
            raise RuntimeError(f"Canlı adres HTTP {cevap.status}")
        sayfa = cevap.read().decode("utf-8", errors="replace")
    canli_metin = html.unescape(re.sub(r"<[^>]+>", " ", sayfa))
    if tipografi_norm(ilk_h3) not in tipografi_norm(canli_metin):
        raise RuntimeError(f"Canlı adreste ilk h3 bulunamadı: {ilk_h3}")
    return adres


def durum_yaz(n, durum_degeri, pid, yedek, hata=None):
    durum = oku_json(DURUM)
    kayit = durum[str(n)]
    kayit["adim"]["yazim"] = durum_degeri
    kayit["yazim"] = {"pid": pid, "zaman": simdi(), "yedek": str(yedek)}
    if hata:
        kayit["yazim"]["hata"] = str(hata)[:1000]
    kayit["guncelleme"] = simdi()
    yaz_json(DURUM, durum)


def log_yaz(n, pid, sonuc, ayrinti):
    yol = KOK / "logs" / "yazim.log"
    yol.parent.mkdir(parents=True, exist_ok=True)
    with yol.open("a", encoding="utf-8") as f:
        f.write(f"{simdi()}\t{n}\t{pid}\t{sonuc}\t{ayrinti}\n")


def geri_al(klasor, pid):
    yedek_yolu = klasor / f"{pid}.json"
    yedek = oku_json(yedek_yolu)
    if not yedek or int(yedek["wp_posts"]["ID"]) != pid:
        raise RuntimeError(f"Geçersiz yedek: {yedek_yolu}")
    post, meta = yedek["wp_posts"], yedek["wp_postmeta"]
    alanlar = {"title": post["post_title"], "content": post["post_content"],
               "excerpt": post["post_excerpt"],
               "meta": {k: v for k, v in meta.items() if k in META_ALANLARI and v is not None}}
    aralik = IstekAraligi()
    rest_post(pid, alanlar, aralik)
    print(f"{pid}: yedekten REST ile geri yazıldı: {yedek_yolu}")


def yaz(n, kuru=False, kuru_zorla=False, zorla_pid=None):
    durum = oku_json(DURUM)
    kayit = durum.get(str(n))
    if not kayit or kayit.get("adim", {}).get("kur") != "tamam":
        print(f"{n}: taslak kurulu değil")
        return 1
    onayli = kayit["adim"].get("onay") == "onaylandi"
    if not onayli and not kuru_zorla:
        print(f"{n}: onaylı değil; yazım yapılmadı")
        return 1
    env = oku_json(KOK / "envanter.json").get(str(n), {})
    pidler = {int(y["pid"]) for y in env.get("yazilar", [])}
    pid = (zorla_pid if kuru_zorla else kayit.get("onay", {}).get("pid"))
    if pid is None or int(pid) not in pidler:
        raise RuntimeError(f"{n}: seçilen pid envanterde yok; --pid verin")
    pid = int(pid)
    baslik_degissin = bool(kayit.get("onay", {}).get("baslik_degissin")) if onayli else False
    alanlar = taslak_yuku(n, baslik_degissin)
    aralik = IstekAraligi()
    yedek = yedek_verisi(pid, aralik)
    if env.get("ek"):
        alanlar = ek_uygula(alanlar, yedek)
    ozet_yaz(pid, yedek, alanlar, baslik_degissin)
    if kuru:
        print("Kuru çalışma: POST ve yedek dosyası yok")
        return 0
    klasor = KOK / "yedek" / datetime.now().strftime("%Y%m%d_%H%M%S")
    klasor.mkdir(parents=True, exist_ok=False)
    yedek_yolu = klasor / f"{pid}.json"
    yaz_json(yedek_yolu, yedek)
    try:
        rest_post(pid, alanlar, aralik)
        adres = dogrula(pid, alanlar["content"], yedek["wp_posts"]["post_name"], aralik)
    except Exception as e:
        durum_yaz(n, "hata", pid, yedek_yolu, e)
        log_yaz(n, pid, "hata", str(e))
        print(f"{n}: yazım/doğrulama hatası: {e}", file=sys.stderr)
        print(f"Geri yükleme komutu: python hat/yaz.py --geri-al \"{klasor}\" {pid}", file=sys.stderr)
        return 1
    durum_yaz(n, "tamam", pid, yedek_yolu)
    log_yaz(n, pid, "tamam", adres)
    print(f"{n}: yazım ve doğrulama tamam: {adres}; yedek={yedek_yolu}")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bolum", nargs="?", type=int)
    p.add_argument("--kuru", action="store_true")
    p.add_argument("--kuru-zorla", action="store_true", help="Yalnız kuru SELECT için onay kapısını geç")
    p.add_argument("--pid", type=int, help="--kuru-zorla ile denenecek envanter pid'si")
    p.add_argument("--geri-al", nargs=2, metavar=("KLASOR", "PID"))
    a = p.parse_args()
    if a.kuru_zorla and not a.kuru:
        p.error("--kuru-zorla yalnız --kuru ile geçerli")
    if a.pid is not None and not a.kuru_zorla:
        p.error("--pid yalnız --kuru-zorla ile geçerli")
    if a.geri_al:
        if a.bolum is not None or a.kuru or a.pid is not None:
            p.error("--geri-al başka seçenek almaz")
        with kilit():
            geri_al(Path(a.geri_al[0]), int(a.geri_al[1]))
        return 0
    if a.bolum is None:
        p.error("yazılacak bölüm açıkça belirtilmeli; toplu yazım yok")
    with kilit():
        return yaz(a.bolum, a.kuru, a.kuru_zorla, a.pid)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"HATA: {e}", file=sys.stderr)
        sys.exit(1)
