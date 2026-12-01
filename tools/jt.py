import sys,re; sys.path.insert(0,'tools')
from mem import u32
L=open('code.dis').read().split('\n'); A={}
for i,l in enumerate(L):
    m=re.match(r'^([0-9a-f]{8}) ',l)
    if m: A[int(m[1],16)]=i
base=int(sys.argv[1],16); n=int(sys.argv[2],16)
for k in range(n):
    t=u32(base+4*k); tgt='?'
    if t in A:
        for l in L[A[t]:A[t]+6]:
            m=re.search(r'(CALLP|B|BNOP)\.S\d\s+(0x[0-9a-f]+)',l)
            if m: tgt=m[1]+' '+m[2]; break
    print('sub %02x -> %08x  %s'%(k,t,tgt))
