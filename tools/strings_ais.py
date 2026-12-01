import re,struct
d=open('main_img.bin','rb').read()
def sections():
    p=4
    while p<len(d):
        op=struct.unpack_from('<I',d,p)[0]; p+=4
        if op==0x5853590d: n=struct.unpack_from('<I',d,p)[0]>>16; p+=4+4*n
        elif op==0x58535901:
            a,s=struct.unpack_from('<II',d,p); p+=8; yield a,s,p; p+=(s+3)&~3
        elif op==0x58535906: return
secs=list(sections())
def off(addr):
    for a,s,o in secs:
        if a<=addr<a+s: return o+addr-a
with open('strings_ais.txt','w',encoding='utf-8') as w:
    for a,s,o in secs:
        if s>0x80000: continue
        for m in re.finditer(rb'[\x20-\x7e\n\r\t]{4,}\x00',d[o:o+s]):
            w.write('%08x %s\n'%(a+m.start(),m.group()[:-1].decode().replace('\n','\\n').replace('\r','\\r')))
print(sum(1 for _ in open('strings_ais.txt',encoding='utf-8')),'strings')
