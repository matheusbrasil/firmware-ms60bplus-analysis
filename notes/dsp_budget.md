# DSP load: declared number vs processor cycles

Static estimate only; no pedal was touched. Per-effect numbers: `dsp_budget_table.txt`; fit output: `dsp_fit.out`.
Tools: `tools/dsp_est.py` (one kernel), `tools/dsp_all.py` (all effects), `tools/dsp_fit.py` (fit).

## Method

- Extracted the DATA ELF of all 99 `.ZD2` files from the pedal and disassembled them with TI `dis6x`.
- Audio kernel located exactly, not by name: parameter record 1 holds `*_init` at offset 0x1C and the audio function at 0x20, both filled by `R_C6000_ABS32` relocations. The kernel is the relocation 4 bytes after the one pointing at `_init`. (Several effects export the kernel under another name, e.g. BASS_BB's `BASSPREAMP_Bass_BB` is a tail-call stub into `Fx_DRV_Stomp_KawaOD_Bass`; unconditional branches out of a function are treated as calls.)
- Cycles per 16-sample call = execute packets + NOP/BNOP stall cycles; loops = trip count x body (nested); SPLOOP = trip count x ii + one body; internal calls add the callee's estimate.
- Trip counts: a constant is accepted only if the loop decrements its predicate register (or compares against a constant) and the counter's last write before the loop is an `MVK` of 1..256; SPLOOP counts come from the `MVC ... ILC` source if it is an `MVK`. Otherwise the loop is assumed to run 16 times (once per sample) and flagged `trip?` / `sploop-trip?`.
- Calls through registers (host helpers in the context table, e.g. log/exp, ramp, get_param) are counted (`host` column) but not costed.

## Limits

- Memory stalls (cache misses, SDRAM) are not modelled; neither are interrupts.
- Forward branches are not followed: both arms of an if/else are counted, so conditional code is over-counted.
- Compiler loop versioning (two copies of the same loop, one chosen at run time) is summed, not alternated. Duke has this (see below); some stock outliers probably do too.
- Only 2 of 97 kernels resolve every trip count with no host calls; 95 carry at least one assumed 16-trip loop. The result is a population estimate, not a per-effect measurement.

## Result: declared load vs cycles

| Set | n | Spearman | Pearson | cycles per load unit, median (IQR) |
|---|---|---|---|---|
| all stock kernels | 97 | 0.83 | 0.43 | 230 (176..358) |
| class 0 (normal effects) | 83 | 0.77 | 0.36 | 223 (164..372) |
| class 0x80 (bass amps) | 11 | 0.35 | 0.28 | 275 (230..312) |
| static code size instead of loop-weighted cycles | 97 | 0.57 | 0.67 | - |

- The declared load tracks estimated cost well by rank (0.83): bigger declared loads really are heavier kernels. Pearson is low because a handful of wild estimates (unresolved trip counts) dominate a linear fit; the ratio median is the robust number.
- Working relationship: **1 load unit ~ 230 cycles per 16-sample call** (middle half of effects 176..358; trimming the outer 20% gives median 230, mean 251).
- **The 270 budget ~ 62,000 cycles per call** (IQR 47,000..97,000). One 16-sample block at 44.1 kHz on a 372 MHz C674x is 134,966 cycles, so the effect chain gets **about 46% of the CPU** (IQR 35..72%), the rest presumably going to the firmware's own audio path, USB audio, UI and tasks. The 372 MHz figure is itself inferred (24 MHz crystal assumption, REPORT.md section 3).
- Outliers (outside p10..p90 of the ratio), with likely causes:
  - very low ratio: BSTDSYN (206 cycles for load 131: kernel is mostly host calls, 9 per call, uncosted), LMT1176 / BLACKOPT / OPTCOMP (32-48 host calls each, uncosted), AIR5G, simple EQs (SPLITTER, LOW_EQ, HIGH_EQ, BA_PEQ; probably declared with a fixed minimum).
  - very high ratio: AC370_1U (408k) and CRNTRI5G (100k) - almost certainly a mis-read trip count or versioned loops; B_DETUNE, B_PITCH, SPLOPR (288-512 uncosted host calls plus delay-line loops), DUADLY_M, DEFRET, MB_COMP, VOODOO_B.

## Duke DI v1.13

- Kernel `Fx_SFX_DukeDI` at 0x0 (symbols from the unstripped linked ELF `MBDUKE.out`, whose 6,103 code words are identical to the release file).
- Raw estimate 26,431 cycles, but the compiler emitted two versions of the per-sample loop (858 and 770 cycles per iteration) and a branch at 0x640 selects one. Corrected: **~14,100 cycles per call** for the heavier version (~12,700 for the other), no host calls, ~10.5% of a block.
- At 230 cycles per unit that is a load of **~61** (IQR-based range 39..80). **The declared 128 is conservative by roughly a factor of two.** Lowering it would let heavier effects share a chain, but only after a real measurement (below); the static model ignores stalls, and Duke's table lookups and 4x oversampling are exactly the kind of code where stalls add up.
- `MBFETCMP` (load 30, also in the MB prefix) is another stripped custom build; it was excluded from the fit like MBDUKE.

## On-pedal measurement: what the firmware offers

- The main firmware contains TI's time-stamp-counter helpers: `c0239da0` writes `TSCL` (starts the counter) and `c0239dc0` reads it; `c022a920` stores a `TSCL` read into a caller's variable, next to getters returning another time base and a constant 1,000,000.
- `c0239da0` is referenced only from a SYS/BIOS function table at `c0274058` (most likely the timestamp provider); `c022a920` has no visible caller. No code was found that measures or displays audio or CPU load, and there are no load/CPU strings. **There is no built-in way to read DSP load from the pedal.**
- Feasible method: a probe effect. Reading `TSCL` is a single `MVC TSCL,Bx` instruction (no call, allowed in a SAFE-DSP kernel); writing `TSCL` once starts the counter if the firmware has not. A probe kernel can time a copy of the kernel under test (or its own busy loop) and encode the cycle count into the audio it outputs, e.g. as a DC level or pulse train on one channel, which can be recorded over the pedal's USB audio and decoded on the PC. A cruder alternative is a burner effect with an adjustable busy loop, raised until audio breaks, to find the real per-block headroom. Either needs a custom effect and an install, so it is a separate, user-approved step.
