# -*- coding: utf-8 -*-
"""Üç bağımsız dökümü (A=temel, B, C) kelime düzeyinde oylar. Çıktı: uzlaşı metni + çözülemeyen farklar."""
import re, sys, json, difflib, unicodedata
sys.stdout.reconfigure(encoding='utf-8')
def n(w):
    w = w.replace('İ', 'i').replace('I', 'ı').lower()
    w = unicodedata.normalize('NFD', w); w = ''.join(c for c in w if unicodedata.category(c) != 'Mn')
    for a, b in zip('çşğöüı', 'csgoui'): w = w.replace(a, b)
    return re.sub(r'[^a-z0-9]', '', w)
def words(s):
    s = re.sub(r"(\[\d\d:\d\d\]\s*Lâ ilâhe illâllah\.\s*)+", ' ', s)
    s = re.sub(r'\[\d\d:\d\d\]', ' ', s)
    return [w for w in s.split() if n(w)]
A, B, C = (words(open(f, encoding='utf-8').read()) for f in sys.argv[1:4])
alt = ' ' + ' '.join(n(w) for w in open(sys.argv[4], encoding='utf-8').read().split()) + ' '
nA, nB, nC = ([n(w) for w in X] for X in (A, B, C))
def eslem(x, y):
    ops = difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes()
    bas, son = {}, {}
    for op, i1, i2, j1, j2 in ops:
        for i in range(i1, i2 + 1):
            if op == 'equal':
                bas.setdefault(i, j1 + (i - i1)); son[i] = j1 + (i - i1)
            else:
                bas.setdefault(i, j1); son[i] = j2 if i == i2 else j1
    return ops, bas, son
opsAB, _, _ = eslem(nA, nB)
_, basC, sonC = eslem(nA, nC)
cikti, cozulmedi, sayac = [], [], {'A': 0, 'B': 0, 'altyazi': 0, 'cozulmedi': 0}
for op, i1, i2, j1, j2 in opsAB:
    if op == 'equal':
        cikti += A[i1:i2]; continue
    ra, rb = ' '.join(nA[i1:i2]), ' '.join(nB[j1:j2])
    rc = ' '.join(nC[basC.get(i1, 0):sonC.get(i2, len(nC))])
    if rc == ra: cikti += A[i1:i2]; sayac['A'] += 1
    elif rc == rb: cikti += B[j1:j2]; sayac['B'] += 1
    else:
        ia = bool(ra) and f' {ra} ' in alt; ib = bool(rb) and f' {rb} ' in alt
        if ia != ib:
            cikti += A[i1:i2] if ia else B[j1:j2]; sayac['altyazi'] += 1
        else:
            sayac['cozulmedi'] += 1
            cozulmedi.append({'sira': len(cikti), 'once': ' '.join(A[max(0, i1-6):i1]), 'A': ' '.join(A[i1:i2]), 'B': ' '.join(B[j1:j2]), 'C': ' '.join(C[basC.get(i1, 0):sonC.get(i2, len(nC))])})
            cikti += A[i1:i2]  # varsayılan: temel döküm; işaretli, denetime gider
open(sys.argv[5], 'w', encoding='utf-8').write(' '.join(cikti))
json.dump(cozulmedi, open(sys.argv[5] + '.cozulmedi.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('fark bölgesi kararları:', sayac, '| uzlaşı', len(cikti), 'kelime')
