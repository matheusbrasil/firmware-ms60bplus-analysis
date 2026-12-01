import re,sys
lo=int(sys.argv[1],16); hi=lo+int(sys.argv[2],16)
for l in open('code.dis'):
    m=re.match(r'^([0-9a-f]{8})[ -]',l)
    if m and lo<=int(m[1],16)<hi and '.fphead' not in l: print(l[:8],l[20:].rstrip())
