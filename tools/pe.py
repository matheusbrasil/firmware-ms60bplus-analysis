import struct,sys
d=open("../ZOOM_MS-60B Plus_System_v1.20_Updater.exe","rb").read()
pe=struct.unpack_from('<I',d,0x3c)[0]
nsec=struct.unpack_from('<H',d,pe+6)[0];opt=struct.unpack_from('<H',d,pe+20)[0]
base=struct.unpack_from('<I',d,pe+24+28)[0]
secs=[]
for i in range(nsec):
    o=pe+24+opt+i*40
    n=d[o:o+8].rstrip(b'\0');vs,va,rs,rp=struct.unpack_from('<IIII',d,o+8)
    secs.append((n,va,vs,rp,rs))
def off(va):
    r=va-base
    for n,a,vs,rp,rs in secs:
        if a<=r<a+max(vs,rs): return rp+r-a
def rd(va,n): o=off(va); return d[o:o+n] if o is not None else None
if __name__=="__main__":
    print(hex(base),[(s[0],hex(s[1]),hex(s[2])) for s in secs])
    for a in sys.argv[1:]:
        a=int(a,16);print(hex(a),(rd(a,64) or b'').hex(' '))
