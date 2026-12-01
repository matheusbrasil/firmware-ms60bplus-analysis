import struct,sys
# usage: mkelf.py in.bin out.o base [start] [len]  -> C674x EABI ELF with .text (+ISA attributes)
src,dst,base=sys.argv[1],sys.argv[2],int(sys.argv[3],0)
d=open(src,'rb').read()
st=int(sys.argv[4],0) if len(sys.argv)>4 else 0
ln=int(sys.argv[5],0) if len(sys.argv)>5 else len(d)-st
d=d[st:st+ln]; base+=st
attr=open('attr.bin','rb').read()
names=[b'',b'.text',b'.c6xabi.attributes',b'.shstrtab']
shstr=b'\0';idx=[0]
for n in names[1:]: idx.append(len(shstr)); shstr+=n+b'\0'
def al(x,a=4): return x+(-x)%a
o_text=0x34; o_attr=al(o_text+len(d)); o_str=al(o_attr+len(attr)); o_sh=al(o_str+len(shstr))
eh=struct.pack('<16sHHIIIIIHHHHHH',b'\x7fELF\x01\x01\x01\x00'+b'\0'*8,1,140,1,0,0,o_sh,0,52,0,0,40,4,3)
def sh(name,typ,flags,addr,off,size,align): return struct.pack('<IIIIIIIIII',name,typ,flags,addr,off,size,0,0,align,0)
sec=sh(0,0,0,0,0,0,0)+sh(idx[1],1,6,base,o_text,len(d),32)+sh(idx[2],0x70000003,0,0,o_attr,len(attr),1)+sh(idx[3],3,0,0,o_str,len(shstr),1)
out=bytearray(eh); out+=d; out+=b'\0'*(o_attr-len(out)); out+=attr; out+=b'\0'*(o_str-len(out)); out+=shstr; out+=b'\0'*(o_sh-len(out)); out+=sec
open(dst,'wb').write(out)
