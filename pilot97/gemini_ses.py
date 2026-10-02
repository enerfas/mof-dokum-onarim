import json, sys, time, base64, urllib.request, urllib.error, socket
sys.stdout.reconfigure(encoding='utf-8')
_o = socket.getaddrinfo
socket.getaddrinfo = lambda h, *a, **k: [r for r in _o(h, *a, **k) if r[0] == socket.AF_INET] or _o(h, *a, **k)
env = dict(l.strip().split('=', 1) for l in open(r'C:/Users/HQ/Documents/gemini-mcp/.env', encoding='utf-8') if '=' in l and not l.startswith('#'))
KEY = env['GEMINI_API_KEY'].strip().strip('"')
MODEL, SES, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
ISTEM = open('istem_ses.txt', encoding='utf-8').read()
body = {'contents': [{'parts': [{'inline_data': {'mime_type': 'audio/mp3', 'data': base64.b64encode(open(SES, 'rb').read()).decode()}}, ]}]} if 'transcribe' in MODEL else {'contents': [{'parts': [{'inline_data': {'mime_type': 'audio/mp3', 'data': base64.b64encode(open(SES, 'rb').read()).decode()}}, {'text': ISTEM}]}], 'generationConfig': {'temperature': 0.0, 'maxOutputTokens': 30000}}
url = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={KEY}'
t0 = time.time()
for deneme in range(6):
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=900) as r: d = json.loads(r.read())
        break
    except urllib.error.HTTPError as e:
        m = e.read().decode()[:300].replace('\n', ' ')
        print('HTTP', e.code, m[:200], flush=True)
        if e.code not in (429, 500, 503) or deneme == 5: sys.exit(1)
        time.sleep(30 * (deneme + 1))
c = d['candidates'][0]
txt = ''.join((p.get('audioTranscription') or {}).get('text', '') or (p.get('text', '') if not p.get('thought') else '') for p in c['content']['parts'])
open(OUT, 'w', encoding='utf-8').write(txt)
u = d.get('usageMetadata', {})
print(MODEL, c.get('finishReason'), round(time.time() - t0), 'sn', u.get('promptTokenCount'), u.get('candidatesTokenCount'), 'kelime:', len(txt.split()))
with open(r'C:/Users/HQ/Documents/ekip/logs/gemini_kullanim.log', 'a', encoding='utf-8') as f:
    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\tREST\t{MODEL}\tv97-ses\t{json.dumps(u)}\n")
