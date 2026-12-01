import sys,struct; sys.path.insert(0,'.')
from pe import d,secs,base,rd
from capstone import Cs,CS_ARCH_X86,CS_MODE_32
tgt=int(sys.argv[1],16)
for n,va,vs,rp,rs in secs:
    if n!=b'.text': continue
    t=d[rp:rp+rs]
    for i in range(len(t)-5):
        if t[i]==0xe8 and (base+va+i+5+struct.unpack_from('<i',t,i+1)[0])&0xffffffff==tgt:
            site=base+va+i; print('call site %08x'%site)
            md=Cs(CS_ARCH_X86,CS_MODE_32)
            for k in range(60,20,-1):
                ins=list(md.disasm(rd(site-k,k+5),site-k))
                if ins and ins[-1].address==site: 
                    for x in ins[-12:]: print('   %08x %s %s'%(x.address,x.mnemonic,x.op_str))
                    break
