# Effect host interface in MS-60B+ firmware 1.20 (main image)

Static analysis of `main_img.bin` (fw_clean.c / code.dis / fw.lst). Tags: [V] read from code, [I] inferred, [?] open.
Compared against the StompHacks ABI (docs/zd2-abi.md, sh_params.h) that Duke DI v1.13 uses.

## 1. Per-slot structures

| Address | Size | Content | Basis |
|---|---|---|---|
| `0xC01AC958 + s*0x24` | 36 B | descriptor handed to the effect's `Dll_*` entry by the loader `FUN_c01cb9cc`; entry writes +0 count, +4 param table, +0xC image info; loader zeroes +0x10..+0x20 first | [V] |
| `0xC01ADE98 + s*4` | 4 B | entry point per slot (built-ins `c0238a74`, `c0238a20`) | [V] |
| `0x11F02C00 + k*0x18` | 6 words | instance record passed as A4 to every handler and kernel (`FUN_c0211ab8(k)`) | [V] |
| `0x11F03AF8 + s*0x54` | 21 words | live parameter values of slot s (+4 = effect id) | [V] |
| `0x11F03FD8 + s*4` | 4 B | audio-kernel pointer per slot; placeholder `c0238aa8`/`c0238aa0` | [V] writers only |

Instance record, built once at boot by `FUN_c02118c0` [V]:

| Word | Value | Meaning |
|---|---|---|
| [0] | slot index k | the "host parameter object" is just the slot number |
| [1] | `0x11F00000 + k*0x348` | coefficient buffer, **840 B** (210 floats), on-chip L1D RAM |
| [2] | `0x11F01400 + k*0x2A0` | state buffer, **672 B**, on-chip L1D RAM |
| [3] | `0xC02758A8 + k*12` | 12-byte per-slot record [?] |
| [4] | `0xC028B940 + k*4` | pointer to a per-slot word (zero at boot) [?] |
| [5] | `0xC0275900 + k*0x3010` | 12,304-B SDRAM buffer (delay memory) [I] |

Both on-chip buffers are zeroed by `FUN_c0231220` **at boot only** (memset 0x348 and 0x2A0). Nothing in the effect-change path clears [1] or [2]; zeroing is the effect `_init`'s job. [V]

## 2. Parameter records and handlers

`FUN_c01cd760(s, n)` = `desc.param_table + n*0x38`: 56-byte record n [V]. Fields used by the host:
- `+0x1C` handler, called as `handler(instance, ctx)` [V]. Record 0 = OnOff → `_onf`; record 1 = effect type → `_init`; records 2.. → `_<Param>_edit`.
- `+0x20` (record 1 only) audio kernel pointer, copied into `0x11F03FD8[s]` (`FUN_c02312a8`, `FUN_c01f8b00`) [V]. Matches 160_COMP: record 1 has +0x1C = 0x9A0 (`_init`), +0x20 = 0 (`Fx_DYN_160_Comp` at .text+0).

Edit dispatch `FUN_c0204a7c(slot, idx, value, notify)` [V]: stores `value` at `0x11F03AF8 + slot*0x54 + idx*4`, returns early for idx 1, then (if notify and the slot bit in `0xC0295C14` is clear) calls `record[idx]+0x1C(instance, ctx)`. **No bypass test**: edit handlers run while bypassed (matches StompHacks).

On/off: `FUN_c01f8e60` calls record 0 `+0x1C` for every unmasked slot [V]. Default on/off handlers when an effect supplies none: `FUN_c02339a8` = `ramp(coeff_base, 1.0f, 705.6f)` [V]; `FUN_c0233960` = ramp toward 0 at 705.6 (destination operand decodes ambiguously, likely coeff[0]) [I]. So **coeff[0] is the bypass crossfade**, ramped at 705.6 — as StompHacks and Duke assume. coeff[1] role not seen [?].

Descriptor handler block (`FUN_c01cd940(s)` = desc+0x10) [V]: +0x10 called `(inst, flag, ctx)` (`FUN_c01f8828`); +0x14 per-slot pass with default `FUN_c0233960` (`FUN_c01f8720`); +0x18 on patch change (`FUN_c01f9020`); +0x1C periodic task call, skipped while the slot holds the placeholder kernel (`c0231954` loop); +0x20 `(inst, val, ctx)` (`FUN_c01f8990`). Who fills +0x10..+0x20 was not found (loader zeroes them; `Dll_160_Comp` does not write them) [?].

## 3. Effect insertion order (`FUN_c01f8c94`) [V]

1. `FUN_c0291a20(inst)`: reset the slot's 8 timer-hook entries (`0xC01ABA58`, `0xC01ABB78`, `0xC01AD8D8`).
2. Set the "edit" flag (`0xC029640C |= 2`) and `FUN_c022a0d0` (sets `0xC02758FC = 1`, which makes the ramp/smooth services return without acting).
3. `FUN_c0291d00`: kernel pointer := placeholder `c0238aa8`.
4. `FUN_c01eb5b0`: store default parameter values (no handler calls).
5. **`_init(instance, ctx)`** with the placeholder kernel still installed.
6. Re-run on/off and edit handlers for the chain (`FUN_c01f886c`, `FUN_c01f89d4`).
7. `FUN_c01f8b00`: install the real kernel; `FUN_c022a0b8` (flag back to 0).
8. **`_init` again**, now with the real kernel installed and audio running.

So on this path the kernel never runs before the first `_init` [V]. The second `_init` runs while the kernel is live [V]; audio is not actually stopped (the `0xC02758FC` flag only gates the smoothing services) [V]. Patch-load and preload paths (`FUN_c0216a00`, `FUN_c0207cb4`) were not traced end to end [?].

## 4. ctx (base `0x11F02CA8`, filled by `FUN_c0211ad8`; getter `FUN_c0211e50`) [V]

| Word | Byte | Value | Meaning |
|---|---|---|---|
| 0 | +0 | `0x11F02BC0` | input buffer, 0x40 B = 16 mono floats [V size] |
| 1 | +4 | `0x11F02A40` | effect bus, 0x80 B = 16 frames × 2 ch [V size] |
| 2 | +8 | `0x11F02AC0` | second 0x80-B buffer (output/aux) [I] |
| 3 | +12 | `FUN_c0229fd0` | ramp(dest, target, rate) [V use: default on/off] |
| 4 | +16 | `FUN_c0229f40` | smooth/set float: posts {dest,target,rate} to a mailbox at `0x11F03184` and **blocks with Task_sleep(1)** until the audio side clears `0x11F031EC` [V] |
| 5 | +20 | `FUN_c022ff8c` | integer counterpart of 3 [I] |
| 6 | +24 | `FUN_c022ff00` | integer set, same blocking mailbox (`0x11F031E4`/`0x11F0325C`) [V] |
| 7–10 | +28..+40 | `0x11F03180`, `0x11F03140`, `0x11F031D8`, `0x11F03198` | firmware mailbox/queue blocks; word 8 is what StompHacks calls LEGACY_IN — it is live firmware state, not an input [I] |
| 11–20 | +44..+80 | `c022e524`, `c022e4c0`, `c0214f00`, `c0214d00`, `c0214b80`.. | not identified [?] |
| 21 | +84 | `FUN_c0291a20` | reset per-slot timer hooks [V] |
| 22–29 | +88..+116 | data pointers `c0215088`.. | tables [?] |
| 30–39 | +120..+156 | `c021a880`, `c021a660`, `c0212620`, `c02339ec`, `c0291438`.. | not identified [?] |
| 40 | +160 | `0xC01E8918` | get_param(slot, idx) = word idx of `0x11F03AF8 + slot*0x54` (raw int) [V] |
| 41 | +164 | `FUN_c01f886c` | re-run on/off logic for the chain [V] |
| 42 | +168 | `0xC01EE220` | [?] |
| 43 | +172 | `FUN_c0235b60` | memcpy [V] |
| 44 | +176 | `FUN_c0233340` | memset [V] |
| 45–46 | +180/+184 | `c022d1c8`, `c022a9c0` | atanf / atan2f (π/2, −1/3, 0.2 series) [I] |
| 47, 55, 58 | +188/+220/+232 | `c02306e0`, `c0230800`, `c0230934` | cos/exp-range/sin family (1/π, 1/6 series; ±87.3/88.0 limits) [I] |
| 48, 56, 57, 59, 60 | | `c0237f20`, `c0237f80`, `c0236980`, `c0235c00`, `c0239a60` | [?] |
| 49–51 | +196..+204 | `c022d660`, `c022d480`, `c022d32c` | exp/pow family (ln2, ln10, 88.72) [I] |
| 52–54 | +208..+216 | `c022dac0`, `c022d900`, `c022d7a0` | log family (x−x²/2+x³/3 series); **word 54 = log10f** fits 160_COMP's `20*f(x)` [I] |
| 61 | +244 | `FUN_c02003e0` | uses 44100, π, 20, 10: sample-rate-aware coefficient/dB helper [I] |
| 62 | +248 | `0xC0293400` | table [?] |
| 63 | +252 | 0 | end |

StompHacks' offsets for ramp (+12), smooth (+16), get_param (+160), memcpy (+172), memset (+176) are all **confirmed**.

## 5. Not found

The code that reads `0x11F03FD8[s]` and calls the kernels each block was not located [?]. Every reference to that address in C code is a write. `FUN_c01e26a0` / `FUN_c01e3244` (DMA side: fill the bus, clamp it to ±1.0, post events `1/2/4`) and the event task `FUN_c0236500` were checked and do not call kernels. The runner is probably hand-written assembly or reaches the table through an address computed in a way the constant scan misses. Consequently the run order of slots and the exact registers passed (A4 = instance, B4 = ctx per StompHacks and the stock kernels) are not independently confirmed here.

## 6. Consequences for Duke DI v1.13

- **State size**: the firmware gives every slot a fixed 672-byte state buffer; the 192-byte figure is not a firmware limit [V]. Duke's 188 bytes (guard at byte 188–191) is well inside. Not derived from the effect.
- **Guard word**: the firmware writes no guard; Duke's `_init` (scaffold) does. State is not cleared between effects, so an older effect's bytes stay in the slot until `_init` runs. On the insertion path the kernel is only installed after the first `_init`, so the guard check is a belt-and-braces measure there [V]; other paths [?].
- **Second `_init` while live**: `_init` runs again after the kernel is installed and audio keeps running, so the kernel may see state being re-zeroed mid-block. Zeroed state is benign for Duke's filters; v1.13's non-finite recovery and NaN-safe clamp cover the rest [I].
- **Never call ctx services from the kernel**: smooth (+16) and the integer set (+24) block in Task_sleep and must only be used from `_init`/edit/on-off handlers [V]. Duke's kernel makes no calls (audited).
- **Coefficients**: Duke reads coeff[0] (bypass fade) and coeff[5..9] (params); the coefficient buffer is 840 B, so no overlap risk [V].
- **Bypass**: edit handlers fire while bypassed [V]; Duke keeps processing at fade 0 (exact dry), consistent.

## Outside scope, noted only

`FUN_c01d0f30` writes a 32-bit value into a slot's coefficient buffer at an index assembled from MIDI bytes, with no bounds check (called from `c01d0fcc`).
