"""Uzlaşı dökümünden yayına GİTMEYEN taslak kurar: imlâ + bölümler + Gutenberg HTML + sadakat raporu.

Konuşmacı metni mekaniktir: `veri/<n>/uzlasi_son.txt` kelimeleri aynen, yalnız imlâ sözlüğü ve
noktalama/büyük harf düzeltmesi. Bölüm başlıkları ve giriş özeti editör metnidir (Gemini önerir).
"""

from __future__ import annotations

import argparse
from difflib import SequenceMatcher
import html
import json
from pathlib import Path
import re
import sys

from ortak import KOK, VERI, DURUM, gunluk, oku_json, simdi, yaz_json, yaz_metin
from dokum import Istekci, KotaDoldu, norm
from evren import EvrenIstemci

TASLAK = KOK / "taslak"
KAL = Path("C:/Users/HQ/Documents/mof-bozuk-kume-yedek/calisma")
BOLUMLEME_MODELLERI = ["gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-3.5-flash"]
EVREN_BOLUMLEME_MODELLERI = ["gemma-4-31b", "deepseek-v4-flash", "glm-5.3", "qwen3.8-flash-next"]
SERI_ADRES = "https://mustafaozbag.com/category/dergah-sohbetleri-serisi/"

IMLA = oku_json(KAL / "sadik" / "imla.json")
IMLA.update(oku_json(KAL / "imla_ek.json"))
IMLA.update({"hanefiye": "Hanefî'ye", "veliyullah": "veliyullâh", "veliyullahtan": "veliyullâhtan",
             "efendinin": "efendinin", "kafirler": "kâfirler", "mehdi": "Mehdî", "mehdi'yi": "Mehdî'yi",
             "müşkilat": "müşkilât", "iştigal": "iştigâl", "aliyeye": "aliyyeye", "tarikat-ı": "tarîkat-ı"})
OBEK = [("Ehli tasavvuf", "Ehl-i tasavvuf"), ("dîni inanış", "dînî inanış")]

ACILIS = re.compile(r"^(Selamünaleyküm|Selâmün aleyküm|Aleykümselam|Aleyküm selam|Eûzü|Euzubillah|Bismillah)", re.I)
ZIKIR = re.compile(r"(l[aâ] il[aâ]he ill[aâ]ll[aâ]h|fatiha|fâtiha|elhamd[üu]lill[aâ]h|muhammed[üu]n res[uû]l|b[aâ]rekall[aâ]h|"
                   r"sadakall[aâ]h|minel enbiy|ihl[aâ]s)", re.I)
HATIME = re.compile(r"hediye eyle|v[aâ]sıl ve hissedar|ruhlarına hediye|f[aâ]tiha|"
                    r"[iİ]hlas-ı şerif|[uÜ]ç [iİ]hl[aâ]s|l[aâ] il[aâ]he ill[aâ]ll[aâ]h", re.I)
AYET_ADAYI = re.compile(r"\b(âyet|ayet|hadîs|hadis|buyur\w*|Cenâb-ı Hak|Cenab-ı Hak|Resûlullah|Resulullah)\b", re.I)


def tr_lower(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def tr_upper1(s):
    if not s:
        return s
    c = s[0]
    c = "İ" if c == "i" else ("I" if c == "ı" else c.upper())
    return c + s[1:]


def imla(s: str) -> str:
    out = []
    for tok in s.split():
        m = re.match(r"^([«(…]*)([^\W\d_]+(?:['’][^\W\d_]+)*)(.*)$", tok)
        if not m:
            out.append(tok)
            continue
        on, w, arka = m.groups()
        r = IMLA.get(tr_lower(w))
        if r:
            w = tr_upper1(r) if w[:1].isupper() else r
        out.append(on + w + arka)
    t = " ".join(out)
    for a, b in OBEK:
        t = t.replace(a, b)
    return t


def cumleler(metin: str) -> tuple[list[str], int]:
    """Belirsiz işaretlerini «…»ya çevirip cümlelere böler; (cümleler, belirsiz_sayısı)."""
    belirsiz = len(re.findall(r"⟦\?", metin))
    metin = re.sub(r"⟦\?[^⟧]*⟧", "…", metin)
    metin = re.sub(r'["“”]', "", metin)
    metin = re.sub(r"\s+([.,?!])", r"\1", metin)
    metin = re.sub(r"\?\s+(mı|mi|mu|mü)\?", r" \1?", metin)
    parca = re.split(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜÂÎÛ«…])", metin.strip())
    return [c.strip() for c in parca if c.strip()], belirsiz


def bas_son_kirp(cs: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Açılış selamı/duâsı ve sondaki zikir/hâtime gövdeden çıkar."""
    bas, son = [], []
    while cs and ACILIS.match(cs[0]):
        bas.append(cs.pop(0))
    son_ceyrek = (3 * len(cs) + 3) // 4
    ilk_hatime = next((i for i in range(son_ceyrek, len(cs)) if HATIME.search(cs[i])), None)
    if ilk_hatime is not None:
        son = cs[ilk_hatime:]
        cs = cs[:ilk_hatime]
    while cs and (ZIKIR.search(cs[-1]) or len(norm(cs[-1])) == 0):
        son.insert(0, cs.pop())
    # Son "Allah muhafaza eylesin"den sonra kalan 1-2 kısa cümle (zikre geçiş) da hâtimedir.
    idx = [i for i, c in enumerate(cs) if re.match(r"Allah muhafaza eylesin", c, re.I)]
    if idx and len(cs) - 1 - idx[-1] <= 2 and sum(len(c.split()) for c in cs[idx[-1] + 1:]) < 12:
        son = cs[idx[-1] + 1:] + son
        cs = cs[:idx[-1] + 1]
    return cs, bas, son


def bolumleme_iste(n: int, cs: list[str], ek_baslik: str | None = None) -> dict:
    liste = "\n".join(f"{i}\t{c}" for i, c in enumerate(cs))
    tur = "bir Dergâh sohbetinin" if ek_baslik is None else f"«{ek_baslik}» başlıklı sohbetinin"
    bicim = (f"başlık önerisi \"{n}. Dergâh Sohbeti — Konu, Konu ve Konu\" biçiminde ≤ 80 karakter.\n" if ek_baslik is None else
             "başlık önerisi ≤ 80 karakter (kullanılmayacak, yalnız rapora yazılır); giriş özetinde konuşmacıyı her yerde "
             "«Mustafa Özbağ Efendi» diye an, yalnız «Efendi» deme.\n")
    istem = (f"Aşağıda Mustafa Özbağ Efendi'nin {tur} numaralı cümleleri var. Metni konu değişimlerine göre "
             "8-20 bölüme ayır. Metni DEĞİŞTİRME, yalnız bölüm başlangıç cümlesi numaralarını ve başlıkları ver.\n"
             "Kurallar: ilk bölüm 0'dan başlar; numaralar artan; başlık ≤ 60 karakter, Türkçe, konuşmada geçen kavramlarla; "
             "giriş özeti 2-3 cümle, konuşmada OLMAYAN hiçbir bilgi, isim, âyet künyesi ekleme; " + bicim +
             'Yalnız JSON: {"giris":"...","baslik_onerisi":"...","bolumler":[{"ilk_cumle":0,"baslik":"..."}]}\n\n' + liste)

    def gecerli(j):
        try:
            b = j["bolumler"]
            ilk = [int(x["ilk_cumle"]) for x in b]
            return (isinstance(j.get("giris"), str) and isinstance(j.get("baslik_onerisi"), str)
                    and 8 <= len(b) <= 20 and ilk[0] == 0 and ilk == sorted(set(ilk)) and ilk[-1] < len(cs)
                    and all(0 < len(x["baslik"]) <= 60 for x in b) and len(j["baslik_onerisi"]) <= 80)
        except (KeyError, TypeError, ValueError, IndexError):
            return False

    if len(istem) <= 200000:
        try:
            model, cevap = EvrenIstemci().sohbet(istem, EVREN_BOLUMLEME_MODELLERI, dogrula=gecerli)
            cevap["model"] = f"evren/{model}"
            return cevap
        except RuntimeError:
            pass
    istemci = Istekci(n, VERI / str(n))
    model, cevap = istemci.sor(None, "bolumleme", BOLUMLEME_MODELLERI, istem, json_cevap=True, dogrula=gecerli)
    cevap["model"] = model
    return cevap


def para_bol(cs: list[str], hedef: int = 80) -> list[str]:
    ps, cur, say = [], [], 0
    for c in cs:
        cur.append(c)
        say += len(c.split())
        if say >= hedef:
            ps.append(" ".join(cur))
            cur, say = [], 0
    if cur:
        if ps and say < 25:
            ps[-1] += " " + " ".join(cur)
        else:
            ps.append(" ".join(cur))
    return ps


def kayit_tarihi(meta: dict) -> str:
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", meta.get("aciklama_ilk_300", "") or meta.get("aciklama", "") or "")
    if m:
        aylar = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
        return f"{int(m[3])} {aylar[int(m[2]) - 1]} {m[1]}"
    y = str(meta.get("yukleme_tarihi") or meta.get("upload_date") or "")
    return f"{y[6:8]}.{y[4:6]}.{y[:4]}" if len(y) == 8 else ""


def p(icerik: str) -> str:
    return f"<!-- wp:paragraph -->\n<p>{icerik}</p>\n<!-- /wp:paragraph -->\n\n"


def h3(b: str) -> str:
    return (f'<!-- wp:heading {{"level":3}} -->\n<h3 class="wp-block-heading">{html.escape(b, quote=False)}</h3>\n'
            "<!-- /wp:heading -->\n\n")


AYIRAC = '<!-- wp:separator -->\n<hr class="wp-block-separator has-alpha-channel-opacity"/>\n<!-- /wp:separator -->\n\n'


def video_semasi(video, ad, aciklama, slug, yukleme) -> str:
    ld = {"@context": "https://schema.org", "@type": "VideoObject",
          "@id": f"https://mustafaozbag.com/{slug}/#video-{video}", "name": ad, "description": aciklama,
          "thumbnailUrl": [f"https://img.youtube.com/vi/{video}/maxresdefault.jpg", f"https://img.youtube.com/vi/{video}/hqdefault.jpg"],
          "contentUrl": f"https://www.youtube.com/watch?v={video}", "embedUrl": f"https://www.youtube.com/embed/{video}",
          "publisher": {"@type": "Organization", "name": "Mustafa Özbağ Efendi", "url": "https://mustafaozbag.com"},
          "inLanguage": "tr", "isFamilyFriendly": True}
    if len(yukleme) == 8 and yukleme.isdigit():
        ld["uploadDate"] = f"{yukleme[:4]}-{yukleme[4:6]}-{yukleme[6:]}T00:00:00Z"
    return ("<!-- mof:videoobject-schema -->\n<!-- wp:html -->\n<script type=\"application/ld+json\">"
            + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>\n<!-- /wp:html -->\n")


def html_kur(n, video, giris, bolumler, belirsiz, tarih, ek=None) -> str:
    out = p(f"<strong>{html.escape(imla(giris), quote=False)}</strong>")
    out += (f'<!-- wp:embed {{"url":"https://www.youtube.com/watch?v={video}","type":"video","providerNameSlug":"youtube",'
            f'"responsive":true,"className":"wp-embed-aspect-16-9 wp-has-aspect-ratio"}} -->\n<figure class="wp-block-embed '
            f'is-type-video is-provider-youtube wp-block-embed-youtube wp-embed-aspect-16-9 wp-has-aspect-ratio"><div '
            f'class="wp-block-embed__wrapper">\nhttps://www.youtube.com/watch?v={video}\n</div></figure>\n<!-- /wp:embed -->\n\n')
    out += AYIRAC
    for baslik, ps in bolumler:
        out += h3(imla(baslik))
        for x in ps:
            out += p(f"<strong>{html.escape(x, quote=False)}</strong>")
    out += AYIRAC
    if belirsiz:
        out += p("<em>«…» ile gösterilen yerler kayıtta kesin olarak anlaşılamayan kısımlardır.</em>")
    if ek is None:
        kaynak = f"Mustafa Özbağ Efendi, {n}. Dergâh Sohbeti" + (f" ({tarih})" if tarih else "")
        out += p(f"<strong>Kaynak:</strong> {html.escape(kaynak, quote=False)} | "
                 f'<strong>Seri:</strong> <a href="{SERI_ADRES}">Dergâh Sohbetleri</a>')
        return out.rstrip() + "\n"
    # Ek liste: başlık değişmez; kaynak satırı yazının kendi başlığıyla, seri bağı yalnız Dergâh serisindeyse.
    kaynak = f"Mustafa Özbağ Efendi, «{ek['baslik']}»" + (f" ({tarih})" if tarih else "")
    seri = (f' | <strong>Seri:</strong> <a href="{SERI_ADRES}">Dergâh Sohbetleri</a>' if ek.get("dergah") else "")
    out += p(f"<strong>Kaynak:</strong> {html.escape(kaynak, quote=False)}{seri}")
    out += "\n" + video_semasi(video, ek["baslik"], imla(giris), ek.get("slug", ""), ek.get("yukleme", ""))
    return out.rstrip() + "\n"


def onizleme(n, baslik, govde, rapor_ozet) -> str:
    return ('<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><title>{n}. Dergâh Sohbeti — taslak</title><style>body{{font:17px/1.7 Georgia,serif;max-width:760px;'
            'margin:0 auto;padding:16px;color:#1a3a2a;background:#f8f6f0}h3{margin-top:1.8em;color:#2a5a3a}em{color:#555}'
            '.not{background:#fff;border:1px solid #d8d0bc;padding:10px 14px;border-radius:6px;font-size:.9em}</style></head><body>'
            f'<div class="not"><b>TASLAK — siteye yazılmadı.</b> {html.escape(rapor_ozet)}</div>'
            f"<h1>{html.escape(baslik)}</h1>{govde}</body></html>")


def sadakat(konusmaci: list[str], kaynak: str) -> float:
    a = [norm(w) for p_ in konusmaci for w in p_.split() if norm(w)]
    b = [norm(w) for w in re.sub(r"⟦\?[^⟧]*⟧", " ", kaynak).split() if norm(w)]
    if not a:
        return 0.0
    return round(100 * sum(x.size for x in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()) / len(a), 2)


def durum_yaz(n, kur, hata=None):
    durum = oku_json(DURUM)
    kayit = durum.setdefault(str(n), {})
    adim = kayit.setdefault("adim", {})
    adim["kur"] = kur
    if kur == "tamam" and adim.get("onay") in (None, "bekliyor"):
        adim["onay"] = "bekliyor"
    if hata:
        kayit["kur_hata"] = str(hata)[:500]
    kayit["guncelleme"] = simdi()
    yaz_json(DURUM, durum)


def bolum_kur(n: int, bolumleme_dosyasi: Path | None = None, yeniden: bool = False) -> dict:
    if yeniden:
        adim = oku_json(DURUM).get(str(n), {}).get("adim", {})
        if adim.get("onay") == "onaylandi" or adim.get("yazim") == "tamam":
            raise RuntimeError(f"{n}: onaylanmış veya yayımlanmış taslak --yeniden ile kurulamaz")
        if not (TASLAK / f"{n}_bolumleme.json").is_file():
            raise FileNotFoundError(f"{n}: önbellekte bölümleme yok")
    klasor = VERI / str(n)
    kaynak = (klasor / "uzlasi_son.txt").read_text(encoding="utf-8")
    env = oku_json(KOK / "envanter.json")[str(n)]
    meta = oku_json(klasor / "meta.json")
    cs, belirsiz = cumleler(kaynak)
    cs, bas, son = bas_son_kirp(cs)
    TASLAK.mkdir(exist_ok=True)
    bol_yol = TASLAK / f"{n}_bolumleme.json"
    if yeniden:
        bolumleme = oku_json(bol_yol)
    elif bolumleme_dosyasi:
        bolumleme = oku_json(bolumleme_dosyasi)
    elif bol_yol.exists():
        bolumleme = oku_json(bol_yol)
    else:
        bolumleme = bolumleme_iste(n, cs, (env.get("ek") or {}).get("baslik"))
    bolumleme["bolumler"] = [x for x in bolumleme["bolumler"] if int(x["ilk_cumle"]) < len(cs)]
    if not bolumleme["bolumler"]:
        raise RuntimeError(f"{n}: kırpma sonrasında bölüm kalmadı")
    yaz_json(bol_yol, bolumleme)
    ilk = [int(x["ilk_cumle"]) for x in bolumleme["bolumler"]] + [len(cs)]
    bolumler = [(x["baslik"], [imla(pp) for pp in para_bol(cs[ilk[i]:ilk[i + 1]])])
                for i, x in enumerate(bolumleme["bolumler"])]
    konusmaci = [pp for _, ps in bolumler for pp in ps]
    belirsiz = sum(pp.count("…") for pp in konusmaci)
    oran = sadakat(konusmaci, kaynak)
    giris = bolumleme["giris"]
    metin_n = " " + " ".join(norm(w) for w in kaynak.split()) + " "
    ozel_ad_yok = sorted({w for w in re.findall(r"\b[A-ZÇĞİÖŞÜÂÎÛ][\wçğıöşüâîû'’-]+", giris)
                          if f" {norm(w.split(chr(39))[0].split('’')[0])}" not in metin_n and giris.find(w) > 0
                          and norm(w)[:6] not in ("mustaf", "ozbag", "efendi", "peygam", "dergah", "sohbet")})
    ayet = [c for c in cs if AYET_ADAYI.search(c)]
    video = env["video"]
    baslik = bolumleme.get("baslik_onerisi") or f"{n}. Dergâh Sohbeti"
    ek = None
    if env.get("ek"):
        ek = dict(env["ek"], yukleme=str(meta.get("yukleme_tarihi") or meta.get("upload_date") or ""))
    govde = html_kur(n, video, giris, bolumler, belirsiz, kayit_tarihi(meta), ek)
    yaz_metin(TASLAK / f"{n}.html", govde)
    rapor = {"bolum": n, "baslik_onerisi": baslik, "bolum_sayisi": len(bolumler), "paragraf": len(konusmaci),
             "kelime": sum(len(x.split()) for x in konusmaci), "sadakat_yuzde": oran, "belirsiz": belirsiz,
             "cikan_bas": bas, "cikan_son": son, "ozetteki_metinde_olmayan_ozel_adlar": ozel_ad_yok,
             "ayet_adayi_cumleler": ayet, "bolumleme_model": bolumleme.get("model", "dosya"),
             "yazilar": [y["pid"] for y in env.get("yazilar", [])]}
    yaz_json(TASLAK / f"{n}.json", {"bolumler": bolumler, "giris": giris, "rapor": rapor})
    md = [f"# {n}. bölüm taslak raporu", "", f"- Başlık önerisi: **{baslik}**",
          f"- Mevcut yazı(lar): {rapor['yazilar']}", f"- Bölüm/paragraf/kelime: {len(bolumler)} / {len(konusmaci)} / {rapor['kelime']}",
          f"- Sadakat (taslak kelimelerinin dökümde aynen bulunma oranı): **%{oran}**", f"- «…» (belirsiz): {belirsiz}",
          f"- Çıkarılan açılış: {bas}", f"- Çıkarılan kapanış: {son}",
          f"- Özette metinde geçmeyen özel ad: {ozel_ad_yok or 'yok'}", "", "## Âyet/hadîs adayı cümleler (Diyanet doğrulaması bekliyor)", ""]
    md += [f"- {c}" for c in ayet] or ["- yok"]
    yaz_metin(TASLAK / f"{n}_rapor.md", "\n".join(md) + "\n")
    ozet = f"Önerilen başlık: {baslik}. Sadakat %{oran}, «…» {belirsiz}, âyet adayı {len(ayet)}."
    yaz_metin(TASLAK / f"{n}_onizleme.html", onizleme(n, baslik, govde, ozet))
    if oran < 99:
        durum_yaz(n, "hata", f"sadakat %{oran} < %99")
        raise RuntimeError(f"{n}: sadakat %{oran} < %99")
    durum_yaz(n, "tamam")
    return rapor


def main():
    p_ = argparse.ArgumentParser(description=__doc__)
    p_.add_argument("bolumler", nargs="+", type=int)
    p_.add_argument("--bolumleme-dosyasi", type=Path)
    p_.add_argument("--yeniden", action="store_true", help="Önbellekteki bölümlemeyle taslağı yeniden kur")
    a = p_.parse_args()
    kod = 0
    for n in a.bolumler:
        try:
            r = bolum_kur(n, a.bolumleme_dosyasi, a.yeniden)
            print(f"{n}: taslak tamam — sadakat %{r['sadakat_yuzde']}, {r['bolum_sayisi']} bölüm, «…» {r['belirsiz']}")
        except KotaDoldu as e:
            print(f"{n}: kota doldu: {e}", file=sys.stderr)
            return 2
        except Exception as e:
            gunluk().exception("%s taslak hatası", n)
            print(f"{n}: HATA {e}", file=sys.stderr)
            kod = 1
    return kod


if __name__ == "__main__":
    sys.exit(main())
