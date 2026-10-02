import json, sys, time, urllib.request, socket
sys.stdout.reconfigure(encoding='utf-8')
_o = socket.getaddrinfo
socket.getaddrinfo = lambda h, *a, **k: [r for r in _o(h, *a, **k) if r[0] == socket.AF_INET] or _o(h, *a, **k)
env = dict(l.strip().split('=', 1) for l in open(r'C:/Users/HQ/Documents/gemini-mcp/.env', encoding='utf-8') if '=' in l and not l.startswith('#'))
KEY = env['GEMINI_API_KEY'].strip().strip('"')
MODEL = sys.argv[1] if len(sys.argv) > 1 else 'gemini-3.1-pro-preview'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'gemini_dokum.txt'
BAS = int(sys.argv[3]) if len(sys.argv) > 3 else None
SON = int(sys.argv[4]) if len(sys.argv) > 4 else None
ISTEM = """Bu video, Mustafa Özbağ Efendi'nin 2010 yılında İzmir'deki dergâhta yaptığı Türkçe bir tasavvuf sohbetidir (32 dakika). Sesi dinleyerek konuşmanın TAM ve KELİMESİ KELİMESİNE dökümünü çıkar.

Kurallar:
- Özetleme, kısaltma, yeniden ifade etme YOK. Konuşmacı ne dediyse o; tekrarlar, yarım cümleler, yöresel/konuşma dili ("hadi", "yani", "bak") aynen kalır.
- Konuşmacının dil bilgisi hatalarını, sürçmelerini, olgusal yanlışlarını DÜZELTME.
- Anlaşılmayan yer olursa tahmin ederek doldurma; [anlaşılmıyor] yaz. Emin olmadığın tek kelimeyi [?kelime] şeklinde işaretle.
- Konuşmacı dinleyicilerden gelen yazılı soruları okuyorsa o kısmı "SORU:" diye başlat, cevabı "CEVAP:" ile başlat.
- Başka biri konuşursa [Dinleyici] diye belirt.
- Bu parça videonun bir bölümüdür; yalnız bu bölümde duyulanı yaz. Zaman damgası KOYMA. Konuşma yoksa (zikir, sessizlik) bunu [zikir] veya [sessizlik] diye kısaca belirt, uydurma metin yazma.
- Arapça âyet, hadîs, duâ geçerse duyduğun gibi Latin harfleriyle yaz.
- Yalnız dökümü ver; başına veya sonuna açıklama, başlık, yorum ekleme."""
body = {
    'contents': [{'parts': [
        dict({'file_data': {'file_uri': 'https://www.youtube.com/watch?v=35WL9XiWcb4', 'mime_type': 'video/*'}}, **({'video_metadata': {'start_offset': f'{BAS}s', 'end_offset': f'{SON}s'}} if BAS is not None else {})),
        {'text': ISTEM}]}],
    'generationConfig': {'temperature': 0.0, 'maxOutputTokens': 60000},
}
url = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={KEY}'
t0 = time.time()
req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
for deneme in range(8):
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=900) as r:
            d = json.loads(r.read())
        break
    except urllib.error.HTTPError as e:
        msg = e.read().decode()[:300]
        print('HTTP', e.code, 'deneme', deneme + 1, msg.replace(chr(10), ' ')[:160], flush=True)
        if e.code not in (429, 500, 503) or deneme == 7: sys.exit(1)
        time.sleep(30 * (deneme + 1))
c = d['candidates'][0]
txt = ''.join(p.get('text', '') for p in c['content']['parts'] if not p.get('thought'))
open(OUT, 'w', encoding='utf-8').write(txt)
u = d.get('usageMetadata', {})
print(MODEL, 'bitis:', c.get('finishReason'), 'sure:', round(time.time() - t0), 'sn', 'kullanim:', u, 'karakter:', len(txt), 'kelime:', len(txt.split()))
with open(r'C:/Users/HQ/Documents/ekip/logs/gemini_kullanim.log', 'a', encoding='utf-8') as f:
    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\tREST\t{MODEL}\tv97-dokum\t{json.dumps(u)}\n")
