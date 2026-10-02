# -*- coding: utf-8 -*-
"""Hakem v2: farklı model (3.8-flash→3.5-flash) kesiti dinler, çoktan seçmeli karar verir. Kaldığı yerden devam eder."""
import re, sys, json, difflib, subprocess, os, base64, time, urllib.request, urllib.error, socket
sys.stdout.reconfigure(encoding='utf-8')
_o = socket.getaddrinfo
socket.getaddrinfo = lambda h, *a, **k: [r for r in _o(h, *a, **k) if r[0] == socket.AF_INET] or _o(h, *a, **k)
env = dict(l.strip().split('=', 1) for l in open(r'C:/Users/HQ/Documents/gemini-mcp/.env', encoding='utf-8') if '=' in l and not l.startswith('#'))
KEY = env['GEMINI_API_KEY'].strip().strip('"')
exec(open('oyla.py', encoding='utf-8').read().split('A, B, C =')[0])
uz = open('uzlasi.txt', encoding='utf-8').read().split()
coz = json.load(open('uzlasi.txt.cozulmedi.json', encoding='utf-8'))
# zaman: önce C dökümünün kaydırılmış parçalarından (parça sınırı bilinir) orantılı konum; altyazı eşlemesi yedek
zt = []
for ln in open('v97_zamanli.txt', encoding='utf-8'):
    m = re.match(r'\[(\d\d):(\d\d):(\d\d)\] (.*)', ln)
    if m: zt += [(int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]), w) for w in m[4].split() if n(w)]
parcalar = [(0, 'ses_parca_0.txt'), (480, 'ses_parca_480.txt'), (960, 'ses_parca_960.txt'), (1440, 'ses_parca_1440.txt')]
konum = []  # A dökümündeki her kelime için tahmini saniye (parça içinde doğrusal)
for bas, f in parcalar:
    w = [x for x in open(f, encoding='utf-8').read().split() if n(x)]
    konum += [bas + 480 * i / max(1, len(w)) for i in range(len(w))]
smA = difflib.SequenceMatcher(None, [n(w) for w in uz], [n(w) for w in words(open('ses_dokum.txt', encoding='utf-8').read())], autojunk=False)
uz2A = {}
for b in smA.get_matching_blocks():
    for k in range(b.size): uz2A[b.a + k] = b.b + k
def zaman(i):
    for d in range(0, 60):
        for j in (i - d, i + d):
            if j in uz2A and uz2A[j] < len(konum): return konum[uz2A[j]]
    return 0
MODELLER = ['gemini-3-flash-preview', 'gemini-2.5-flash', 'gemini-3.8-flash', 'gemini-3.5-flash']
KAPALI = set()  # devre kesici: bu çalıştırmada 503/429 veren model atlanır
def sor(ses, istem):
    body = {'contents': [{'parts': [{'inline_data': {'mime_type': 'audio/mp3', 'data': base64.b64encode(open(ses, 'rb').read()).decode()}}, {'text': istem}]}],
            'generationConfig': {'temperature': 0.0, 'responseMimeType': 'application/json', 'maxOutputTokens': 4000}}
    for model in MODELLER:
        if model in KAPALI: continue
        for deneme in range(2):
            try:
                req = urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={KEY}', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
                with urllib.request.urlopen(req, timeout=90) as r: d = json.loads(r.read())
                t = ''.join(p.get('text', '') for p in d['candidates'][0]['content']['parts'] if not p.get('thought'))
                with open(r'C:/Users/HQ/Documents/ekip/logs/gemini_kullanim.log', 'a', encoding='utf-8') as f:
                    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\tREST\t{model}\tv97-hakem\t{json.dumps(d.get('usageMetadata', {}))}\n")
                return model, json.loads(t)
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, socket.timeout, KeyError, json.JSONDecodeError) as e:
                kod = getattr(e, 'code', None)
                if kod in (429, 503): KAPALI.add(model); break
                if kod not in (None, 500): break
                time.sleep(10)
    return None, None
sonuc = json.load(open('hakem2.json', encoding='utf-8')) if os.path.exists('hakem2.json') else {}
for x in coz:
    anahtar = str(x['sira'])
    if anahtar in sonuc and sonuc[anahtar].get('karar'): continue
    t = zaman(x['sira']); bas = max(0, int(t) - 15)
    f = f'hakem2_{anahtar}.mp3'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-ss', str(bas), '-t', '30', '-i', 'ses97.m4a', '-ac', '1', '-ar', '16000', '-b:a', '48k', f], check=True)
    sonra = ' '.join(uz[x['sira'] + len(x['A'].split()): x['sira'] + len(x['A'].split()) + 6])
    secenek = [s for s in dict.fromkeys([x['A'], x['B'], x['C']]) if s.strip()]
    istem = ("Bu 30 saniyelik Türkçe ses kaydında konuşmacı şu bağlamda bir şey söylüyor:\n"
             f"ÖNCE: «…{x['once']}»\nSONRA: «{sonra}…»\n"
             "Aradaki boşlukta tam olarak ne söylendiğini dikkatle dinle. Seçenekler:\n" +
             '\n'.join(f'{i+1}) «{s}»' for i, s in enumerate(secenek)) +
             f"\n{len(secenek)+1}) hiçbiri / anlaşılmıyor\n"
             'Yalnız JSON ver: {"secim": <numara>, "duyulan": "<boşlukta duyduğun kelimeler, duyduğun gibi>", "emin": <0-1>}')
    model, cev = sor(f, istem)
    karar = None
    if cev and isinstance(cev.get('secim'), int) and 1 <= cev['secim'] <= len(secenek) and (cev.get('emin') or 0) >= 0.6:
        karar = secenek[cev['secim'] - 1]
    sonuc[anahtar] = dict(x, zaman=round(t), model=model, cevap=cev, secenekler=secenek, karar=karar)
    json.dump(sonuc, open('hakem2.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"{int(t)//60:02d}:{int(t)%60:02d} {model} karar={karar!r} | duyulan={cev and cev.get('duyulan')!r} emin={cev and cev.get('emin')}", flush=True)
print('karar verilen:', sum(1 for v in sonuc.values() if v.get('karar')), '/', len(coz))
