# Residue: audio stages, USB audio, power-down, checksum wait, flash WP (firmware 1.20)

Static only. Tags: [V] read in code (addresses cited), [I] inferred, [?] unknown, [D] live measurement relayed by the coordinator.
Tools used: x2/s291e.dis, code.dis, plus two scratch emulators (symbolic SPLOOP / straight-line) to expand the unrolled loops.
Names: notes/names_residue_audio.tsv.

## 1. Stages 8, 10, 12/13, c0292004, c0292780

### Stage 8 `c0293230` (MS-60B+/50G+ path, runs first after input conversion): dual-gain ADC combiner [V maths, I purpose]
- Inputs: the two ADC words that stage 3 extracts per frame, Q31 at `0x11F029C0` (ch0) and `0x11F02A00` (ch1). Coefficients:
  13 Q31 words copied at boot from `0xC0273CD4` to `0x11F030D8` (`c0237da0`); state `0x11F03118` (10 words), peak `0x11F03110`.
- Loop 1 (SPLOOP `c02932ba`, emulated): per channel a first-order filter `y = 4*(b0*x + b1*x[-1] + a1*y[-1])` (SMPY32 then SSHL 2):
  ch0 b0 0.2827, b1 -0.0432, a1 0.7605; ch1 0.2804 / -0.0402 / 0.7599. Unity at DC, -3 dB at about 1.96 kHz, -14.6 dB at Nyquist
  (nearly identical pair, so it matches the two analog paths) [V coeffs, I purpose].
- Loop 2 (`c029336c`, 16 samples): peak hold on |raw ch0|: `p = max(|x0|, 0.99994*p)` (c0 = 0x7FFE0000; about 0.37 s decay);
  crossfade `g = clamp((p - 0.75) * 0.3395 * 16, 0, 1)` (c1 0.75, c2 0.3395, SSHL 4); output
  `y = (1-g) * 0.06019 * f0 + g * f1` (c11 = 0.06019 = -24.4 dB), written back to BOTH `0x11F029C0` and `0x11F02A00`.
- Reading: ch0 is a high-gain ADC channel scaled down by 24.4 dB; when its peak passes 0.75 FS the signal fades to the low-gain
  channel ch1 (fully by 0.93 FS). A dynamic-range extension scheme with two ADC gains [I, strong]. Stage 7 then converts
  `0x11F029C0` to the float bus. Runs every block before stage 7.

### Stage 10 `c0292f80` (MS-70CDR+ path): same combiner on two channel pairs from the 4-channel SDRAM buffer `0xC01ABFB8` (loop
B2 = 2, same coefficient/state addresses, results to `0xC01AD058`-area), plus a ramp loop on `0x11F03198`/`0x11F031D8` [V partial, I].

### Stage 12 `c0291f50` (mono) / 13 `c0291e8c` (stereo): input fade and second-buffer clear [V]
- 16 samples: `*(*0x11F03180) = ramp[i]` (ramp stream `0x11F03140`, per-sample smoothing service), `busA[i] *= *0x11F0324C`;
  stage 12 writes the product to bus A and bus B (mono -> both), stage 13 does each half separately.
- Then clears the second buffer `0x11F02AC0` (32 words) every block.
- `0x11F0324C` = input fade gain: ramped to 1.0 / 0 by `c022b0d4`/`c022b0f8` (rate 704.8) and `c0291568`/`c029158c` (220.5 / 396.9),
  the latter called from patch load `c0216a00` (`c0216a68` fade out, `c0216a78` fade in) and `c01dd18c`/`c01de2a4` [V].

### Post-chain mix `c0292004` (flag 0, MS-60B+) / `c0292780` (flag 1) [V formula]
Two passes (A0 = 2): channel A then channel B (pointers step 64 B: `ADDAD 8` at `c02926f4`, `c029276c`). Per sample
(also re-stores `ramp[i]` through `*0x11F03180`):

`bus[i] = g3250 * ( g3230 * g3238 * ( m*bus[i] + (1-m)*aux[i] ) + g3234 * dry[i] )`

- `bus` = `0x11F02A40` (chain output), `aux` = `0x11F02AC0` (second buffer, ctx word 2; zeroed by stage 12 each block),
  `dry` = `0x11F02B40` / `0x11F02B80` (input copy written by stage 5), `m` = `0x11F0323C`.
- Ramped gains (all through `c0229fd0`; boot values copied from `0xC02742E0` to `0x11F03230..57` by `c02388e0`):
  - `0x11F03230` chain gain (1.0) and `0x11F03234` dry gain (0.0): tuner output mode. `c01f8f84` sets 3230 -> 0, 3234 -> 1.0, i.e.
    the output becomes the DRY input; `c01f8fd0` sets both -> 0, i.e. SILENCE. So `tuner_output_mute`/`tuner_output_bypass` in
    names_tuner.tsv are swapped relative to what the code produces [V formula; label of each menu value not re-checked].
  - `0x11F03238` (1.0): ramped to 1.0 by `c02915b0` (from `c0291470` chain rebuild and `c01d5c34`) [V], role [I: chain fade-in].
  - `0x11F0323C` m (1.0): `c02915d4(flag)` ramps it to flag (rate 396.9). `c01f8a78` passes the on/off value of a slot that has
    feature flag 10 set (`c01f1a88`), else 1. With m = 0 the chain output is replaced by the aux buffer [V]; which effects use
    flag 10 is [?].
  - `0x11F03250` (1.0): post-chain fade, 0 via `c0291544`, back via `c0291520`, around chain rebuilds (e.g. MOVE EFFECT
    `c020b220`) [V].
- `c0292780` computes the same expression (emulated first half identical); scheduling differs [V].

## 2. Fixed high shelf `c0293ac0` = the DAC output stage [V]
Called once per block just before `c0293fc0`. Coefficients `0x11F031F0` (from `0xC0274680`), state `0x11F03210`.
1. SPLOOP `c0293b28` (emulated) on bus A and bus B: `y = 2.1819 x - 1.4083 x[-1] + 0.2264 y[-1]`: first-order high shelf, 0 dB at DC,
   +0.4 dB at 1 kHz, +1.4 dB at 2 kHz, +4.7 dB at 5 kHz (half-gain point about 5 kHz), +7.7 dB at 10 kHz, +9.3 dB at Nyquist.
2. Loop `c0293c0c`: x 1.86209 (c6, +5.40 dB), DC blocker (c3/c4 +/-0.9999928, pole 0.9999858, about 0.1 Hz), clamp +/-1.0
   (also written back to the bus), x 2^31 (`0x4F000000`), SPTRUNC -> Q31 into `0x11F029C0` (L/MONO, from bus A) and `0x11F02A00` (R, bus B).
3. SPLOOP `c0293d10`: both Q31 channels x master gain `0x11F0320C` (SMPY32), plus a per-sample ramp `0x11F03198` -> `*0x11F031D8`.
So the shelf (and +5.4 dB) applies to BOTH line outputs, after the patch level, not to the input, tuner or USB [V]. Net fixed gain
input-to-output = +3.80 -3.80 +5.40 = +5.40 dB plus the shelf. With the stage 8 low-pass (-3 dB at 1.96 kHz) it reads as analog
path compensation [I].

Live [D]: OUTPUT VOLUME 100 -> 90 changed 34 floats at `0x11F03140..` from 1.0 to 0.9. That block is the ramp stream stored
per sample through `*0x11F03180` by stages 12/13, `c0292004` and `c0294920`, and `0x11F03194` (gain in `c0294920`) lies inside it,
so `c0294920` is where OUTPUT VOLUME (linear vol/100) is applied [V location, D value].

## 3. USB audio: can it be enabled on the MS-60B+?

### 3a. Descriptor assembly and the deciding condition [V]
- Two complete USB device profiles exist (0x1A4 B each, copied to `0xC01AAD44` by `c01f5514(pid)`):
  `0xC026748C` = VID 0x1686 **PID 0x07AF**, function word `0x30001`; `0xC0267630` = VID 0x1686 **PID 0x07A1**, word `0x303`.
  `c01f5514` accepts only these two PIDs (else returns 0); its `0x30404` branch is unreachable.
- Function word (bytes: [0] full-speed function, [1] high-speed, [2] second function), copied with the profile to `0xC01AA780`
  by `c01bb000` (each byte must be <= 5). The config builder `c01bbc4c` picks the byte with `c01ead18` (table `0xC02956FC`) and
  switches on it (table `0xC0295408`): 0 none, 1 UAC1 audio (`c01bb6f4`, only if config +36 != 0: profile byte `0xC02674A4` = 1),
  2 IAD + UAC2 (`c01bbd70`, templates `0xC028BBF8/BC04`), 3 MIDIStreaming (`c01bb438`); byte [2] via table `0xC029542C`
  (3 = MIDI). So 07AF = UAC1 audio (2-in/2-out templates at `0xC028BB68..`) + MIDI; 07A1 = MIDI only.
- Profile choice: USB task loop `c01fabe8` pends on event `B14[39]`: bit 2 -> `c01faaa0(0)` = PID 07AF with stream callbacks
  `c01fb1a4`/`c01fb260`; bit 4 -> mode 1 = PID 0xFFFF (rejected by `c01f5514`, callbacks `c01fb0b0`/`c01fafd8`: dead third mode,
  probably the app/other config of other builds [I]); bit 8 -> `c01faaa0(2)` = PID 07A1, no callbacks.
- The bit is posted by `c01fac98(mode)`, called only from `c0237b14(flag)`: flag != 0 -> mode 0 (07AF), flag 0 -> mode 2 (07A1).
  `c0237b34` gets flag = `c01fc2d8()` (stored at B14[229]) and is called at USB (re)start (`c0225a30`, `c0225a90`, `c0225b80`, `c022e644`).
- **`c01fc2d8` is the USB AUDIO mode getter and is hard-wired: `MVK.L1 0,A4` at `c01fc2da` (halfword 0x0626), then return.** Every
  other getter in that block loads its RAM word (e.g. `c01fc2e4` loads `0x11F03FAC`). Its setter `c01fc018` is stubbed too: it
  stores constant 0 to `0x11F03FCC` (`MVK.L1 0,A0` at `c01fc028`, halfword 0x0426) instead of its argument.
- No model test anywhere on this path: the decision is the constant 0, not model id 1 or a feature flag [V]. The image knows
  only the three model names in `c0226360` (no MS-80IR+), and there is no per-model PID table: PIDs come only from the two profiles.
  So "USB AUDIO mode" = choice between the audio-interface profile (07AF) and the MIDI-only profile (07A1); this matches the
  MS-80IR+ hypothesis (interface vs app/MIDI config) [I].

### 3b. MENU item 3 (USB AUDIO) [V]
Not hidden by a test: it is simply absent from the menu order table `0xC028AF78` (20 entries: 25, 14, 9, 30, 17, 10, 18, 19, 24, 6,
22, 28, 29, 23, 4, 5, 16, 12, 7, 27; count `B14[145]` = 20). The only model-dependent edit is `c0208590`: when model flag
`0xC02963AC` != 1 (i.e. not MS-60B+) it deletes entry 3 (30 = R OUT POSITION) and sets the count to 19.

### 3c. Data path: present but unlinked [V]
- The streaming glue exists but has NO caller (no CALLP, no data pointer, no MVK/MVKH pair, in code/code2/code3/s2976):
  `c021e880` (send `0xC01AD258` to the IN endpoint via `c01fb2ec`), `c021e894` (read OUT endpoint into `0xC01AD1D8` via `c01fb30c`),
  `c021e8ac` (128-B loopback copy), and the mix stage `c021e9f4`, which per block does:
  record send `rec[i] = bus[i] * g_rec` into `0xC01AD158` (both channels), `c021e8cc` (clamp, Q31, x master gain -> `0xC01AD258`),
  `c021e96c` (host playback Q31 `0xC01AD0D8` -> float), then mixes playback into the bus with gains `0x11F0328C..0x11F03294`.
  `c02941e0` never calls it. Only its init `c021eb6c` (gains = 1.0 from `0xC0275178`, at boot `c02378f4` and in resync `c0294a6c`)
  is still linked.
- Gain law [V]: RECORDING GAIN `c0228840`: `g_rec = 10^((RG-15)/20)` (`c02339ec` = pow(10, x/20)), ramped into `0x11F03288`
  (coefficient `0x3A77C5F5`): stored 0..30 = -15..+15 dB, default 15 = 0 dB (matches the MS-80IR+ "USB REC GAIN").
  `c0228878(v)`: v in 1/256 dB (UAC volume units): v >= 0 -> 1.0, -40 dB < v < 0 -> 10^(v/256/20), else 0 -> `0x11F0328C`
  (host volume of the feature unit [I]). MONITOR BALANCE `c02288f0`: MB < 50 -> a = MB, b = 50; MB > 50 -> a = 50, b = 100-MB;
  `0x11F03290` = curve(a), `0x11F03294` = curve(b) with `c021a880(1.0, 0, 51 steps)` (curve shape [?]); 50 = both full.
- Readers of 11F03F60 / 11F03FC8 / 11F03FCC: only the accessors (`c01fbfec`, `c01fc2ac`, `c01fc004`, `c01fc2c4`, `c01fc608`, `c01fc018`),
  the gain calculators above and SysEx reply builders (`c01c09c4` id 18, `c01c09f8` id 17, `c01c2538/2544`). No access via the
  0x11F03F40 base with offset 0x20/0x88/0x8C was found [V by search for 0x3f40 builders]. Nothing in the audio task reads them.
- Mode setter path `c01d686c(v)`: if v != getter -> setter, then `c0225a00` (USB stop/restart). `c0225ae0` resets the mode to 0
  when switching to battery [V].

### 3d. Minimal patch (not made; static reasoning only) [I unless noted]
1. Enumerate as audio: `c01fc2da` halfword 0x0626 -> 0x2626 (`MVK.L1 1,A4`) [V encoding seen elsewhere]; MAIN image file offset
   0x4E05E (`26 06` -> `26 26`, offset inside main_img.bin via tools/mem.off). Gives PID 07AF (UAC1 + MIDI) at every USB start.
   Better (keeps the switch): setter `c01fc028` 0x0426 -> 0x0246 (`MV.L1 A4,A0`, reads A4 before the parallel MVKH) at offset
   0x4DDAC, plus a getter that loads `0x11F03FCC` (needs the 4-instruction form of `c01fc2e4`; no free slot found).
2. Menu access: put item 3 into `0xC028AF78` (replace one entry; table at offset 0xD49E4 for entry 0).
3. Audio flow: insert a per-block call to `c021e9f4` (logically after `c0294920`, before `c0293ac0`) and drive `c021e880`/`c021e894`
   from the USB callbacks or the block; the per-block routine has no spare call slot and the 16-sample block vs 1 ms frame
   (44.1 frames) rate matching is not visible [?]. Without step 3 the host sees a 2x2 audio device that streams nothing.
4. Any MAIN change must be repacked into the AIS stream and pass the updater's checks (REPORT.md 8) [?]. A Windows driver is not
   needed for UAC1 but PID 07AF may bind to Zoom's driver if installed [I].

## 4. Power-down after ECO (event 34) [V]
- Event 34 (0x22) goes through the global table `0xC0294EE8` (index event-11) -> `c01e4bd4`: if `c0232758()` (flag `0xC01AE128`,
  from GPIO 84 read by `c0290fb8` == 1) is 1 and `c0225ac8()` (`0xC01AE164`, GPIO 17 state) is 0 -> `c0291dcc` -> `c0233dec`.
  Pin meaning (battery vs external power) [I, see system.md 5].
- `c0233dec` steps: return if `0xC02968F0` == 0; Task_setPri(`0xC0296924`, 21); `0xC0296414` = 1; master mute ramp `c0238b00`
  (`0x11F0320C` -> 0); take UI lock `0xC0296974`; clear framebuffer `c01b38f4(0,1)`, send blank frame `c028f838`; LCD off `c021ef08`:
  ST75256 0x30,0xAE (display off), 0x30,0x95 (sleep in), 120 ms, GPIO 64 low (`c0290e60(0)`, LCD supply/backlight [I]), 300 ms;
  release lock; busy loop 18000 (`c029136c`); GPIO 49 low (`c0225cac(0)`), GPIO 48 low (`c0225cd8(0)`), GPIO 77 high
  (`c0225c40(1)`, power latch release [I]); then loop Task_sleep(100) forever. No flash write, no settings save, no halt
  instruction: the board loses power when the latch drops [I].

## 5. `c0214490` [V]
`c0214490(ms, cb)`: an event-servicing wait. Loops in steps of <= 25 ms (`c0218960`), fetches a UI event (`c021422c`), notes whether
it is one of the 4 protected events in table `0xC028B188` (0x26, 0x17, 0x27, 0x28), calls `cb(event)`, and stops when the time is
used up or `cb` returns 0; then `c0214460` and re-posts each protected event seen (`c0291c80`). In the checksum loop
(`c022c320`) it runs once per 4 KB block when a callback is supplied (A11 != 0), so the long flash read keeps the UI mailbox
drained without losing USB/popup events; the callback result can abort the sum (`c022c334`). It does not touch the sum [V].
Other callers: effect loader `c01ca620`, `c01cad98`.

## 6. Flash commands (SPI1 CS1, dev 5) [V]
All dev-5 transfers are in `c020c800`-`c020ca24`: `c020c800` wait-ready (0x05 RDSR, loop on bit 0 WIP with timeout),
`c020c88c` 0x06 WREN, `c020c8e0` 0x20 4 KB erase, `c020c918` 0x02 page program, `c020c994` 0x0B fast read (+dummy),
`c020c9f8` 0xD8 64 KB erase (address bytes by `c020c8c0`). No 0x01 WRSR, 0x31, 0x35, 0x50 or other status writes exist, and no
other code calls `c02901ec` with dev 5. MAIN never sets or clears the block-protect bits; the chip's WP state is whatever it was
left in [V for MAIN; bootloader not checked].

## Summary
| Q | Answer | Tag | Key addresses |
|---|---|---|---|
| 1 | Stage 8 = two-ADC-gain combiner (1.96 kHz LP pair, -24.4 dB, crossfade above 0.75 FS); stage 10 = same, stereo; 12/13 = input fade 0x11F0324C + clear aux; c0292004/c0292780 = chain/aux/dry mix with tuner, slot-flag-10 and rebuild fades | V (purpose I) | c0293230, 0xC0273CD4, c0291f50, c0292004, 0x11F03230-50 |
| 2 | High shelf (+9.3 dB at Nyquist, half-gain ~5 kHz) + x1.862 + 0.1 Hz DC block + clamp + Q31 x master gain on BOTH DAC outputs | V | c0293ac0, 0xC0274680 |
| 3 | Audio profile PID 07AF exists; MIDI-only 07A1 chosen because getter c01fc2d8 returns constant 0 (setter c01fc018 stores 0); no model check; menu item 3 absent from order table; stream glue c021e880/c021e894/c021e9f4 unlinked; REC GAIN = 10^((v-15)/20) | V | c01fc2da, c0237b14, c01f5514, 0xC026748C/0xC0267630, 0xC028AF78, c021e9f4, c0228840 |
| 4 | Event 34 -> c01e4bd4 (power-pin test) -> c0233dec: mute, LCD blank/off, GPIO64, 49, 48 low, GPIO77 high, sleep forever | V (pins I) | c0294f44, c0233dec, c021ef08 |
| 5 | Event-pumping wait with protected-event re-post; per 4 KB checksum block; abortable | V | c0214490, 0xC028B188, c022c320 |
| 6 | Opcodes 05, 06, 20, 02, 0B, D8 only; no status-register write; WP bits never changed by MAIN | V | c020c800-c020ca24 |
