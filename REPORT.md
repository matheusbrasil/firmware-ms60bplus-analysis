# ZOOM MS-60B+ System v1.20 – firmware analysis

Static analysis of the update package, plus a read-only session with a real MS-60B+ (firmware 1.20, bootloader 1.00) over USB-MIDI. The analysis itself wrote nothing to the device: the client (tools/zmidi.py) only sends commands from a read-only allowlist, and files are opened with the lookup-only flag. See section 0 for what the device session established. Later, with the user's approval for each step, modified firmware and custom effects were installed (section 14: USB audio, custom user IRs, fixed backlight colour); the pedal no longer runs stock 1.20, and Zoom's original updater restores it.
Confidence tags: [V] read directly from the file's bytes or code; [D] confirmed on the real device; [I] inferred, consistent with the evidence; [?] unknown.
This replaces the earlier notes (kept in REPORT_history.md), some of which were wrong (see section 11).

## 0. Results from the connected pedal (read-only) [D]
- Identity reply: F0 7E 00 06 02 52 6E 00 27 00 31 2E 32 30 F7, i.e. MS-60B+ (family 6E, model 27), firmware "1.20".
- Full 8 MB SPI flash read twice with command 60 30; both copies are identical (pedal/flash_a.bin, pedal/flash_b.bin). Reading at 0x800000 returns the same bytes as address 0, so the flash chip is 8 MB.
- Flash map confirmed: MAIN at 0x068000 matches this package's image byte for byte; INFO at 0x149000 holds "1.20" and the copyright line; model name "MS-60B Plus" at 0x067FE0; the update-flag sector at 0x031000 is erased (no pending update); settings bank A is erased and bank B is in use.
- Bootloader obtained and analysed (flash 0x000000-0x01D827; version "1.00" at 0x030FFC). It is a TI AIS stream with the same PLL and SDRAM setup as MAIN, a small SYS/BIOS program with its own USB-MIDI stack. Details in section 8.
- All 217 files in the flash filesystem downloaded with per-chunk CRC checks (pedal/files/): 99 effects (.ZD2), 101 icons (.ZIC), 13 impulse responses (.ZIR), FLST_SEQ.ZT2, DUMMY.WAV, INFBKUP.BIN and IR_INFO.BIN. About 3.2 MB in total.
- Effect format, effect ABI and DSP budget confirmed from the real files and the firmware code (section 6).

## 1. Summary
- One firmware serves MS-50G+, MS-60B+ and MS-70CDR+. A strap value gives a model ID, and per-model data in flash carries the model name. [V]
- TI TMS320C6745DPTP3 floating-point DSP (C674x; read off the MS-60B+ board [D], section 10), TI SYS/BIOS, about 372 MHz [I], 8 MB SDRAM [I], 8 MB SPI NOR flash [I].
- Effects are not inside this firmware. They are .ZD2 plug-ins (TI dynamic-load modules) kept in a flash filesystem and loaded into 6 slots of 80 KB each. [V]
- The updater and image carry no signature or encryption. The checks found are a byte-sum (host side) and a CRC-32 per transfer block. The bootloader does not verify MAIN's contents before starting it; its only validity test is a 48-byte copyright string inside INFO (section 8). [V] from the bootloader dumped off the device.
- The running firmware has a USB command (60 30) that reads raw flash with no address check. It works on the real device and was used to take a complete, verified backup. [D]
- The bootloader has a power-on button check that forces USB update mode, independent of MAIN (section 8): hold the ADD and MENU knobs together while plugging in USB. Confirmed on the unit (dark screen, blinking LED, bootloader answers over USB). [D]

## 2. Package layout [V]
- Updater: 32-bit Windows MFC program, WinMM MIDI only. Firmware = resource BIN/144 (926,464 bytes).
- Container "D382 System Data": u32 @0x60 = 0x11 (matches the two section slots present [I]); u32 @0x64 = 0x01, a model-compatibility mask sent with command 0x12; slot table at 0x68. There are two slots of 0x50 bytes, each holding the name, the offset in the container, the length including the section header, the flash address and the flash length: INFO at +0x68 (0x100, 0x1100, 0x149000, 0x1000) and MAIN at +0xB8 (0x1200, 0xE1100, 0x068000, 0xE1000); the same in the MS-80IR+ 1.10 updater [V]. Bytes +0xE0 to +0xFF are spaces. A parser must stop there: the INFO section header at +0x100 also starts with "INFO" (at +0x108) and reads as a bogus third slot.
- Sections INFO (flash 0x149000) and MAIN (flash 0x68000). The 0x100-byte section header holds the used length at +0x10 and a big-endian 32-bit byte-sum of the payload at +0xFC (verified for both sections).
- No BOOT section in v1.20, so this update does not touch the bootloader.

### MAIN is a TI AIS boot stream [V]
41504954 magic, boot-ROM function calls, section loads, jump. It ends exactly at the declared used length. Parser: tools/ais.py.

| Load address | Size | Contents |
|---|---|---|
| C01AE2C8 | 0x18 | small header record |
| C01AE2E0 | 0x8C340 (574 KB) | code |
| C023A620 | 0x3B284 (241 KB) | constants, strings, graphics |
| C028EE90 to C029A568 | about 35 KB in 7 pieces | more data, jump tables, startup tables |

Entry point C02358E0. Data pointer B14 = C0296420. Initialised globals are RLE-packed in TI .cinit records (table near C029A4C0), unpacked by tools/cinit.py.

## 3. Hardware and limits

### Boot-time configuration [V values]
The two AIS ROM calls match the C6745/C6747 bootloader guide (https://www.ti.com/lit/pdf/sprabb1) by index and argument count, not the OMAP-L138/AM18xx table.
- PLL and clock (index 5): 1E010202 0105018C 00000003 -> PLLM=0x1E (x31), post-divider /2, SYSCLK3 and SYSCLK5 dividers /3.
- SDRAM (index 2): SDCR=0001C620, SDTIM1=10922A10, SDTIM2=30090005, SDRFC=0000078E.

### Derived [I]
- Assuming a 24 MHz input clock (not visible anywhere): CPU is about 372 MHz, SDRAM about 124 MHz. The refresh value 0x78E matches 4096 rows at about 124 MHz, which is consistent with that assumption.
- SDRAM: 16-bit bus, 4 banks, 256-column pages, CL3 by my reading of SDCR. With 4096 rows that is 8 MB. Code addresses stay inside it; there is also a C8FBxxxx alias, apparently a second view of the same RAM.
- Chip marking [D, MS-60B+ board photo 2026-12-03]: TMS320C6745DPTP3, the 375 MHz grade, so 372 MHz runs just under its limit (section 10). The crystal is still unread.

### CPU budget [I]
44.1 kHz sample rate gives roughly 8,400 cycles per sample, shared across all active effects, USB audio, the UI and the rest of the system.

### RAM map (from the startup zero-fill and loader tables) [V]
| Range | Size | Use |
|---|---|---|
| C0000000 - C01AE2C2 | 1.68 MB | zero-filled globals and buffers (effect file staged at C00B4000) |
| C01AE2E0 - C029A568 | about 0.9 MB | firmware code and data |
| C0275900 - C0287960 | 74 KB | zero-filled, in a gap between data sections |
| C0300000 - C0378000 | 480 KB | 6 effect slots of 0x14000 each (tables at C028B958 / C028B970) |
| C0378000 - C0781980 | 4,233,600 B | six per-slot delay regions of 705,600 bytes each (6 x 705,600 = 4,233,600) [V, looper analysis, section 14]. Earlier read as the looper buffer; that was wrong. |
| C0782000 - C0783400 | 5 KB | zero-filled |
| 11F00000 - 11F04000 | 16 KB | on-chip L1D SRAM: fast variables and audio buffers |

I found no large unused block in what I checked, but I have not proved how much SDRAM is actually free.

### Audio [V unless noted]
- McASP0 with EDMA3: 32-bit slots, 2-slot TDM, two receive serializers (AXR3, AXR4) and one transmit (AXR5). The DSP drives bit clock and frame sync; the high-frequency master clock comes from outside (512 x fs = 22.58 MHz is [I]). PaRAM sets 68-71 form a 4 x 256-byte receive ring at 11F023C0-26C0 (transmit ring at 11F027C0); one 256-byte buffer is one 16-frame block. An overrun check compares the live DMA address with the active buffer. (Section 14.)
- USB audio advertises 44,100 Hz only (the other clock sources are labelled "dummy"); the codec setup also uses 44100.
- Processing block = 16 frames (about 363 us). Input samples are scaled to float and polarity-inverted; output is clamped to +/-0.99998 and converted to Q31. Codec part and its register setup: [?].

## 4. SPI flash map
Reader function: FUN_c020cba8 (status 05, fast read 0B, 24-bit address). [V]

| Flash | Contents | Basis |
|---|---|---|
| 000000-030FFF | bootloader (AIS stream ends at 01D827, rest erased); version "1.00" at 030FFC | [D] |
| 031000-031FFF | update flag bytes (031FF8, 031FFC) | [V] |
| 032000-067FFF | per-model data (0x35FF0 bytes loaded to RAM); model name at 067FE0 | [V]/[I] |
| 068000-148FFF | MAIN | [V] |
| 149000-149FFF | INFO (version at 149FC0) | [V] |
| 14A000-19CFFF | settings bank A (EEPROM emulation) | [V] |
| 19D000-1EFFFF | settings bank B | [V] |
| 1F0000-7FFFFF | filesystem, superblock magic AA55 | [V] start; [D] the chip is 8 MB, so the filesystem runs to the end |

Settings store: 104 variables, of which 100 are 848 bytes each (likely the patch memories [I]), then entries of 24, 4, 4 and 300 bytes.
Filesystem: FAT-like, 4 KB sectors, 32-byte directory entries, names up to 12 characters, up to 1000 entries. Operation names (init, open, read, write, close, unlink, find, filelength, diskfree, inforead, format) match its debug-name table.

## 5. USB-MIDI protocol of the running firmware
MIDI parser FUN_c021576c -> Zoom dispatcher at C021CCE0. Framing: F0 52 00 <dev> <cmd> ... F7. Identity reply built by FUN_c0215608.
7-bit packing: one header byte (bit 6 = MSB of the first data byte) per 7 data bytes. CRC-32 (poly 0xEDB88320, init 0xFFFFFFFF, no final XOR) sent as 5x7 bits. Multi-byte numbers are little-endian 7-bit groups.

### Commands present [V]
01 03 05 07 09 12 28 2D 2E 2F 33 44 45 46 48 50 51 52 53 55 56 57 5A 60 64
(64 is itself a sub-command group.) The updater's own write (02) and erase (0A) commands are absent from the running application.

Confirmed by reading the code: 01 arms the update, 12 is the compatibility check, 60 is the file/flash group.
Taken from the public zoom-zt2 project for related pedals (https://github.com/mungewell/zoom-zt2), not independently re-verified handler by handler here: 50/51 editor mode on/off, 52/53 PC mode on/off, 44 patch info, 45/46 patch upload/download, 09 patch download (old form), 64 13 current patch, 64 0B/0C tuner on/off. The rest are [?].

Two more public projects, thammer/stomphacks and thammer/zoom-explorer (both MIT, both built on zoom-zt2), add detail worth recording here, with the same caveat: taken from their documentation, not independently re-verified against this firmware's own decompiled handlers, and their own hardware testing covered the MS-70CDR+/MS-50G+, not the MS-60B+ specifically.

Device identity bytes (manufacturer/family/model, from zoom-explorer): MS-60B (original) = 52 5F 00 00 00; MS-60B+ = 52 6E 00 27 00; MS-50G+ = 52 6E 00 23 00; MS-200D+ = 52 6E 00 25 00; MS-70CDR+ = 52 6E 00 26 00; MS-80IR+ = 52 6E 00 28 00; MS-90LP+ = 52 6E 00 2B 00. Identity request is the generic F0 7E 7F 06 01 F7; the reply carries these bytes plus an ASCII version string. This refines "a strap value gives a model ID" in section 1/7 - the model ID the firmware reports over MIDI is this family/model pair, not necessarily the same value as the internal strap.

Fuller command list from zoom-explorer's README (external source, same caveat as above): 00=ACK/00 01=unknown cmd/00 0A=error; 01/04=enter/exit firmware mode (matches 01=arm update found here; 04 as the matching "exit" was not separately identified in this firmware's own code); 05=unknown (replies 00 00); 06/07=bank-patch info/request; 08/09=patch dump for a slot/request it; 28=send current patch (edit buffer); 33=get current bank/program; 43/44=patch info v2/request; 45/46=patch-by-bank/program upload/request, sent a few seconds after a user edit; 50/51=edit enable/disable; 52/53=PC mode on/off; 60 xx=file API ("Show caution!"), only 60 05 00 (flush buffer) is documented there - the raw-flash-read sub-command 60 30 found in this firmware's own code is not documented in either public project, so it appears to be a genuine undocumented command, not a known one I simply hadn't labelled; 64 01/02=screens; 64 0B/0C=tuner on/off; 64 12/13=current-patch dump/request; 64 20 00=parameter edit (value as 5x7-bit groups), 64 20 01=its ACK; 64 26=bank/program reply; 64 47=create new bank; 5B=factory reset (wipes user patches, per their README, not verified here).
64 20 00 sub-commands (from stomphacks/zoom-explorer): 01 select slot, 02 tempo, 03 routing (series/parallel/alternate), 04 split-after position, 07 insert effect, 08 replace with empty, 09 move/swap (values above 0x0A reported to freeze the pedal), 0C/0D/0E tuning/tuner type/flat tuning, 0F autosave, 10 tuner bypass mode, 14 contrast, 1E eco mode, 1F preselect, 6E delete effect in slot. This lines up with the UI feature list in section 7 (tuner, eco mode, autosave, chain editing) and gives concrete sub-command numbers for several of those features.

CRC, settled on the device [D]: the 5x7-bit CRC on 60 22 and 60 30 replies is the CRC-32 register with init 0xFFFFFFFF and no final inversion, i.e. zlib.crc32(data) ^ 0xFFFFFFFF, exactly as read from the firmware code. The .ZD2 file checksum is a different thing: standard zlib CRC-32 over bytes 12 to end-16 (97 of the 99 stock files match; see section 6). zoom-explorer's patch-dump CRC may be a third structure; not checked here.

Reading a file, as confirmed on the device [D] (all from the firmware's handlers, offsets counted from F0):
1. 60 25 00 00 <pattern, 12 bytes ASCII, zero padded> -> first directory entry; 60 26 (same body) -> next; 60 27 closes the search. Each reply carries the name at offset 15 and the size as 5x7 bits at offset 30.
2. 60 20 <flags 5x7> <5x7> <name, 12 bytes ASCII> opens a file. Flag bit 0 selects the create path in the filesystem (it writes a fresh directory entry), so 0 is the read-only lookup. The firmware keeps one open file at a time.
3. 60 22 <5x7, unused> <length 5x7> reads up to that many bytes into a pedal-side buffer and replies with a short header: 60 04 22 <seq x2> 04 00 <bytes read 5x7>.
4. The host then sends 60 05 00 ("continue"); the pedal replies 60 04 22 <seq x2> <len 2x7> <7-bit packed data> <CRC 5x7>. Without this step no data arrives, which is why a first naive attempt only saw headers.
5. 60 21 <5x7> closes the file.
60 30 <address 5x7> <length 5x7> replies with the data directly (same layout, sub-command byte 30), no continue step. The handler takes the SPI lock around the read. 4 KB per request; the full 8 MB took about 30 s.

### 60 file and flash sub-commands
| Sub | Action | Basis |
|---|---|---|
| 05 | continue: after 60 22 it makes the pedal send the read data; after other commands it returns the status | [V], [D] for reads |
| 10 | format the filesystem | [V] |
| 11 | filesystem info | [V] |
| 20 | open by name; flag bit 0 = create (one special name, G6.ZUF, noted below) | [V], [D] for read mode |
| 21 | close | [V] |
| 22 | read a chunk | [V] |
| 23 | write a chunk, up to 4 KB, CRC checked (errors: -100 bad CRC, -101 too long) | [V] |
| 24 | delete a file | [V] |
| 25 26 27 | find first / next / close | [V] |
| 28 | file length | [V] |
| 29 | disk usage | [V] |
| 30 | raw SPI flash read: address, length up to 4 KB | [D] works; addresses past 8 MB wrap to 0 |
| 00 01 06 07 08 0A | stubs that answer status 0 | [V] |
| 02 | fixed capability reply | [V] meaning [?] |
| 09 | not decoded | [?] |

zoom-zt2 independently uses 05, 09, 20-27, 29 with the same packing and CRC, which supports this reading.

Raw read request: F0 52 00 <dev> 60 30 <address, 5x7 bit> <length, 5x7 bit> F7.
Reply: F0 52 00 <dev> 60 04 30 <seq x2> <len x2> <packed data> <CRC x5> F7.
The handler (FUN_c01d57e4) caps the length but I saw no check that the address stays inside flash, either there or in the lower read routine.

The name "G6.ZUF" is a special case: opening it routes later writes to a RAM address (C01AE278 plus offset) instead of to the filesystem. That address sits just below the running code. This looks like a leftover or internal test path rather than something meant for normal use, and I would avoid exercising it. [V] that the path exists; [?] its purpose.

## 6. Effects (.ZD2) - loader FUN_c01cb9cc
1. A few IDs are built in (0, 1, 1E000010, 1F000010, 1F000020, and one computed ID). [V]
2. Other IDs are looked up in a table that is built from the filesystem listing, mapping ID to filename. [V]
3. The file is a list of tag + u32-size chunks; ZDLF, INFO and DATA are all required. [V]
4. Checks performed: file size at most 0x28000 (160 KB); the ZDLF target mask must include the device bit 0x80 (present for all three MS+ model names; zoom-zt2 labels the same bit "ms-50g+"); one ZDLF byte must be under 3. [V], though the exact order of these checks in the decompiled output is hard to follow.
5. DATA is staged at C00B4000, then TI's dynamic loader places it into the slot's 80 KB region and returns an entry point. [V] the loader calls themselves; [I] that this is TI's standard DLOAD mechanism.
6. The entry point fills a 36-byte descriptor: byte 0 is a parameter count; +4 points to a table of 56-byte parameter records (name, maximum, handler pointer, ...); +0xC and +0x10 through +0x20 are pointers to graphics, data and functions. Only partly worked out. [V] partial.
- INFO ends with a float "dspload" value (per zoom-zt2). How the firmware enforces a DSP-load budget from this is [?].
- FLST_SEQ.ZT2 is the installed-effect list by category (its structure is documented in zoom-zt2). Related files: BLANK.ZD2, BPM_MDL.ZD2, .ZIC icons, .ZIR impulse responses.
- The audio calling convention inside an effect is covered in the two subsections below (external description, then confirmed on the stock files from the device).

### ZD2 format and effect ABI, per thammer/stomphacks (external source)
The stomphacks project (MIT, hardware-tested on an MS-70CDR+ at firmware 1.20, not on an MS-60B+) reverse-engineered the .ZD2 container and the DSP-side effect ABI in enough detail to build and load working third-party effects. Not independently re-verified against this firmware's own decompile; recorded here because it directly fills several of the [?] items above and the exact byte layout is checkable against a real file.

**Container.** Magic "ZDLF" (not independently seen in this firmware's strings, but consistent with the ZDLF target-mask check this firmware's loader performs, item 4 above). Header: magic(4) + length u32le(4) + checksum u32le(4, CRC32 - see the CRC caveat above) + target u32le bitfield(4) + 73 unknown bytes + version 4 ASCII(4) + group(1) + id u32le(4) + name 11-byte padded CString + groupname 11-byte padded CString + 3 unknown bytes. Then tagged sections (4-byte tag + u32le length + payload): ICON (BMP, the effect name shown on the pedal is rendered into this bitmap, not taken from the name field), TXJ1/TXE1 (Shift-JIS/English description), INFO (16 bytes + a trailing float32 "dspload"), DATA (the effect code, optional if the effect has none), and optionally INF2, CCOE, PRMJ/PRME (JSON parameter descriptions). INFO word 0 is an effect-class marker (0 = normal knob effect, 1 = graphic-EQ slider bank, 2 = stock line selector). This is consistent with, and more detailed than, the 36-byte-descriptor reading in item 6 above - the two should be reconciled against a real file rather than assumed to agree.

**DATA is a full ELF.** DATA is not a raw code blob but a little-endian ELF32 shared object for TI C674x EABI (e_machine 0x8C; relocation types limited to R_C6000_ABS32/ABS_L16/ABS_H16; no undefined symbols). This matches section 6's "TI dynamic loader" / DLOAD reading directly - the loader is described as name-blind, entering at e_entry. Sizes run 1.3-72 KB, under this firmware's 80 KB slot size. Entry stub convention: `Dll_<Name>`; handler names `Fx_<GROUP>_<Name>_init`, `_onf`, `_<Param>_edit`. The entry call fills in a parameter-table count, a pointer to the parameter/function table, and a pointer to image info - which lines up with item 6's descriptor fields (count at +0, table pointer at +4) closely enough to be the same structure described from two directions.

**Audio calling convention** (previously fully [?] in this report): kernel receives an instance pointer in register A4 and a context pointer in B4. Sample rate 44,100 Hz, float32 samples, 16 frames x 2 channels per call - channel A at word offsets 0-15, channel B at 16-31. The effect's output bus is ctx[1]; writing other context slots is reported to hard-freeze the pedal. Instance array: [0] host parameter object, [1] live coefficient table (float32), [2] per-instance state (a fixed 672-byte buffer per slot in on-chip RAM, confirmed in the firmware; see section 13), [3] delay memory (not covered by the source). Host service table inside the context, by byte offset: ctx+12 ramp(dest,target,rate), ctx+16 smooth(dest,target,rate), ctx+160 get_param(obj,index), ctx+172 memcpy, ctx+176 memset; the bypass on/off handler ramps a crossfade pair at coeff[0]/coeff[1] at rate 705.6. init runs on every chain edit and re-runs all edit handlers, including while bypassed, and the firmware can call the audio function before init has run - so a plug-in needs its own init-written guard and output clamping, or it can crash the pedal on load. The firmware does not set up the B14 data-page register for plug-ins, so a plug-in's own startup code must not assume it is set.
Stock VOL curve, as an example of parameter scaling: v<=80 gives gain=v/80 (unity at 80); v>=81 gives gain=1+(v-80)/40 (+3.5 dB at 100).
Compiler flags used for the stock effects: `--abi=eabi --array_alignment=8 --endian=little --long_precision_bits=32 --mem_model:code=near --mem_model:const=data --mem_model:data=far_aggregates --object_format=elf --silicon_version=6740`. silicon_version=6740 is a C674x variant tag, consistent with this report's C6745/C6747-class identification in section 3 but more specific than anything found directly in this firmware image.

### Checked against the 99 stock effects on the device [D]
- Container: every file has the sections ICON, TXJ1, TXE1, INFO, DATA, PRMJ, PRME, then a 16-byte trailer. Header length field is always 0x78. Exact header offsets (the stomphacks description is a few bytes off): target mask u32 at 0x0C; version string at 0x59 (e.g. "1.10"); group byte at 0x5F; effect ID u32 at 0x60 (e.g. 0x01000070 for 160 Comp, matching zoom-explorer's ID scheme); name at 0x64 (11 bytes); group name at 0x6F (11 bytes).
- Checksum at 0x08 is standard zlib CRC-32 over bytes 12 to end-16. BASS_BB.ZD2 and STBGEQ1U.ZD2 do not match it yet are stock and in use, and I found no checksum test in the loader, so the firmware apparently does not check it.
- Target mask: 0xA0 on 83 files, 0x80 on 13, 0x90 on one. Bit 0x80 is the one this firmware's loader requires.
- INFO (20 bytes): u32 class (0 = normal, 0x80 = the 11 bass amp models, 1 = graphic EQ, 2 = line selector), 12 bytes of short group tags, then the float32 DSP-load value.
- DSP load ranges from 6.6 (lightest) to 142.0 (SUN CB amp). The heaviest are amp and synth models: SUN CB 142.0, BaTalkSyn 139.5, BassSynth 130.7, Duke DI 128.0, AC 370 126.9.
- DSP budget, confirmed in the firmware code: before accepting a change to the chain, it adds the new effect's load to the current total and refuses it if the sum is above 270.0 (constant at c01d97c8; the same test appears at three other sites). So at most one of the heaviest models fits alongside lighter effects. [V] code, values [D].
- DATA is a TI ELF shared object built with TI linker 7.3.7, with full symbol names. Two loadable segments: .text at 0 and .const at 0x80000000 (relocated by the loader). The largest loaded size among the 99 is 59,220 bytes, inside the 80 KB slot; file sizes up to 99 KB are larger only because of symbols and debug data.
- Example, 160_COMP.ZD2: audio kernel Fx_DYN_160_Comp (hand-written assembly, source name Audio_Fx_DYN_160_Comp.asm), handlers Fx_DYN_160_Comp_init / _onf / _threshold_edit / _ratio_edit / _knee_edit / _level_edit / _gain_edit, display helpers GetString_*, and the entry Dll_160_Comp at the ELF entry point.
- The entry function writes the 36-byte descriptor exactly as section 6 item 6 described from the loader side: byte 0 = parameter count (6), +4 = parameter table (0x80000000), +0xC = image info (0x80000284).
- Parameter records are 56 bytes: name (12 bytes ASCII), maximum, default, two flag words, edit-handler address, a reserved word, optional display-text function, then reserved words. For 160 Comp: OnOff (handler _onf), the effect-type entry (handler _init), THRSHLD max 60 default 38, Ratio max 90 default 30, Knee max 1 default 1, VOL max 100 default 80.
- The kernel takes the instance pointer in A4 (coefficient table at [1], state at [2]) and the context pointer in B4, processes 16 samples per call, and calls a host helper through the context table (entry 54, used with the constant 20.0, so most likely a log10 for dB conversion). This agrees with the stomphacks ABI description.

This materially changes item 6's "audio calling convention... is [?]" and most of the "still unknown" line in section 10 about it: the calling convention is now reasonably well understood from an external, hardware-tested source, though not yet checked against this firmware's own decompiled loader code or a real MS-60B+ .ZD2 file.

## 7. Software structure [V from strings and code]
- Tasks: MainApp, AudioProcess, UpdateUI, QFuncService, 1msTask, TunerService, RhythmService, LooperUI, LooperAudioEv, DataStore, PreLoad, SendUSB_MIDI, RepeatEventHandler, PopUpTimeCounter, SwitchNrmlSpdRead, AD. Software interrupts: AudioProcess, UsbInterrupt, EDMA.
- USB: composite audio and MIDI device, named "ZOOM MS Plus Series". A Bluetooth-MIDI mailbox also exists.
- Features: patch memories and banks, effect chain editing (up to 6 slots), tuner (chromatic, guitar, bass and open tunings), looper (mono/stereo, undo), rhythm machine (drum samples referenced by name as .raw files), output setting with per-model EQ files, battery type, eco mode, USB MIDI channel, external pedal option, factory reset.
- Startup order: init, mount filesystem, check update flag, load model data, open settings store, start audio (FUN_c01ff4e8), start tasks (FUN_c0221d10).
- Not analysed: UI rendering, tuner and looper algorithms, rhythm engine, patch byte format, the large majority of roughly 3,500 functions.

## 8. Update sequence
| Step | What happens | Basis |
|---|---|---|
| 1 | Updater sends an identity request and command 64 44 | [V]; meaning of 64 44 [?] |
| 2 | Command 12 with the mask: the app tests mask & (1<<model_id); replies 0, or 100 for the wrong model | [V] |
| 3 | Command 01: the app checks preconditions and writes a flag byte at flash 031FFC; replies 0x0B (accepted) or 0x65 (refused) | [V] |
| 4 | Pedal shows "Ready for firmware update!"; the user unplugs and replugs power | [V] screen text and guide |
| 5 | The bootloader starts its update task and accepts erase (0A) and write (02) commands | [V] in the bootloader code; the running application itself has no handlers for these two commands |
| 6 | The new application finds the flag, shows a result screen, clears the flag sector at 031000, and waits for a restart | [V] code; [I] overall meaning |

Write format: 02 <address, 5x7> <length, 2x7> <packed data> <CRC, 5x7>, in blocks up to 4 KB. Erase format: 0A <address, 5x7> <size, 5x7>.

### The bootloader, from the device dump [V unless noted]
Layout: AIS stream at flash 0, the same two boot-ROM calls as MAIN (PLL, SDRAM), code at C0300000 (100 KB) plus a second small code section at C0334B60 (6 KB), entry C03151E0, B14 = C0337E00. Built on SYS/BIOS; tasks include Task_BootMain, g_Task_VersionUpdateMIDI, UsbTask and UsbTestMidi_Task; it enumerates as "ZOOM MS Plus Series". Decompiled with the same Ghidra pipeline: 32,613 instructions, 652 functions, none failed (pedal/boot.c, pedal/boot_clean.c).

Boot decision (code at C03172D0):
1. Power-on button check (FUN_c0336280). It reads nine GPIO inputs (pins 37, 30, 26, 39, 29, 38, 27, 3 and 35) and returns true only when pins 38 and 35 are low (pressed) and the other seven are high. (An earlier reading here said pin 38 alone; that missed an instruction executed in a branch delay slot at the end of the function.) If true, the bootloader goes to its update task.
2. Otherwise it reads the word at flash 0x31FFC. If it equals 1, it goes to the update task.
3. Otherwise it starts MAIN: FUN_c0335fd4 first compares 48 bytes at flash 0x149FD0 (inside INFO) with its own copy of "(c) 2023 ZOOM CORPORATION. All Rights Reserved.". If they match, it walks the AIS records at 0x68000-0x149000 itself (section load, fill, jump) and jumps to MAIN. There is no checksum, CRC or signature test on MAIN's contents.
4. If the INFO string does not match, it goes to the update task instead.

Update task (FUN_c030d5ec): it stays in USB update mode only when GPIO 17 or GPIO 84 (active low) is asserted, or a byte read from an SPI-connected converter is at least 0x8D. The running firmware uses the same two pins plus a battery-level value as its power-source check (FUN_c0229640 reports the "external power" level when they are active, and FUN_c022978c only allows command 01 to arm an update under external power or a sufficient battery). So these conditions most likely mean "safe power present": USB or adapter power, or a well-charged battery [I]. When the pedal is powered over USB, as Zoom's guide does, that should hold.

Which button is the recovery button [I]. The main firmware reads the same nine inputs through identical helpers and packs them into a key bitmask (FUN_c02908c8): bit 0 = GPIO 29, bits 1-4 = group A (GPIO 37, 30, 26, 39), bits 5-8 = group B (GPIO 38, 27, 3, 35). Key events are numbered 2 x bit (press) and dispatched through 18-entry per-screen handler tables (e.g. at c0295220). The UI code identifies group A as the MEMORY and SCROLL buttons: in the library browser, events 6/8 step the list by -1/+1 and events 2/4 by +10/-10, with auto-repeat while held, so group A index 0-3 = MEMORY down, MEMORY up, SCROLL left, SCROLL right, i.e. left-to-right order on the panel. Bit 0 is then the center footswitch and group B the four knob pushes. GPIO 38 and GPIO 35 are group B index 0 and index 3, the two ends of the knob row.

Confirmed on the unit [D]: holding the leftmost (ADD) and rightmost (MENU) knobs together while connecting USB (USB as the only power source) gives a dark screen and a blinking LED; the main firmware does not start. Holding ADD alone or MENU alone does nothing, as the corrected reading predicts. In this state the pedal still enumerates as "ZOOM MS Plus Series" and answers the MIDI identity request with version "1.00" (the bootloader) instead of "1.20", so the updater can reach it without the main firmware.

Recovery procedure: unplug, hold ADD + MENU, plug in USB, release after a few seconds, then run the updater. Disconnecting and reconnecting without holding the knob should start the pedal normally. While waiting in update mode the bootloader writes nothing unless the updater sends commands; if its update task instead falls through to a normal start (power conditions not met), it writes the same small flag markers at 0x31FF8/0x31FFC that the update path always writes, inside the update-flag sector that the main firmware manages. The main program area is not touched in either case. If the INFO string is invalid, the boot task blinks the LED indefinitely; the USB tasks are separate, so the updater can presumably still connect [I]. The LED blinking at different rates matches the guide's "the indicator will blink" during an update.

Flag values: the running firmware's command 01 writes 0 or 1 to 0x31FFC, and only if that word is still erased. It writes 1 only when GPIO17 is low, a USB status variable is 0 and GPIO84 is high, most likely the guide's "computer USB, no adapter" setup [I]. The bootloader treats exactly 1 as "enter the update task". A written 0 does not lead to update mode: the bootloader boots MAIN, which shows a result screen, erases the flag sector and waits for power-off [V]. See section 13 for the full updater sequence.

Bootloader commands: 01, 02 (write), 04 (finish), 0A (erase), 12 (compatibility mask), 16, 52, 60 and 64. Write blocks are limited to 16 KB, CRC-checked, and read back and compared after programming. Erase requires a 4 KB-aligned start and an end inside 8 MB. Neither write nor erase restricts which addresses can be changed, so the bootloader's own area is not protected by software; whether the flash chip's own write-protect bits are set was not checked.

What this means for recovery. Three separate routes lead to the bootloader's USB update mode without needing MAIN to run: the power-on button, an update flag value of 1, and an INFO area that does not hold the expected string. As long as the bootloader itself (flash 0x000000-0x030FFF) is intact, a bad MAIN should therefore be recoverable over USB, most simply with the ADD + MENU power-on route, which is now confirmed to reach the bootloader on this unit. A full reflash through it has not been tried. Two caveats remain: a MAIN that is corrupt but whose INFO string is intact will be started without any check, so that case depends on the button route; and an image that damaged the bootloader region itself would not be recoverable this way.

## 9. Options for an improved version

### Tier 1 - new or changed effects, no firmware change
Write .ZD2 plug-ins and install them with the file commands.
- Limits: 6 slots; 80 KB of loaded code and data per effect; 160 KB file size; target bit 0x80 must be set; CPU time is shared with everything else running.
- TI's C6000 compiler, which targets C674x EABI, is already available in this environment.
- The audio calling convention is now confirmed against the stock MS-60B+ effects (section 6): instance/context pointers in A4/B4, 16-sample blocks, host helpers through the context table, plus the real descriptor and parameter-table layout. The stock files carry full symbol names, which makes them good templates. stomphacks also ships example effect kernels and a builder.
- A new effect has to fit the 270 DSP-load budget together with the rest of the chain, and its INFO load value is what the firmware trusts for that check.
- This is the lowest-risk path, though not risk-free: a crashing effect saved into the current patch could crash again on every boot. Testing in a patch slot that is not the default, with a settings backup kept beforehand, reduces that risk. [I]

### Tier 2 - small patches inside MAIN
UI text, small behaviour fixes, MIDI mapping changes. Edit bytes in place inside the AIS sections, keep section sizes the same, and recompute the MAIN byte-sum; the host side needs no other change. This should wait until the bootloader has been read and a recovery path is understood.

### Tier 3 - replacement firmware
The DSP architecture is documented and the toolchain is available, but drivers for the codec, display, controls, USB and flash are not mapped in enough detail here, and rebuilding them is a large undertaking. Not a recommended next goal.

### Limits that no software change removes
CPU clock speed, RAM size, flash size, the 44.1 kHz audio chain (changing it touches the codec and USB code), the physical display and controls. Adding more than 6 effect slots, or larger ones, would need memory-map and UI changes inside MAIN (Tier 2 or beyond), and total CPU time would still be the same shared budget.

### A reasonable order of work
1. Done: full 8 MB backup, read twice and identical, MAIN confirmed at 0x68000 (pedal/flash_a.bin). Keep a copy somewhere safe off this PC too.
2. Done: bootloader read and analysed (section 8). It offers recovery routes that do not depend on MAIN.
3. Done: stock .ZD2 files pulled and the descriptor, parameter table, ABI and DSP budget confirmed.
4. Done: the recovery route is ADD + MENU held at USB power-on, confirmed on the unit (section 8).
5. Done (the user's Duke DI effect, then the CUSTOMIR effects; CUSTOMIR installed with StompHacks' fail-closed `pedal_diy.py`): the first write experiment, the lowest-risk one: build a minimal pass-through or gain .ZD2 with TI's compiler (same flags as the stock files), give it an unused effect ID, upload it with the file commands (60 20 with the create flag, 60 23, 60 21), and load it into a patch that is not the start-up patch. This touches only the filesystem area; the stock files and the backup allow restoring it. That step needs your explicit go-ahead since it writes to the pedal.
6. Done: Tier 2 (patching MAIN) after step 4 had shown the recovery route works on this unit (USB audio, phase 5/7; custom IR support, phase 8D; section 14). The DSP part number has since been read off the MS-60B+ board (section 10); the crystal is still unread.

## 10. Still unknown (updated 2026-11-28, after the residue wave)
Likely parts, from a public teardown of the sister MS-50G+ (kanengomibako.github.io/pages/00340.html, 2024) [I for the MS-60B+; same firmware build, so very likely the same main board design, analog parts may differ]: DSP TI TMS320C6745; SDRAM Etron EM638165TSE-7G (64 Mbit x16 = 8 MB, matching the measured size and the controller settings); flash Winbond W25Q64JV (8 MB, matches the dump size and the opcodes used); ADC TI PCM1803A and DAC TI PCM5101A (both pin-controlled, no control port - matching the GPIO 48/49-only codec start, most likely ADC power-down and DAC soft-mute pins); op-amp NJM2100 as the extra gain stage in front of the ADC; headphone amp TS482. The dual-gain input combiner in stage 8 (one ADC channel 24.4 dB hotter, crossfade near clipping) fits a mono input fed to both PCM1803A channels with different analog gain. With the PLL at x31 /2, a 24 MHz crystal would give 372 MHz, matching the ~8,400 cycles per sample in section 3 [I]. Not covered by the teardown: crystal, Bluetooth module, regulators, the MS-60B+'s own input stage.
MS-70CDR+ board photos (user, 2026-11-28; same firmware build as the MS-60B+) [D for that unit, I for the MS-60B+]: digital board with the DSP marked "TMS320 C674.D.TP3 ... PTP" (partly covered by a marker "A"; consistent with TMS320C6745DPTP3), an 8-pin SOIC next to it at IC101 (most likely the SPI flash: a clip-friendly package), DC jack and USB connector at the top, the LCD on a flex cable ("362551"), connectors CN301 (10-pin) and CN302 (5-pin), a 2 x AA battery holder, three 20-pin TSSOP chips IC301-IC303 in the converter area (markings not readable in the photo; consistent with PCM1803A/PCM5101A, and a third converter would fit the MS-70CDR+'s stereo input and the stereo dual-gain stage 10), and an "M 1 2 4 8 / D 1 2 4 8 16" marking grid. The jacks sit on a separate "ANALOG PCB PCB-1467-03" with test points TP401-TP420. The SDRAM and the crystal frequency are not visible in the photos.
DSP part TMS320C6745DPTP3 (user, 2026-11-28; TI datasheet SPRS377F, nomenclature figure 7-1 and section 5.3) [V datasheet, I for this unit]: D = silicon revision 3.0, PTP = 176-pin PowerPAD QFP, blank = commercial 0-90 C, speed digit 3 = 375 MHz (4 = 456 MHz); 375 MHz parts run at CVDD 1.2 V, the 456 MHz part needs 1.3 V. (TI's product page headline says 456 MHz for the family; the nomenclature is the authority for the suffix.) The PLL must produce 300-600 MHz at PLLOUT. Reading the AIS PLL call as PLLM / PREDIV / PLLDIV3 / PLLDIV5 bytes fits all of this with a 24 MHz crystal: MS-60B+ 0x1E010202 = x31 with /2 predivider = 372 MHz CPU (just under the 375 MHz grade), peripheral clocks /3 = 124 MHz; MS-80IR+ 0x12000303 = x19, /1 = 456 MHz, peripheral clocks /4 = 114 MHz [I]. So the MS-80IR+ needs the 456 MHz grade and a 1.3 V core supply: different parts, not a firmware setting, and raising the MS-60B+ clock would run the chip out of specification. Other datasheet facts that match the firmware: L1P 32 KB, L1D 32 KB, L2 256 KB (0x11800000-0x1183FFFF; tools/zmem.py's allowlist was narrowed to this), EMIFB 16-bit SDRAM up to 128 MB, 2 McASPs, USB0 = USB 2.0 OTG full-speed only (device mode, as the USB-MIDI/audio code expects), no USB 1.1 host.
MS-60B+ board photo (user, 2026-12-03; pedal opened, front side of the main board) [D for this unit]:
- The digital board matches the MS-70CDR+ photos part for part wherever both are visible: DSP position and orientation, the 8-pin SOIC at IC101 beside it, CN301 (10-way ribbon to the analog board), CN302 (5-pin), the large connector at the top centre (by its shape the DC power jack) with J202 beside it, and the same purple marker "A" on the DSP. With the shared firmware build (section 1) and the MS-50G+ teardown above, this supports one main-board design for the MS-50G+, MS-60B+ and MS-70CDR+; only the MS-50G+ board has not been seen by us directly.
- DSP marking, fully readable: "TMS320 / C6745DPTP3 / YF-44A9E4W G4 / 30 538 PTP" (the last lines are TI lot and trace codes; G4 is TI's green/Pb-free mark). This settles the part for the MS-60B+ itself: the 375 MHz grade with a 1.2 V core, so the PLL's 372 MHz is just inside specification and there is no clock headroom (the MS-80IR+'s 456 MHz needs a different part, as above). It also settles C6745 over C6747: a 16-bit SDRAM bus on EMIFB, 2 McASPs and full-speed-only USB 2.0, as the firmware uses (datasheet facts above).
- IC101 (8-pin SOIC, marking not readable) is most likely the Winbond W25Q64 SPI flash, as on the sister boards [I].
- Other references visible on the digital board: IC102-IC104, IC201/IC202, Q203-Q207, resistor arrays RA106-RA113, D207/D208, L101/L102, L205, and in the supply area (top left) two 220 uF 16 V and two 220 uF 6.3 V electrolytics. Kapton tape covers part of the DSP's right-hand pins and the jack bodies (factory insulation).
- Differences from the MS-70CDR+: the analog board reads "ANALOG PCB PCB-1467-04 SIDE A" (MS-70CDR+: PCB-1467-03), the same board family at a later revision, which may carry the bass-specific input stage [I]; its converter area sits under a metal shield can, so IC301-IC303 and their markings are hidden; a strip labelled ENCODER with test points TP535-TP547 sits between the two boards.
- Still not visible: SDRAM (most likely on the other side), crystal, converter and flash markings. A photo of the board's back, and of the converter area if the shield is clipped rather than soldered, would settle them.
Conclusions if the MS-60B+ uses the same parts [I]: (1) the teardown author's suspicion of pre/de-emphasis is borne out by the firmware: the input path has a fixed 1st-order low-pass near 1.96 kHz (stage 8, de-emphasis after an analog treble boost before the ADC) and the output path a fixed +9.3 dB high shelf (c0293ac0, pre-emphasis ahead of an analog low-pass after the DAC) - a noise-reduction pair around the converters; (2) all processing, UI, LCD, keys and USB run on the one DSP (no separate microcontroller in the parts list), so every behaviour seen here is changeable in MAIN; (3) the ADC's two channels are both used for the one mono input (dual gain), so no spare input channel exists, while the DAC is true stereo (L/R outputs, R OUT POSITION, a hard-panned two-amp idea are all supported by the hardware); (4) analog gain cannot be changed by firmware (pin-controlled converters); (5) memory and clock are fixed at 8 MB SDRAM and about 372 MHz, which is at or near the C6745's lower speed grade, so no headroom should be assumed; (6) the flash is a standard SPI NOR chip, so an external clip programmer writing the phase-0 backup would be a last-resort recovery even for a damaged bootloader (package and access not checked).
Hardware, not readable from the firmware: the crystal frequency (the DSP part is now read off the board); the codec part (no control port, only GPIO 48/49 power-up); the Bluetooth module and how it is connected; whether the flash chip's block-protect bits or WP# pin are set in hardware (neither the main firmware nor the bootloader ever writes the status register: section 14 and notes/recovery_path.md).
Done on the device 2026-11-28 [D]: the official 1.20 reflash by the normal route and by the ADD + MENU recovery route both completed; flash dumps before and after are identical except routine current-patch records, and VERSION still reads 1.20 / 1.00 / 1.00 / CHECKSUM 4372 (notes/recovery_test_plan.md). Offline, the update package can now be rebuilt byte-identically from its parts (tools/zpack.py, notes/recovery_test_plan.md phase 3). Modified firmware works on the device [D]: a test image with one changed text label ("CHECKSUM" -> "TESTSUM") was repacked, accepted by Zoom's updater, booted, and showed the predicted checksum 4354 (algorithm: 16-bit byte sum of five flash areas, reproduces 4372); Zoom's original updater then restored stock (4372) (phase 4). Still never tried: writing with our own tool or a repacked package, and a raw restore of the file-storage area through the bootloader. A staged test plan using only the stock 1.20 image is in notes/recovery_test_plan.md. Both are prerequisites for any modified firmware, including enabling USB audio (section 14: the code exists but is not linked into the audio loop).
Audio: the shape of the MONITOR BALANCE curve and the block/USB-frame matching (dormant USB audio only); which of the two tuner output functions is mute and which is bypass (conflicting readings).
UI and patch format: the exact label text of the unreachable OUTPUT AMP/LINE item; whether field 28 is the START-UP option; PRM2 fields 0-6, 14-18, 20, 22-30 and 32.
To investigate (user request, 2026-11-28): parallel amps. Stock routing is serial; R OUT POSITION gives R = chain at a tap point, L = whole chain (amp + DI style). LineSel (EFX LVL / OUT LVL) together with the post-chain mixer c0292004 (aux buffer 0x11F02AC0, m at 0x11F0323C) most likely gives one amp in parallel with the dry signal [I, not yet tested live]. Two different amps in true parallel (summed mono or hard L/R on bus channels A/B) look possible only with custom ZD2 effects: one effect holding two amp models, or helper effects that save and restore the dry signal around two stock amps (relies on cross-slot memory, untested).
To investigate (user request, 2026-11-28): footswitch gestures in a custom firmware. Wanted: short press = effect on/off, long press = tuner (as now), tap + hold = SCROLL left, tap + tap + hold = SCROLL right. Basis: the 1 ms key scan (FUN_c0290ac4) posts footswitch press/release codes 0/1 and the one-shot 1000 ms long-press event 0x18; the HOME key handler FUN_c01da1d0 toggles the effect and FUN_c01d9b64 opens the tuner; SCROLL left/right are key codes 6/7 and 8/9, so a gesture recognizer in the HOME handler could post them. Open: whether the toggle fires on press or release (decides the added latency of about 250-300 ms, or a toggle-then-undo design), free code space for the patch, and the untested repack/reflash/recovery path. Not possible from a ZD2 effect or MIDI.
Dormant on this model (shared code the MS-60B+ never offers): USB audio streaming, the patch-list mode, pop-ups 1, 3, 10 and 11, the built-in looper's memory placement and kernel maths, and the rhythm machine's mixing and feature flag 7.
Measured since the first version of this list: cycles per DSP-load unit (section 13), SDRAM size (8 MB), the 4 s per-slot delay buffer, the UI state words, the menu list, LIBRARY SOUND and the linear output volume (section 14). (Command 60 30, the raw flash read, works as the code suggested; neither public project documents it.)

## 11. Corrections to earlier notes in this project
- The DSP family was previously guessed as OMAP-L138/C6748; the boot-ROM call pattern instead matches C6745/C6747.
- The load address was previously a placeholder (0xE0366000, then 0xE0367300, then 0xE03685FC used only for alignment). The real code base, read from the firmware's own AIS header, is 0xC01AE2E0. Addresses and function names from the earlier placeholder-based analysis are superseded by this document.
- Command 12 carries a model-compatibility mask, not a job count, and does not by itself start update mode; command 01 does that.
- The header words at the start of MAIN are the AIS boot stream, not unidentified loader metadata as earlier notes guessed.

## 12. How to reproduce this (run inside work/, with python -I)
| File | Purpose |
|---|---|
| main_img.bin | the MAIN image (the AIS stream) |
| tools/ais.py <img> | list boot commands and sections |
| mkelf.py main_img.bin code.o 0xC01AE27C 0x64 0x8C340, then TI dis6x | produces code.dis |
| tools/entries.py | builds the function entry list |
| tools/C6Ais.java | Ghidra: load, analyse, decompile everything. Args: image, entries file, output prefix, base address C0296420 |
| fw.c, fw.lst | decompiled C and instruction listing (186,940 instructions, 3,557 functions, 6 decode-error bookmarks, 1 function the decompiler could not handle) |
| tools/clean.py fw.c fw_clean.c | strips repetitive circular-addressing boilerplate from the decompiler output for readability; always check anything important against code.dis |
| tools/fn.py show / brief / calls / callers / grep | browse functions by address |
| tools/cinit.py, tools/mem.py | unpack initial RAM data, read memory by address |
| tools/cmds.py, tools/jt.py, tools/xref.py, tools/c6dis.py, tools/hw.py, tools/strings_ais.py | build the command tables, follow cross-references, disassemble ranges, find hardware constants, extract strings |

Device tools (read-only; run with the pedal connected over USB, python -I, from work/):
| File | Purpose |
|---|---|
| tools/zmidi.py | WinMM SysEx client with a read-only command allowlist; open_read() always uses the lookup-only flag and refuses G6.ZUF |
| tools/zfiles.py list / get NAME / getall [EXT] | list and download filesystem files into pedal/files (CRC checked) |
| tools/zflash.py OUT [start] [size] | raw flash dump with 60 30 (about 30 s for 8 MB) |
| tools/zd2.py FILE... / -x FILE DIR | summarise or split .ZD2 files (DATA comes out as an ELF for TI's ofd6x/nm6x/dis6x) |
| tools/flashmap.py | checks the dump against the package and prints region usage |
| pedal/flash_a.bin, flash_b.bin | the two identical 8 MB dumps; pedal/boot.bin is the bootloader region |
| pedal/boot.c, boot_clean.c, boot.dis, boot2.dis | bootloader decompile and disassembly (FN_SRC=pedal/boot_clean.c makes tools/fn.py browse it) |
| pedal/zd2_table.txt | all 99 effects: ID, name, group, class, DSP load, loaded size |
| tools/gr_probe.py [S] [OFF], tools/gr_record.py OUT [S], tools/gr_scan.py REC | compressor GR study: print a gain word live, record all slots' state + coefficient buffers (~10 frames/s), list gain-like words offline (notes/gr_meter.md) |

Ghidra needs the community ghidra-c6000 extension (already installed here); the launcher class lives in C6Ais.jar inside that extension's lib folder.

External cross-reference used for section 5/6: https://github.com/thammer/stomphacks and https://github.com/thammer/zoom-explorer (both MIT), which in turn build on https://github.com/mungewell/zoom-zt2. Their documentation and source were read but not independently re-verified handler-by-handler against this firmware's own decompile, and their own hardware testing covered the MS-70CDR+/MS-50G+ rather than the MS-60B+ - treat anything attributed to them above as a strong lead, not as independently confirmed for this specific pedal.

## 13. Follow-up analysis (2026-11-25)
Four focused analyses, each spot-checked against the code before inclusion. Full notes with addresses are in work/notes/.

### Official update sequence and recovery (notes/recovery_path.md)
- The updater sends 52, 64 44, 12 <model mask>, then 01. A reply of 0B means the main firmware accepted and the user must restart; 00 means the bootloader is already answering and the jobs start at once. [V]
- Jobs, in fixed order: erase INFO (0x149000, 4 KB), erase MAIN (0x68000, 0xE1000), write MAIN in 4 KB blocks, write INFO last, then 04. The bootloader reads back and compares every block before acknowledging it. Retries: erase up to 5 times, each block up to 30 times; no rollback. [V]
- Because INFO is erased first and written last, the copyright marker stays invalid until MAIN is complete, so an interrupted update leaves the pedal in update mode and the updater can simply be run again. [V/I]
- The bootloader's 60 group handles only 30 (raw read), 64 only 44, and 16 returns a fixed reply: it has no file-system commands. Its erase and write accept any address inside 8 MB. In recovery mode, a half-written file-storage area could therefore in principle be restored from a raw backup, but any such tool must enforce its own address ranges, since the bootloader would equally overwrite itself. Untested.
- Neither program writes the flash status register (only opcodes 05, 06, 02, 20, D8, 0B are used).
- The update container can also carry BOOT, PRST and FILE sections; v1.20 uses only INFO and MAIN, so a future official update could replace the bootloader.

### Effect host interface (notes/effect_host_abi.md)
- Confirmed in the firmware: ctx at 0x11F02CA8 (word 0 = mono input, word 1 = effect bus); service offsets +12 ramp, +16 smooth, +160 get_param, +172 memcpy, +176 memset; ctx word 54 in a logarithm group, most likely log10f; instance[0] = slot index; coefficient word 0 = bypass crossfade ramped at 705.6; edit handlers run even while bypassed. [V]
- Correction: each of the 6 slots has a fixed 672-byte state buffer and an 840-byte coefficient buffer in on-chip RAM, set up once at boot (FUN_c0231220, tables at c028B8F8/c028B910). The 192-byte figure is not a firmware limit. [V]
- State is zeroed only at boot; clearing it and writing a guard word is the effect's _init's job. On insertion the kernel is installed only after the first _init; _init also runs again while audio is live. Smooth (+16) and the integer set (+24) block in Task_sleep and must never be called from a kernel. [V]
- Not found: the code that reads the kernel table (0x11F03FD8) and calls kernels each block, so slot order and kernel registers are confirmed only from the effects' side. [?]

### DSP budget in cycles (notes/dsp_budget.md)
- Over 97 stock kernels, declared load and estimated cycles rank well together (Spearman 0.83). Robust fit: 1 load unit is about 230 cycles per 16-sample call (middle half 176-358). The 270 budget is then about 62,000 cycles per call, roughly 46% of the CPU at the inferred ~372 MHz. Static estimate only: few kernels have every loop count resolved, host calls and memory stalls are not costed. [I]
- No built-in load measurement exists, but the firmware has cycle-counter helpers (TSCL start at c0239da0, read at c0239dc0), and an effect may read the counter itself.
- Measured on the pedal [D]: a probe effect (MBPROBE, id 0x0900A002, in the duke-di repo) wraps Duke DI v1.13's unmodified kernel with TSCL reads and reports the result as tone pitch. The counter runs in the firmware, and Duke costs 14,060 cycles per 16-sample call on average (2-second windows ranged 14,050-14,080 over 28 s), within 0.3% of the static estimate. So memory stalls add almost nothing for this kernel (its state sits in on-chip RAM). With ~230 cycles per load unit that is a load of about 61 against the declared 128. The peak channel (recorded from the R output on its own) shows a worst call of about 19,950 cycles (decaying reading 19,700-19,950 over 29 s), about 42% above the mean. The counter measures elapsed time, so this most likely includes interrupts landing during the call. Even that worst case corresponds to a load of about 87, still well under 128.

### Patch format and storage (notes/patch_format.md, tools/ptcf_parse.py, tools/ptcf_bank.py)
- 848-byte PTCF records: header (version 2, 1-6 effects, target 0x00080000, short name, effect IDs), then TXJ1, TXE1, EDTB, PRM2 and NAME. EDTB is 24 bytes per slot read as one little-endian bit field: bit 0 = on, bits 1-29 = effect ID, then parameters at widths 12/12/12/12/12/8/8/8/12/8/8/8/12/8/8/8/1/1/1. Validated on all 100 patches plus the current one. [V]
- Factory images live at 0x32A00 + (n-1)*0x350. User patches live in the two-bank EEPROM-emulation store (0x14A000 / 0x19D000): directory entries grow upward, data downward, the last entry per id is current; bank B is active on this pedal and its newest copies match all 100 dumps. 104 variables: 100 patches plus four settings records. [V]
- No saved patch on this pedal contains a non-stock effect.

## 14. Second round (2026-11-27)

### Audio engine (notes/audio_engine.md)
Ghidra had disassembled only about a tenth of the code section loaded at 0xC0291E00, and that section calls its stages through a numbered dispatcher, which is why earlier scans missed the chain runner. It was disassembled separately with dis6x (work/x2/s291e.dis).
- Per-block routine c02941e0 [V]: parameter mailboxes, then input conversion, then pre-chain stages, then the effect kernels, then post-chain stages, then output to the transmit ring. Stages are called through c02397c0 with a stage number from a 21-entry table at 0xC0272C88.
- Kernel loop at c02942e0 [V, checked in the listing]: for slots 0 to 5 in order it loads the kernel from 0x11F03FD8 + 4k and calls it with A4 = instance record and B4 = ctx. This confirms from the firmware side what was known only from the effects' side: slots run one after another on a single in-place bus. The whole loop is skipped while the mute flag B14[290] is set.
- Empty slots get a pass-through kernel (c0238aa0); while an effect is being inserted a kernel that zeroes the bus (c0238aa8) runs instead [V].
- Output split [V mechanism, I meaning]: at chain position P (0x11F03254) channel B of the bus is saved and copied back after the chain, so the R output carries the signal as it was at P while L/MONO carries the whole chain. P comes from patch load and is most likely the Line Selector position.
- Model branch [V]: a per-model flag set at boot (c0226360, from the model name at 0x32000 checked against a hardware strap) selects the MS-70CDR+ stereo-input path; the MS-60B+ takes the mono path.
- A per-model filter set (MS-60B+: DC blocker and a roughly 400 Hz low-pass) feeds what looks like the tuner / signal-detect path [I].
- Thread wiring (second pass) [V]: McASP0 receive DMA completion (EDMA event 0) calls c01ff9f8 through the callback table at 0xC0296200; it posts the software interrupt at 0xC028A9F8 (c0294a20, priority 15), which increments the block counter 0x11F03298 and posts event bit 1. The audio task c0294384 (0x3000-byte stack) wakes and runs c02941e0 once per pending block, with the overrun check and resync.
- Serial buses [V]: SPI0 CS0 at 1 MHz is the 10-bit battery converter, SPI1 CS0 at 3 MHz the LCD, SPI1 CS1 at 23.25 MHz the flash. No I2C controller is used at all.
- Codec [V GPIO sequence, I part]: there are no control-register writes. After McASP starts and a 10 ms wait, GPIO 48 then GPIO 49 go high; power-off reverses this and then drives GPIO 77. So the converter is most likely pin-configured with no control port, GPIO 48 releasing reset/power-down and GPIO 49 enabling the output [I]. Its part number is [?].
- Stage roles (second pass): stage 7 converts Q31 to float [V]; stage 5 applies +3.80 dB input gain and copies the mono input to both channels and to the gate/ZNR detection buffer 0x11F02BC0 [V]; c0294520 applies the matching -3.80 dB output trim [V]; c029484c / c0294800 are block-synchronous bulk-copy mailboxes [V]; c0294920 applies a per-sample ramped gain on the bus, most likely the patch level [V mechanism, I meaning]; c0294400 samples GPIO inputs every block, so footswitches and possibly encoders are scanned at about 2.76 kHz [V sampling, I purpose]; c0293ac0 is a filter with eight coefficients fixed at boot, read as a ~0.1 Hz DC blocker plus a first-order high shelf of about +9.3 dB [I], on a signal not yet identified.
- Still open: the converter part number; the detailed work of stages 8, 10, 11, 12/13 and c0292004 / c0292780 (likely tuner analysis, signal detection, looper and rhythm); the USB-audio driver and its levels (c021e8cc / c021e96c and c0293fc0 are the likely paths [I]). No EQ that depends on the OUTPUT setting was found inside the audio task.

### User interface (notes/ui.md, notes/names_ui.tsv)
- Display [V commands, I chip]: a 160 x 128 one-colour panel on SPI with its own chip-select and command/data line. The setup routine c021f028 uses the Sitronix ST75256 command set (extension commands 0x30/0x31, sleep-out 0x94, power control 0x20, display control 0xCA, scan direction 0xBC, normal display 0xA6). The chip itself is not named in the firmware. Contrast default is 0x011D and the contrast menu item uses the same command.
- Two framebuffers: the main image and an overlay for the blinking cursor (about 512 ms on, 512 ms off). Only changed 8-pixel rows are sent to the panel [V].
- Drawing primitives (pixel, lines, invert, bitmap copy) and six fonts with their glyph data are located [V].
- Input [V]: every button, knob push and knob turn becomes a numbered event in a mailbox read by the main UI task. A footswitch hold of 1000 ms is a long press; MEMORY and SCROLL auto-repeat after 1000 ms, then every 150 ms. Knobs 1, 3 and 4 act on release, knob 2 on press. Which physical knob is ADD, DELETE or LIBRARY is [I].
- Screens [V structure]: five base modes with their own entry routine and key handler: 0 home/patch, 1 effect library, 2 an unidentified list screen, 3 MENU, 4 tuner (opened by holding the footswitch, closed by any key). Pop-ups sit on top of a mode, one bit each; the parameter-edit view (turning a knob on the home screen) is identified, most others are not.
- Fixed screens found through their text: USB cable, firmware update, patch save/copy, factory reset, version, start-up, external pedal, USB audio, tuner types and settings, and the menu dispatcher. Looper and rhythm appear as built-in pseudo-effects with their own parameter tables.
- Knobs (second pass) [V]: the four knobs are quadrature encoders, polled by c0294400 at the end of every audio block (about every 0.36 ms) on GPIO pairs (42, 83), (18, 24), (28, 0) and (1, 4). A 6-bit history per knob gives +1/-1 per detent into counters at c02963b0, and the 16 ms task c02907c0 turns them into events 0x13-0x16 carrying the step count. Buttons are scanned and debounced by c0290ac4 in the 1 ms task. The routine first taken for the encoder reader is only an init helper.
- Knob roles: left to right ADD, DELETE, LIBRARY, MENU as printed on the panel; LIBRARY and MENU are [V] from explicit compares, ADD and DELETE [I]. Mode 2 is the effect-type browser for the selected slot, opened by LIBRARY [I, strong]. Some screen-switch arguments in the first pass were misread (an instruction issued in parallel with a call belongs to that call) and are corrected in notes/ui.md.
- Menu [V labels]: 31 item slots, each with a descriptor (label bitmap, picture, handlers). Labels rendered from the bitmaps (notes/ui_bitmaps/menu_small.png) read: BACKLIGHT, CONTRAST, AUTO SAVE, VERSION, PATCH NAME, COPY PATCH, SAVE PATCH, OUTPUT, FACTORY RESET, MOVE EFFECT, ECO MODE, REVERT PATCH, NEW PATCH, ERASE PATCH, START-UP, PRESELECT, BATTERY TYPE, OUTPUT VOLUME, BPM, USB BUS POWER, HELP, LIBRARY SORT, USB MIDI CH, R OUT POSITION, plus USB AUDIO. Where the handler addresses agree with the settings code, items map to global-settings fields: OUTPUT VOLUME 0, AUTO SAVE 3, CONTRAST 4, ECO MODE 5, PRESELECT 6, EXTERNAL PEDAL 7, USB AUDIO 8 (recording gain), BATTERY TYPE 16, START-UP 28, USB MIDI CH 31. Items 0-2 and 8 are [?].
- Screens [V]: the UpdateUI task draws the base screen for the current mode, then the highest-priority active pop-up, then sends the frame. Rendered pop-ups include PROCESS OVERFLOW (the 270 DSP-load limit), EDITED, the OUTPUT window, USB CABLE, the patch-memory messages and the scroll arrows. The parameter view shows four parameters per page from the effect's own parameter records; SCROLL changes page while it is open and knob k edits column k [I].
- Still open: what mode 1 is and how it is entered, about ten pop-ups, how the home screen, chain and effect icons are drawn, and what the PopUpTimeCounter task does inside.

### System, settings and MIDI (notes/system.md, notes/names_system.tsv)
- Settings store [V]: read c01ec404, write c01ec298, format c01ecfa4, with writes going through the DataStore task. c01fc428 / c01fc830 compare the live settings with the last-saved copy and save on change.
- Global settings [V layout, partly named]: store id 100, 24 bytes holding 34 bit-packed fields (widths from table c026E280), unpacked to words at 11F03F40; minimum, maximum and default per field come from c0289C60. Named so far: output volume, tempo (40-250), AUTO SAVE, CONTRAST, ECO, PRESELECT, tuner output mode, calibration (default 440 Hz), type and flat, BATTERY TYPE, OUTPUT SETTING, USB MIDI CH (0 = OMNI) and power state. Second pass [V]: field 7 = EXTERNAL PEDAL, field 8 = USB audio RECORDING GAIN (0-30, SysEx sub 0x12), fields 13-15 = global output EQ Lo/Mid/Hi, field 29 = the USB CONNECT power choice (set by the USB CONNECT pop-up and at boot from the power-detect pins; it drives GPIO 0x4E, the pin the bootloader also sets for USB-powered updates). MONITOR BALANCE (sub 0x11) and the USB AUDIO mode sit after the saved block and reset at every boot. Fields 18-25 are never read in 1.20 apart from the generic pack/unpack/reset code, so they look like dormant rhythm/looper settings [I]. Field 17 (display or indicator style) and field 27 (a two-way SCROLL option that re-runs the slot-order code) are [I]; field 30 is [?].
- R OUT POSITION is stored per patch [V]: c0231800 stores it, and c0231864 -> c022b0c0 applies it as the chain tap P at 0x11F03254 (audio section above); SysEx sub 0x04 uses the same path. This settles the tap as the R output position.
- Settings over SysEx [V]: 64 20 00 64 <sub>, dispatcher c01e4014; sub-commands 0-18 use table c0294C88, 30-70 use c0294CD4, and 0x6E deletes an effect.
- MIDI input [V]: only Program Change, Control Change and SysEx are acted on; clock, notes and pitch bend are ignored. Program Change selects patch program + 10 x bank, with Bank Select from CC 0/32. No other CC does anything, so effect parameters have no CC map. USB input is filtered by USB MIDI CH: a setting of 0 (or the override flag at c02965AC) accepts every channel, otherwise only channel setting - 1 is accepted [V]; a second parser instance without the filter is most likely Bluetooth LE (a BleMsg mailbox exists) [I].
- Battery [V]: a 10-bit SPI converter read every 100 ms, with a low/OK threshold pair per battery type (105/110, 126/131, 136/141) and hysteresis. A reading above 140 is required before a firmware update is allowed.
- ECO [V]: a timer task ticks every 50 ms, giving exactly 10 hours; it is disabled on external power and posts event 34 on expiry. The handler of event 34 (the actual power-down sequence) is [?].
- Factory reset [V]: rewrites the 100 factory patches from the model data and resets every setting except CONTRAST. Installed effect files are not touched.
- Model data 0x32000-0x67FFF [V]: logo bitmap, factory patches, MIDI identity bytes, model name; "1.00" at 0x67FFC is probably the preset version [I]. c0226360 picks the model by comparing that name with "MS-50G Plus" / "MS-60B Plus" / "MS-70CDR Plus" and then checks it against a 3-bit hardware ID read from GPIO 61, 57 and 58 (c0226314; MS-50G+ 0, MS-60B+ 1, MS-70CDR+ 3), returning -2 on mismatch, which shows "Preset Error!" and stops at boot. So the name chooses the model and the hardware pins only confirm it (checked in the decompile).
- Boot [V]: an empty or corrupt settings store is re-formatted with factory content; bad model data shows "Model different." or "Preset Error!" and stops. No watchdog setup was found.
- VERSION screen CHECKSUM [V method, ? variant]: a 16-bit byte sum over bootloader, model data, MAIN, INFO and the file system (range table c028B330), so it changes when effects are installed. It is computed when the screen opens as a 32-bit byte sum over exactly five ranges, and the screen shows the low 16 bits [V]. This dump gives 0x2CE7, from before the later effect installs changed the file system, so today's pedal will show a different value. The role of c0214490 inside the loop (shared with the effect loader) is [?].

### Tuner (notes/tuner.md, notes/names_tuner.tsv)
- Method [V]: a filtered zero-crossing period tracker. The measurement path uses only integer comparisons; floating-point and the note tables appear only in the table builder, which is why earlier constant searches found nothing.
- Audio side [V]: audio stage 11 (c0293800), every block. It low-passes the mono detection buffer (MS-60B+ set about 400 Hz; guitar set about 1.1 kHz, 4th order) and follows a peak envelope (decay 0.999869, ~60 Hz smoother). Signal below 1/256 (about -48 dBFS) is ignored. Accepted crossings (0.8 slope ratio) write their interval in samples into a 64-entry ring at 0x11F02FA4; intervals over 2205 samples (below 20 Hz) mean no pitch.
- Task side [V]: TunerService (c0231900) runs FUN_c01ee8d0 every two ticks. It locks onto 1-8 crossings per period (two consecutive groups must agree within 26 samples, period 16-2205 samples). It then averages for about 100 ms (more than 4409 samples), or about 15 ms (more than 659 samples) when an effect uses the pitch (checked in the decompile). Pitch is also published per slot at 0xC028B940, so effects can read it.
- Note and needle [V]: the period is scaled by (430 + CALIB) / 440, then octave and semitone come from a quarter-tone table at 0xC0272008 (the bass set starts an octave lower, at 13.36 Hz). The needle has 53 positions (26 = in tune) over +/-45 cents: 1-cent steps near the centre, widening to 2 and then 3-4 cents. The tables are rebuilt in double precision at boot and after every calibration change.
- Types [V]: MS-60B+ CHROMATIC and BASS (6-string B0 E1 A1 D2 G2 C3); the guitar set has GUITAR (7-string), OPEN A, OPEN D, OPEN E, OPEN G and DADGAD. There are no drop tunings; FLAT 0-3 lowers by 1-3 semitones. A note outside the tolerance shows the nearest string with the needle pegged.
- Output modes [V]: entering the tuner (footswitch hold, UI mode 4) ramps two gains. BYPASS takes the effect gain to 0; MUTE also takes the mute gain to 1. Leaving restores both and re-runs each active slot's on/off handler. Which gain is the mix and which the mute is [I].
- Still open: the drawing inside FUN_c01eeee8, the run-time values of the threshold table 0xC0171D90, who reads the per-slot pitch words, and the knob mapping in tuner mode.

### Looper (notes/looper.md, notes/names_looper.tsv)
- Built-in effects, not .ZD2 files [V]: 0x1F000010 MONO-LP and 0x1F000020 STEREO-LP, category LOOPER. Their audio kernels are c01e3244 (mono) and c01e26a0 (stereo); both sit in the descriptors next to the names and the Time parameter (checked in the image). These two functions were described as format converters in the first audio pass; that was wrong. Running as the looper slot's kernel, the looper records whatever the effects before it produce.
- Parameters [V]: Time (MANUAL or quarter-note x1 ... x64), Undo OFF/ON, Stop INSTANT / FINISH / FADE OUT, VOL 0-100 (default 80).
- Storage [V]: 16-bit samples; the mono looper averages L and R. The looper analysis read MONO-LP as 40 s plus a second same-size region (undo); the OS-map analysis reads the same constants as one 80 s region for mono and two 20 s regions for stereo. Which reading is right is not settled. A 2-second pre-roll ring comes first. The minimum loop is 1.5 s, and Time sets the length from the tempo.
- Control [V]: the LooperUI task dispatches 22 mailbox events (table c029517c): record -> play -> overdub <-> play, the three stop modes, undo/redo and clear. LooperAudioEv (c0236500) turns kernel flags 1/2/4 into events 13/10/11. The status word is at 0xC0296644 (0 no data, 1 precount, 5 rec, 6 play, 7 or bit 0x20 overdub, low bits 4 stop, 0x40 finish, 0x80 fade out, 0x100 armed).
- Footswitch on a looper slot [V]: press = event 0 (record/play/overdub cycle); release = event 1 (acts only during overdub); the 1 s hold does not open the tuner and does not reach the looper; a patch change sends event 2 (stop and clear).
- Inferred: rhythm sync (precount, start on the next bar, backdating a start from the pre-roll ring), about 10 ms fades at loop points, event 3 as a remote stop, loops kept in RAM only.
- Still open: where the sample memory sits at run time (the boot-time data init does set the base to 0xC01AE278, and the layout taken literally would overlap the firmware in the inferred 8 MB SDRAM); the overdub mix, VOL scaling and fade length inside the kernels; events 13 and 21.

### Rhythm machine and tempo (notes/rhythm.md, notes/names_rhythm.tsv)
- Patterns [V]: 68 records of 0x7C bytes at 0xC026F194, each with a name, 9 sample filenames, time signature, bar count and an event pointer; a second list at 0xC028A710 gives the display order (GUIDE ... Metro). Events are a start delay followed by [event][delay] pairs ending in F0, with event = (voice + 1) << 4 | level (0-15), at 12 ticks per beat. All 68 decode to 2-bar patterns (Metro: 1 bar). Count-in clicks for six time signatures are at 0xC028B9A0.
- Samples [V]: loaded at run time by filename (Kik1.raw etc., 24 names) through the normal file functions. This pedal has no .raw file in its file system, and every "Kik1.raw" in the flash dump is one of the 53 copies inside MAIN's pattern records (checked). DUMMY.WAV is 80 KB of zeros. So the MS-60B+ carries the shared rhythm code without any drum samples; a missing sample loads as "ERROR" with length 0. Nothing could be extracted.
- Playback [V]: the rhythm is a built-in effect with its own kernel (c021C25C) and parameters OnOff, Rhythm, PATTERN (0-67) and Count (count-in). Like the looper it sits in the chain, so the unexplained runner stages are not the drum mixer. It mixes 9 voices (most likely 16-bit mono at 44.1 kHz [I]) through a 16-step gain table at 0xC02733A8. Sequencer: c01FD440 starts a pattern, c01FDBB8 fires events on ticks, c01FD944 counts beats and bars.
- Tempo clock [V]: driven by the audio sample counter (+16 per block); it adds BPM x elapsed samples and ticks every 220,500, i.e. 12 ticks per beat. Tap tempo (c02242E4) averages the last four taps, ignores gaps over 3 s and limits the result to 40-250 BPM. The running tempo is at 0x11F03FD0; patch load, tap tempo and the BPM screen all write it through one setter, which also sends SysEx 64 20 00 64 02 to a connected editor.
- Tempo for effects [V]: two host services in the effect context, ctx+132 (note length in ms) and ctx+136 (in samples). This is how tempo-synced delays and modulations get the tempo.
- Looper link [V, confirms the looper notes]: the looper switches the clock into a mode locked to its loop length (c0212458), and beat events 7/8/9 drive its count-in and bar-synced start and stop.
- Still open: feature flag 7 on this model (so whether the rhythm can be selected at all on the MS-60B+), the kernel's exact mixing maths, the incoming SysEx path that sets tempo, and the full note-value table at 0xC02672E0.

### SysEx command table and operating system (notes/sysex_os.md, notes/names_sysex_os.tsv)
- Every top-level SysEx handler is now labelled from its code [V]. New findings:
  - 03 reads any DSP memory address (RAM, on-chip memory, peripheral registers): `03 <addr 5x7> <len 2x7>`, reply `02 <addr> <len> <packed data> <CRC>`, limited by the 0x1400-byte reply buffer. It is read-only and not documented publicly (framing checked in the decompile).
  - 2F writes any 32-bit value into a live effect's coefficient buffer, so it can crash the DSP.
  - 28 loads a patch from the host into the edit buffer (zoom-explorer reads it the other way round).
  - 5B, listed as factory reset by zoom-explorer, has no handler in 1.20.
  - 45 (patch write) replies OK even when its CRC check fails.
  - Opening "G6.ZUF" sets a flag; every following write chunk is copied into RAM from C01AE278 upward with no upper limit, over live code. Nothing ever executes that buffer. Together with 2F, 60 10 (format the effect file system), 60 24 (delete files), 01 (arm update mode) and 2D without 2E (audio stays stopped until restart), it is in the dangerous class. notes/sysex_os.md part C classifies every command as read-only, RAM-only, flash-writing or dangerous.
  - The 64 table is fully mapped. Most 64 sub-commands become UI events through a 366-entry ring at C018C2D0. 60 02 is a file-API geometry reply; 60 09 reloads effects and the current patch.
- Tasks [V]: 17 tasks with priorities, stacks and entry functions. Static priorities: 1msTask 31, MainApp 3, Idle 0. The others are set at run time, with AudioProcess highest at 25 and LooperUI at 16.
- Interrupts [V]: four software interrupts (audio 15, EDMA 14, USB 13, clock 13). Only INT4 (EDMA) is routed statically; the SYS/BIOS clock uses Timer64P1 on INT15.
- Start-up [V]: c_int00 -> reset functions and data init -> main -> BIOS_start -> MainApp init (c0221d10) -> task activation (c01e3b54) -> UI loop.
- Memory [V layout, I size]: L1D is split into 16 KB cache and 16 KB on-chip RAM, which holds all audio buffers. The full map is in the notes, with about 406 KB of SDRAM that nothing references. The SDRAM controller settings fit a 64 Mbit x16 part, i.e. 8 MB [I, strong].
- The looper's memory placement is still open: the base really is C01AE278 at run time, and the layout from the constants would overlap code. Reading the looper pointers with command 03 while recording, and comparing with the 8 MB mirror, would settle it without writing anything.

### Live memory check with command 03 (2026-11-28, read-only, tools/zmem.py) [D]
- tools/zmem.py sends only command 03 and only for RAM ranges (SDRAM window, L2 and L1D RAM); peripheral registers are refused because reading them can have side effects. The reply carries the data and a CRC, as decoded from the handler.
- SDRAM is 8 MB [D]: C0800000 reads the same bytes as C0000000 (the address wraps at 8 MB), and the static parts of C8FB5000 and C07B5000 are byte-identical (offsets 0x4000, 0x9000, 0x12000; only a live buffer at the start differs between reads). So C8FB5000 is a mirror of the top of the 8 MB part.
- The region table at C02758A8 on the running pedal matches the analysis: six delay regions C0378000-C0781980 and entry 6 = {C01AE278, C01AE27C, 4}. The looper limits at C029664C/C0296650 hold 80,000 / 40,000 (the mono default), and the looper pointers C01AE0F4-C01AE114 are all zero. Live firmware variables sit immediately after C01AE278. The start of SDRAM (C0000000) holds a loaded ZD2 file ("ZDLF" header), i.e. an effect cache.
- Looper on this model: the MS-60B+ manual describes no looper and no rhythm machine, and the pedal's effect list (FLST_SEQ.ZT2) and file system contain no MONO-LP/STEREO-LP or rhythm entry. The looper and rhythm code is shared with the other MS Plus models and stays dormant here; it would only run if a patch contained ID 0x1F000010/0x1F000020, which the pedal's own UI never creates. That explains why the looper layout from C01AE278 cannot fit: it is never exercised on this model. Where the looper buffer sits on the models that offer it (e.g. MS-50G+, which likely has more memory or a different layout) is outside this pedal's scope. A recording test was therefore not possible without writing a patch, and was not done. Not to be confused with LOOPROLL.ZD2 (LoopRoll, SFX, id 0x09000010, v1.10), a normal ZD2 effect on this pedal: a tempo-synced sample-and-hold loop roll with Time, Duty, Balance and ON/OFF (LATCH/UNLATCH footswitch mode). It is not the built-in looper. Measured on the pedal [D] (tools/zslots.py, read-only): with no time-based effect running, all six delay regions were static. With a BPM module in slot 0 at 70 BPM and LoopRoll in slot 1 (Time x4) running, only region 1 (C0424440) changed: 11 of 16 sample points held data and 5 changed within one second, while regions 2-5 stayed empty. The contents are 32-bit floats with audio-like values. So each slot k owns the delay region C0378000 + k x 0xAC440, indexed by slot position, and 705,600 bytes = 176,400 floats = 4.0 s of mono audio at 44.1 kHz per slot. LoopRoll's x4 loop at 70 BPM (3.43 s) fits inside it. This is also the practical ceiling for any delay, reverb or loop time a ZD2 effect can use from its slot buffer. A second, denser read while LoopRoll played (64 points across the region plus the slot's 672-byte state buffer at 0x11F01400 + 1 x 0x2A0, three passes about 0.1 s apart) showed audio across the whole 4 s region, with the only changes at the moving write position. State word +4 held 0x43740, then 0x40600, then 0x3D6C0: a byte offset into the region that counts down by about 0x3140 per pass. So LoopRoll writes a descending ring buffer over the full region and keeps its write offset in its own state buffer; state word +0 changes every pass and looks like a float sample. This also confirms on the device that slot k's state buffer is at 0x11F01400 + k x 0x2A0 (boot setup FUN_c0231220) [D].

### Final wave: tempo and audio (notes/audio_engine.md 9d, notes/rhythm.md 9-10)
- Note-value table [V, checked]: 0xC02672E0 holds 71 entries of three 16-bit values {a, b, c}, value = a x b / (100 x c) quarter notes: 0 = 1/16, 1 = 1/8 triplet, 2 = dotted 1/16, 3 = 1/8, 4 = 1/4 triplet, 5 = dotted 1/8, 6 = x1, 7 = x1.5, 8-70 = x2 ... x64. These are the Time choices of tempo-synced effects such as LoopRoll.
- Tempo services [V]: ctx+132 returns the note length in 1/100 ms, ctx+136 in samples, at the running tempo 0x11F03FD0. When the length exceeds a limit the calling effect passes in, the service halves it until it fits; the host itself does not enforce the 4 s slot region. So a long setting at a slow tempo plays at half (or a quarter of) its nominal length rather than overrunning, provided the effect passes its buffer size, as stock effects most likely do [I].
- Incoming tempo [V]: SysEx 64 20 00 64 02 <value> -> c01e4014 -> table 0xC0294C88[2] = c01e424c -> FUN_c02242a4, which writes the patch edit buffer and 0x11F03FD0, marks the patch edited and redraws. Neither function checks the 40-250 range.
- Output stage c0293fc0 [V]: two DAC channels; integer samples from 0x11F029C0 / 0x11F02A00 (the input conversion buffers, reused) are polarity-inverted and interleaved into a 4 x 128-byte transmit ring.
- USB audio [I]: c021e7ac-c021e96c look like the streaming unit. Host playback arrives as Q31 at 0xC01AD0D8 and is converted to float; the record send leaves from 0xC01AD158 after clamping, Q31 conversion and the master gain 0x11F0320C, through 0xC01AD258 and the endpoint writer FUN_c01fb2ec. How these buffers connect to the audio task (pre- or post-chain), and where RECORDING GAIN and MONITOR BALANCE are applied, remain [?]; no code or data reference to the USB converters was found.

### Final wave: user interface (notes/ui.md 13-15, notes/ui_bitmaps/home.png, sheet_final.png)
- Each mode has its own base-screen drawer (table c0295760) [V]. HOME is drawn by FUN_c01fba24; its rendered chain-view bitmaps are the hints SELECT EFFECT, PUSH, LIBRARY and MOVE (empty slot and reordering) [V, rendered]. While the USB-mode flag is set, HOME and the patch list are replaced by a large USB symbol screen [V].
- Tuner screen [V]: drawn by FUN_c020762c: a -50 to +50 cent dial bitmap, a 5-line-wide needle placed from a 101-entry coordinate table, the note name, a flat / in-tune / sharp marker, an info line, and the front LED set to in tune or not. FUN_c01eeee8 is the needle smoothing filter, not the drawer.
- Mode 1 [V content]: the patch-memory list. SCROLL steps +/-1, MEMORY +/-10, with a 4-frame scroll animation, wrapping 0-99; the footswitch confirms. What switches into mode 1 is [?]. On HOME, MEMORY up/down either change patch directly or only pre-select it, depending on a flag that is most likely PRESELECT [I].
- Menu [I]: items 0 and 1 have no label or picture (hidden entries); item 8 is EXIT; item 2 is [?]. Pop-up bits identified from bitmaps: 30 text-entry frame (patch name), 27/28 move/insert marker, 26 tempo indicator; bits 1, 3, 10, 11 and 15 are [?].
- PopUpTimeCounter [V]: every 64 ms it counts down the timers of up to 31 timed pop-ups and clears each one when it expires.

### Residue wave (2026-11-28; notes/residue_audio_system.md, notes/residue_ui.md, live checks in pedal/watch/)
USB audio interface (dormant on all models this build supports)
- Two complete USB profiles are in the image [V, checked]: VID 1686 PID 07AF at 0xC026748C (2-in/2-out audio plus MIDI) and PID 07A1 at 0xC0267630 (MIDI only). The pedal enumerates as 07A1 with a single MIDI interface [D, Windows device list]. c01f5514(pid) picks the profile from the USB AUDIO mode value: non-zero gives 07AF.
- The mode getter c01fc2d8 is hard-wired to return 0 (MVK.L1 0,A4 at c01fc2da) while its neighbour still loads MONITOR BALANCE from 11F03FC8 [V, checked]; the setter also stores a constant 0 (c01fc028). No model or feature-flag test is involved. The build names only MS-50G+, MS-60B+ and MS-70CDR+; the MS-80IR+, which does offer a 2-in/2-out interface (its manual: 44.1 kHz/32-bit, send after the effects, return mixed after the effects, USB REC GAIN -15..+15 dB, USB MONITOR 0-100 reset to 50), has its own firmware.
- Menu item 3 USB AUDIO is not hidden by a test; it is simply absent from the 20-entry menu order list at 0xC028AF78 [V, checked].
- The streaming code is present but nothing calls it [V, no call, pointer or MVK pair found]: c021e880 (IN endpoint), c021e894 (OUT endpoint) and the mix stage c021e9f4 (record send = bus x rec gain into 0xC01AD158, then master gain; playback from 0xC01AD0D8 mixed in with gains at 0x11F0328C-94). The per-block routine c02941e0 never runs it; only the gain init c021eb6c is linked. Gain laws [V]: RECORDING GAIN = 10^((v-15)/20), i.e. -15..+15 dB; MONITOR BALANCE splits into two gains around 50 through a 51-step curve (shape [?]).
- So enabling USB audio is a code modification, not a toggle: flipping the getter (one halfword at main_img.bin offset 0x4E05E) would only make the pedal enumerate as a 2x2 audio device carrying no audio. A working interface also needs the mix and endpoint code linked into the audio loop, block/USB-frame matching (16-sample blocks vs 1 ms frames, [?]), and a repacked image the updater accepts, and it depends on the recovery route that is still untested. Not attempted.
Audio stages and output
- Stage 8 (c0293230) [V maths, I purpose]: combines the two ADC words, each through a 1st-order low-pass (-3 dB near 1.96 kHz); channel 0 is scaled by 0.0602 (-24.4 dB), and the output crossfades to channel 1 as channel 0's peak passes 0.75 FS (fully by 0.93 FS). Stage 10 is the stereo variant (MS-70CDR+). Stages 12/13 apply the patch-load input fade (0x11F0324C, ramped by c0216a00) and clear the aux buffer 0x11F02AC0 each block.
- c0292004 / c0292780 [V]: dry/wet mixer, bus = g3250 x (g3230 x g3238 x (m x bus + (1-m) x aux) + g3234 x dry), dry at 0x11F02B40, m at 0x11F0323C. By this formula the tuner output functions c01f8f84 / c01f8fd0 pass dry / give silence, i.e. the mute and bypass names in notes/names_tuner.tsv look swapped [?, to recheck].
- c0293ac0 is the DAC output stage on both L and R [V]: a fixed high shelf (+9.3 dB at Nyquist, half gain near 5 kHz), x1.862 (+5.4 dB), 0.1 Hz DC blocker, clamp, Q31, master gain 0x11F0320C, written to 0x11F029C0 / 0x11F02A00.
- OUTPUT VOLUME is linear [D]: changing it from 100 to 90 changed 11F03F40 and the 34-float gain block at 0x11F03140 (used by c0294920) from 1.0 to 0.9 exactly.
System
- Power-down after the ECO timer (event 34, c01e4bd4 -> c0233dec) [V; pin roles I]: master mute, LCD blank, ST75256 display off and sleep, GPIO 64 low, GPIO 49 then 48 low (codec off), GPIO 77 high (power latch), then sleep forever. Nothing is saved.
- c0214490 [V]: a wait loop that keeps handling UI events in steps of up to 25 ms and re-posts protected events (table 0xC028B188); the checksum loop calls it once per 4 KB block. It does not touch the sum.
- Flash write protection [V]: the main firmware's flash driver (c020c800-c020ca24, the only SPI1 CS1 code) uses only opcodes 05, 06, 20, 02, 0B and D8; it never writes the status register (no 01/31/50), so MAIN never sets or clears the protection bits. The bootloader was not checked.
User interface
- RAM state words [V, confirmed live D]: current mode 0xC01AE154 (0 HOME, 1 patch list, 2 effect browser, 3 MENU, 4 TUNER), last processed mode 0xC01AE158, return mode 0xC01AE15C (0/1); pop-up mask 0xC0296100 (bit n = pop-up n) with millisecond timers at 0xC0296108 + 4n; menu cursor 0xC0296660 (selected id = word at 0xC028AF78 + 4 x (cursor+1)), list length 0xC0296664 (20 on the MS-60B+), current menu screen 0xC02968D4 (descriptor pointer; item 1 = the menu list itself). Live on the pedal: MENU read mode 3, TUNER 4, effect browser 2, HOME 0; the cursor read entry 12 = USB MIDI CH while the user was on it; SCROLL on HOME set pop-up bit 15 with timer 1000 ms, cleared about 1 s later (earlier on the next press) [D]. Tools: tools/zwatch.py (snapshot and diff), tools/zui.py, tools/zpoll.py, all read-only.
- Menu on the MS-60B+ [V, cursor confirmed D]: 25 BPM, 14 MOVE EFFECT, 9 PATCH NAME, 30 R OUT POSITION, 17 REVERT PATCH, 10 SAVE/COPY, 18 NEW, 19 ERASE, 24 OUTPUT (volume), 6 AUTO SAVE, 22 PRESELECT, 28 LIBRARY SOUND, 29 USB MIDI CH, 23 BATTERY TYPE, 4 BACKLIGHT, 5 CONTRAST, 16 ECO, 12 FACTORY RESET, 7 VERSION, 27 HELP. c0208590 removes R OUT POSITION on models whose index (0xC02963AC) is not 1. Never in the list: 0, 1, 2 (an unused TUNER picture, no handlers), 3 USB AUDIO, 8, 11 OUTPUT AMP/LINE, 20 START-UP, 21 EXTERNAL PEDAL, 26 USB BUS POWER (opens by itself when USB is connected, c01d7424).
- Settings field 27 = OUTPUT AMP/LINE [V] (item 11 draws the AMP and LINE pictures; SCROLL sets it); so field 28 is most likely the START-UP "show at start-up" option [I]. Field 30 = LIBRARY SOUND [V]: 0 = single effect sound, 1 = patch memory sound; on entering the effect browser with 0, c0223218 turns the other slots off and c0223140 restores them. Confirmed live [D]: entering the browser set another slot's on flag (11F03B4C) and gain (11F00348) to 0.
- Mode 1 (patch list) is never entered in 1.20 [V]: every mode change goes through c021f3f8, and none of the 14 call sites of c01d6b50 passes 1. Dormant like pop-ups 1, 3, 10 and 11, which have show functions that nothing calls (bit 11 would draw off-screen at x = 234). Pop-up 15 = the 1 s chain mini-map after SCROLL selects another slot [V, D].
- HOME draws one effect, not six [V]: the 102x128 effect picture at x = 29. The 6-slot layout exists only in the chain mini-map c0203ae4 (pop-ups 15 and 26): 16x22 blocks at a 24-pixel pitch, x = 12 ... 132, y = 89 (87 when an R OUT tap is set), drawn mirrored. Corrections to the final-wave UI notes above: item 1 is the menu list itself, not a hidden entry; pop-up 26 is a framed chain box, not a tempo indicator; no BPM indicator on HOME was found; tools/ui_overlays.py has show and clear swapped (c020dbf0 shows, c020dc40 clears).
- ZIC icons [V, checked on the pedal's 104 files by the agent]: "ZBMP" magic, u32 header length 0x18, image 1 size at +8/+10 (72x97), image 2 at +12/+14 (102x128), flag at +16, then two raw 1-bit images in the firmware bitmap layout; no compression. c01c3140 builds the name (<effect>.ZIC, or IR.ZIC for category 0x1B) and c01c31b8 reads up to 4 KB into 0xC0197BE8. HOME draws image 2.
- Battery [V]: there is no small battery icon; at battery level 0, after 3 s without a key (outside the tuner), the whole screen is replaced by a "LOW BATTERY!" bitmap (0xC02512E8) until the next key.
- PRM2 [V]: 33 bit-packed fields (packer c0222d64, widths 0xC026EA78) from the current patch buffer. Identified: 7 patch level 0-120 (byte 9 is 0x80, correcting patch_format.md), 8 edit slot, 9-12 slot sequence, 13 R OUT POSITION, 19 BASS AMP slot mask, 21 LINESEL slot mask, 31 tempo; 22-30 written only by SysEx code; 0-6, 14-18, 20, 32 open.

### Impulse responses (2026-11-28, notes/ir_path.md)
- Bass amp cabinets [V]: when the chain is built, every class-0x80 slot (the 11 bass amp models) loads "<effect file>.ZIR" (FUN_c01f89d4 -> FUN_c01dbbe4) into its slot descriptor buffer: 3 x 512 float32 on the MS-60B+ (3 x 256 on the other models). Each file holds three time-reversed 512-tap IRs (11.6 ms) of similar shape, most likely three mic/cab variants [I]; a missing file gives neutral unit impulses.
- User IRs [V]: the MS-80IR+ import path is present and active in this build: boot creates IR000/IR001.ZIR (2,048 floats), IR_INFO.BIN and DUMMY.WAV; SysEx 64 21 deletes DUMMY.WAV, SOURCE.WAV is uploaded, and SysEx 64 27 <slot> <name> converts it (PCM WAV, 1-2 ch, 44.1-192 kHz, 16/24/32-bit, max 80 KB) into IR000.ZIR. 64 27 is the IR import, not a patch rename (correcting sysex_os.md). Only slot 0 is accepted. The loader that would give a user IR to an effect (c01dd048) is never called, so nothing plays user IRs.
- Routes: replace a cabinet .ZIR (no firmware change, untested), connect the user-IR loader with a firmware patch plus a playing effect, or build the IR into a custom ZD2. Taken: custom ZD2 effects playing a user .ZIR, with a small firmware patch (see "Custom user IRs" below).

### MS-80IR+ comparison (2026-11-28; notes/ms80ir.md, notes/ms80_usb.md, notes/ms80_ir.md; offline, nothing run)
- Package and build [V]: the MS-80IR+ updater 1.10 uses the same container and flash layout (INFO 149000, MAIN 068000); its MAIN is a separate build (model "MS-80IR Plus" only), 21 KB larger, clocked at 456 MHz (needs the C6745's 456 MHz grade and a 1.3 V core: different parts, see section 10), with USB PIDs 08C1 (audio) / 08C0 and a DSP chain budget of 314.0 (MS-60B+: 270.0; both checked as float immediates 0x439D0000 / 0x43870000).
- USB audio [V, call order checked]: the MS-80IR+ runs the same USB-audio code as the dormant MS-60B+ code, at other addresses. Its per-block runner c0296840 calls, after the -3.8 dB trim: OUT read c0295314 (= MS-60B+ c021e894), mix c0295488 (= c021e9f4), IN write c0295300 (= c021e880), then volume and the DAC output stage. Its mode getter c01f2238 reads RAM 0x11F02E68 (MS-60B+ c01fc2d8 returns 0). Both use asynchronous isochronous endpoints with a 10.14 feedback endpoint 0x81 (identical descriptors); an empty playback window gives a silent block, a full record window drops the block; 32-bit samples (24/16-bit paths exist). Patch plan for the MS-60B+: enable the getter, replace the call at c0294358 (to c0294520) with a ~0x20-byte stub calling c0294520, c021e894, c021e9f4, c021e880; optionally add menu item 3 and change the audio PID 07AF -> 08C1 so Zoom's signed driver binds. Cost about 2 % of the DSP per block [I]. Open: free code space for the stub; the ring buffer behind run-time driver pointers.
- MS-80IR+ driver [V, unpacked offline]: the INF installs only for USB\VID_1686&PID_08C1&MI_02 and is covered by a signed catalog; the ASIO DLL searches for the same ID string; the kernel driver is a generic USB audio class driver without a PID 08C1 check. Editing the driver would need driver-signature enforcement off (not recommended); Windows' own USB Audio 2.0 driver or a PID change in the pedal firmware avoid that.
- User IRs on the MS-80IR+ [V, slot table checked]: "IR1.ZD2".."IR80.ZD2" are virtual effect IDs 0x1B000010+n (table C024B628, "IR  1" / "IR1.ZD2" ...) mapped to a built-in IR effect in MAIN, not files. Storage is IR000..IR079.ZIR (2 x 2,048 float32, time-reversed, 16 KB), IR_INFO.BIN (presence bitmap + 80 names of 21 bytes) and INFBKUP.BIN. Import is the same on-pedal design as the MS-60B+ code but extended: 64 21, upload SOURCE.WAV (up to 160 KB), 64 27 <slot 0-79> <20-char name>, 64 4A <slot> deletes; PCM 16/24/32-bit or float, 1-2 channels, 44.1-192 kHz; 88.2/96 and 176.4/192 kHz are decimated with a 5th-order IIR low-pass, 48 kHz is resampled to 44.1 kHz by plain linear interpolation; truncated to 2,048 taps with a 128-tap fade; no normalisation.
- Playback [V]: the built-in IR effect (parameters OnOff, IR, LO, HI, BAL, VOL) loads the slot's .ZIR from its init (c01fe5c8 -> c01d0470, the counterpart of the MS-60B+'s uncalled loader c01dd048) into a 16 KB SDRAM buffer published as ctx word 63, and runs a direct time-domain FIR (mono 2,048 taps, stereo 2 x 1,024), plus EQ, with DSP load 83.0 (checked at c01c6a20). When an IR is in the chain the amp cabinet files are not loaded and each amp's +0x10 handler gets flag 0 instead of 2 [V code, I meaning: cabinet off].
- What the MS-60B+ lacks for user IRs [V absence, I size]: the IR effect itself (handlers, parameter table, FIR kernel, about 4 KB of code), a 16 KB SDRAM buffer and its ctx publication, the loader hook mapping 0x1B0000xx IDs to a built-in entry, list registration with load 83, the call to the loader, and the cabinet-off flag; its import accepts slot 0 only (8 KB mono). Cost: 83 of the MS-60B+'s 270 units (about 31 %); IR + the heaviest bass amp (142) = 225, which fits. Porting it is a larger firmware change than USB audio; a custom ZD2 with a built-in IR, or a replaced cabinet .ZIR, remain the low-effort routes (notes/ir_path.md).

### USB audio enabled on the MS-60B+ (2026-11-28/29, notes/recovery_test_plan.md phase 5) [D]
- A 33-byte patch to MAIN (mode getter c01fc2da returns 1; a 32-byte hook over dead code at C01DC6A0 calling the trim c0294520, then USB OUT read c021e894, mix c021e9f4 and USB IN write c021e880; the runner's call at c0294358 redirected to the hook) was repacked with tools/zpack.py and installed with a copy of Zoom's updater. VERSION shows the predicted checksum 43B8; flash dumps show only the three patched MAIN sectors changed.
- Windows enumerates PID 07AF with an audio interface (MI_00) and MIDI (MI_03) on its in-box USB Audio 1.0 driver: playback and capture endpoints "Line (ZOOM MS Plus Series)", 2 channels, 44.1 kHz, 32-bit. MIDI still works.
- On an Android phone over USB-C, playback works (host left -> OUTPUT L, host right -> OUTPUT R, mixed with the live bass at the fixed monitor balance 50) and recording from the pedal works. Each output jack is mono.
- Menu items like the MS-80IR+ (phase 7, notes/usb_menu_port.md) [D]: a first attempt that put the old USB AUDIO screen (item 3) in place of HELP showed garbled graphics and ignored the knobs (phase 6, checksum 43A0). Phase 7 instead extends the MENU list to 22 entries (moved to C0203828, length cinit 20 -> 22): USB MONITOR (id 2, 0-100, not saved, 50 at power-on) and USB REC GAIN (id 3, -15..+15 dB, settings field 8, saved) after ECO MODE, nothing removed. Both use the stock single-value screen (enter c021fe44) with new handlers at c022e620-c022e73f and the MS-80IR+'s 40x45 label / 78x77 picture bitmaps at c025d250-c025da5f. Installed 2026-11-29 with checksum D6E3 as predicted (the first updater run crashed partway and left the pedal in the bootloader answering "1.00"; a rerun completed). On the unit: graphics correct, both screens open, knobs change the values, press returns. On Android: USB REC GAIN changes the recorded level audibly and visibly between -15 and +15 dB; USB MONITOR works with Zoom's law, a linear crossfade per side (c02288f0: a = min(MB, 50), b = min(100-MB, 50), gains a/50 and b/50 through curve type 0 of c021a880 = linear), so the far side is only -34 dB at 1 and mutes only at 0/100 - identical code on the MS-80IR+. Not yet checked: REC GAIN kept across a power cycle.
- Not done: ASIO use on Windows (ASIO4ALL over the in-box driver), latency and long-run measurements. Stock firmware is restored with Zoom's original updater.

### Custom user IRs on the MS-60B+ (2026-11-29 to 12-01; notes/ir_firmware_patch.md, customir/README.md) [D]
- Design (user's): three fixed effects CUSTOMIR1/2/3 (MBCSTIR1/2/3.ZD2, ids 0x0900A002-4, SFX group, StompHacks
  clean-room build), each playing its own `MBCSTIRn.ZIR`. They follow the MS-80IR+ IR effect: mono, LO / HI EQ
  (same filter designs), 1,536-tap direct FIR, BAL crossfade with the dry signal (minus side inverts the IR), VOL.
  The IR uses the slot's existing 3 x 512-float cabinet buffer (time-reversed, 34.8 ms); the input history lives in
  the upper half of the same 12,304-byte SDRAM buffer. INFO word0 0x80 (amp class) makes the firmware load the file.
- Stock rules found on the way [D]: Zoom allows only one amp per patch (two stock amps are refused too; an effect
  in the BASS AMP group with class 0x80 counts as one, and moving CUSTOMIR to SFX lifted it), and .ZIR files load only for BASS AMP group effects of class 0x80 (gate c01d60e4 -> c01f6ca0 compares the
  slot's group with 5). So a firmware hook is needed whatever group a user-IR effect has.
- Firmware phase 8D = phase 7 + 628 bytes, in dead space freed by disabling the never-used on-pedal WAV import
  (SysEx 64 27, now returns its own error code): ir_gate (c01dcf00) lets the CUSTOMIR ids load their .ZIR;
  ir_load (c01dcda0) gives amp slots, while a CUSTOMIR is in the chain, neutral impulses of height 1/DynIR Coe[1]
  (per-amp table at c01dcf80), so the amp's cabinet path is flat at the same level and its Cabinet knob changes
  nothing; cand_load (c01dd040, hooked at c01c3d18) makes a second CUSTOMIR read as load ~1000 so the stock 270
  budget check refuses it; cir_in_chain (c02027c0). Installed 2026-11-29 (VERSION CHECKSUM 3D23 with CUSTOMIR1
  installed). Confirmed live: each CUSTOMIR buffer holds its .ZIR byte-exact, amp cabinet neutral (e.g. SVT 14.9624
  x 0.0668 = 1.0000) and back on removal, second CUSTOMIR refused, no audible change across the Cabinet knob.
- DSP load, measured with a TSCL cycle probe: first kernel 21,054 cycles per call (~92 units); the second kernel
  (four outputs per pass, inner loops at the two-multiplier limit, 6-term correction for overwritten history)
  15,471 cycles (~67 units, -27%), declared 68 (Zoom's 2,048-tap IR effect: 83). Same sound by ear.
- CustomIR Manager (customir/manager, Windows exe): shows which CUSTOMIR has an IR, converts a WAV the MS-80IR+ way
  (resample to 44.1 kHz, 1,536 taps, 128-tap fade, no normalisation) and uploads it with read-back. Live-tested.
- Not done: stereo IRs, IRs longer than 1,536 taps (the slot buffer is the limit), and an IR in a slot other than
  these three effects.

### Backlight colour and phase 8E: fixed colour (2026-12-05; notes/backlight_color.md) [V; installed and confirmed on the unit 2026-12-05]
- How it works today:
  - The RGB backlight is driven by three eHRPWM duty channels, all set through one function, c022e780(0, idx).
  - There are 16 palette colours.
  - MENU > BACKLIGHT (settings field 17) is NORMAL/BRIGHT and picks between two palettes, the second at about 2x
    the duty. The old reading "display/indicator style" was wrong.
  - Colours by screen: an effect slot shows the colour of its category (c02266d8 -> c0226540), menus and start-up
    show white, and the tuner shows green when in tune and white otherwise.
- Phase 8E (build/ledcolor8e, on top of 8D): a new MENU item LIGHT COLOR (id 15, right after BACKLIGHT).
  - Values: DYNAMIC (stock) or one of WHITE, RED, ORANGE, YELLOW, GREEN, CYAN, TEAL, BLUE, VIOLET, PINK.
  - The choice is stored in the dormant settings field 18, which the firmware's own changed-settings check saves.
  - The 7 non-tuner colour calls go through a wrapper that substitutes the fixed colour. The tuner and the
    blank (off) call are untouched.
  - BACKLIGHT NORMAL/BRIGHT still sets the brightness.
  - New code and our own bitmaps (1.5 KB) sit in the dead helpers of the WAV import driver that 8D removed.
  - 1,478 bytes differ from 8D. MAIN sha256 1baf2c8c..., updater 9e46be8d...
  - Expected VERSION CHECKSUM was the 8D value + 0x355D; the pedal shows 1292 because the file system had changed
    since the 3D23 reading. Read-only dumps (pedal/post8e_a/b.bin, identical) show MAIN = the 8E image byte for byte
    and their five-range sum is 1292, so 8E is installed [D].
- Live test [D]: all 10 colour names match, so the R/G/B order is confirmed. Fixed colour holds across effects and
  MENU, NORMAL/BRIGHT sets its brightness, the tuner keeps white/green, and the choice survives a power cycle. "DYNAMIC" overran the value line;
  phase 8E2 (build/ledcolor8e2) renames it AUTO; installed 2026-12-05, CHECKSUM 12E5 as predicted [D] (current).

### Compressor gain-reduction meter: study (2026-12-22; notes/gr_meter.md) [V static, D live; nothing built]
- Goal (user): show a compressor's gain reduction (GR) on the display, as backlight colour, or on the red LED.
  The user wants it exact, like a hardware compressor's meter, so the effects' own gain values are read rather
  than estimated from levels around the slot.
- Where effects keep data: the instance record of slot k (0x11F02C00 + k*0x18) points to its coefficients
  (0x11F00000 + k*0x348) and state (0x11F01400 + k*0x2A0); the slot's effect id is at 0x11F03AF8 + k*0x54 + 4.
  The kernel loop calls each slot through `CALLP c0238ce0` at c0294324, a possible hook point.
- A GR source was found for all 9 compressors on the pedal (8 stock + the user's FETCOMP; SQUEAK5G is a drive):
  - one stored, smoothed linear gain, GR = 20*log10(g), confirmed in code and live: 1176 LIMITER (state +0x18),
    160 Comp and Glam Comp (state +0x0C), BlackOpt (state +0x10), OptComp (state +0x08);
  - DYN Comp: an OTA model, audio x c^2 with c = coef +0x18, GR = 40*log10(c) [I];
  - MB Comp: one gain per band at state +0x1D0 / +0x1D4 [D, not traced in code];
  - DualComp: circuit model, one gain per band at state +0x00 / +0x04, band order and rest value unconfirmed [I];
  - FETCOMP (MBFETCMP, the user's own effect): no stored gain; computed from envelope (state +0x00), IN
    (state +0x08, threshold = -60*IN dB) and ratio slope (state +0x4C) [V, D].
- Red LED: GPIO 25, on/off only (c0225c84; state byte c02962e0; blink table c02962e8 run by c021d734).
  Backlight: any RGB duty via c022c400. Screen: free strips left and right of the effect picture.
- Read-only tools: tools/gr_probe.py, gr_record.py, gr_scan.py (section 12). Knob ranges as the pedal shows
  them: notes/gr_meter.md section 6.
- Parked by the user (2026-12-22, "Not now"): no phase 8F design or build yet.

### Published for community testing (2026-12-01; notes/ir_firmware_patch.md section 17)
- Effects and Manager: https://github.com/matheusbrasil/customir (MIT).
  - Source and tools only; release v1.0 carries the built effects and the Manager exe.
  - No ZOOM files and no IRs.
- Firmware: https://github.com/matheusbrasil/unofficial-zoom-ms60bplus-firmware (MIT), as a patcher with no ZOOM
  code. It turns the user's own official MS-60B+ 1.20 updater into the tested test updater, byte for byte: 8E2 by
  default since 2026-12-05 (commit a8a8e46), 8D with `--8d`.
  - It applies our 1,200 bytes and copies the four MS-80IR+ menu pictures from the user's MS-80IR+ 1.10 updater.
  - It checks every input and output by SHA-256.
  - 2026-12-01 fix (commit 1d1b393): the patcher's slot loop no longer reads the INFO section header as a slot.
    MAIN and the output were never affected.
  - `docs/CHANGES.md` there lists every change against 1.20: phase 5 USB audio, phase 7 menu items, phase 8D
    custom IRs, phase 8E2 LIGHT COLOR.
- Analysis: https://github.com/matheusbrasil/firmware-ms60bplus-analysis (MIT): this report, the notes, name
  tables and tools.
  - Added guides for the safe path, adding features (phases 5, 7 and 8D as worked examples) and working with AI
    agents, a feature index, a tools guide, and tools/extract_main.py.
  - No decompiled code, listings, rendered bitmaps or binaries.
- All three repositories link to each other.
- All are marked as unofficial, test-only and not supported by ZOOM. All credit thammer/stomphacks,
  thammer/zoom-explorer and mungewell/zoom-zt2 for what was taken from them.

### MIDI control compared with the MS-80IR+ (notes/midi_compare.md)
- Both firmwares share the MIDI receive code [V; CC handler c021cfc0 checked]: Program Change selects patches (PC + 10 x bank; 0-99 on the MS-60B+, 0-79 on the MS-80IR+) with Bank Select CC0/CC32 remembered; every other CC, notes, pitch bend, aftertouch, MIDI clock and Start/Stop are ignored; receive channel OMNI or 1-16. Neither pedal sends PC/CC/clock on its own. Everything else is controllable only through Zoom SysEx (e.g. 64 0D patch, 64 0B/0C tuner, 64 20 parameter edit). SysEx tables are the same except the MS-80IR+'s 64 4A (IR delete) and its extended 64 27.
- MIDI over USB only; the BLE MIDI input routine (MS-60B+ c02351cc) is set up but never called on either model, and no radio is known. Possible MS-60B+ additions [I sizes]: CC map ~150-300 B, MIDI clock to tempo ~200-400 B, PC out on patch change ~20-40 B.

Note: Zoom's update guide states that reverse engineering of the software is restricted under its terms. That is worth keeping in mind before this analysis, or anything built from it, is shared or published. What has been published (section 14, "Published for community testing") holds no ZOOM code or data; the published READMEs and code still describe firmware internals (addresses, and knob laws decoded from the firmware).
