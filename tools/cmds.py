import sys,re; sys.path.insert(0,'tools')
from mem import u32
L=open('code.dis').read().split('\n'); A={}
for i,l in enumerate(L):
    m=re.match(r'^([0-9a-f]{8}) ',l)
    if m: A[int(m[1],16)]=i
def calls(t,limit=40):
    out=[]
    if t not in A: return ['?']
    for l in L[A[t]:A[t]+limit]:
        m=re.search(r'CALLP\.S\d\s+(0x[0-9a-f]+)',l)
        if m: out.append(m[1])
        if 'c021cef8' in l or re.search(r'BNOP\.S\d\s+0xc021cef[0-9a-f]',l): break
    return out
for base,first,n in [(0xc0294b8c,1,0x12),(0xc0294bd4,0x28,12),(0xc0294c04,0x44,0x21)]:
    for k in range(n):
        t=u32(base+4*k)
        if t!=0xc021cef8: print('cmd %02x -> %08x %s'%(first+k,t,' '.join(calls(t,14))))
