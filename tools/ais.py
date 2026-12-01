import struct,sys
d=open(sys.argv[1],'rb').read()
p=0
def u():
    global p
    v=struct.unpack_from('<I',d,p)[0]; p+=4; return v
assert u()==0x41504954,'no AIS magic'
while p<len(d):
    at=p; op=u()
    if op==0x58535963: print(f'{at:06x} SEQUENTIAL_READ_ENABLE')
    elif op==0x5853590d:
        w=u(); idx,n=w&0xffff,w>>16; args=[u() for _ in range(n)]
        print(f'{at:06x} FUNCTION_EXEC idx={idx} args={[hex(a) for a in args]}')
    elif op==0x58535901:
        a,s=u(),u(); print(f'{at:06x} SECTION_LOAD addr={a:08x} size={s:x} fileoff={p:06x} head={d[p:p+16].hex()}'); p+=(s+3)&~3
    elif op==0x5853590a:
        a,s,t,pat=u(),u(),u(),u(); print(f'{at:06x} SECTION_FILL addr={a:08x} size={s:x} type={t} pat={pat:x}')
    elif op==0x58535907: print(f'{at:06x} BOOT_TABLE {u():x} {u():x} {u():x} {u():x}')
    elif op in (0x58535903,0x58535904): print(f'{at:06x} CRC_{"ENABLE" if op&0xf==3 else "DISABLE"}')
    elif op==0x58535902: print(f'{at:06x} VALIDATE_CRC {u():x} {u():x}')
    elif op==0x58535905: print(f'{at:06x} JUMP {u():x}')
    elif op==0x58535906: print(f'{at:06x} JUMP_CLOSE entry={u():08x} ; end at {p:x}'); break
    else: print(f'{at:06x} UNKNOWN {op:08x}'); break
