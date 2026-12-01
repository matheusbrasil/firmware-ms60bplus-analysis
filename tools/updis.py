import sys; sys.path.insert(0,'.')
from pe import rd
from capstone import Cs,CS_ARCH_X86,CS_MODE_32
md=Cs(CS_ARCH_X86,CS_MODE_32)
a=int(sys.argv[1],16); n=int(sys.argv[2],16)
for i in md.disasm(rd(a,n),a): print('%08x %s %s'%(i.address,i.mnemonic,i.op_str))
