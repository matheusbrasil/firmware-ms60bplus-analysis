# MS-60B+ firmware 1.20 - audio engine (work in progress)

Static analysis of the main image (`fw_clean.c`, `code.dis`, `fw.lst`). Tags: [V] read from code, [I] inferred, [?] open.
Builds on `effect_host_abi.md` (slot structures, ctx), `dsp_budget.md`, `patch_format.md`.

## 1. Buffers in on-chip RAM (0x11F0xxxx, L1D/L2 SRAM)

| Address | Size | Use | Basis |
|---|---|---|---|
| `0x11F02A40` | 0x80 | effect bus: 16 frames x 2 ch float, processed in place by every slot kernel (ctx word 1) | [V] |
| `0x11F02A80` / `0x11F02B00` | | half-bus / second-buffer pointers used by `FUN_c0291de0` | [V] address, [?] role |
| `0x11F02AC0` | 0x80 | second stereo float buffer (ctx word 2) | [V] address, [I] output/aux |
| `0x11F02B40`, `0x11F02B80` | | buffers touched by `FUN_c0234e40` / `FUN_c0293d90` | [V] address |
| `0x11F02BC0` | 0x40 | mono input buffer, 16 floats (ctx word 0) | [V] |
| `0x11F02C00 + k*0x18` | 6 words | per-slot instance records | [V] |
| `0x11F02CA8` | 64 words | ctx table | [V] |
| `0x11F0320C` | 4 | master output gain, Q31 | [V] |
| `0x11F03FD8 + s*4` | 6 words | per-slot audio-kernel pointers | [V] |

## 2. Converters between DMA buffers and the float bus [CORRECTED: these are the looper kernels]

Correction (looper analysis, checked in the image): `FUN_c01e3244` is the MONO-LP kernel and `FUN_c01e26a0` the STEREO-LP kernel; their pointers sit in the built-in effect descriptors next to the names "MONO-LP"/"STEREO-LP" and the Time parameter. The SDRAM buffers they touch are looper memory. The text below is the original, superseded reading.


`FUN_c01e26a0` (2.9 KB) and `FUN_c01e3244` (2.2 KB) are software-pipelined loops (SPLOOP) that convert between 32-bit integer
DMA buffers in SDRAM (`0xC01Axxxx` / `0xC01Bxxxx` area) and the float bus at `0x11F02A40`: scale constant `0x4F000000` (2^31),
clamp constant `0xBF800000` (-1.0), i.e. integer samples are scaled to [-1, 1) on the way in and the bus is clamped to +/-1.0 and
scaled by 2^31 on the way out. They contain no indirect calls, so they do not run the effect chain. Both are reached only through
function pointers ("Entry Point"). They also post events 1/2/4 (per `effect_host_abi.md`).

## 3. Output gain stage and mute ramp [V]

- `FUN_c0293d90(src, dst)`: for 16 samples, clamps each float to +/-1.0 and converts it to a Q31 integer (x 2^31 with the
  FPU rounding mode from FMCR); called from `FUN_c021e8cc` and listed in a function table at `0xC02753EC`.
- `FUN_c021e8cc`: calls `FUN_c021eba8` three times on buffer pairs (`0xC01AD158`/`0xC01AE078`, +0x40, ...), converts with
  `FUN_c0293d90`, then multiplies the result by the Q31 value at `0x11F0320C` (saturating, `x*g >> 31`) and stores into
  `0xC01AD258`/`0xC01AD25C`. Reached through a function pointer.
- `0x11F0320C` is the master output gain. `FUN_c0238ae0` ramps it to `0x7FFFFFFF` (rate 0xDD) and `FUN_c0238b00` ramps it to 0
  (rate 0x18D), both through the integer ramp service `FUN_c022ff8c` (ctx word 5): unmute and mute.
- `FUN_c01f8e34` / `FUN_c01f8e48` wrap these with a flag at `B14[290]` (mute state).

## 4. Placeholder kernels [V]

- `FUN_c0238aa0`: returns immediately. Installed in every slot at boot (`FUN_c0231220`), so an empty slot is a pass-through
  (the bus is processed in place).
- `FUN_c0238aa8`: writes 0.0 to all 32 bus words (16 frames x 2 channels) and returns. Installed while an effect is being
  inserted (`FUN_c0291d00`, step 3 of the insertion sequence in `effect_host_abi.md`), so the chain output is muted until
  the new effect's `_init` has run and its real kernel is installed.

## 5. The per-block effect-chain runner [V]

Why it was invisible: the audio pipeline lives in the data-loaded code section at `0xC0291E00` (0x2C80 bytes), which Ghidra had
only 10% disassembled, and it calls its stages through a numbered dispatcher. Disassembled directly with `dis6x`
(`work/x2/s291e.dis`; base `0xC01C7838`, file offset `0xCA5C8`).

- `FUN_c02397c0` = stage dispatcher: loads function number B2 from the table at `0xC0272C88` into B31 and jumps to
  `FUN_c0238ce0`, which saves the caller-saved registers, calls B31 and restores them. Every `CALLP c02397c0` with `MVK n,B2`
  is a call to stage n.
- Stage table `0xC0272C88` (21 entries): 0 `c0291b84`, 1 `c0294720`, 2 `c0294620`, 3 `c02940f8`, 4 `c0294044`, 5 `c0293f30`,
  6 `c02948a0`, 7 `c0293d60`, 8 `c0293230`, 9 `c0293df0`, 10 `c0292f80`, 11 `c0293800`, 12 `c0291f50`, 13 `c0291e8c`,
  14 `c0292f38`, 15 `c0211e50` (get ctx), 16 `c0211ab8` (get instance record k), 17 `c020a540`, 18 `c0294180`,
  19 `c0237280`, 20 `c023a280`.
- Kernel loop at `c02942e0`-`c0294330`: skipped entirely while the mute flag `B14[290]` is set (see section 3). Otherwise
  B5 = `0x11F03FD8`, and for slot k = 0..5 in order: stage 16(k) -> instance record, stage 15 -> ctx, `LDW *B5++[1]` -> kernel,
  then `FUN_c0238ce0` calls the kernel with **A4 = instance record, B4 = ctx**. This confirms the StompHacks calling
  convention and shows slots run strictly in slot order, one after another, on the single bus.
- Stage 14 (`c0292f38`) is called before the loop when A6 == 0 and after it when A7 == 6 [V]; role [?].
- After the kernels the runner calls, in order: `c0291e00`, `c0291b84`, then `c0292780` or `c0292004` (chosen by the result of
  `c0291b84`), `c0294520`, `c0294920`, `c0293ac0`, `c0293fc0`, `c029484c`, `c0294800`, `c0294400` [V]; roles in section 6.

## 6. Block structure and model branches [V unless noted]

Per-block routine `c02941e0` (reached through a function pointer; caller [?]):
1. A7 := `*(0x11F03254)` (insertion position for stage 14, see below).
2. Stage 2 (`c0294620`) and stage 1 (`c0294720`): apply pending float / integer parameter writes posted by the blocking ctx
   services (ctx +16 smooth/set -> mailbox `0x11F03184`, flag `0x11F031EC`; ctx +24 integer set -> `0x11F031DC`, flag
   `0x11F0325C`). So parameter changes from `_init`/edit handlers take effect at a block boundary.
3. Stage 0 = `c0291b84`: returns `*(0xC02963A4)`, a per-model flag set at boot by `FUN_c0226360` (model detection from the
   per-model flash data at `0x32000`, name compared with "MS-50G Plus"/"MS-60B Plus"/"MS-70CDR Plus", then checks a 3-pin
   hardware ID via `FUN_c0226314`): MS-50G+ 0, **MS-60B+ 0**, MS-70CDR+ 1. Same routine also sets
   `0xC029639C` (1 only on MS-60B+), `0xC02963AC` (0/1/2) and the slot count `0xC02963A8` = 6. Every "stage 0 ?" branch
   below therefore picks the MS-70CDR+ (stereo-input) path when true.
4. Input conversion: stage 3 (`c02940f8`, flag 0) or stage 4 (`c0294044`, flag 1). Stage 3 takes buffer `idx` of the 4-entry
   DMA receive ring at `0x11F023C0` (4 x 256 B; index `0x11F032A8`, wraps at 4), reads TDM slots 0 and 2 of each 16-byte
   frame, multiplies by Q31 -1.0 (`SMPY32` with `0x80000000`, polarity inversion) and stores 16 samples each at `0x11F029C0`
   and `0x11F02A00`. 256 B = 16 frames x 4 slots x 32 bit, so the codec link is 4-slot TDM, 32-bit words, 16-frame blocks.
   Stage 4 additionally uses the SDRAM buffer `0xC01ABFB8`.
5. Stage 0 again: MS-60B+/50G+ path = stage 8 (`c0293230`, 812 instr), stage 7 (`c0293d60`) with (`0x11F029C0` -> bus),
   stage 6 (`c02948a0`, clamp to +/-0.99998: constants `0x3F7FFF11`/`0xBF7FFF88`) on (bus, `0x11F03260`), then stage 5
   (`c0293f30`). MS-70CDR+ path = stage 10 (`c0292f80`), stage 7 twice from `0xC019BFB8`/`0xC019C038` into both bus
   halves, stage 6 per channel, stage 9 (`c0293df0`).
6. Stage 11 (`c0293800`, 408 instr), then stage 12 (`c0291f50`, flag 0) or 13 (`c0291e8c`, flag 1): bus vs `0x11F02AC0`
   with the float mailbox (`0x11F03140`/`0x11F03180`) and `0x11F0324C`.
7. Effect kernels slots 0..5 (section 5), unless muted (`B14[290]`). Stage 14 (`c0292f38`, uses `0xC01AD968` and
   `0x11F02A80`) runs at chain position `*(0x11F03254)` (before slot k when k equals it, after slot 5 when it is 6).
8. Post-chain: `c0291e00` (uses `0xC01AD968`, `0x11F02A80`/`0x11F02B00`, `0x11F03254`; posts via `FUN_c01f17e4(10)`), then
   `c0292004` (flag 0, 901 instr) or `c0292780` (flag 1); `c0294520`; `c0294920` (bus + float mailbox + `0x11F03194`);
   `c0293ac0` (uses `0x11F03210`, `0x11F031F0`, `0x11F02A00`); `c0293fc0` (output: writes the transmit ring `0x11F027C0`
   from the same index `0x11F032A8`); `c029484c` / `c0294800` (small, `0x11F02DA8`/`0x11F03278` and `0x11F02E38`/`0x11F03280`);
   `c0294400` (reads a GPIO via `FUN_c0290eb8`, calls `FUN_c02379b0`).
9. Stage 18 (`c0294180`) checks the EDMA PaRAM register `0x01C0400C` (current DMA address) against the active ring
   buffer; when they overlap it calls `c0294a58` (resynchronisation) [V], i.e. overrun detection.

## 7. Output split at the chain tap (Line Selector) [V mechanism, I meaning]

- Stage 14 (`c0292f38`) copies the 16 channel-B samples of the bus (`0x11F02A80` = bus + 0x40) into `0xC01AD968`. It runs at
  chain position P = `*(0x11F03254)` (before slot P; after slot 5 when P = 6).
- Post-chain `c0291e00` copies `0xC01AD968` back into bus channel B, so **channel B (R output) leaves with the signal as it was
  at position P while channel A (L/MONO) carries the whole chain**. With P = 6 both channels are identical. If P is below the
  last slot set in the bitmask returned by `FUN_c01f17e4(10)` (via `c01f18ac`), it also copies the snapshot into
  `0x11F02B00` (channel B of the second buffer `0x11F02AC0`) [V], role [?].
- P is set by `FUN_c022b0c0`, called from patch load (`FUN_c0216a94`) and from `FUN_c0231864(pos)`, which mutes, stores P,
  reloads the chain from the live parameter table (`FUN_c0216a00(0x11F03AF8)`) and unmutes [V]. The patch format stores a
  LineSel slot in PRM2 (`patch_format.md`), so P is most likely the Line Selector position: on the MS-60B+ the R output can
  carry the signal before the line selector (e.g. a clean/DI feed) while L/MONO carries the full chain [I].
- Consistent with the probe measurement: with no Line Selector the R output carried the probe's own channel B tone.

## 8. McASP0, EDMA and block timing [V unless noted]

`FUN_c01ff4e8` (audio start; called from boot `c0221e08` and from the resync path `c0294a70`) programs McASP0 through the
register-base pointer `0xC02963F0` (McASP register offsets per TI SPRUFM1):
- RMASK `0xFFFFFF00` (receive: top 24 bits significant), XMASK `0xFFFFFFFF`.
- RFMT/XFMT `0x000180F0`: 32-bit slots, MSB first, 1-bit data delay (I2S-style). AFSRCTL/AFSXCTL `0x113`: 2-slot TDM,
  word-length frame sync. ACLKRCTL/ACLKXCTL `0xA7`: internal bit clock = AHCLK / 8, synchronous transmit/receive.
  AHCLKRCTL/AHCLKXCTL 0 (external high-frequency clock). RTDM/XTDM 3: slots 0 and 1 active.
- SRCTL3 = SRCTL4 = `0xE` (receive), SRCTL5 = `0xD` (transmit): two ADC data lines (AXR3, AXR4) and one DAC line (AXR5).
- PFUNC `0x0200FFC7`, PDIR `0x1600FFE7`: AXR3-5 and the clock/frame-sync pins are McASP pins, ACLKX and AFSX are outputs (the
  DSP is bit-clock and frame-sync master), AHCLKX is an input (master clock comes from outside; at 32-bit x 2 slots and /8
  that is 512 x fs = 22.5792 MHz for 44.1 kHz [I]). AMUTE and unused AXR pins are GPIO.
- Then the TI-documented start order (high-frequency clocks, bit clocks, serializers, state machines, frame sync), EDMA events
  0 and 1 (McASP0 receive/transmit) enabled through the EDMA3 channel-controller pointer `0xC02963D8`.
- `FUN_c01ff264` sets up the receive ring: PaRAM sets 68-71 (`FUN_c021ff20(0x44..0x47)` + `FUN_c0291858`), source the McASP0 data
  port `0x01D02000`, destinations `0x11F023C0`, `0x11F024C0`, `0x11F025C0`, `0x11F026C0` (4 x 256 B), linked as a ring.
  `FUN_c01ff3a4` does the same for the transmit side (ring at `0x11F027C0`) [I by symmetry].
- Frame = 2 serializers x 2 slots x 32 bit = 16 bytes; a 256-byte buffer = 16 frames = one processing block
  (362.8 us at 44.1 kHz). With a 4-buffer ring, DMA-side buffering is up to 4 blocks [I].

## 8b. Thread wiring: interrupt -> Swi -> Task [V]

1. McASP0 receive DMA (EDMA event 0) completes; the EDMA completion handler dispatches per-channel callbacks from the table
   `0xC0296200` (filled by `FUN_c02200d0(ch, fn)` in `FUN_c01ff4e8`: channel 0 -> `c01ff9f8`, channel 1 -> `c01ffa48`).
2. `c01ff9f8` posts the software interrupt object `0xC028A9F8` (handle in `B14[327]`; `FUN_c022efc0` = Swi_post [I]). That
   static Swi object has function `c0294a20`, priority 15 (`0x0F`), mask `0x8000`.
3. Swi function `c0294a20`: increments the pending-block counter `0x11F03298`; if the posted flag `0x11F0329C` is clear, sets
   it and posts event bit 1 to the event object `0xC028AF0C` (handle `B14[379]`; `FUN_c0220240` = Event_post [I]).
4. Task function `c0294384` (static task object at `0xC02886A0`: stack 0x3000 B at `0xC0110200`): Event_pend(event, 0, 1,
   forever) via stage 17 (`c020a540`), then while the counter is non-zero: overrun check (stage 18); if OK run
   `c02941e0`, stage 20 (`c023a280`) and decrement the counter (stage 19 `c0237280` around the store, likely Hwi/Swi disable)
   [V]; on overrun set `0x11F032A0` = 1 and loop. The posted flag is cleared at `c02943f0`.
5. Resync `c0294a58` (called when the overrun check fails): `c01ff1d8`, `c01ff9b4` (stop), clear the three counters
   (`c02397a0`), `c021eb6c`, then restart McASP/EDMA with `c01ff4e8`.

So processing is decoupled from the interrupt: the Swi only counts blocks, and the task processes every pending block
before sleeping again.

## 8c. Codec control: no control port, pin-configured [V for SPI/I2C census, I for the codec]

- Peripheral base pointers in initialized data: McASP0, EDMA3, PSC0/1, PLL0, SYSCFG, GPIO, TIMER0/1, USB0, SPI0
  (`0x11F03E94`), SPI1 (`0x11F03E98`). No I2C controller base appears anywhere (data or code), so nothing uses I2C.
- SPI driver: `FUN_c0206948` (init; per-device table at `0x11F03E9C + dev*0x14` = {enabled, mode, ..., clock Hz}; devices
  0-3 = SPI0 CS0-3, 4-7 = SPI1 CS0-3; SPI0 DMA on EDMA channels 14/15) and `FUN_c02901ec` (transfer: tx, rx, len, dev, dma;
  DMA bounce buffer `0xC8FB5000`). Enabled devices and their only callers:
  - dev 0 (SPI0 CS0, 1 MHz, mode 2): `FUN_c0234da0`, a 3-byte read returning a 10-bit value `(b2 >> 6) | (b1 << 2)`, chip
    select by GPIO (`c0290ea8`): the battery-voltage ADC (same read as the bootloader's).
  - dev 4 (SPI1 CS0, 3 MHz, mode 3): `FUN_c028eeec(dc, byte)` / `FUN_c028ef98`, with a data/command GPIO (`c0290e70`) and
    GPIO chip select (`c0290e84`), called from the display code: the LCD controller (ST75256).
  - dev 5 (SPI1 CS1, 23.25 MHz, mode 3): the flash driver `c020c800`-`c020ca24`.
- So no SPI or I2C device is left for the codec: it has no software control interface and is configured by its mode pins
  (format must match the McASP setup: 24-bit data in 32-bit I2S-style slots, 2 ADC lines, 1 DAC line) [I].
- Codec bring-up is done with GPIO only (boot `FUN_c0221d10`): pins 62 and 76 high early (power enables [I]); audio start
  `FUN_c01ff4e8` (McASP clocks running); 10 ms delay; `FUN_c0225cd8(0, 1)` = GPIO 48 high (codec reset / power-down
  released [I]); `FUN_c0225cac(1)` = GPIO 49 high (analog output enable / mute release [I]). Power-off `FUN_c0233dec`
  reverses it: master-gain mute (`c0238b00`), 18 ms, GPIO 49 low, GPIO 48 low, then GPIO 77 high (power latch release [I]).
- `FUN_c022a2cc`: when input GPIO 88 reads 1 it drives GPIO 65 and GPIO 55 high and initialises `FUN_c0237920` [V]; role [?]
  (likely a board-variant or accessory path).

## 9. Input analysis filters and other stages [I]

- `FUN_c0236900` (boot) copies a 16-float per-model set from `0xC026ED98 + 0x40 * is_bass_model()` to `0x11F02F50` and clears
  state at `0x11F02F90` (0x114 B) and `0x11F030A4` (0x34 B). MS-60B+ set: DC blocker pole 0.999869, one-pole pair
  0.00853/0.99147, one 2nd-order low-pass around 400 Hz (b0 0.000792, a1 1.95931, a2 -0.96011), second biquad = identity,
  0.8. MS-50G+ set: two cascaded low-passes around 1.1 kHz. These coefficients are used by stages 8/10/11 (`c0293230`,
  `c0292f80`, `c0293800`, which also use 1/256 = `0x3B800000` and the mono input buffer `0x11F02BC0`), so the most likely role
  is the tuner / signal-detect analysis path, low-passed per instrument [I].
- Stage 8 is also where the mono input buffer `0x11F02BC0` (ctx word 0, read by stock N_GATE/ZNR "GTRIN" detection) is filled [I].
- The SDRAM buffers `0xC01ABFB8` (used by the output stage `c0293fc0` and the MS-70CDR+ input stage) and `0xC01AD058`
  (MS-70CDR+ stage 9) are probably the USB-audio exchange buffers [I]; the USB side was not traced.

## 9b. Stage roles decoded in the second pass

| Stage / function | Role | Basis |
|---|---|---|
| 7 `c0293d60` (src, dst) | Q31 integer -> float: `dst[i] = src[i] * 2^-31` (constant `3 << 28` = `0x30000000`) | [V] |
| 5 `c0293f30` | input gain x1.5488 (+3.80 dB, double `0x3FF8C7E28240B780`) on the mono input in bus channel A; writes the result to bus A, bus B (mono -> stereo), the detection buffer `0x11F02BC0` (ctx word 0, "GTRIN") and the copy `0x11F02B40` | [V] |
| `c0294520` (post-chain) | output gain x0.6457 (-3.80 dB, double `0x3FE4A9419637021E`) on bus A, bus B and channel A of the second buffer `0x11F02AC0`: undoes stage 5's +3.8 dB, i.e. effects see the input 3.8 dB hotter than unity | [V] |
| `c0293ac0` | filter pass over the bus with 8 coefficients copied at boot from `0xC0274680` to `0x11F031F0` (state `0x11F03210`): read as a first-order DC blocker (b0/b1 +/-0.9999928, pole 0.9999858, about 0.1 Hz) plus a first-order high shelf (b0 2.1819, b1 -1.4083, pole 0.2264: unity at DC, about +9.3 dB at Nyquist), with clamps at +/-1.0 | [V] coefficients and use, [I] interpretation; fixed at boot, so not switched by the OUTPUT setting |
| `c029484c`, `c0294800` | block-synchronous bulk-copy mailboxes: copy `count` words from staging buffers `0x11F02DA8` (0x8C B) / `0x11F02E38` to the destination pointer at `0x11F03278` / `0x11F03280`, then clear the request (initialised by `c022e5d8` / `c022e5a4`); lets the task side update tables atomically between blocks | [V] |
| 1, 2 | parameter mailboxes (section 6) | [V] |
| 6 `c02948a0` | clamp to +/-0.99998 | [V] |

## 9c. Further stages [V mechanism, I meaning]

- `c0294920` (post-chain): for each of the 16 samples, stores the next value of a per-sample ramp stream (`0x11F03140`, 16
  floats, ctx word 8) into the variable whose address is at `0x11F03180` (ctx word 7), and multiplies bus A and B by the gain
  at `0x11F03194`. This is where the ctx +12 ramp service is advanced sample by sample and a smoothed output gain is applied;
  most likely the patch level [I]. `c02949a0` is a variant of the same loop.
- `c0294400` (last stage of every block): samples GPIO 83 (`c0290eb8`) and pins 42, 24, 18, 28, 4, 1 (`c02379b0`), stores
  them in `0xC0296348` and compares with the previous set at `0xC0296338`: block-rate (about 2.76 kHz) scanning of
  footswitch/encoder inputs, so encoder quadrature is sampled in the audio task [I].
- Stages 8 (`c0293230`), 10 (`c0292f80`), 11 (`c0293800`) and the post-chain `c0292004` / `c0292780` are long (400-900
  instructions) and use the per-model analysis coefficients (`0x11F02F50`), the detection buffer `0x11F02BC0`, the
  -1.0/1/256 constants and the float/int mailboxes; their exact functions (tuner pitch analysis, signal detect, looper/rhythm
  mixing) were not decoded [?].
- USB audio: the SDRAM buffers `0xC01AD0D8`-`0xC01AD258`, `0xC01AE068`/`0xC01AE078` and `0xC01ABFB8` are handled by
  `FUN_c021e8cc` / `FUN_c021e96c` (reached only through function pointers; Q31 conversion, master gain `0x11F0320C`, clamp
  stage 6 with state `0x11F03260`) and by the output stage `c0293fc0`; these are the probable USB-audio in/out paths, but the
  USB driver side (USB0 base pointer at `0xC02754C4`) was not traced [?].

## 9d. Third pass: output stage, 4-channel input, USB-audio unit, tempo

Corrections from the other analyses (REPORT.md section 14): stage 11 (`c0293800`) is the tuner front end (notes/tuner.md);
`c01e3244` / `c01e26a0` are the kernels of the built-in MONO-LP / STEREO-LP looper (dormant on the MS-60B+), not DMA
converters as section 2 says; each slot k owns a 4.0 s float delay region at `0xC0378000 + k * 0xAC440` (measured live).

- Output stage `c0293fc0` [V]: takes 16 Q31 samples each from `0x11F029C0` (left) and `0x11F02A00` (right), inverts them
  (`SMPY32` by Q31 -1.0, saturating add of -1), interleaves them into the transmit ring `0x11F027C0 + idx * 128` (4 x 128 B =
  16 frames x 2 DAC slots x 32 bit, index `0x11F032A4`). So the two input conversion buffers are reused as the output
  integer buffers later in the block, and the DAC carries two channels (L/MONO and R).
- Stage 4 `c0294044` (MS-70CDR+ path) [V]: copies all four receive slots of each frame to SDRAM `0xC01ABFB8` (+0x40, +0x80,
  +0xC0): a 4-channel input path on that model, not USB.
- USB-audio streaming unit `c021e7ac`-`c021e96c` [V code, I meaning]: `c021d9f4(0 / 1)` returns per-interface state;
  `c021e880` hands the 16-word buffer `0xC01AD258` to `FUN_c01fb2ec` (most likely the isochronous endpoint write);
  `c021e8cc` builds that buffer from the float stereo buffer `0xC01AD158` (clamp +/-0.99998 with state `0xC01AE078`, Q31
  conversion, multiply by the master gain `0x11F0320C`); `c021e96c` converts the incoming buffer `0xC01AD0D8` (Q31 -> float,
  clamp with state `0xC01AE068`). Both use a second three-entry converter table at `0xC02753EC` (0 = float->Q31 clamp
  `c0293d90`, 1 = clamp `c02948a0`, 2 = Q31->float `c0293d60`) through the dispatcher `c021eba8`. So host playback arrives as
  Q31 in `0xC01AD0D8` and the record send leaves from `0xC01AD158` after the master gain [I]. How these buffers are filled
  from / mixed into the audio-task buffers, where RECORDING GAIN (settings field 8) and MONITOR BALANCE are applied, and the
  caller of `c021e8cc` / `c021e96c` (no code or data reference found; probably a USB Swi/callback table) are [?].
- Tempo (details in notes/rhythm.md sections 9-10) [V]: note table `0xC02672E0` (71 entries: 1/16, 1/8 triplet, dotted
  1/16, 1/8, 1/4 triplet, dotted 1/8, x1, x1.5, x2 ... x64); ctx+132 / ctx+136 return the note length in 1/100 ms or samples
  and halve it until it fits the limit the effect passes (the host itself does not enforce the 4 s slot region); incoming
  `64 20 00 64 02 <value>` reaches the tempo setter `FUN_c02242a4` with no range check on that path.
- Still not decoded: stages 8 (`c0293230`), 10 (`c0292f80`), 12/13 (`c0291f50`/`c0291e8c`) and `c0292004`/`c0292780` (their
  constants overlap with the tuner front end, the output filter and the float mailbox; stage 12/13 move data between the bus
  and the second buffer `0x11F02AC0` under a ramped value at `0x11F0324C`), and which signal the `c0293ac0` filter
  (DC block + high shelf) is applied to (it reads bus A and B; its destination was not followed).

## 10. Coverage and remaining unknowns

Confirmed [V]:
- Thread wiring: McASP0 receive EDMA completion -> callback `c01ff9f8` -> Swi `0xC028A9F8` (`c0294a20`, priority 15) ->
  Event `0xC028AF0C` -> Task `c0294384` (0x3000-B stack) -> per-block routine `c02941e0`; overrun check and resync path.
- The per-block pipeline and its 21-entry stage table; effect kernels run slots 0..5 in order with A4 = instance record, B4 =
  ctx, skipped while muted.
- McASP0 setup (32-bit 2-slot TDM, 24-bit receive mask, AXR3/AXR4 receive, AXR5 transmit, DSP clock master, external master
  clock), EDMA rings of 4 x 256 B, 16-frame blocks.
- Gain staging: +3.80 dB input gain (stage 5) and the matching -3.80 dB output trim (`c0294520`); per-sample smoothed output
  gain (`c0294920`); output clamp +/-0.99998; master mute ramp `0x11F0320C`.
- Mono input duplicated to both bus channels; R output = signal at the chain tap position P, L = full chain.
- SPI census: battery ADC (SPI0 CS0), LCD (SPI1 CS0), flash (SPI1 CS1); no I2C in use; codec bring-up by GPIO only.
- Model selection by name with a 3-pin hardware ID check; per-model analysis filter coefficients.
- Block-synchronous parameter and bulk-copy mailboxes.

Inferred [I]: the codec is pin-configured (no control port); GPIO 48 = codec reset release, GPIO 49 = output enable;
master clock 512 x fs; the analysis filters feed the tuner/signal detect; `c0293ac0` = fixed DC block + high shelf;
`c0294920` = patch level; `c0294400` = footswitch/encoder scanning; USB-audio buffers.

Unknown [?] (after the third pass): USB-audio mixing into the output and the record-send point, RECORDING GAIN /
MONITOR BALANCE application, the caller of the USB converters; codec part number; the exact work of stages 8, 10, 11, 12/13 and `c0292004`/`c0292780` (tuner, detection,
looper/rhythm); which signal the high shelf in `c0293ac0` applies to; the USB-audio driver and its levels; any per-OUTPUT-
setting EQ (none found in the audio task: the only filter coefficients loaded there are fixed at boot or per model).

Disassembly of the hidden section: `work/x2/s291e.dis` (`mkelf.py main_img.bin x2/s291e.o 0xC01C7838 0xca5c8 0x2c80` + dis6x).
The other uncovered sections `0xC0297600` (0x2F68, 908 undecodable words, mostly data) and `0xC0287960` (SYS/BIOS static
objects, e.g. the audio Task object at `0xC02886A0`) were not analysed further.
