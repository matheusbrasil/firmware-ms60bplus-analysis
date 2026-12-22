"""Find gain-like words in a gr_record.py recording (offline).
   gr_scan.py REC.bin [QUIET_END_S PLAY_START_S PLAY_END_S]

For each filled slot, lists float words of the state buffer that look like a linear gain: close to 1.0 while
quiet (before QUIET_END_S) and clearly below 1.0 for part of the playing window. Also lists words that look like
a gain in dB (about 0 when quiet, negative while playing). Defaults: quiet 0-4 s, playing 6-20 s."""
import sys, struct, math

rec = open(sys.argv[1], 'rb').read()
q_end, p0, p1 = (float(x) for x in sys.argv[2:5]) if len(sys.argv) >= 5 else (4.0, 6.0, 20.0)
FR = 8 + 24 + 6 * 0x2A0 + 6 * 0x348
frames = []
for i in range(0, len(rec) - FR + 1, FR):
    t, *ids = struct.unpack_from('<d6I', rec, i)
    frames.append((t, ids, rec[i + 32:i + FR]))  # state x6 then coef x6
print(len(frames), 'frames, %.1f s' % frames[-1][0])
ids = frames[0][1]
for s in range(6):
    if not ids[s]:
        continue
    print('== slot %d id %08x' % (s, ids[s]))
    for w in range((0x2A0 + 0x348) // 4):
        base = s * 0x2A0 + 4 * w if w < 0x2A0 // 4 else 6 * 0x2A0 + s * 0x348 + 4 * w - 0x2A0
        v = [(t, struct.unpack_from('<f', st, base)[0]) for t, _, st in frames]
        if any(math.isnan(x) or math.isinf(x) for _, x in v):
            continue
        quiet = [x for t, x in v if t < q_end]
        play = [x for t, x in v if p0 <= t <= p1]
        if not quiet or not play:
            continue
        qmin, qmax, pmin, pmax = min(quiet), max(quiet), min(play), max(play)
        lin = 0.97 <= qmin and qmax <= 1.03 and pmin < 0.95 and pmax <= 1.05 and pmin > 0.0
        db = -0.3 <= qmin and qmax <= 0.3 and pmin < -0.5 and pmin > -80
        if lin or db:
            print('  %s+%03x %s quiet %.4f..%.4f  play %.4f..%.4f  (%s)' % (
                'state' if w < 0x2A0 // 4 else 'coef ', 4 * w if w < 0x2A0 // 4 else 4 * w - 0x2A0, 'LIN' if lin else 'dB ', qmin, qmax, pmin, pmax,
                '%.1f dB at most' % (20 * math.log10(pmin)) if lin else 'dB value'))
