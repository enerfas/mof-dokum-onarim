import re, sys, difflib, unicodedata
sys.stdout.reconfigure(encoding='utf-8')
def tok(s):
    s = re.sub(r'\[[^\]]*\]', ' ', s)
    s = s.replace('İ', 'i').replace('I', 'ı').lower()
    s = unicodedata.normalize('NFD', s); s = ''.join(c for c in s if unicodedata.category(c) != 'Mn' or c in '\u0307')
    s = s.replace('\u0307', '')
    return re.findall(r"[a-zçğıöşü0-9]+", s)
alt = tok(open('v97_ham.txt', encoding='utf-8').read())
gem_raw = open(sys.argv[1], encoding='utf-8').read()
gem_raw = re.sub(r"(\[\d\d:\d\d\]\s*Lâ ilâhe illâllah\.\s*)+", ' ', gem_raw)
gem = tok(gem_raw)
sm = difflib.SequenceMatcher(None, alt, gem, autojunk=False)
eslesen = sum(b.size for b in sm.get_matching_blocks())
print(f'altyazı {len(alt)} kelime, gemini {len(gem)} kelime; ortak sıralı {eslesen}')
print(f'altyazının Gemini\'de karşılığı olan oranı: %{100*eslesen/len(alt):.1f}')
# Gemini'de altyazıda hiç karşılığı olmayan uzun bölümler (>=25 kelime)
bloklar = sm.get_matching_blocks(); onceki = 0; uzun = []
for b in bloklar:
    if b.b - onceki >= 25: uzun.append((onceki, b.b))
    onceki = b.b + b.size
print('altyazıda karşılığı olmayan >=25 kelimelik Gemini bölümleri:', len(uzun), 'toplam', sum(y-x for x,y in uzun), 'kelime')
for x, y in uzun: print(f'  [{x}-{y}] {y-x} kelime: ', ' '.join(gem[x:y])[:220])
# Altyazıda olup Gemini'de olmayan uzun bölümler
onceki = 0
print('\nGemini\'de karşılığı olmayan >=12 kelimelik altyazı bölümleri:')
for b in bloklar:
    if b.a - onceki >= 12: print(f'  [{onceki}-{b.a}]', ' '.join(alt[onceki:b.a])[:220])
    onceki = b.a + b.size
