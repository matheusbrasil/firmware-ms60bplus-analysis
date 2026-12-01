# MS-60B+ firmware 1.20 — tuner

Tags: [V] read from code/data, [I] inferred, [?] unknown. Addresses are load addresses.
"Model set 0" = guitar models (MS-50G+), "set 1" = bass (MS-60B+), selected by `FUN_c0291b58()`
(returns 1 only on the MS-60B+).

## 1. Overview [V]
The tuner is a two-stage, integer-friendly period tracker:
1. Audio side (every 16-sample block, ~2.76 kHz): stage 11 of the per-block runner, `c0293800`,
   low-passes the mono detection buffer and records the length, in samples, of each accepted
   zero-crossing interval into a 64-entry ring.
2. Task side (TunerService, `c0231900`, every 2 ticks): `FUN_c01ee8d0` groups intervals into
   periods, locks onto the number of crossings per period, averages, normalises by the
   calibration and picks note, octave and a 53-step needle position by integer comparisons
   against tables precomputed in double precision at start-up / on calibration change.
No logarithms run per measurement; the only floating-point maths is in the table builder.

## 2. Signal path and audio-side detector (`c0293800`, stage 11) [V]
- Input: the mono detection buffer `0x11F02BC0` (ctx word 0, filled by stage 5 with the input
  after the +3.8 dB input gain), 16 samples per block.
- Per-model coefficient set: 16 words copied at boot by `FUN_c0236900` from
  `0xC026ED98 + 0x40*set` to `0x11F02F50`; state cleared at `0x11F02F90` (0x114 B) and
  `0x11F030A4` (0x34 B).

| word | set 1 (MS-60B+) | set 0 (guitar) | use |
|---|---|---|---|
| 0 | 0.999869 | same | peak-hold decay per sample (time constant ~7600 samples, ~170 ms) |
| 1, 2 | 0.00853 / 0.99147 | same | one-pole smoother of the peak value (~60 Hz) -> envelope `0x11F02F94` |
| 3-7 | b 0.000792 0.001584 0.000792, a1 1.95931 a2 -0.96011 | b 0.006257 0.012513 0.006257, a1 1.76209 a2 -0.787118 | biquad 1: 2nd-order low-pass, ~400 Hz (bass) / ~1.1 kHz (guitar) |
| 8-12 | identity (b0 1) | same low-pass again | biquad 2 (guitar: 4th-order total) |
| 13 | 0.8 | 0.8 | slope ratio for crossing acceptance |
| 14 | 0 | 0 | — |
| 15 | 0x89D = 2205 | same | longest interval in samples (20 Hz at 44.1 kHz) |

Per sample (pseudocode, [V] structure, [I] exact slope rule):
```
peak = max(peak * c0, |x|)                 # raw input
env  = c2*env + c1*peak                    # 0x11F02F94
y    = biquad2(biquad1(x))
count += 1
if y * y_prev < 0:                          # zero crossing
    slope = y - y_prev
    if slope agrees with the stored reference slope and |slope| > 0.8 * |ref|
       (or the stored slope is replaced), and env > 1/256 (-48 dBFS):
        ring[w & 63] = count; w += 1; count = 0   # interval in samples
    ref = slope
if count > 2205: ring[w & 63] = 0xFFFF; w += 1; count = 0   # "no pitch" marker
y_prev = y
```
Ring of intervals `0x11F02FA4` (64 words), write index `0x11F02F88`, running count `0x11F02FA0`.

## 3. Task side: TunerService and the estimator [V]
- TunerService task entry `c0231900` (SYS/BIOS task table at `0xC0288100`, stride 0x5C, task
  name order). Start-up: `FUN_c01ee2d0` (clear the 512-entry pitch log `0xC019DB68`, reset),
  `FUN_c01ee244` (note = 12 "none", octave 3, needle centre, timeout 500 ticks). Loop:
  `Task_sleep(2)`; if the UI mode is not 4 and no other gate, it calls every loaded effect's
  service callback (descriptor word 3, see section 7); then `FUN_c01ee8d0`.
- `FUN_c01ee8d0` (estimator), per new ring entry (up to 64 per call):
```
if env(0x11F02F94) < 0.001 or interval <= 0 or interval == 0xFFFF: reset()
hist16[i++ & 15] = interval                # 0xC01ADD30
if not locked:
    for k in 1..8:                          # crossings per period
        a = sum(last k intervals); b = sum(previous k intervals)
        if |b - a| < 26 and 16 < b < 2205:  # FUN_c01ee750
            period = b; locked = k; fill hist with 0x7FFF; break
else every k intervals: recheck sum(last k) against period (tolerance 26), else reset()
sum += period; n += 1
if sum >= 4410 (or >= 660 when an effect uses the pitch service, flag B14[97]):
    v = (430 + CALIB) * sum / 440           # normalise to A = 440
    octave o = first 0..7 with (v << (o+3)) > n * T[set][12]; o > 6 -> no note
    semitone s = 11 down to 0 while (v << (o+3)) <= n * T[set][s]
    FUN_c01ee770(set, s, o, sum)             # needle position
    sum = period; n = 1
if no valid interval for > 500 ticks: reset(); note = 12
```
  Each period is also divided by the count (`FUN_c0234020` = unsigned divide) and written to six
  per-slot words at `0xC028B940` and to the pitch log [V]; these feed pitch-tracking effects [I].
- Semitone table `T` at `0xC0272008`, 13 words per set: period thresholds in samples x 8 at
  44.1 kHz, ratio 2^(-1/12) between entries, placed at quarter-tone boundaries:
  set 0: 13205 ... 6603 (T[0] = 26.72 Hz, just below A0; T[12] = 53.43 Hz, below A1);
  set 1: 26410 ... 13205 (one octave lower, from 13.36 Hz). Semitone index 0 = A, 1 = A#,
  ..., 7 = E, ..., 11 = G#.
- Range: lowest by the interval cap 2205 samples = 20 Hz (both sets; covers 5-string low B
  30.87 Hz); highest octave index 6: about 1.7 kHz (bass), 3.4 kHz (guitar), in practice limited
  by the 400 Hz / 1.1 kHz low-pass. Response: about 100 ms of signal per reading.

## 4. Needle and cents (`FUN_c01ee770`, tables from `FUN_c01ee694` / `FUN_c01ee3e4`) [V]
- `expected = n * D[set][octave][semitone] * 44100` (D: doubles at `0xC01A9D68`, guitar octave
  index +1); deviation = sum - expected; then the first k in 0..25 whose threshold
  (`0xC0171D90`, ints indexed by semitone, octave, sign) exceeds |deviation|; needle =
  26 - k (one side) or 26 + k (other side), stored at `0xC0296564`; note at `0xC0296560`.
- Steps in cents (`0xC028A410`, doubles): 1, 2, ..., 11, 13, 15, ..., 35, 38, 41, 45 — 1-cent
  resolution near centre, ±45 cents full scale, 53 positions with 26 = in tune.
  `FUN_c01ee350` converts a position back to cents (-50 = no note).
- `FUN_c01ee694` rebuilds both tables for 2 sets x 7 octaves x 12 semitones x 26 steps; it is
  called at start-up (`c01d7488`) and on calibration change (`c01e43f8`), and clamps CALIB > 20.
  The builder `FUN_c01ee3e4` builds its constants in code: 2^(1/12) (double
  0x3FF0F38F92D97978, via `pow` `c02059a0`), 430 + CALIB, 1200, 1000, 100, 44100.

## 5. Tuner types and flat tuning (`FUN_c01eef94`, called from the display code `c01f1f80`) [V]
- Settings (store 100, see system.md): field 9 OUTPUT 0 BYPASS / 1 MUTE (getter `c01fc138`),
  field 10 CALIB 0-20 = 430-450 Hz, default 10 = 440 (getter `c01fc168`), field 11 TYPE
  (getter `c01fc124`), field 12 FLAT 0-3 semitones (getter `c01fc150`).
- CHROMATIC (type 0): displays the detected note.
- String types: for each string of the type, target note = table note - FLAT (wrap into the
  octave below); if detected note and octave match a string, that string is shown; otherwise
  the nearest string (by semitone distance) is chosen and the needle is pegged at 0 or 52.
  Needle clamp 0..52; indicator state `0xC028BC98`: 3 below 26 (flat), 1 at 26, 2 above 26.
  Draw call `FUN_c01eeee8(needle, note_or_string, ...)`.
- Tables: string count `0xC02748D8` (shorts, set*7 + type), notes `0xC0272348` (bytes,
  set*0x31 + type*7 + string), octaves `0xC026C2B0` (shorts, same index); 12 = end.

| set | type | name | strings (high to low), A = 440 |
|---|---|---|---|
| 1 | 0 | CHROMATIC | — |
| 1 | 1 | BASS | C3 130.81, G2 98.00, D2 73.42, A1 55.00, E1 41.20, B0 30.87 (6-string bass) |
| 0 | 0 | CHROMATIC | — |
| 0 | 1 | GUITAR | E4 B3 G3 D3 A2 E2 B1 (7-string) |
| 0 | 2 | OPEN A | E4 C#4 A3 E3 A2 E2 |
| 0 | 3 | OPEN D | D4 A3 F#3 D3 A2 D2 |
| 0 | 4 | OPEN E | E4 B3 G#3 E3 B2 E2 |
| 0 | 5 | OPEN G | D4 B3 G3 D3 G2 D2 |
| 0 | 6 | DADGAD | D4 A3 G3 D3 A2 D2 |
(Octave numbers from the table's octave field mapped to scientific pitch [I]; notes [V].)
Type names: `c026dfb0` (getter `c01da4a0`, 10-byte slots, 7 per set). No drop tunings exist;
FLAT 1-3 lowers every string by 1-3 semitones.

## 6. Entering/leaving, output mode, SysEx [V unless noted]
- Footswitch held 1 s on the home screen -> `FUN_c01d9b64` sets UI mode 4 (TUNER); any key
  release returns via `FUN_c021f504` (ui.md). Mode-4 entry `FUN_c021aee8` resets the tuner
  (`FUN_c01ee2f0`) and applies the output mode through `c021aeb0`:
  - MUTE: `FUN_c01f8f84` ramps `0x11F03230` -> 0 and `0x11F03234` -> 1.0;
  - BYPASS: `FUN_c01f8fd0` ramps both -> 0;
  ramp rate 705.6 (`FUN_c0229fd0`). Normal values (boot block `0xC02742E0`): `0x11F03230` = 1.0,
  `0x11F03234` = 0.0. Exit `FUN_c01f8e60` ramps them back and re-runs each active slot's on/off
  handler. Reading: `0x11F03230` = effect-chain gain, `0x11F03234` = output mute amount, so BYPASS
  passes the dry signal and MUTE silences the output [I].
- In mode 4, knob pushes change tuner settings (`FUN_c021b0c4`, events 0x13-0x16) [I: which knob].
- SysEx `64 0B` / `64 0C`: `FUN_c01c2cd0` posts {0xFF, 1, 0, msg} to the UI message ring
  `0xC018C2D0` (`FUN_c01c1378`), consumed by `FUN_c01c3040` in the UI loop, which enters/leaves
  tuner mode [I: the final handler not traced]. SysEx `64 20 00 64 0C/0D/0E/10` write CALIB, TYPE,
  FLAT, OUTPUT (system.md); a CALIB change triggers the table rebuild.

## 7. Shared pitch service [V mechanism, I purpose]
TunerService also runs while not tuning: for each slot whose kernel is not the default and whose
descriptor has a service callback (word 3), it sets flag `B14[97]` (fast 15 ms averaging) and
calls the callback with the slot's instance (`FUN_c0211ab8`, `FUN_c0211e50`). The per-slot period
words at `0xC028B940` make the detected pitch available to pitch-tracking effects (synth,
octaver) [I].

## 8. Coverage and remaining unknowns
Confirmed [V]: detector stage, coefficients, ring, estimator algorithm with constants (tolerance
26, lock 1-8 crossings, 4410/660-sample windows, 16..2205-sample range, 500-tick timeout),
calibration normalisation, semitone/octave tables, needle tables and cents steps, table rebuild
triggers, tuner types and all string tables, FLAT handling, indicator states, output-mode ramps.
Inferred [I]: exact slope-acceptance rule in stage 11; which of the two gains is mute vs effect
mix; octave labels in scientific pitch; consumers of the per-slot pitch words; knob-to-setting
mapping in tuner mode; the final UI handler for SysEx 64 0B/0C.
Unknown [?]: the drawing details inside `FUN_c01eeee8` (bitmaps); the exact contents of the
threshold table `0xC0171D90` (computed at run time; formula only from code shape).
