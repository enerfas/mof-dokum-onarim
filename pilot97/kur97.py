# -*- coding: utf-8 -*-
"""97. sohbet pilot taslağı: uzlaşı dökümü -> kararlar -> imlâ -> bölümler -> Gutenberg HTML."""
import json, re, sys, io, html
sys.stdout.reconfigure(encoding='utf-8')
exec(open('oyla.py', encoding='utf-8').read().split('A, B, C =')[0])  # n(), words()
KAL = 'C:/Users/HQ/Documents/mof-bozuk-kume-yedek/calisma/'
IMLA = json.load(open(KAL + 'sadik/imla.json', encoding='utf-8')); IMLA.update(json.load(open(KAL + 'imla_ek.json', encoding='utf-8')))
IMLA.update({'hanefiye': "Hanefî'ye", 'veliyullah': 'veliyullâh', 'veliyullahtan': 'veliyullâhtan', 'efendinin': 'efendinin', 'kafirler': 'kâfirler', 'mehdi': 'Mehdî', "mehdi'yi": "Mehdî'yi",
             'müşkilat': 'müşkilât', 'iştigal': 'iştigâl', 'menkıbeleri': 'menkıbeleri', 'aliyeye': 'aliyyeye', 'tarikat-ı': 'tarîkat-ı'})
def tr_lower(s): return s.replace('I', 'ı').replace('İ', 'i').lower()
def tr_upper1(s):
    if not s: return s
    c = s[0]; c = 'İ' if c == 'i' else ('I' if c == 'ı' else c.upper()); return c + s[1:]
STOP = {n(w) for w in 'ya yani bu o e ve de da ki bir şey şu dedim dedi diyor ben sen biz öyle böyle şöyle var vardı mı mi'.split()}
def kok(s): return [w[:3] for w in (n(x) for x in s.split()) if len(w) > 2 and w not in STOP]
uz = open('uzlasi.txt', encoding='utf-8').read().split()
coz = sorted(json.load(open('uzlasi.txt.cozulmedi.json', encoding='utf-8')), key=lambda x: -x['sira'])
hk = json.load(open('hakem2.json', encoding='utf-8'))
notlar = []
for x in coz:  # sondan başa: indeksler kaymasın
    i, la = x['sira'], len(x['A'].split())
    k = str(i)
    if hk.get(k, {}).get('karar'): yeni = hk[k]['karar']
    elif x['C'] and kok(x['A']) == kok(x['C']): yeni = x['A']
    elif x['B'] and x['C'] and kok(x['B']) == kok(x['C']): yeni = x['B']
    elif kok(x['A']) == kok(x['B']): yeni = x['A']  # boş == boş dahil: yalnız dolgu kelimesi farkı
    else:
        yeni = '…'; notlar.append((i, x['A'], x['B'], x['C']))
    uz[i:i + la] = yeni.split()
metin = ' '.join(uz)
metin = re.sub(r'["“”]', '', metin)
metin = re.sub(r'\s+([.,?!])', r'\1', metin).replace('var? mı?', 'var mı?')
cumle = re.split(r'(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜÂÎÛ«…])', metin)
# açılış selamı ve sondaki zikir/hâtime gövdeye alınmaz
while cumle and re.match(r'(Selamünaleyküm|Aleykümselam)\.?$', cumle[0]): cumle.pop(0)
son = max(i for i, c in enumerate(cumle) if c.startswith('Allah muhafaza eylesin'))
cumle = cumle[:son + 1]
def imla(s):
    out = []
    for tok in re.findall(r"\S+", s):
        m = re.match(r"^([«(]*)([^\W\d_]+(?:['’][^\W\d_]+)*)(.*)$", tok)
        if not m: out.append(tok); continue
        on, w, arka = m.groups(); lw = tr_lower(w)
        r = IMLA.get(lw)
        if r: w = tr_upper1(r) if w[:1].isupper() else r
        out.append(on + w + arka)
    t = ' '.join(out)
    # kelime öbeği düzeltmeleri (yalnız imlâ/noktalama)
    for a, b in [('Ehli tasavvuf', 'Ehl-i tasavvuf'), ('dîni inanış', 'dînî inanış'), ('Bizim Benim', 'Bizim, benim')]:
        t = t.replace(a, b)
    return t
BOLUM = [  # (başlık, ilk cümlenin başı)
    ('Vesvese: Dokunduğu Her Yeri Yıkamak', 'Psikolojik bir rahatsızlık'),
    ('Süt Kardeşliği', 'Bu süt kardeşliği'),
    ('«Siz Kendinizi Değiştirmedikçe Allah Sizi Değiştirmez»', 'Biz durumumuzu'),
    ('Gökten İlâhî Bir El Beklemek', 'Bizim insanımızda'),
    ('Ümmetin ve Ehl-i Tasavvufun Hastalığı', 'Bu ümmetin içerisinde'),
    ('Böyle Bir Din Yok', 'Böyle bir İslam yok'),
    ('Pîr Efendilerin İşleri', 'Pir efendilerimizin'),
    ('Gerçek Allah Dostu Kenarda Oturmaz', 'Şimdi hiçbir kimse yoktur'),
    ('Taşı Sıkıp Yağını Çıkarmak', 'İş yokmuş'),
    ('Ödemiş\'te «İhtiyacın Kadar Al»', 'Şeyh Efendi ödemişe'),
    ('Bursa\'ya Borçla Göç', 'Ondan sonra dedim efendim'),
    ('Boş Gezen Derviş Olmaz', 'Dervişlik ha'),
    ('Ticarette Vefa Olur mu?', 'Ticarette vefa olur mu'),
    ('Borç Silmek Alacaklının İnsafına Kalmış', 'O yüzden ticarette de'),
    ('Hukuku Gözünüzün Önünden Ayırmayın', 'Nerede olursanız olun'),
    ('Hacı İbrahim Abi\'nin Dükkânı', 'Bizim Bayındır'),
    ('Vefadan Önce Hukuk', 'Bildiğim bir tek'),
]
bas = []
for b, ilk in BOLUM:
    j = next((i for i, c in enumerate(cumle) if c.startswith(ilk)), None)
    assert j is not None, ('bulunamadı', ilk)
    bas.append(j)
assert bas == sorted(bas), bas
def para_bol(cs, hedef=80):
    ps, cur, say = [], [], 0
    for c in cs:
        cur.append(c); say += len(c.split())
        if say >= hedef: ps.append(' '.join(cur)); cur, say = [], 0
    if cur:
        if ps and say < 25: ps[-1] += ' ' + ' '.join(cur)
        else: ps.append(' '.join(cur))
    return ps
bolumler = []
for k, (b, _) in enumerate(BOLUM):
    cs = cumle[bas[k]: bas[k + 1] if k + 1 < len(bas) else len(cumle)]
    bolumler.append((b, [imla(p) for p in para_bol(cs)]))
notlar = [x for x in notlar if not x[1].startswith('Söyle hemen')]
json.dump({'bolumler': bolumler, 'notlar': notlar}, open('taslak97.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('bölüm', len(bolumler), 'paragraf', sum(len(p) for _, p in bolumler), 'kelime', sum(len(x.split()) for _, p in bolumler for x in p), 'elips', len(notlar))
for i, a, b, c in sorted(notlar): print('  «…»', i, '| A:', a, '| B:', b[:40], '| C:', c[:40])
