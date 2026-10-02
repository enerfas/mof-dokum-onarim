"""Taslağı kullanıcının inceleyeceği okuma sayfasına çevirir (claude.ai Artifact olarak yayınlanır). Siteye gitmez.

Kullanım: python hat/okuma.py 141  ->  taslak/141_okuma.html
"""
import html
import json
import re
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
AYLAR = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()


def e(s):
    return html.escape(s, quote=False)


def govde(p):
    return e(p).replace("…", '<mark title="Kayıtta kesin anlaşılamayan yer">…</mark>')


def kayit_tarihi(meta):
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", meta.get("aciklama_ilk_300", "") or "")
    return f"{int(m[3])} {AYLAR[int(m[2]) - 1]} {m[1]}" if m else ""


def kur(n):
    T = json.load(open(KOK / "taslak" / f"{n}.json", encoding="utf-8"))
    R = T["rapor"]
    meta = json.load(open(KOK / "veri" / str(n) / "meta.json", encoding="utf-8"))
    env = json.load(open(KOK / "envanter.json", encoding="utf-8"))[str(n)]
    yazilar = ", ".join(f"{y['pid']} («{y['baslik']}»)" for y in env["yazilar"]) or "yok — yeni yazı"
    toc, sec = [], []
    for i, (b, ps) in enumerate(T["bolumler"], 1):
        toc.append(f'<li><a href="#b{i}">{e(b)}</a></li>')
        sec.append(f'<section id="b{i}"><h2><span class="no">{i}</span>{e(b)}</h2>'
                   + "".join(f"<p>{govde(p)}</p>" for p in ps) + "</section>")
    ayet = "".join(f"<li>{e(c)}</li>" for c in R.get("ayet_adayi_cumleler", [])) or "<li>yok</li>"
    sure = round(float(meta.get("sure_sn") or 0) / 60)
    tarih = kayit_tarihi(meta)
    alt = " · ".join(x for x in ["Mustafa Özbağ Efendi", "Dergâh sohbeti", tarih, f"{sure} dakika" if sure else ""] if x)
    kelime = f"{R['kelime']:,}".replace(",", ".")
    sadakat = str(R["sadakat_yuzde"]).replace(".", ",")
    css = open(KOK / "taslak" / "97_okuma.html", encoding="utf-8").read()
    css = css[css.index("<link rel=\"preconnect\""):css.index("</style>") + len("</style>")]
    return f'''<title>{n}. Dergâh Sohbeti</title>
{css}
<div class="kap">
  <div class="durum"><span class="taslak">Taslak · siteye yazılmadı</span>
    <span>Kelime <b>{kelime}</b></span><span>Bölüm <b>{R["bolum_sayisi"]}</b></span>
    <span>Sadakat <b>%{sadakat}</b></span><span>Anlaşılamayan yer <b>{R["belirsiz"]}</b></span></div>
  <header><h1>{e(R["baslik_onerisi"])}</h1><p class="alt">{e(alt)}</p></header>
  <p class="giris">{e(T["giris"])}</p>
  <a class="video" href="https://www.youtube.com/watch?v={env["video"]}">▶ Videoyu YouTube'da aç</a>
  <details open><summary>Bölümler</summary><ol>{"".join(toc)}</ol></details>
  <main>{"".join(sec)}</main>
  <footer>
    <h3>Yerine geçeceği yazı</h3><p>{e(yazilar)}</p>
    <h3>Kaynak doğrulaması bekleyen cümleler</h3><ul>{ayet}</ul>
    <p class="kucuk">Konuşmacının sözleri sesten aynen aktarılmıştır; yalnız imlâ ve noktalama düzenlenmiştir. Giriş paragrafı ve
    bölüm başlıkları editör metnidir. Açılış selâmı ve kapanış duâsı metne alınmamıştır. Sitede konuşmacı metni kalın yazıyla gösterilecek.</p>
  </footer>
</div>
'''


if __name__ == "__main__":
    for n in map(int, sys.argv[1:]):
        yol = KOK / "taslak" / f"{n}_okuma.html"
        yol.write_text(kur(n), encoding="utf-8")
        print(yol)
