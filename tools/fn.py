import re,sys,os
src=open(os.environ.get('FN_SRC','fw_clean.c'),encoding='utf-8').read()
blocks=re.split(r'(?m)^(?=//===== )',src)
idx={}
for b in blocks:
    m=re.match(r'//===== \S+ @ ([0-9a-f]{8})',b)
    if m: idx[m[1]]=b
cmd=sys.argv[1]
if cmd=='show':
    for a in sys.argv[2:]: print(idx.get(a.lower().replace('fun_',''),'?? '+a))
elif cmd=='brief':
    for a in sys.argv[2:]:
        b=idx.get(a.lower().replace('fun_',''),'?? '+a)
        print(chr(10).join(l for l in b.split(chr(10)) if l.strip() and not re.match(r'^\s*(unsigned |uint|undefined\w*|int|char|byte|ushort|short|bool|ulonglong|code) \*?\*?\w+( \[\d+\])?;|^\s*/\*',l) and not re.search(r'uVar\d+ = \*\(undefined1 \*\)\(|\*\(undefined1 \*\)\(uVar\d+ \|',l)))
elif cmd=='calls':
    for a in sys.argv[2:]:
        b=idx.get(a,'')
        print(a,'->',' '.join(dict.fromkeys(x for x in re.findall(r'FUN_(c0[0-9a-f]{6})',b) if x!=a)))
elif cmd=='grep':
    r=re.compile(sys.argv[2])
    for a,b in idx.items():
        n=len(r.findall(b))
        if n: print(a,n,'lines=%d'%b.count('\n'))
elif cmd=='callers':
    for a in sys.argv[2:]:
        c=[k for k,b in idx.items() if k!=a and re.search(r'FUN_%s\b'%a,b)]
        print(a,'<-',' '.join(c))
