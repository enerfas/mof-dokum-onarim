"""Dergâh Sohbetleri için salt okunur döküm kalite taraması."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request

from ortak import (KOK, VERI, DURUM, duz_html, govde_html, gunluk, kelimeler,
                   kilit, norm_kelimeler, oku_json, simdi, yaz_json, yaz_metin)

# Raporlanan bütün kategori ve güvenilirlik eşikleri.
ESIK_KOPYA = 0.60
ESIK_ALTYAZI_KPM = 85.0
ESIK_DESTEKSIZ = 25.0  # olc() yüzde döndürür
ESIK_ORAN = 0.50
ESIK_KAPSAM_SON = 80.0  # yüzde
SQL_ARALIK_SN = 0.30
SQL_GRUP = 40
ONCELIK = {"anlamsiz": 0, "ozet": 1, "uydurma": 2,
           "eksik": 3, "belirsiz": 4, "yok": 5, "saglam": 6}

# Bu iki dosyanın içe aktarılması güvenlidir; diğer dış modüller çalıştırılmaz.
sys.path.insert(0, "C:/Users/HQ/Documents/mof-bozuk-kume-yedek/calisma")
from sql import q  # noqa: E402
from olcum import olc  # noqa: E402


def argumanlar():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bolumler", nargs="*", type=int, help="Örnek: 97 98")
    p.add_argument("--hepsi", action="store_true", help="1–150 bölümün tamamı")
    p.add_argument("--aralik", metavar="ILK-SON", help="Örnek: 1-150")
    p.add_argument("--jev", action="store_true", help="TypeSafe anlamlılık denetimi")
    p.add_argument("--tazele", action="store_true", help="Altyazı ve meta önbelleğini yok say")
    a = p.parse_args()
    if sum([bool(a.bolumler), a.hepsi, bool(a.aralik)]) != 1:
        p.error("Bölüm numaraları, --hepsi veya --aralik seçeneklerinden birini verin.")
    if a.hepsi:
        sayilar = list(range(1, 151))
    elif a.aralik:
        m = re.fullmatch(r"(\d+)-(\d+)", a.aralik)
        if not m or int(m[1]) > int(m[2]):
            p.error("--aralik biçimi ILK-SON olmalı.")
        sayilar = list(range(int(m[1]), int(m[2]) + 1))
    else:
        sayilar = sorted(set(a.bolumler))
    if any(n < 1 or n > 150 for n in sayilar):
        p.error("Bölüm numarası 1–150 arasında olmalı.")
    return a, sayilar


def sql_yazilar(envanter, sayilar):
    pidler = sorted({int(y["pid"]) for n in sayilar for y in envanter[str(n)]["yazilar"]})
    sonuc = {}
    son_istek = 0.0
    for bas in range(0, len(pidler), SQL_GRUP):
        grup = pidler[bas:bas + SQL_GRUP]
        if son_istek:
            time.sleep(max(0.0, SQL_ARALIK_SN - (time.monotonic() - son_istek)))
        sorgu = ("SELECT ID, post_content, post_title, post_name, post_status "
                 "FROM wp_posts WHERE ID IN (" + ",".join(map(str, grup)) + ")")
        son_istek = time.monotonic()
        cevap = q(sorgu)
        if not isinstance(cevap, dict) or not isinstance(cevap.get("rows"), list):
            raise RuntimeError("SQL yanıtında rows listesi bulunamadı.")
        for satir in cevap["rows"]:
            sonuc[int(satir["ID"])] = satir
    return sonuc


def vtt_metni(yol: Path):
    """altyazi_cek.py/vtt2txt satır ayıklama ve tekrar eleme mantığı."""
    raw = yol.read_text(encoding="utf-8-sig")
    satirlar = []
    zaman = "00:00:00"
    for ln in raw.splitlines():
        if "-->" in ln:
            m = re.match(r"\s*(?:(\d+):)?(\d{2}):(\d{2})[.,]\d+\s*-->", ln)
            if m:
                zaman = f"{int(m[1] or 0):02d}:{int(m[2]):02d}:{int(m[3]):02d}"
            continue
        if ln.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or not ln.strip():
            continue
        t = re.sub(r"<[^>]+>", "", ln).strip()
        if t and (not satirlar or satirlar[-1][1] != t):
            satirlar.append((zaman, t))
    out = []
    for zaman, t in satirlar:
        if out and (t in out[-1][1] or out[-1][1].endswith(t)):
            continue
        out.append((zaman, t))
    temiz = [(z, re.sub(r">>\s*", "» ", html.unescape(t))) for z, t in out]
    duz = re.sub(r"\s+", " ", " ".join(t for _, t in temiz)).strip()
    zamanli = "\n".join(f"[{z}] {t}" for z, t in temiz) + "\n"
    return duz, zamanli


def video_verisi(n: int, vid: str, tazele: bool):
    klasor = VERI / str(n)
    meta_yolu = klasor / "meta.json"
    duz_yolu = klasor / "altyazi.txt"
    zaman_yolu = klasor / "altyazi_zamanli.txt"
    if not tazele and all(p.exists() for p in (meta_yolu, duz_yolu, zaman_yolu)):
        meta = oku_json(meta_yolu)
        if meta.get("video") == vid:
            return meta, duz_yolu.read_text(encoding="utf-8")
    klasor.mkdir(parents=True, exist_ok=True)
    hedef = klasor / "indir"
    info = klasor / "indir.info.json"
    vtt = klasor / "indir.tr-orig.vtt"
    vtt_yedek = klasor / "indir.tr.vtt"
    komut = ["yt-dlp", "--js-runtimes", "node", "--skip-download",
             "--write-auto-sub", "--sub-lang", "tr-orig,tr", "--sub-format", "vtt",
             "--write-info-json", "-o", hedef.as_posix(), f"https://youtu.be/{vid}"]
    try:
        islem = subprocess.run(komut, capture_output=True, text=True, timeout=300)
        if islem.returncode or not info.exists():
            ayrinti = (islem.stderr or "").strip().splitlines()
            raise RuntimeError(f"{n}. bölüm yt-dlp başarısız: {ayrinti[-1][:180] if ayrinti else islem.returncode}")
        bilgi = oku_json(info)
        meta = {"video": vid, "baslik": bilgi.get("title"),
                "sure_sn": bilgi.get("duration"), "yukleme_tarihi": bilgi.get("upload_date"),
                "aciklama_ilk_300": (bilgi.get("description") or "")[:300]}
        secilen_vtt = vtt if vtt.exists() else vtt_yedek
        duz, zamanli = vtt_metni(secilen_vtt) if secilen_vtt.exists() else ("", "")
        yaz_json(meta_yolu, meta)
        yaz_metin(duz_yolu, duz + "\n")
        yaz_metin(zaman_yolu, zamanli)
        return meta, duz
    finally:
        info.unlink(missing_ok=True)
        vtt.unlink(missing_ok=True)
        vtt_yedek.unlink(missing_ok=True)


def jev_anahtar():
    anahtar = os.environ.get("TYPESAFE_API_KEY", "").strip()
    if anahtar:
        return anahtar
    yol = Path("C:/Users/HQ/Documents/jev-mcp/.env")
    try:
        for satir in yol.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*TYPESAFE_API_KEY\s*=\s*(.*)", satir)
            if m:
                return m[1].strip().strip("\"'")
    except OSError:
        pass
    return ""


def evet_olasiligi(yanit):
    """TypeSafe choice yanıtındaki evet olasılığını farklı JSON sarmallarında bul."""
    if isinstance(yanit, dict):
        for ad in ("probabilities", "probs", "distribution", "scores", "criteria"):
            if ad in yanit:
                deger = evet_olasiligi(yanit[ad])
                if deger is not None:
                    return deger
        for ad, deger in yanit.items():
            if ad.casefold() in ("evet", "yes"):
                if isinstance(deger, (int, float)) and not isinstance(deger, bool):
                    return float(deger) / (100 if deger > 1 else 1)
                if isinstance(deger, dict):
                    for k in ("probability", "prob", "score"):
                        if isinstance(deger.get(k), (int, float)):
                            v = float(deger[k])
                            return v / (100 if v > 1 else 1)
        for deger in yanit.values():
            sonuc = evet_olasiligi(deger)
            if sonuc is not None:
                return sonuc
    if isinstance(yanit, list):
        for deger in yanit:
            sonuc = evet_olasiligi(deger)
            if sonuc is not None:
                return sonuc
    return None


def jev_olc(metin: str):
    anahtar = jev_anahtar()
    if not anahtar:
        return None
    ws = kelimeler(metin)
    if not ws:
        return None
    baslar = [0, max(0, (len(ws) - 150) // 2), max(0, len(ws) - 150)]
    sorular = {f"ornek{i}": {"type": "choice",
                 "instructions": f"Yalnız state.ornek{i} metnini değerlendir: Bu metin anlamlı ve tutarlı Türkçe konuşma mı?",
                 "criteria": {"evet": "Anlamlı ve tutarlı konuşma", "hayir": "Anlamsız veya kopuk sözler"}}
               for i in range(1, 4)}
    icerik = {"model": "jev-latest",
              "state": {f"ornek{i}": " ".join(ws[bas:bas + 150])
                        for i, bas in enumerate(baslar, 1)},
              "questions": sorular}
    try:
        istek = urllib.request.Request(
            "https://api.typesafe.ai/v1/systemone",
            data=json.dumps(icerik, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {anahtar}", "Content-Type": "application/json",
                     "Accept": "application/json"}, method="POST")
        with urllib.request.urlopen(istek, timeout=35) as yanit:
            veri = json.load(yanit)
        cevaplar = veri.get("answers", veri.get("results", {}))
        degerler = [evet_olasiligi(cevaplar.get(f"ornek{i}")) for i in range(1, 4)]
        if any(v is None for v in degerler):
            return None
        return round(sum(degerler) / 3, 4)
    except Exception:
        return None


def eslesme(yazi: str, altyazi: str):
    yw = norm_kelimeler(yazi)
    aw = norm_kelimeler(altyazi)
    if not yw or not aw:
        return 0.0, 0.0
    bloklar = SequenceMatcher(None, yw, aw, autojunk=False).get_matching_blocks()
    kopya = sum(b.size for b in bloklar) / len(yw)
    # Tek kelimelik rastlantılar kapsamın sonunu yapay biçimde uzatmasın.
    gercek = [b for b in bloklar if b.size >= 3]
    son = max((b.b + b.size for b in gercek), default=0)
    return round(kopya, 4), round(100 * son / len(aw), 2)


def kategori_bul(yazi_var, kopya, kpm, jev, desteksiz, oran, kapsam):
    dokum = kpm < ESIK_ALTYAZI_KPM
    if not yazi_var:
        kategori = "yok"
    elif kopya >= ESIK_KOPYA and dokum:
        kategori = "anlamsiz"
    elif oran < 0.35:
        kategori = "ozet"
    elif desteksiz >= ESIK_DESTEKSIZ:
        kategori = "uydurma"
    elif oran < ESIK_ORAN:
        kategori = "ozet"
    elif kapsam < ESIK_KAPSAM_SON:
        kategori = "eksik"
    else:
        kategori = "saglam"
    return kategori, dokum


def yazi_olc(n, env, asil, satirlar, meta, altyazi, jev):
    pid = int(asil["pid"])
    post = satirlar.get(pid)
    if post is None:
        raise RuntimeError(f"{n}. bölümün {pid} numaralı yazısı SQL yanıtında yok.")
    govde = govde_html(post["post_content"] or "")
    yazi = duz_html(govde)
    sure_sn = meta.get("sure_sn")
    sure_dk = round(float(sure_sn) / 60, 2) if sure_sn else None
    altyazi_kelime = len(kelimeler(altyazi))
    yazi_kelime = len(kelimeler(yazi))
    kpm = round(altyazi_kelime / sure_dk, 2) if sure_dk else 0.0
    oran = round(yazi_kelime / altyazi_kelime, 4) if altyazi_kelime else 0.0
    destek = olc(govde, altyazi)["desteksiz"]
    kopya, kapsam = eslesme(yazi, altyazi)
    kategori, dokum = kategori_bul(True, kopya, kpm, jev, destek, oran, kapsam)
    return {"bolum": n, "video": env["video"], "pid": pid,
            "baslik": post["post_title"] if post else None,
            "slug": post["post_name"] if post else None,
            "post_status": post["post_status"] if post else None,
            "sure_dk": sure_dk, "altyazi_kelime": altyazi_kelime,
            "altyazi_kpm": kpm, "yazi_kelime": yazi_kelime, "oran": oran,
            "desteksiz": round(destek, 2) if destek is not None else None,
            "kopya": kopya, "kapsam_son": kapsam, "jev_anlamli": jev,
            "baslik_kayik": asil.get("baslik_no") != n,
            "baslik_no": asil.get("baslik_no"), "baglanti": asil.get("baglanti"),
            "kategori": kategori, "dokum_gerekli": dokum}


def aday_yazilar(sayilar, envanter):
    bos = [n for n in sayilar if not envanter[str(n)]["yazilar"]]
    if not bos:
        return {}
    kosullar = " OR ".join(f"post_title LIKE '{n}. Dergâh Sohbeti%'" for n in bos)
    cevap = q("SELECT ID, post_title FROM wp_posts WHERE post_type = 'post' AND (" + kosullar + ")")
    bagli = {int(y["pid"]) for env in envanter.values() for y in env["yazilar"]}
    adaylar = defaultdict(list)
    for satir in cevap.get("rows", []):
        pid = int(satir["ID"])
        m = re.match(r"^\s*(\d+)\.", satir["post_title"] or "")
        if pid not in bagli and m and int(m[1]) in bos:
            adaylar[int(m[1])].append(pid)
    return {n: sorted(set(adaylar[n])) for n in bos}


def bos_bolum(n, env, meta, altyazi, jev, adaylar):
    sure_dk = round(float(meta["sure_sn"]) / 60, 2) if meta.get("sure_sn") else None
    kelime = len(kelimeler(altyazi))
    kpm = round(kelime / sure_dk, 2) if sure_dk else 0.0
    return {"bolum": n, "video": env["video"], "pid": None, "baslik": None,
            "slug": None, "post_status": None, "sure_dk": sure_dk,
            "altyazi_kelime": kelime, "altyazi_kpm": kpm, "yazi_kelime": 0,
            "oran": 0.0, "desteksiz": None, "kopya": None,
            "kapsam_son": None, "jev_anlamli": jev, "baslik_kayik": False,
            "baslik_no": None, "adaylar": adaylar,
            "kategori": "belirsiz" if adaylar else "yok",
            "dokum_gerekli": kpm < ESIK_ALTYAZI_KPM}


def durum_birlestir(durum, n, sonuclar):
    sonuc = min(sonuclar, key=lambda r: ONCELIK[r["kategori"]])
    kayit = durum.get(str(n), {})
    adim = kayit.get("adim", {})
    yeni_adim = {"tara": "tamam", "dokum": "bekliyor" if sonuc["dokum_gerekli"] else "gereksiz",
                 "kur": "bekliyor", "onay": "bekliyor", "yazim": "bekliyor"}
    yeni_adim.update(adim)
    yeni_adim["tara"] = "tamam"
    kayit.update({"kategori": sonuc["kategori"], "dokum_gerekli": sonuc["dokum_gerekli"],
                  "yazilar": [{"pid": r["pid"], "kategori": r["kategori"]}
                              for r in sonuclar if r["pid"] is not None],
                  "adim": yeni_adim, "guncelleme": simdi()})
    durum[str(n)] = kayit


def rapor(liste, envanter):
    rows = sorted(liste.values(), key=lambda r: (ONCELIK[r["kategori"]], -r["bolum"]))
    sayim = Counter(r["kategori"] for r in rows)
    out = ["# Dergâh Sohbetleri — öncelikli tarama listesi", "",
           f"Taranan bölüm: **{len({r['bolum'] for r in rows})}/150**. Satır: **{len(rows)}**. Öncelik: anlamsiz → ozet → uydurma → eksik → belirsiz → yok → saglam; grup içinde büyük numara önce.", "",
           "## Eşikler", "",
           f"Kopya ≥ {ESIK_KOPYA:.2f}; altyazı < {ESIK_ALTYAZI_KPM:g} kelime/dk; "
           f"oran < 0.35; desteksiz ≥ %{ESIK_DESTEKSIZ:g}; oran < {ESIK_ORAN:.2f}; kapsam sonu < %{ESIK_KAPSAM_SON:g}. Jev bilgi amaçlıdır.", "",
           "## Kategori sayıları", "",
           "| Kategori | Adet |", "|---|---:|"]
    for ad in ONCELIK:
        out.append(f"| {ad} | {sayim[ad]} |")
    out += ["", "## Öncelikli liste", "",
            "| Bölüm | PID | Kategori | Döküm | Süre dk | Altyazı kelime | KPM | Yazı kelime | Oran | Desteksiz % | Kopya | Kapsam son % | Jev | Başlık kayık |",
            "|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    def fmt(v):
        return "—" if v is None else str(v)
    for r in rows:
        out.append("| " + " | ".join(fmt(r[k]) for k in (
            "bolum", "pid", "kategori", "dokum_gerekli", "sure_dk", "altyazi_kelime",
            "altyazi_kpm", "yazi_kelime", "oran", "desteksiz", "kopya",
            "kapsam_son", "jev_anlamli", "baslik_kayik")) + " |")
    out += ["", "## Yazısı olmayan bölümlerin adayları", "", "| Bölüm | Aday PID'ler |", "|---:|---|"]
    out.extend(f"| {r['bolum']} | {', '.join(map(str, r.get('adaylar', []))) or '—'} |"
               for r in rows if r["pid"] is None)
    out += ["", "## Kayık başlıklar", "", "| Bölüm | PID | Başlık no |", "|---:|---:|---:|"]
    kayik = []
    for r in sorted(rows, key=lambda x: (x["bolum"], x["pid"] or 0)):
        if r.get("baslik_kayik"):
            kayik.append(f"| {r['bolum']} | {r['pid']} | {r['baslik_no']} |")
    out.extend(kayik or ["| — | — | — |"])
    out += ["", "## Aynı videoya bağlı yazılar", "", "| Bölüm | Video | PID'ler |", "|---:|---|---|"]
    cok = [(n, env["video"], [y["pid"] for y in env["yazilar"]])
           for n, env in ((int(k), v) for k, v in envanter.items())
           if len(env["yazilar"]) > 1 and any(r["bolum"] == n for r in rows)]
    out.extend(f"| {n} | {vid} | {', '.join(map(str, pids))} |" for n, vid, pids in cok)
    if not cok:
        out.append("| — | — | — |")
    out.append("")
    yaz_metin(KOK / "LISTE.md", "\n".join(out))


def tara_bolumler(sayilar, jev=False, tazele=False):
    logger = gunluk()
    envanter = oku_json(KOK / "envanter.json")
    satirlar = sql_yazilar(envanter, sayilar)
    adaylar = aday_yazilar(sayilar, envanter)
    eski = oku_json(KOK / "liste.json")
    liste = {(f"{r['bolum']}:{r['pid']}" if r.get("pid") is not None else f"{r['bolum']}:null"): r
             for r in eski.values() if isinstance(r, dict) and "bolum" in r}
    durum = oku_json(DURUM)
    for n in sayilar:
        try:
            env = envanter[str(n)]
            meta, altyazi = video_verisi(n, env["video"], tazele)
            onceki = next((r.get("jev_anlamli") for r in liste.values() if r["bolum"] == n), None)
            anlam = jev_olc(altyazi) if jev else (None if tazele else onceki)
            sonuclar = ([yazi_olc(n, env, y, satirlar, meta, altyazi, anlam)
                         for y in env["yazilar"]] if env["yazilar"] else
                        [bos_bolum(n, env, meta, altyazi, anlam, adaylar.get(n, []))])
            for key in list(liste):
                if liste[key]["bolum"] == n:
                    del liste[key]
            for sonuc in sonuclar:
                liste[f"{n}:{sonuc['pid'] if sonuc['pid'] is not None else 'null'}"] = sonuc
            durum_birlestir(durum, n, sonuclar)
            yaz_json(KOK / "liste.json", liste)
            yaz_json(DURUM, durum)
            logger.info("Bölüm %d: %s", n, [(r["pid"], r["kategori"]) for r in sonuclar])
            print(f"{n}: " + ", ".join(f"{r['pid']}: {r['kategori']}" +
                  (f" adaylar={r['adaylar']}" if r.get("adaylar") else "") for r in sonuclar))
        except Exception as e:
            logger.exception("Bölüm %d taranamadı", n)
            print(f"{n}: HATA: {e}", file=sys.stderr)
    rapor(liste, envanter)


def main():
    a, sayilar = argumanlar()
    with kilit():
        tara_bolumler(sayilar, a.jev, a.tazele)


if __name__ == "__main__":
    main()
