"""Read firmware memory by load address: mem.py w <addr> <count>  |  mem.py s <addr>  |  mem.py b <addr> <count>
   mem.py find <hexword> (locations of a 32-bit value in data sections)"""
import struct,sys
d=open('main_img.bin','rb').read()
def sections():
    p=4
    while p<len(d):
        op=struct.unpack_from('<I',d,p)[0]; p+=4
        if op==0x5853590d: n=struct.unpack_from('<I',d,p)[0]>>16; p+=4+4*n
        elif op==0x58535901:
            a,s=struct.unpack_from('<II',d,p); p+=8; yield a,s,p; p+=(s+3)&~3
        elif op==0x58535906: return
SECS=list(sections())
def _load_cinit():
    global d
    import os,pickle
    if not os.path.exists('cinit_ram.pkl'): return
    for r,data in pickle.load(open('cinit_ram.pkl','rb')):
        if any(data):               # initialised .data records only, appended as extra "sections"
            SECS.append((r,len(data),len(d))); d=d+data
_load_cinit()
def off(addr):
    for a,s,o in SECS:
        if a<=addr<a+s: return o+addr-a
def u32(a): o=off(a); return None if o is None else struct.unpack_from('<I',d,o)[0]
def cstr(a):
    o=off(a)
    if o is None: return None
    return d[o:d.index(b'\0',o)].decode('latin1')
if __name__=='__main__':
    c=sys.argv[1]; a=int(sys.argv[2],16)
    if c=='w':
        for i in range(int(sys.argv[3])):
            v=u32(a+4*i); extra=''
            if v is not None and off(v) is not None and v>=0xc023a620:
                t=cstr(v)
                if t and t.isprintable(): extra=repr(t[:40])
            print('%08x: %s %s'%(a+4*i,'--------' if v is None else '%08x'%v,extra))
    elif c=='s': print(repr(cstr(a)))
    elif c=='b':
        o=off(a); print(d[o:o+int(sys.argv[3])].hex(' '))
    elif c=='find':
        for sa,s,o in SECS:
            for i in range(0,s&~3,4):
                if struct.unpack_from('<I',d,o+i)[0]==a: print('%08x'%(sa+i))
