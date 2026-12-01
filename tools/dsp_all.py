"""Run dsp_est over every extracted stock effect and write notes/dsp_budget_table.txt."""
import os, re, subprocess, sys
T = r'C:\ti\ti-cgt-c6000_8.3.15\ti-cgt-c6000_8.3.15\bin'
rows = {}
for l in open('pedal/zd2_table.txt', encoding='utf-8').readlines()[1:]:
    p = l.split(); f = p[0]; i = l.index(p[3]) + 9
    rows[f[:-4]] = dict(file=f, id=p[3], name=l[i:i + 11].strip(), group=l[i + 12:i + 21].strip(),
                        cls=p[-4], dsp=float(p[-3]), loadbytes=int(p[-2]))
out = []
for b, r in sorted(rows.items()):
    d = os.path.join('pedal', 'x', b)
    ofd = os.path.join(d, 'ofd.txt')
    if not os.path.exists(ofd):
        with open(ofd, 'w') as w: subprocess.run([os.path.join(T, 'ofd6x.exe'), '-v', os.path.join(d, 'DATA.elf')], stdout=w, stderr=subprocess.STDOUT)
    res = subprocess.run([sys.executable, '-I', 'tools/dsp_est.py', os.path.join(d, 'DATA.dis'), os.path.join(d, 'syms.txt'), ofd],
                         capture_output=True, text=True, timeout=600).stdout.strip().splitlines()
    line = res[-1] if res else 'ERROR'
    m = re.match(r'(\S+) cycles=(\d+) hostcalls=(\d+) static=(\d+) loops=(\d+) flags=(\S+)', line)
    if m:
        r.update(kernel=m[1], cyc=int(m[2]), host=int(m[3]), static=int(m[4]), loops=int(m[5]), flags=m[6])
    else:
        r.update(kernel=line, cyc=0, host=0, static=0, loops=0, flags='nokernel')
    out.append(r)
    print('%-9s %7.2f %8d %4d %s' % (b, r['dsp'], r['cyc'], r['host'], r['flags']), flush=True)
with open('notes/dsp_budget_table.txt', 'w', encoding='utf-8') as w:
    w.write('# per-effect static estimate of one 16-sample audio call (tools/dsp_est.py); dspload from the INFO section\n')
    w.write('%-9s %-11s %-10s %5s %7s %8s %6s %6s %5s  %-34s %s\n' % ('file', 'name', 'group', 'class', 'dspload', 'cycles', 'static', 'host', 'loops', 'kernel', 'flags'))
    for r in out:
        w.write('%-9s %-11s %-10s %5s %7.2f %8d %6d %6d %5d  %-34s %s\n' % (r['file'][:-4], r['name'][:11], r['group'][:10], r['cls'], r['dsp'], r['cyc'], r['static'], r['host'], r['loops'], r['kernel'][:34], r['flags']))
