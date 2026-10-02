"""Yerel taslaklar için bağımsız, açık/koyu temalı HTML dizini oluştur."""

from __future__ import annotations

import html
from pathlib import Path
import sys

from ortak import DURUM, KOK, oku_json, yaz_metin


TASLAK = KOK / "taslak"


def esc(deger):
    return html.escape(str(deger), quote=True)


def dizin_uret():
    env, liste, durum = (oku_json(KOK / "envanter.json"), oku_json(KOK / "liste.json"),
                          oku_json(DURUM))
    gruplar = {"Yayınlananlar": [], "Elle karar bekleyenler": [], "Diğer taslaklar": []}
    dosyalar = sorted((p for p in TASLAK.glob("*.json") if p.stem.isdigit()),
                      key=lambda p: int(p.stem))
    for yol in dosyalar:
        n = int(yol.stem)
        taslak = oku_json(yol)
        rapor = taslak.get("rapor", {})
        yazilar = env.get(str(n), {}).get("yazilar", [])
        liste_yazilar = {int(r["pid"]): r for r in liste.values()
                         if r.get("bolum") == n and r.get("pid")}
        yazilar_html = "<br>".join(
            f"{esc(y['pid'])}: {esc(liste_yazilar.get(int(y['pid']), {}).get('baslik') or y.get('baslik', ''))}"
            for y in yazilar) or "—"
        kayit = durum.get(str(n), {})
        onay = kayit.get("adim", {}).get("onay", "bekliyor")
        oto = kayit.get("otoyayin", {})
        if kayit.get("adim", {}).get("yazim") == "tamam":
            grup = "Yayınlananlar"
        elif oto.get("karar") == "elle":
            grup = "Elle karar bekleyenler"
        else:
            grup = "Diğer taslaklar"
        kategori = kayit.get("kategori") or ", ".join(sorted({r.get("kategori", "") for r in liste_yazilar.values()}))
        baglar = " · ".join(
            f'<a href="{n}_{ek}">{ad}</a>' for ek, ad in
            (("onizleme.html", "Önizleme"), ("rapor.md", "Rapor"))
            if (TASLAK / f"{n}_{ek}").exists()) or "—"
        gruplar[grup].append((n,
            f'<tr><td>{n}</td><td>{esc(rapor.get("baslik_onerisi", "—"))}</td>'
            f'<td>{yazilar_html}</td><td>{esc(kategori or "—")}</td>'
            f'<td>%{esc(rapor.get("sadakat_yuzde", "—"))}</td>'
            f'<td>{esc(rapor.get("belirsiz", "—"))}</td>'
            f'<td>{len(rapor.get("ayet_adayi_cumleler", []))}</td>'
            f'<td>{esc(onay)}</td><td>{esc("; ".join(oto.get("sebepler", [])) or "—")}</td>'
            f'<td>{baglar}</td></tr>'))
    toplam = sum(len(satirlar) for satirlar in gruplar.values())
    tablolar = ""
    for grup, satirlar in gruplar.items():
        satirlar.sort(key=lambda x: x[0])
        tablolar += (f'<h2>{esc(grup)} ({len(satirlar)})</h2>'
                     '<table><thead><tr><th>Bölüm</th><th>Önerilen başlık</th><th>Mevcut pid ve başlık</th>'
                     '<th>Kategori</th><th>Sadakat</th><th>«…»</th><th>Âyet adayı</th>'
                     '<th>Onay</th><th>Elle karar sebebi</th><th>Dosyalar</th></tr></thead><tbody>'
                     + "".join(s[1] for s in satirlar) + '</tbody></table>')
    sayfa = ('<!doctype html><html lang="tr"><head><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width,initial-scale=1">'
             '<title>Taslak dizini</title><style>'
             ':root{color-scheme:light dark;font:16px/1.5 system-ui,sans-serif}'
             'body{max-width:1400px;margin:auto;padding:1.5rem;background:#fff;color:#222}'
             'table{border-collapse:collapse;width:100%}th,td{padding:.55rem;text-align:left;'
             'vertical-align:top;border-bottom:1px solid #bbb}th{position:sticky;top:0;background:#eee}'
             'a{color:#075a9c}tr:hover{background:#f2f6f8}'
             '@media(max-width:850px){table{display:block;overflow-x:auto}}'
             '@media(prefers-color-scheme:dark){body{background:#15191c;color:#eee}'
             'th{background:#27313a}a{color:#83c7ff}tr:hover{background:#253039}'
             'th,td{border-color:#4b555c}}</style></head><body>'
             f'<h1>Taslak dizini</h1><p>{toplam} taslak</p>'
             + tablolar + '</body></html>')
    hedef = TASLAK / "index.html"
    yaz_metin(hedef, sayfa)
    return hedef, toplam


if __name__ == "__main__":
    hedef, adet = dizin_uret()
    print(f"{hedef}: {adet} taslak")
    sys.exit(0)
