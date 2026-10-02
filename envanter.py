# -*- coding: utf-8 -*-
"""1-150 Dergâh Sohbetleri: bölüm -> video -> sitedeki yazı(lar) envanteri (salt okunur)."""
import json, re, sys, gzip, html
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
KOK = Path(__file__).resolve().parent
DOC = KOK.parent
pl = json.load(open(DOC / 'Codex/2026-04-30/masa-st-cl-ile-belgeler-claude/cl/playlist_remaining.json', encoding='utf-8'))
oe = json.load(open(DOC / 'yt-fix/oembed_cache.json', encoding='utf-8'))
yazi = json.load(gzip.open(sys.argv[1], 'rt', encoding='utf-8'))
ep = {}
for x in pl:
    m = re.match(r'(\d+)\. Mustafa Özbağ Efendi Dergah Sohbetleri', x['title'])
    if m: ep[int(m.group(1))] = x['id']
for k, v in oe.items():
    m = re.match(r'(\d+)\. Mustafa Özbağ Efendi Dergah Sohbetleri', v if isinstance(v, str) else '')
    if m: ep.setdefault(int(m.group(1)), k)
def metin(c):
    c = re.sub(r'<!--.*?-->', ' ', c, flags=re.S)
    c = re.sub(r'<script\b.*?</script>', ' ', c, flags=re.S)
    return html.unescape(re.sub(r'<[^>]+>', ' ', c))
out = {}
for n in range(1, 151):
    vid = ep[n]
    kayit = {'bolum': n, 'video': vid, 'yazilar': []}
    for pid, v in yazi.items():
        c = v['post_content']; t = v['post_title']
        mt = re.match(r'\s*(\d+)\.\s*(?:Mustafa Özbağ Efendi\s*)?Derg[aâ]h Sohbet', t)
        # Yeni seride ("N. Dergâh Sohbeti — ...") numaralar kaymış; numarayla bağlama YOK.
        # Bağ: içerikte video kimliği VEYA başlık YouTube başlığıyla birebir (eski toplu seri, 7342 türü).
        yt_baslik = re.fullmatch(r'\s*%d\.\s*Mustafa Özbağ Efendi Derg[aâ]h Sohbetleri\s*' % n, t)
        if vid in c or yt_baslik:
            govde = metin(c)
            ek = govde.split('Ek kaynaklar')[0]
            kayit['yazilar'].append({'pid': int(pid), 'baslik': t, 'slug': v['post_name'],
                'video_icerikte': vid in c, 'baglanti': 'video' if vid in c else 'yt_baslik', 'baslik_no': int(mt.group(1)) if mt else None,
                'kelime': len(ek.split()), 'strong': c.count('<strong>')})
    out[n] = kayit
json.dump(out, open(KOK / 'envanter.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
yok = [n for n, k in out.items() if not k['yazilar']]
cok = {n: [y['pid'] for y in k['yazilar']] for n, k in out.items() if len(k['yazilar']) > 1}
kayik = [(n, y['pid'], y['baslik_no']) for n, k in out.items() for y in k['yazilar'] if y['baslik_no'] and y['baslik_no'] != n]
print('yazısı olmayan bölüm:', len(yok), yok[:40])
print('birden çok yazısı olan bölüm:', len(cok))
print('başlık numarası videoyla uyuşmayan yazı:', len(kayik), kayik[:15])
