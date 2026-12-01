import re,sys
# strip the AMR circular-addressing boilerplate from decompiler output (AMR==0 in compiler code)
s=open(sys.argv[1],encoding='utf-8').read()
blk=re.compile(r'[ \t]*(\w+) = 0xffffffff;\n\s*(\w+) = in_AMR(?: >> \w+)? & 3;\n\s*if \(\2 != 0 && \2 != 3\) \{\n\s*\1 = in_AMR >> 0x10;\n\s*if \(\2 == 2\) \{\n\s*\1 = in_AMR >> 0x15;\n\s*\}\n\s*\1 = \(1 << \(\1 & 0x1f\) \+ 1\) - 1;\n\s*\}\n')
out=[]
for fn in re.split(r'(?m)^(?=//===== )',s):
    names={m[1] for m in blk.finditer(fn)}
    fn=blk.sub('',fn)
    for v in names:
        # (base & ~v | (expr) & v)  ->  (expr)
        fn=re.sub(r'(?:[\w]+|0x[0-9a-f]+) & ~%s \| ([^;()]*?(?:\([^()]*\)[^;()]*?)*) & %s\b'%(v,v),r'\1',fn)
        fn=re.sub(r'~%s & (?:\w+) \| ([^;()]*?) & %s\b'%(v,v),r'\1',fn)
    fn=re.sub(r'\s*\n\s*(?=[\)\&|])',' ',fn) if False else fn
    out.append(fn)
r=''.join(out)
open(sys.argv[2],'w',encoding='utf-8').write(r)
print(len(s),'->',len(r))
