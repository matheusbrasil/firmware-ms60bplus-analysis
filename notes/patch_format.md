# MS-60B+ patch format and patch storage

Sources: 100 patch dumps (`duke-di/pedal-backup-2026-11-25-v113-pre/PATCH_*.ZPTC`), the current patch
(`pedal-session-2026-11-25-v113-pre/CURRENT.ZPTC`), the 8 MB flash dump `work/pedal/flash_a.bin`
(read the same morning), the 99 stock/DIY `.ZD2` files, and the main firmware decompile.
Tags: [V] checked against data or code, [I] inferred, [?] unknown.
Tools: `tools/ptcf_parse.py` (patch parser), `tools/ptcf_bank.py` (settings-bank walker).
Per-patch listing: `notes/patch_list.txt`.

## 1. Patch container (PTCF), 848-byte record

All values little-endian. Checked on all 101 files: same chunk sequence, no unknown effect IDs, no
parameter above its maximum, header ID list always equal to the EDTB order. [V]

| Offset | Size | Field |
|---|---|---|
| 0x00 | 4 | `PTCF` |
| 0x04 | 4 | used length (header + chunks); bytes after it are stale leftovers and must be ignored [V] |
| 0x08 | 4 | version, always 2 [V] |
| 0x0C | 4 | number of effects 1..6 [V] |
| 0x10 | 4 | target, always 0x00080000 = MS-60B+ [V] |
| 0x14 | 6 | always zero [V] |
| 0x1A | 10 | short name; in 6 patches it is an older name than NAME, so the pedal does not always refresh it [V]/[I] |
| 0x24 | 4 x n | effect IDs in slot order [V] |
| then | | chunks `TXJ1`, `TXE1`, `EDTB`, `PRM2`, `NAME`, each tag + u32 length + payload [V] |

- TXJ1 / TXE1: Japanese (Shift-JIS) / English description, NUL-terminated. [V]
- NAME: 32 bytes, 28 ASCII + 4 zero. [V]
- An empty patch ("Empty") has one slot with ID 0. [V]

### EDTB: 24 bytes per slot [V]
Read the 24 bytes as one little-endian 192-bit integer v:
- bit 0: enabled
- bits 1..29: effect ID (e.g. 0x04000040 = Clear DRV)
- from bit 30: parameters 2..20 with widths 12,12,12,12,12,8,8,8,12,8,8,8,12,8,8,8,1,1,1 (zoom-explorer's list), then 3 zero bits.

Parameters map in order to the effect's parameter table (record 2 onward) in the `.ZD2` DATA ELF (56-byte
records: name, max, default; first record "OnOff"). All 101 files stay within each parameter's maximum,
and unused positions are zero. [V]

### PRM2: 32 bytes
| Byte(s) | Meaning | Basis |
|---|---|---|
| 10 bits 2-3 | always set (0x0C) | [?] |
| 10 bits 5-7 | edit (selected) slot 0..5 | [V] matches zoom-explorer; values 0-4 seen |
| 11-12 | up to four 4-bit entries = 2 x slot number of the slots after the edit slot, e.g. n=6, edit 0 -> 2,4,6,8; edit 1 -> 4,6,8,A; edit 3, n=4 -> none | [I] fits every patch checked |
| 13 bit 3 | set in 2 patches (088, 089) only | [?] |
| 20 (bits 1-6) | amp-model slot: bit k+1 set when slot k holds a BASS AMP (group 5) | [V] 100/100 patches |
| 22 bit 7 / 23 bit 0.. | LineSel slot, one-hot starting at byte 22 bit 7 (slot 0 -> 0x80 in byte 22, slot 1 -> 0x01 in byte 23) | [V] 4 patches |
| 30-31 | u16 = tempo x 16 (BPM 75..203 seen; low 4 bits always 0) | [V] |
| other bytes | always zero in this set | [?] |

## 2. Where patches live in flash

### Factory presets [V]
The per-model data area holds the factory image of all 100 patches at `0x32A00 + (n-1) x 0x350`.
68 of the 100 saved patches are still identical to it (marked F in patch_list.txt). This is presumably
what FACTORY RESET restores. [I]

### Settings store: EEPROM emulation in two banks [V]
Bank table in the firmware at c028BAF0: bank A = {0x14A000, 0x53000}, bank B = {0x19D000, 0x53000}.
Variable-size table at c02970D8: 104 variables (0x68), ids 0-99 = patches (0x350 = 848 bytes each),
then 24, 4, 4 and 300 bytes. Code: append FUN_c01ebfac, compaction FUN_c01ec064, mount FUN_c01ec4e4.

Bank header (36 bytes):
| Offset | Content |
|---|---|
| +0x00 | 12 x 0xAA: formatted marker |
| +0x0C | 8 zero bytes (required by mount) |
| +0x14 | 8 bytes: zero = bank holds data |
| +0x1C | 8 bytes: still 0xFF = bank not retired; written to zero when compaction moves away |
| +0x24 | first directory entry |

Directory entry, 24 bytes, growing upward from +0x24:
`[7FFFFFFF, var id, data address, BFFFFFFF, DFFFFFFF, status 00000000]`.
Write order in code: word 0, id, address, BFFFFFFF, then the data, then DFFFFFFF, then the status word.
Each step only clears bits, so a write torn partway leaves a recognisably incomplete entry. [V] order; [I] that mount skips such entries.
Data grows downward from the bank end, each record rounded up to 4 bytes. [V]
The current value of a variable is the data of its last directory entry. [V]

Compaction (FUN_c01ec064): when a bank fills, the newest copy of each of the 104 variables is copied to
the other bank, the old bank's +0x1C is cleared, the old bank is erased and re-marked with 0xAA. The
active-bank index is kept in RAM at 11F03FF8. [V] code; [I] trigger condition.

State of this pedal (flash_a.bin):
- Bank B active. Bank A is formatted but empty: 0xAA marker and zeros at +0x0C, +0x14 still erased,
  everything else 0xFF. That is exactly the state the compaction code leaves a retired bank in. [V]
- 594 directory entries, ending at 0x1A07D4; newest data at 0x1CB7AC; about 172 KB free between them. [V]
- Newest copy of ids 0-99 equals PATCH_001..100 over the used length, 100/100. [V]
  Bytes after each patch's used length differ between flash and dump (stale leftovers on both sides). [V]
- id 101 (4 bytes) rewritten 416 times, current value 96 = most likely the selected patch number
  (patch 97, "Empty", which is the current patch). [I]
- id 100 (24 bytes, 3 copies): global settings [?]. id 102 (4 bytes): never written. id 103 (300 bytes): all zero.
- Patches 87-95 have several copies (87: 17, 88: 10, 89: 4, 90: 2, 91: 5, 92: 8, 93: 18, 94: 3, 95: 16);
  all other patches exactly one. [V]

## 3. Non-stock effects in saved patches [V]
None. Every effect ID in the 100 saved patches and the current patch is a stock MS-60B+ effect
present in the pedal's effect files. Duke DI (0x0400A001) does not appear in any saved patch,
and the current patch is the empty patch 97.

## 4. Open points
- PRM2 bytes 10 bits 2-3, byte 13 bit 3, and the always-zero bytes. [?]
- Meaning of the 24-byte global-settings variable (id 100) and the unused id 102. [?]
- Exact compaction trigger and mount fallback when both banks look valid. [?]
