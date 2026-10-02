# -*- coding: utf-8 -*-
"""Çözülemeyen farkları hedefli dinlemeyle çözer: altyazı zaman damgasından yer bul, 20 sn kes, döktür, seçeneği ara."""
import re, sys, json, difflib, subprocess, os
sys.stdout.reconfigure(encoding='utf-8')
exec(open('oyla.py', encoding='utf-8').read().split('A, B, C =')[0])  # n(), words()
uz = open('uzlasi.txt', encoding='utf-8').read().split()
coz = json.load(open('uzlasi.txt.cozulmedi.json', encoding='utf-8'))
zt = []
for ln in open('v97_zamanli.txt', encoding='utf-8'):
    m = re.match(r'\[(\d\d):(\d\d):(\d\d)\] (.*)', ln)
    if not m: continue
    t = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
    zt += [(t, w) for w in m[4].split() if n(w)]
sm = difflib.SequenceMatcher(None, [n(w) for w in uz], [n(w) for w, in [(x[1],) for x in zt]], autojunk=False)
harita = {}
for b in sm.get_matching_blocks():
    for k in range(b.size): harita[b.a + k] = zt[b.b + k][0]
anah = sorted(harita)
def zaman(i):
    once = [k for k in anah if k <= i]; sonra = [k for k in anah if k >= i]
    if once and sonra and sonra[0] != once[-1]:
        a, b = once[-1], sonra[0]
        return harita[a] + (harita[b] - harita[a]) * (i - a) / (b - a)
    return harita[(once or sonra)[-1 if once else 0]]
sonuc = []
for x in coz:
    t = zaman(x['sira'])
    bas = max(0, int(t) - 12)
    f = f'hakem_{x["sira"]}.mp3'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-ss', str(bas), '-t', '24', '-i', 'ses97.m4a', '-ac', '1', '-ar', '16000', '-b:a', '48k', f], check=True)
    r = subprocess.run([sys.executable, 'gemini_ses.py', 'gemini-3.5-transcribe', f, f + '.txt'], capture_output=True, text=True, encoding='utf-8')
    d = ' ' + ' '.join(n(w) for w in open(f + '.txt', encoding='utf-8').read().split()) + ' ' if os.path.exists(f + '.txt') else ''
    bulunan = [k for k in ('A', 'B', 'C') if x[k].strip() and f" {' '.join(n(w) for w in x[k].split())} " in d]
    secim = bulunan[0] if len(set(x[k] for k in bulunan)) == 1 and bulunan else None
    x.update({'zaman': round(t), 'dinleme': open(f + '.txt', encoding='utf-8').read() if os.path.exists(f + '.txt') else '', 'secim': secim})
    sonuc.append(x)
    print(f"{int(t)//60:02d}:{int(t)%60:02d} secim={secim} | A:«{x['A'][:40]}» B:«{x['B'][:40]}» C:«{x['C'][:40]}»", flush=True)
json.dump(sonuc, open('hakem.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('çözülen:', sum(1 for x in sonuc if x['secim']), '/', len(sonuc))
