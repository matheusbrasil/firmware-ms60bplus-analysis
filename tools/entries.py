import re,struct
d=open('main_img.bin','rb').read()
LO,HI=0xC01AE2E0,0xC01AE2E0+0x8C340
calls=set(int(m.group(1),16) for m in re.finditer(r'CALLP\.\S+\s+0x([0-9a-f]+)',open('code.dis').read()))
calls={a for a in calls if LO<=a<HI}
# data sections: (load address, size, file offset) taken from the AIS parse
secs=[(0xc023a620,0x3b284,0x8c3b0),(0xc028ee90,0x10,0xc7640),(0xc028eea0,0x2f60,0xc765c),(0xc0291e00,0x2c80,0xca5c8),
      (0xc0294a80,0xdf8,0xcd254),(0xc02970d8,0x1ec,0xce058),(0xc0297400,0x200,0xce250),(0xc0297600,0x2f68,0xce45c)]
ptrs=set()
for a,s,o in secs:
    for i in range(0,s&~3,4):
        v=struct.unpack_from('<I',d,o+i)[0]
        if LO<=v<HI and v%4==0: ptrs.add(v)
allv=sorted(calls|ptrs|{0xc02358e0})
open('entries_ais.txt','w').write(''.join('%08x\n'%a for a in allv))
print('callp',len(calls),'dataptr',len(ptrs),'new from data',len(ptrs-calls),'total',len(allv))
