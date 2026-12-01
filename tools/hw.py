import re,collections,struct
# 1) 32-bit constants built by MVK/MVKH pairs in the code section
reg={}
consts=collections.defaultdict(list)
pat=re.compile(r'^([0-9a-f]{8}) .*?\b(MVK|MVKL|MVKH|MVKLH)\.\S+\s+(0x[0-9a-f]+|-?\d+),([AB]\d+)')
for l in open('code.dis'):
    m=pat.match(l)
    if not m: continue
    a,op,v,r=int(m[1],16),m[2],m[3],m[4]
    v=int(v,16) if v.startswith('0x') else int(v)
    if op in('MVKH','MVKLH'):
        if r in reg and a-reg[r][0]<0x80:
            hi=v&0xffff0000 if op=='MVKH' else (v&0xffff)<<16
            consts[hi|(reg[r][1]&0xffff)].append(a)
    else:
        reg[r]=(a,v&0xffffffff)
def region(c):
    for lo,hi,n in [(0x00700000,0x00800000,'L2/ROM local'),(0x00800000,0x00900000,'L2 RAM'),(0x00E00000,0x00F00000,'L1P'),(0x00F00000,0x01000000,'L1D'),
      (0x01800000,0x01900000,'C674x megamodule'),(0x01C00000,0x02000000,'SoC peripherals'),(0x11700000,0x12000000,'L2/L1 global alias'),
      (0x40000000,0x70000000,'EMIFA'),(0x80000000,0x80020000,'shared RAM'),(0xB0000000,0xB0001000,'DDR ctrl'),(0xC0000000,0xE0000000,'DDR')]:
        if lo<=c<hi: return n
per=collections.defaultdict(list)
for c,u in consts.items():
    n=region(c)
    if n: per[n].append((c,len(u),u[0]))
for n,v in per.items():
    v.sort()
    print('==',n,len(v),'distinct, range %08x-%08x'%(v[0][0],v[-1][0]))
    if n!='DDR':
        pages=collections.defaultdict(lambda:[0,None])
        for c,k,u in v:
            pages[c&0xfffff000][0]+=k; pages[c&0xfffff000][1]=pages[c&0xfffff000][1] or u
        for p,(k,u) in sorted(pages.items()): print('   %08x  uses=%d  first@%08x'%(p,k,u))
print('== DDR histogram by 1MB (constants built by MVK/MVKH)')
h=collections.Counter(); 
for c,u in consts.items():
    if 0xc0000000<=c<0xc2000000: h[c>>20]+=len(u)
for k in sorted(h): print('  %03xxxxxx %d'%(k,h[k]))
for c in sorted(c for c in consts if 0xc02a0000<=c<0xc2000000): print('   %08x x%d @%08x'%(c,len(consts[c]),consts[c][0]))
