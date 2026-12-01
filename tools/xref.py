"""find code that builds given 32-bit constants (MVK/MVKL + MVKH pairs, any distance up to 0x60)"""
import re,sys
want={int(a,16) for a in sys.argv[1:]}
reg={}
import bisect
funcs=sorted(int(l.split()[1],16) for l in open('fw.lst') if l.startswith('FUNC '))
for l in open('code.dis'):
    m=re.match(r'^([0-9a-f]{8}) .*?\b(MVK|MVKH|MVKL)\.\S+\s+(0x[0-9a-f]+|-?\d+),([AB]\d+)',l)
    if not m: continue
    a,op,v,r=m.groups(); a=int(a,16); v=int(v,16) if v[:2]=='0x' else int(v)
    if op=='MVKH':
        if r in reg and a-reg[r][0]<0x60:
            c=(v&0xffff0000)|(reg[r][1]&0xffff)
            if c in want:
                f=funcs[bisect.bisect_right(funcs,a)-1]; print('%08x built @%08x in FUN_%08x'%(c,a,f))
    else: reg[r]=(a,v)
