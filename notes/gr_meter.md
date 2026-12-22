# Compressor gain-reduction meter: feasibility (2026-12-22, study only, nothing built)

**Status (2026-12-22):** a GR source is known for all 9 compressors on the pedal (8 stock + the user's FETCOMP);
table in section 7. The user chose exact values (the effects' own gain words, section 4 end) over method A's
estimate. Design and build (phase 8F) parked by the user ("Not now"). Sections 1-3 are the first feasibility pass;
where they disagree with sections 5-7, the later sections win.

Question: can the MS-60B+ show a compressor's gain reduction (GR) live, on the display, through the backlight
colour, or on the red LED? Tags: [V] read in code/data, [I] inferred, [?] open.

## 1. Where a GR value can come from

Compressors on this pedal are .ZD2 effects: 160_COMP, BLACKOPT, DCOMP, DUAL_CMP, GLAMCOMP, LMT1176, MB_COMP,
OPTCOMP, plus the user's MBFETCMP (corrected list; SQUEAK5G, first listed here, is a drive, Fx_DRV_Squeak). Their GR
lives only inside each effect's private instance memory; the effect ABI has no channel that reports it to the UI
(notes/effect_host_abi.md section 4: the ctx table offers parameter get/set, ramps, maths, memcpy; nothing goes the
other way). Three ways to get one:

A. **Measure it in the firmware, effect-agnostic (recommended first).** The kernel loop c02942e0-c0294336 runs the
   six slots in order on one bus [V]: for slot A0 = 0..5 it fetches the kernel into B31 and calls the trampoline
   `CALLP c0238ce0` at **c0294324**. Retargeting that one CALLP to a small wrapper (the phase-5 technique) lets the
   firmware measure the bus level just before and just after the slot being metered, and keep a smoothed
   gain = out/in. GR = (current gain) - (the gain when the compressor is idle), the idle gain taken as a slow
   peak-hold of the gain, because below threshold a compressor only applies its makeup/level. Works with every
   stock compressor (and any user effect) without touching ZOOM's files.
   - Cost: two short sums over one block (16 frames) for one slot, roughly 100-200 cycles of the ~135,000 a
     block has at 372 MHz, i.e. about 0.1 % [I estimate]. Only the chosen slot is measured.
   - [?] Which buffer each compressor works on: ctx word 1 is the stereo effect bus 0x11F02A40 (16 x 2 floats),
     word 0 a 16-float mono buffer 0x11F02BC0. Check each compressor kernel's loads/stores before building.
   - Limits: an envelope estimate, not the compressor's own number; a MIX/blend knob or multiband (MB_COMP) shows
     the overall gain change only.
B. **Our own compressor effect that publishes its GR** to a fixed RAM word (like the CUSTOMIR effects talk to the
   8D hooks). Exact, but only for that effect.
C. Reading the stock compressors' internal state: needs reverse engineering of each ZOOM effect's private data
   and breaks with any effect update. First judged not recommended; chosen by the user for exactness (section 4)
   and done read-only (sections 5-7); ZOOM's files stay untouched.

Which slot to meter: the selected slot, only when its effect id (0x11F03AF8 + s*0x54 + 4 [V]) is in a list of
compressor ids [I: list to be read from the six .ZD2 headers]. The UI side writes the slot number to a RAM word that
the audio wrapper reads.

## 2. Where to show it

- **Backlight colour (easiest, best fit).** c022c400(module, out, duty%) sets each RGB channel directly [V], so the
  colour can fade smoothly (for example green 0 dB -> yellow -> red at -12 dB or more), not just the 16 palette
  colours. It would be a LIGHT COLOR value, e.g. "COMP": the backlight follows GR while a compressor slot is
  selected, and falls back to AUTO behaviour otherwise; the tuner keeps priority as in 8E2. Updating it at the UI
  rate (16 ms task) is enough for the eye.
- **Display meter.** 160x128 1-bpp, page-major framebuffers with a dirty-page mask and partial flush [V,
  notes/ui.md 1]. A bar of one 8-pixel page row can be drawn into the framebuffer and flagged dirty from a UI-task
  tick. Open: which page rows of the HOME / parameter screen are free when a compressor is selected (a photo of
  that screen helps), and a UI-context periodic hook that redraws without fighting the screen's own redraws.
  More work than the backlight, but doable.
- **Red LED between the MEMORY switches = GPIO 25, on/off only [V code, D behaviour].** User observation
  (2026-12-22): it shows the selected effect's on/off, and blinks at the tempo while the SFX BPM effect is selected.
  In code:
  - `c0225c84(0, on)` writes GPIO 25 (the only variable-pin GPIO wrapper besides the codec pin);
  - the wanted state is bit 0 of byte **c02962e0**, set by `c021d820(0, bit)`, whose callers include the same
    screen routines that set the backlight (c01f2594, c01f2610, c01f26c8, c01f27e4, c0221244, c0221274, c022128c);
  - the periodic `c021d734` (every >= 16 ticks, called from c02917b8) runs the blink table at c02962e8
    (`c021e520`, entries of 16 bytes, type 2 = blink [I]) and writes GPIO 25 whenever the state byte changed.
  - So the LED is a plain on/off GPIO, no PWM (the ePWM1 A 50 % output is something else [?]).
  - GR options for it: light or blink it only while GR passes a threshold (a "compressing" lamp), or blink
    faster with more GR. Real dimming would need software PWM toggling GPIO 25 from the audio-block hook
    (every 0.36 ms, so a flicker-free 16-step PWM near 170 Hz is possible [I]). Any of these overrides its
    meaning as the on/off lamp, so only while a compressor slot is selected and on.
- **Screen layout with a compressor selected (user photos, 2026-12-22):** the effect's picture (.ZIC icon, about
  80 px wide) sits in the middle with "EDITED" at its top right; the strips left and right of it are empty except
  the scroll arrow at bottom left (and presumably at bottom right when there are slots further right).
  FETCOMP and 1176 LIMITER icons even contain a VU-meter drawing; BLACK OPTICAL COMPRESSOR does not.
  - Generic bar: a vertical GR bar in the free right strip, drawn into the main framebuffer 0xC0782000
    (page-major, bit 0 = top) with the dirty-page word c028BA0C; works for every compressor.
  - Live needle (only icons that have a meter): an XOR-drawn line (c01ae664 / c01ae2e0 family) from a per-icon
    pivot, erased by drawing it again. Needs each icon's pivot and arc read from the pedal's screen.

## 3. Suggested order

1. Read the six compressors' kernels: which buffer they use, and their effect ids.
2. Phase 8F: audio wrapper at c0294324 + LIGHT COLOR "COMP" mode on the backlight. Small, uses proven techniques
   (phase 5 runner hook, 8E2 colour code).
3. On-screen bar in the right strip, then optionally needles for the icons that have a meter.
4. Red LED as a "compressing" lamp (threshold), if wanted.

## 4. How precise would it be? (2026-12-22)
- Hardware pedals with a GR meter (e.g. MXR's 10-LED, Empress's 3-LED) read the compressor's own control signal,
  so they are exact by construction, but coarse.
- Method A (measure in/out level around the slot) is exact only for a compressor that is a pure gain stage and
  sometimes idles. Errors: (1) the idle-gain baseline (makeup/level) is wrong if the compressor never drops below
  threshold, so GR reads low; (2) tone/drive/EQ in the emulation is counted as GR; (3) look-ahead or internal delay
  misaligns in and out on transients (averaging over a few blocks helps); (4) MIX shows the net change. Expect
  about 1 dB on clean settings, several dB off on coloured or heavily compressed ones [I, to be measured].
- Exact alternative for the stock compressors: **read their own gain variable** from the slot's instance memory,
  read-only (ZOOM's files stay untouched). Find it per effect by reading the kernel and confirming live with the
  read-only RAM read (SysEx 03) while playing. Then the meter is as exact as a hardware one. Effects whose
  variable is not found can fall back to method A, clearly marked as an estimate.

## 5. Exact GR found in 1176 LIMITER (LMT1176.ZD2, kernel Fx_DYN_LIMIT1176) [V static, D live 2026-12-22]
- Kernel: A4 = instance record, state = *(inst+8) = 0x11F01400 + slot*0x2A0, coefficients = *(inst+4).
- Per sample (16 per block): peak envelope in state+0x04 (attack = take |x| if larger, else x release coef);
  ctx word 54 (log10f) x 20 -> dB; above the threshold (coef[13]) the gain in dB = over*coef[14] - over;
  ctx word 55 with 10.0 -> linear gain, kept in coef[19]; then one-pole smoothing
  g = coef[16]*target + coef[17]*g_prev, written to **state+0x0C and state+0x18**; the output is
  input x g x coef[18] (output volume). So state+0x18 is the limiter's own applied gain without makeup:
  GR dB = 20*log10(state+0x18), 1.0 = no reduction.
- Live check: tools/gr_probe.py (read-only SysEx 03) prints that word per slot ~10 times a second.
- FETCOMP on the pedal is MBFETCMP.ZD2, the user's own clean-room effect (no source on this PC): it can publish
  its GR directly if its source is found.
- Live check 2026-12-22 [D] (tools/gr_probe.py, read-only; 1176 in slot 0, id 01000080; threshold coef[13] = -5.5
  dB, ratio coef[14] = 0.25 = 4:1): over 20 s of playing, state+0x18 followed GR = 0.25*over - over exactly
  (env -2.3 dB -> -2.4 dB, -3.4 -> -1.6, -4.5 -> -0.7) and read 1.0 whenever env < -5.5 dB. Release visibly
  smooth (about 0.2 dB per 0.2 s at these levels). So the meter can show the 1176's real GR.
- With a quiet input (first run, env -44 dB) the word stays at 1.0: no limiting, as expected.

## 6. Compressor parameters as the pedal shows them [V from each DATA ELF: records, value strings, GetString code]
| Effect (file, id, dspload) | Parameters (raw range -> display) |
|---|---|
| 160 Comp (160_COMP, 01000070, 31.6) | THRSHLD 0-60 -> -60..0 dB (raw-60; def -22) · Ratio 0-90 -> 1.0..10.0 ((raw+10)/10; def 4.0) · Knee 0 SOFT / 1 HARD · VOL 0-100 |
| BlackOpt (BLACKOPT, 01000020, 27.1) | Comp 0-100 (depth) · Lo · Hi · VOL |
| DYN Comp (DCOMP, 01000010, 14.1) | Sense 0-10 · Attack 0 SLOW / 1 FAST · Tone · VOL |
| DualComp (DUAL_CMP, 01000040, 20.3) | FREQ 0-9 -> 300 Hz..1.5 kHz · LoComp 0-50 · HiComp 0-50 · VOL |
| Glam Comp (GLAMCOMP, 01000060, 28.1) | Comp 0-100 · Shape 0-10 · VOL · Dry 0-100 (parallel clean) |
| OptComp (OPTCOMP, 01000030, 31.8) | Drive 0-10 (depth) · Lo · Hi · VOL |
| MB Comp (MB_COMP, 01000050, 52.1) | Comp 0-100 · LoTHR / HiTHR 0-100 = detector sensitivity tables (HISENS -27 -> +20.5 dB over the knob), so 100 = most compression [I] · VOL |
| FETCOMP (MBFETCMP, 0100a000, 30.0, user's own) | IN 0-100 = 0..60 dB drive · OUT 50 = unity (-30..+30 dB) · DRY 0 = wet only · RATIO 0-3 = 4:1, 8:1, 12:1, 20:1 · ATACK 2..80 ms · RELSE 50..1100 ms · HPF 20..500 Hz |

## 7. Gain words found, patch A (2026-12-22) [V static + D live unless marked]
Recording: tools/gr_record.py now also stores the 6 coefficient buffers (0x11F00000 + s*0x348) and skips frames
whose read fails its CRC (about 10 frames/s with both buffers). Six compressors in series flatten the level after
the first one, so live correlation only isolates the first; the others were confirmed from their kernels.

| Effect (id) | Gain word | GR in dB | Kernel evidence | Live range (settings of section 6) |
|---|---|---|---|---|
| 1176 LIMITER (01000080) | state +0x18 | 20·log10(g) | section 5 | -2.4 dB at -2.3 dB env (section 5) |
| 160 Comp (01000070) | state +0x0C (copy +0x30) | 20·log10(g) | per block coef[31] = 10^(GR/20) (ctx[55](10, x)); per sample g = coef[28]·coef[31] + coef[29]·g_prev (0.01/0.99); out = x·g·coef[30] | 1.0 .. 0.068 (-23 dB) |
| Glam Comp (01000060) | state +0x0C (copy +0x30) | 20·log10(g) | same kernel family as 160 Comp, same words | 0.25 .. 0.042: at Comp 100 it never released (noise floor still -11 dB) |
| BlackOpt (01000020) | state +0x10 (copy +0x1C) | 20·log10(g) | env -> ctx[54] log10 ·20 -> over coef[12], ·coef[13] -> 10^(GR/20) into coef[18]; g = coef[15]·coef[18] + coef[16]·g_prev (0.1/0.9) | 0.36 .. 0.14: never released at Comp 100 |
| OptComp (01000030) | state +0x08 (copy +0x2C) | 20·log10(g) | env -> ctx[55]/ctx[48] -> coef[25]; g = coef[22]·coef[25] + coef[23]·g_prev (0.002/0.998) | 0.96 .. 0.28 (-11 dB) |
| DYN Comp (01000010) | **coef** +0x18 (coef[6]) | 40·log10(c) [I] | OTA model: c = abs(coef[21]·min(y,1) - 1), audio ·c·c·coef[7]; c = 1 at rest | 0.99 .. 0.74 (-5 dB, input already squashed by 160 Comp) |
| MB Comp (01000050) | state +0x1D0 (low band), +0x1D4 (high band) [D] | 20·log10(g) per band | not traced (pointer arithmetic); rests at exactly 1.0 in every gap, drops only while playing | low 1.0 .. 0.39 (-8 dB), high 1.0 .. 0.41 |
| FETCOMP (0100a000, user's own) | **not stored**: rebuilt every sample | GR = (envdB - thr)·slope above thr (soft knee near thr [I]) | env = state +0x00 (linear peak follower, attack/release coef state +0x40/+0x44); envdB by inline log2·6.02; thr = -60·state +0x08 (IN); slope state +0x4C = 1 - 1/ratio (0.95 at 20:1); gain = 2^(-GR/6.02) | IN 100: thr -60 dB, about -30 dB while playing, 0 in the gaps |
| DualComp (01000040) | state +0x00 and +0x04 (one per band; which is Lo/Hi not settled) [I] | 20·log10(g) | circuit model, no log/pow: g = 1 - clamp(k·env) (XOR sign + 1.0, clamped ±1) stored to state[0]/[1], band audio (state +0x1C) multiplied by it on the next sample (feedback). Rest value 1.0 by the formula, not yet seen live | solo, settings of section 6, played throughout: +0x00 0.85 .. 0.17, +0x04 0.92 .. 0.06 |

FETCOMP options for a meter: compute GR in the UI from the three state words above (same formula as the kernel), or,
since it is the user's own effect, add one store of the per-block GR (or gain) to a free state word in its source.

Status 2026-12-22: a GR source is known for all 9 compressors. Single stored gain: 1176, 160 Comp, Glam Comp,
BlackOpt, OptComp [V+D]; DYN Comp coef[6]^2 [I]; MB Comp per band [D]; DualComp per band [I]; FETCOMP computed
from env/IN/slope [V]. Open: DualComp band order and rest value (one quiet-then-play recording), MB Comp static
trace, FETCOMP source location (user's). Next: phase 8F design (display bar / LIGHT COLOR COMP mode / LED), only
with the user's go-ahead.
