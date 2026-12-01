# MS-60B+ recovery path: updater sequence, bootloader commands, flag semantics

Static analysis of `ZOOM_MS-60B Plus_System_v1.20_Updater.exe` (x86, capstone; helper `tools/rec_x86.py`),
the bootloader dumped from the pedal (`pedal/boot_clean.c`, `pedal/boot.lst`) and the main firmware (`fw_clean.c`, `fw.lst`).
No device was contacted for this note. Tags: [V] read in code, [D] observed on the device earlier, [I] inferred, [?] unknown.

## 1. Official updater sequence

### Message templates [V]
Built from byte templates in the updater's data; byte 3 (device) is patched at run time (`406E40`..`406F00`).

| Template VA | Bytes | Use |
|---|---|---|
| 5D0048 | `F0 52 00 dd 00 00 F7` (+opt. byte 5) | ACK/status replies to the pedal (`404F40`, `404F90`) |
| 5D0050 | `F0 52 00 dd 01 F7` | arm / enter update |
| 5D0058 | `F0 52 00 dd 02 ...` | write block (`404FF0`) |
| 5D0060 | `F0 52 00 dd 03 ... F7` (16 B) | unused in the v1.20 flow [?] |
| 5D0070 | `F0 52 00 dd 04 F7` | finish |
| 5D0078 | `F0 52 00 dd 05 F7` | unused in the v1.20 flow [?] |
| 5D0080 | `F0 52 00 dd 0A ... F7` (16 B) | erase (`405170`) |
| 5D0090 | `F0 52 00 dd 52 F7` | first command after identification |
| 5838F8 | `F0 52 00 dd 12 mm mm F7` | model-compatibility mask (2x7 bits) (`405920`) |
| 583900 | `F0 52 00 dd 64 44 F7` | device/version query (`405870`) |

Packet formats [V]:
- Write: `F0 52 00 dd 02 <addr 5x7> <len 2x7> <7-bit packed data> <CRC32 5x7> F7`; CRC over the raw (unpacked) data (`401BA0`).
- Erase: `F0 52 00 dd 0A <addr 5x7> <size 5x7> F7`; one command for the whole range.

### Order of operations (`407100`..`407DA1`) [V]
1. Identify the device against a model table (up to 3 tries); patch the device byte into all templates.
2. `52` -> wait up to 30 s, reply must be 0.
3. Load BIN/144 into a buffer; `64 44` -> wait up to 60 s, reply must be 0.
4. Parse the container (`408E50`); `12 <mask>` -> wait 60 s; 0 = ok, 0x64 (100) = wrong model, FF = error.
5. `01` -> wait 30 s and branch on the reply:
   - `0B`: the running application accepted; the updater tells the user to restart (the "Ready for firmware update" path).
   - `00`: the bootloader is answering -> wait 500 ms and run the job list (step 6).
   - `65`: refused; `FF`: error.
6. Job list (`405FA0`), strictly in table order, abort on the first failure:
   - `[0]` erase INFO  `0x149000`, size `0x1000`
   - `[1]` erase MAIN  `0x068000`, size `0xE1000`
   - `[2]` write MAIN  `0x068000`, `0xE1000` bytes in 4 KB blocks (225 blocks)
   - `[3]` (empty, skipped)
   - `[4]` write INFO  `0x149000`, `0x1000` bytes (1 block)
7. `04` -> wait 30 s for the reply -> "Version update completed".

Why INFO is written last [V]: the builder (`407322`..`4076E5`) gives container section 0 its erase job first but places its write job at index `2*n` (n = number of sections), i.e. last. Section index = container slot index (`408E50` tests bit i of the mask at container +0x60 = `0x11`), so section 0 is INFO, section 4 is MAIN.

Container slot names [V] (`5D0000`): INFO, BOOT, PRST, FILE, MAIN. The format can carry a bootloader (BOOT, special-cased at `408FB0`), presets (PRST) and file-storage content (FILE); v1.20 uses only INFO and MAIN.

Timeouts and retries [V]: erase waits 60 s, retried up to 5 times on a non-zero reply; each write block waits 1 s, retried up to 30 times (counter reset after each good block); a reply of FF aborts at once. Any failure shows an error dialog and stops; there is no rollback.

### What an interrupted update leaves behind [V]/[I]
- From the moment job 0 runs until the final INFO block is programmed, INFO is erased, so the 48-byte copyright marker at `0x149FD0` does not match [V].
- The flag word at `0x31FFC` is not touched by the updater and is only cleared by a main firmware that has booted [V]. After an interruption it is therefore still 1, and the bootloader enters its update task again on the next power-up [V].
- If the bootloader's power conditions for staying in USB update mode are not met, the INFO-invalid path blinks the LED forever in the boot task [V]. The USB/MIDI tasks are separate SYS/BIOS tasks, so the updater can most likely still connect [I]. ADD + MENU at power-on is an independent route into the same update task [D].
- An interruption during the final INFO write most likely leaves the marker invalid too: the marker is near the end of the 4 KB block and pages are programmed in order [I].
- Each written block is read back and compared by the bootloader before it is acknowledged [V], so MAIN is complete before INFO can become valid.

Conclusion: the official design is fail-safe against interruption as long as the bootloader region (`0x000000`-`0x030FFF`) is intact. An interrupted update cannot leave a valid INFO marker in front of a partial MAIN [V/I].

## 2. Bootloader commands (dispatcher `FUN_c0304e2c`, message handler `FUN_c030510c`)

| Cmd | State | Behaviour | Basis |
|---|---|---|---|
| 01 | 2 | replies status 0 (lets the updater go straight to the jobs) | [V] |
| 02 | 5 | write: length <= 0x4000 (else status 7), CRC check (else 8), program, read back and compare in 64-byte chunks (else 3) | [V] `FUN_c03050b0`, `c030510c` |
| 04 | 7 | sets boot-task state 3: the boot task then runs the normal start path (`FUN_c030d410`), i.e. boots MAIN if INFO is valid | [V] |
| 0A | 9 | erase: start 4 KB-aligned, end <= 0x800000, 4 KB/64 KB erase as alignment allows; sets LED state 1 | [V] `FUN_c0309980` |
| 12 | 4 | compatibility mask: 0 if `mask & (1 << model_id)`, else 100 | [V] |
| 16 | 3 | fixed short reply (`F0 .. dd 02 02 00 00 00 00 F7`), capability/version | [V] `FUN_c0305044`, meaning [?] |
| 52 | 10 | replies status 0 | [V] |
| 60 | 0xB | only sub-command `30`: raw SPI flash read, address 5x7, length 5x7 capped at 4 KB, reply via `FUN_c030d1f8`; no other 60 sub-commands, no file-system access | [V] `FUN_c030d2f0` |
| 64 | 0xC | only `64 44`: replies a model/version byte pair | [V] `FUN_c0304f50` |
| identity | 0xD | sends a 15-byte identity reply from `c03378b0` (version "1.00" seen on the device) | [V], [D] |

Status reply format [V]: `F0 52 00 dd 00 00 <code> F7` (`FUN_c0304fec`). Codes seen: 0 ok, 3 program/verify error, 7 too long, 8 CRC mismatch, 100 wrong model.

Address restrictions [V]: none beyond "inside 8 MB" (erase) and the 16 KB block limit (write). The bootloader's own area is not protected.

Can the bootloader restore the file-storage region from a raw backup? In principle yes [V code, untested]: from recovery mode, `0A` erases `0x1F0000`..`0x7FFFFF` (4 KB aligned) and `02` writes it back in CRC-checked, read-back-verified blocks, and `60 30` lets the result be compared with the backup. About 1,552 blocks of 4 KB. A tool doing this would have to enforce its own address limits, because the bootloader would equally accept writes over itself. This is the only identified route that could repair a half-written file system (the StompHacks "hung transfer" brick); it has not been tried.

## 3. Flag semantics

Arm value [V]: command 01 in the main firmware (`FUN_c021cc98`) writes `(FUN_c01fc36c() == 1)` to `0x31FFC`, only if the word is still erased (`FUN_c0230380`). `FUN_c01fc36c` returns RAM `11F03FB4`, set at start-up by `FUN_c01d7488` to 1 when GPIO 17 is low AND the USB status variable `c0296798` is 0 AND GPIO 84 is high, else 0. Reading GPIO 17 as USB power present, GPIO 84 as adapter present and `c0296798` as a USB link status [I], the value is 1 when powered from a computer's USB with no adapter, which is the guide's setup.

Bootloader on the next power-up (`c03172d0`, `FUN_c03125f8`) [V]:
- word == 1: update task.
- word == 0 or erased: boots MAIN directly (unless the button combination or an invalid INFO intervenes).

So a written 0 does **not** lead to update mode. With 0, MAIN starts, sees a flag word of 0 or 1 (`FUN_c02303b8`, `_DAT_c0296764`), skips normal start-up, shows one of two screens (`FUN_c022f464` contains "Complete!", `FUN_c02364cc`; chosen by whether the word at `0x31FF8` is 0), erases the flag sector (`FUN_c0230478`) and waits for power-off [V]. The meaning of the two screens in each case is [?].

Update task (`FUN_c030d5ec`) [V]:
- With word == 1 it first waits while `FUN_c0314620` reports a low converter reading, then sets GPIO 0x4E (`FUN_c0310fc8(1)`, purpose [?], possibly a power hold).
- It then stays in USB update mode (`FUN_c030d4d8`) when `FUN_c0314660` returns 1: GPIO 84 low, or the SPI converter byte >= 0x8D, or (GPIO 17 low and word != 1). Otherwise it boots MAIN if INFO is valid (writing a marker to `0x31FF8` via `FUN_c03126a4` if the word is not 0), or blinks forever if INFO is invalid.
- Observed on the device: with an erased flag, ADD + MENU under USB-only power reached USB update mode, so at least one of those conditions holds on USB power [D].
- The converter is the same 10-bit SPI part the main firmware reads in `FUN_c0234da0` (shared bus with the display, own chip select) [V]; battery or supply voltage [I].

Write protection [V]: neither program ever writes the flash status register. The only SPI flash opcodes used are 05 (read status, busy wait), 06 (write enable), 02 (page program), 20 (4 KB erase), D8 (64 KB erase) and 0B (fast read) — main firmware `c020c800`..`c020c9f8`, bootloader `c0309640`..`c03097e4`, and no other callers of either SPI-transfer helper send flash commands. Whether the chip's block-protect bits or WP# pin are set in hardware is [?]; status-register bits cannot be read over USB with the known commands.

## Changes to the recovery assessment
1. The official update is fail-safe by design: INFO (the marker the bootloader checks) is erased first and written last, after every MAIN block has been read back and verified.
2. The bootloader's recovery mode is a full raw-flash interface: read (60 30), erase (0A) and write (02) anywhere in the 8 MB, with no software protection. This could, in principle, repair a corrupted file system from a raw backup — and equally could damage the bootloader if misused.
3. Command 01 writes 1 only under the guide's power setup; a 0 cancels the update on the next boot rather than entering update mode.
4. The container format can carry BOOT, PRST and FILE sections; an official-format package could therefore rewrite the bootloader or file storage. v1.20 does not.
