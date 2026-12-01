import re,collections
hits=collections.defaultdict(list)
pat=re.compile(r'^([0-9a-f]{8}) .*?\b(MVK\w*|CMPEQ)\.\S+\s+(0x[0-9a-f]+|-?\d+),')
want={0xf0:'F0',-16:'F0',0x52:'52',0xf7:'F7',-9:'F7',0x7e:'7E'}
for l in open('code.dis'):
    m=pat.match(l)
    if not m: continue
    v=m.group(3); v=int(v,16) if v.startswith('0x') else int(v)
    if v>=0x80000000: v-=1<<32
    if v in want: hits[int(m.group(1),16)>>9].append((int(m.group(1),16),want[v]))
for k,v in sorted(hits.items()):
    s=set(t for _,t in v)
    if len(s)>1 or '52' in s: print(hex(k<<9),' '.join('%x:%s'%x for x in v))
