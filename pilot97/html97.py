# -*- coding: utf-8 -*-
"""taslak97.json -> Gutenberg HTML (sadık şablon: sadik/yeni/3493.html) + önizleme sayfası."""
import json, html, sys
sys.stdout.reconfigure(encoding='utf-8')
T = json.load(open('taslak97.json', encoding='utf-8'))
VID = '35WL9XiWcb4'
SERI = sys.argv[1] if len(sys.argv) > 1 else 'dergah-sohbetleri-serisi'

def p(icerik):
    return f'<!-- wp:paragraph -->\n<p>{icerik}</p>\n<!-- /wp:paragraph -->\n\n'

def h3(b):
    return f'<!-- wp:heading {{"level":3}} -->\n<h3 class="wp-block-heading">{html.escape(b, quote=False)}</h3>\n<!-- /wp:heading -->\n\n'

AYIRAC = '<!-- wp:separator -->\n<hr class="wp-block-separator has-alpha-channel-opacity"/>\n<!-- /wp:separator -->\n\n'
GIRIS = ("Vesvese yüzünden dokunduğu her yeri yıkayan kimsenin çaresi, süt kardeşliği ve «siz kendinizi değiştirmedikçe "
         "Allâh sizi değiştirmez» sözüyle açılan sohbette, hiçbir şey yapmadan gökten ilâhî bir el bekleme anlayışı "
         "eleştiriliyor. Peygamberlerin, pîrlerin ve dervişlerin bir işi olması gerektiği, Mustafa Özbağ Efendi'nin kendi "
         "çalışma hayatından örneklerle anlatılıyor; sohbet, ticarette vefânın değil hukukun esas olduğu ve hukukun en "
         "yakınlarımızda bile gözden ayrılmaması gerektiğiyle bitiyor.")
out = p(f'<strong>{html.escape(GIRIS, quote=False)}</strong>')
out += (f'<!-- wp:embed {{"url":"https://www.youtube.com/watch?v={VID}","type":"video","providerNameSlug":"youtube","responsive":true,'
        f'"className":"wp-embed-aspect-16-9 wp-has-aspect-ratio"}} -->\n<figure class="wp-block-embed is-type-video is-provider-youtube '
        f'wp-block-embed-youtube wp-embed-aspect-16-9 wp-has-aspect-ratio"><div class="wp-block-embed__wrapper">\n'
        f'https://www.youtube.com/watch?v={VID}\n</div></figure>\n<!-- /wp:embed -->\n\n')
out += AYIRAC
for i, (baslik, paragraflar) in enumerate(T['bolumler']):
    out += h3(baslik)
    if i == 0:
        out += p('<em>Okunan soru: vesvese yüzünden dokunduğu her şeyi tekrar tekrar yıkamak; ne yapmalı? '
                 '(Sorunun baş kısmı kayıtta anlaşılmıyor.)</em>')
    for x in paragraflar:
        out += p(f'<strong>{html.escape(x, quote=False)}</strong>')
out += AYIRAC
if T['notlar']:
    out += p('<em>«…» ile gösterilen yerler kayıtta kesin olarak anlaşılamayan kısımlardır.</em>')
out += p(f'<strong>Kaynak:</strong> Mustafa Özbağ Efendi, 97. Dergâh Sohbeti (10 Haziran 2010) | '
         f'<strong>Seri:</strong> <a href="https://mustafaozbag.com/category/{SERI}/">Dergâh Sohbetleri</a>')
out += p('<strong>Ek kaynaklar:</strong>')
KAYNAK = [
    ("Kur'ân-ı Kerîm, Ra'd 13/11", "«Şüphesiz ki, bir kavim kendi durumunu değiştirmedikçe Allah onların durumunu değiştirmez.» "
     "(Diyanet meâli) — Sohbette «siz kendinizi değiştirmedikçe Allâh sizi değiştirmez» şeklinde aktarılır."),
    ("Kur'ân-ı Kerîm, Mü'min 40/60", "«Bana dua edin, duânıza cevap vereyim.» (Diyanet meâli)"),
    ("Kur'ân-ı Kerîm, Bakara 2/152", "«Öyleyse yalnız beni anın ki ben de sizi anayım.» (Diyanet meâli) — Sohbette «zikredin, sizi zikredeyim»."),
]
out += '<!-- wp:list -->\n<ul class="wp-block-list">\n'
for b, a in KAYNAK:
    out += f'<!-- wp:list-item -->\n<li><strong>{html.escape(b, quote=False)}</strong> — {html.escape(a, quote=False)}</li>\n<!-- /wp:list-item -->\n'
out += '</ul>\n<!-- /wp:list -->'
open('taslak97.html', 'w', encoding='utf-8').write(out)

# Önizleme: okunabilir sayfa (siteye gitmez)
onz = ('<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
       '<title>97. Dergâh Sohbeti — taslak</title><style>body{font:17px/1.7 Georgia,serif;max-width:760px;margin:0 auto;padding:16px;'
       'color:#1a3a2a;background:#f8f6f0}h1{font-size:1.5em}h3{margin-top:1.8em;color:#2a5a3a}em{color:#555}'
       '.not{background:#fff;border:1px solid #d8d0bc;padding:10px 14px;border-radius:6px;font-size:.9em}'
       'figure{background:#000;color:#fff;padding:8px;font:13px monospace}</style></head><body>'
       '<div class="not"><b>TASLAK — siteye yazılmadı.</b> Önerilen başlık: <b>97. Dergâh Sohbeti — Vesvese, Gökten El Beklemek ve Ticarette Hukuk</b>'
       f' (şu an: «97. Mustafa Özbağ Efendi Dergah Sohbetleri»). «…» sayısı: {len(T["notlar"])} (kota yenilenince hakemle yeniden denenecek).</div>'
       '<h1>97. Dergâh Sohbeti — Vesvese, Gökten El Beklemek ve Ticarette Hukuk</h1>' + out + '</body></html>')
open('taslak97_onizleme.html', 'w', encoding='utf-8').write(onz)
print('taslak97.html', len(out), 'karakter;', sum(len(x.split()) for _, ps in T['bolumler'] for x in ps), 'kelime konuşmacı metni')
