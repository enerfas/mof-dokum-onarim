import re, sys, difflib, unicodedata
sys.stdout.reconfigure(encoding='utf-8')
def n(w):
    w = w.replace('İ', 'i').replace('I', 'ı').lower()
    w = unicodedata.normalize('NFD', w); w = ''.join(c for c in w if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-zçğıöşü0-9]', '', w.replace('ç','c').replace('ş','s').replace('ğ','g').replace('ö','o').replace('ü','u').replace('ı','i'))
def words(s): return [w for w in re.sub(r'\[[^\]]*\]', ' ', s).split() if n(w)]
A = words(open(sys.argv[1], encoding='utf-8').read())
g = re.sub(r"(\[\d\d:\d\d\]\s*Lâ ilâhe illâllah\.\s*)+", ' ', open(sys.argv[2], encoding='utf-8').read())
B = words(g)
alt = [n(w) for w in open('v97_ham.txt', encoding='utf-8').read().split()]
altset = ' '.join(alt)
sm = difflib.SequenceMatcher(None, [n(w) for w in A], [n(w) for w in B], autojunk=False)
k = 0
for op, i1, i2, j1, j2 in sm.get_opcodes():
    if op == 'equal': continue
    k += 1
    a = ' '.join(A[i1:i2]); b = ' '.join(B[j1:j2])
    na = ' '.join(n(w) for w in A[i1:i2]); nb = ' '.join(n(w) for w in B[j1:j2])
    ipucu = ('ALT=ses' if na and na in altset and not (nb and nb in altset) else 'ALT=video' if nb and nb in altset and not (na and na in altset) else '')
    ctx = ' '.join(A[max(0, i1-5):i1])
    print(f'{k:3d} …{ctx} || SES: «{a}» | VİDEO: «{b}» {ipucu}')
