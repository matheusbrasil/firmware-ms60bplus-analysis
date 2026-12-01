"""Unpack TI EABI .cinit records (RLE24) -> initialised RAM image, saved to cinit_ram.pkl"""
import sys,struct,pickle; sys.path.insert(0,'tools')
from mem import *
def rle24(p):
    out=bytearray()
    def rd():
        nonlocal p
        b=d[p]; p+=1; return b
    delim=rd()
    while True:
        ch=rd()
        if ch!=delim: out.append(ch); continue
        n=rd()
        if n==0:
            n=(rd()<<8)|rd()
            if n==0: return bytes(out)
            if n<=0xff: n=(n<<16)|(rd()<<8)|rd()
            ch=rd()
        elif n<4: ch=delim
        else: ch=rd()
        out+=bytes([ch])*n
if __name__=='__main__':
    a=0xc029a500; ram=[]
    isrec=lambda a:(lambda l,r:l is not None and r is not None and 0xc0297600<=l<0xc029a568 and off(r) is not None or (l is not None and 0xc0297600<=l<0xc029a500 and r is not None and (r>>28) in (0xc,1,8)))(u32(a),u32(a+4))
    while isrec(a-8): a-=8
    print('table starts %08x'%a)
    while True:
        l,r=u32(a),u32(a+4)
        if l is None or r is None or off(l) is None: break
        hid=d[off(l)]
        data=rle24(off(l)+1)
        nz=sum(1 for b in data if b)
        print('run %08x..%08x len 0x%-7x (%d) handler %d %s'%(r,r+len(data),len(data),len(data),hid,'zero' if not nz else '%d nonzero'%nz))
        ram.append((r,data)); a+=8
    pickle.dump(ram,open('cinit_ram.pkl','wb'))
