# MS-60B+ fw 1.20: complete SysEx table and OS / memory map

Static analysis of work/fw_clean.c, code.dis and fw.lst. Nothing was sent to the pedal.
Tags: [V] read from handler code, [I] inferred, [?] unknown. "msg[n]" = byte n of the
received SysEx, counted from F0 (msg[3] = device byte 6E, msg[4] = command).
"5x7" = 32-bit value as 5 little-endian 7-bit groups; "2x7" = 14-bit value.

## Part A - SysEx command set

### Framing and common replies [V]
- Dispatcher C021CCE0: msg[1]==7E with msg[3]==06, msg[4]==01 -> identity reply (FUN_c0215608).
  Otherwise msg[4] indexes three contiguous tables: C0294B8C (cmd 01-12), C0294BD4 (28-33),
  C0294C04 (44-64). Unlisted commands fall through to C021CEF8 (no reply).
- Status reply FUN_c01d02b4(msg, s): `F0 52 00 6E 00 <s & 7F> F7` (template C02757B8).
  s = 00 OK; 0D = needs PC mode; 0E = refused; 0A/10 = patch number out of range; 07 = bad length;
  0B / 65 = update arm accepted / refused; 64 (100) = wrong model.
- Packed payloads: 1 header byte (bit 6..0 = MSB of the next 7 bytes) per 7 data bytes
  (FUN_c01d0398 / FUN_c01d0a30 / FUN_c01c0fac). CRC-32 register (init FFFFFFFF, no final
  inversion) sent as 5x7 after the data where flagged.
- All replies go out through the transport callback at msg_ctx+0x2C4C (FUN_c01cff00 / c01d0578),
  built in a 0x1400-byte buffer at msg_ctx+0x1400; multi-byte builders append via FUN_c01d0358.
- Patch numbers in requests are decimal-coded: n = c + (b + a*10)*10 style digit groups
  (FUN_c01d1070, c01d1bb8, c01d1d34); always rejected if n >= 100.

### Top-level commands
| Cmd | Handler | Request | Reply / effect | Tag | vs public projects |
|---|---|---|---|---|---|
| 01 | c021cc98 | `01` | arm firmware update: if FUN_c022978c (external power or battery OK) writes flag 0x31FFC = 1 only in "USB from computer" state else 0, reply status 0B; else status 65 | V | zoom-explorer: "enter firmware mode" - agrees |
| 03 | c01d1a90 | `03 <addr 5x7> <len 2x7>` | reply `02 <addr 5x7> <len 2x7> <packed bytes read from DSP address addr> <CRC 5x7>`: **raw read of any DSP memory address** (RAM, on-chip, peripherals), not flash; length limited by the 0x1400 reply buffer | V | not documented publicly |
| 05 | c01d02b4 | `05` | status 00 (ping) | V | agrees ("05 -> 00 00") |
| 07 | c01d0314 | `07` | reply `06 64 00 50 06` = 100 patches of 0x350 (848) bytes | V | zoom-explorer "06/07 bank-patch info" - agrees, format now exact |
| 09 | c01d10f0 | `09 <a> <b> <c>` (n = c + (b + a*128)*10) | reply `08 <n%10> 00 <n/10> <len 2x7 = 50 06> <packed patch 848 B> <CRC 5x7>` from stored patch n; status 0A if n>=100 | V | agrees in substance (old-style dump) |
| 12 | c01d1028 | `12 <mask lo> <mask hi>` | status 00 if bit model_id (FUN_c0237800) set in the 14-bit mask, else 64 | V | updater-only; agrees with REPORT s.8 |
| 28 | c01d18c4 | `28 <packed 848 B>` | host -> pedal: loads the patch into the edit buffer (current patch, not stored): copies to C01A6FA0, rebuilds chain (FUN_c01e964c / c01e8dec / c0216a94), notifies UI (FUN_c0238d20 0x444 B); no reply on success | V | zoom-explorer calls 28 "send current patch"; direction here is host->pedal [V] |
| 2D | c01f8e48 | `2D` | stop audio engine: clears 0x18D bytes at L1D 11F0320C (kernel table/chain state, FUN_c0238b00) and sets C02968A8 = 1; no reply | V (effect) / I (purpose: test/maintenance) | undocumented |
| 2E | c01d1b34 | `2E ...` | per payload byte: C02968A8 = 0, restart engine (FUN_c0238ae0); no reply | V | undocumented |
| 2F | c01d0fcc | `2F b0..b12` | **debug poke into an effect's coefficient buffer**: when 11+ bytes received and slot = byte2 < 6, writes 32-bit value (bytes 8..12 as 7-bit groups) to coeff_buffer[slot] + index*4 (index from bytes 3..6), coeff buffers from table C028B8F8; no reply | V | undocumented |
| 33 | c01d08ac | `33` | replies with MIDI messages, not SysEx: CC0 = 0, CC32 = current/10, Program Change = current%10 (FUN_c01cff58; current patch in B14[305]) | V | zoom-explorer "get current bank/program" - agrees |
| 44 | c01d0948 | `44` | reply `43 64 00 50 06 64 00 0A 00 02 00 ...(zeros) F7`: 100 patches, 848 B, 100, 10 banks, 2 [last two fields I] | V/I | agrees ("43/44 bank/patch info v2") |
| 45 | c01d1fa4 | `45 <h 2x7> <t 2x7> <o 2x7> <len 2x7 = 0x350> <packed 848 B> <CRC 5x7>` (n = h*100+t*10+o) | stores patch n if CRC matches and patch validates (FUN_c01e9460), reloading it if it is the current one (FUN_c01e8d50); always status 00 (also on CRC mismatch); 07 = wrong length, 0A = n>=100 | V | zoom-explorer: "45 = patch by bank/program, sent after an edit" - format agrees; direction host->pedal is the store |
| 46 | c01d1c9c | `46 <h 2x7> <t 2x7> <o 2x7>` | reply `45 <h> <t> <o> 50 06 <packed 848 B> <CRC>` (stored patch n) | V | agrees |
| 48 | c01d020c | `48` | reply `47 <PTCF target mask 0x00080000 (MS-60B+) or 0x00040000, 5x7 + 5 more bytes> <FUN_c0226300()> F7` | V (mask) / ? (last byte) | zoom-explorer lists 64 47 "create bank"; this is top-level 48/47, different |
| 50 | c021cda4 | `50` | editor mode on; status 00, or 11 if editor mode already owned by the other interface (USB vs BLE, FUN_c0235168/c0222288) | V/I | agrees |
| 51 | c021ce36 | `51` | editor mode off (FUN_c02221f4(0)); status 00 | V | agrees |
| 52 | c021ce28 | `52` | PC mode on (FUN_c01d1724: enter remote-control state, rebuild UI); status 00 | V | agrees |
| 53 | c021cd84 | `53` | PC mode off (FUN_c01d1560(1): resume, reload current patch); status 00 | V | agrees |
| 55 | c01d0150 | `55` | reply `54 <flag 0/1 as 10 B> <64-byte capability bitmap (C02734B8 or C0273478, model dependent via FUN_c0291b58), 7-bit packed> 02 F7` | V (format) / ? (meaning of bitmap) | undocumented |
| 56 | c01d1950 | `56` | needs PC mode (else status 0D): stop audio engine and suspend effect processing (FUN_c01f9210); status 00 | V/I | undocumented |
| 57 | c01d1788 | `57` | resume: reload current patch and restart engine (FUN_c01f9134); status 00 | V/I | undocumented |
| 5A | c01d1b94 | `5A` | full re-initialisation of patch/effect system (FUN_c022c1d4(0,1,1): stop engine, reload settings and current patch, restart); status 00 | V/I | zoom-explorer: "5B = factory reset" - 5B is not handled here (no reply) [V] |
| 60 | c01d5a20 | file / flash API | see below | V | see REPORT s.5 |
| 64 | c01c2cd0 | sub-command in msg[5] | see below | V | |

### 60 sub-commands (dispatcher C01D5A20, table C0294D78)
| Sub | Handler | Effect | Tag |
|---|---|---|---|
| 00 01 06 07 08 0A | c01d48d4 c01d5538 c01d4f80 c01d48e4 c01d48f0 c01d58d0 | reply `60 05 00` only (template C0275658) | V |
| 02 | c01d4f8c | capability reply `60 04 02 <seq 2x7> 31 00 00 00 00 00 <0x200 5x7> <0x200 5x7> <1 5x7> 00 <0xFFF 5x7> 00x14 <0 5x7> <0 5x7> <0 5x7> F7` (file-API geometry: 512-byte units, 0xFFF max) | V (bytes) / I (meaning) |
| 05 | c01d5a0c -> c01d58e4 | "continue": for a pending 22 read sends the data packet; otherwise resends the last status | V |
| 09 | c01d5170 | **apply/refresh after file changes**: FUN_c01d4080(0) stops audio, re-reads effect files and rebuilds the current patch, restarts audio; reply `60 05 00` | V/I |
| 10 11 20-29 30 | | format, fs info, open/close/read/write/delete/find/length/du, raw flash read: as in REPORT s.5 | V |
| 31-3B | c01f00c4.. | not part of this table's range (other jump-table data follows) | ? |

G6.ZUF [V]: `60 20` with name "G6.ZUF" sets C02965E8 = 1 and offset C02965E4 = 0 without
touching the filesystem and replies like a successful open. Each following `60 23` write
chunk (<= 4 KB, CRC-checked) is copied with memcpy to absolute address 0xC01AE278 + offset,
the offset advanced, and C02965E8 set to 2. `60 21` close skips the filesystem close. Nothing
reads flag value 2 or jumps to the buffer: the data is simply written into RAM starting
0x68 bytes below the running code (code begins C01AE2E0), with no upper bound. It is a
leftover RAM-upload path from the G6 family ("ZUF" = Zoom update file) [I]. Exercising it
would overwrite live code.

### 64 sub-commands (FUN_c01c2cd0, one contiguous jump table C0294A80..C0294B88)
Reply framing for 64 replies: `F0 52 00 6E 64 <reply sub> ...` (template C0275878, FUN_c01c040c).
Many requests are queued as UI events: FUN_c01c1378(target, type, value, msg) appends a
16-byte entry to the ring at C018C2D0 (366 entries, head C0296714, tail C0296718) and signals
event 0x2A; the UI task consumes it (FUN_c01c3040 from FUN_c01e4b38).

| Sub | Handler | Effect | Tag |
|---|---|---|---|
| 02 | c01c2a64 | screen/parameter info request `64 02 <msg6 first> <msg7 last> <msg8 bit0 mode>` -> reply `64 01 ...` 14-byte records per slot and page: slot, page, flags, 10-char parameter text (FUN_c0291c20) | V (format) / I |
| 04 | c01c2a10 | needs PC mode (else 0D): FUN_c021bd28; status 00 | V / ? purpose |
| 05 | c01c29d4 | reply settings record from C01AB3C8 (FUN_c01c1738) or alternate reply | V / ? |
| 0A | c01c24e0 | reply `64 09 ...` 57 bytes: global settings snapshot (about 25 system values: tempo, eco, battery type, autosave, tuner settings etc., from FUN_c01fc1xx getters) | V (format) / I (field names) |
| 0B 0C | c01c2f0c | queue event (FF, 1, 0): tuner on (0B) / off (0C) | V / agrees |
| 0D | c01c2458 | select patch n (digit-coded msg[6..11]): PC mode -> FUN_c022b554(n), else UI event (FF, 2, n) | V |
| 0E | c01c1d24 | enter PC/remote mode variant (sets C029671C = 1); status 00 | V |
| 0F | c01d1560(1) | leave remote mode; status 00 | V |
| 11 | c01c23a0 | reply `64 10 0E 02 04 01 <model flag> F7` (version/capability) | V / ? |
| 13 | c01c12d0 | reply `64 12 01 <len 50 06> <packed current patch 848 B> <CRC>` | V / agrees |
| 14 | c01c21ac | reply `64 15 <4 B> <4 B> <4 B>`: three 4-character version strings (system, preset, boot - FUN_c022eab8 / c022eaa8 / c022eb7c) | V / I |
| 16 | c01c2154 | enter PC mode if not in it and not busy; status 00 | V |
| 17 | c01c02f4 | leave remote/edit state (FUN_c01f9134 etc.); status 00 | V |
| 18 | c01c2120 | parameter-page request (slot msg[6..7], page msg[8..9]) -> FUN_c01c1f78 reply | V / ? |
| 19 | c01c20a4 | if msg[11] == 0A: write parameter text/value block for slot/param (FUN_c022b6e4), echo via c01c1f78 when editor owner = 2; status 00 | V / ? |
| 1A 42 | c01c1494 | effect-list bitmap reply: `64 1B ...` (sub 1A, 7 words) or `64 43 ...` (sub 42, 16 words), 5x7 bitmaps of installed effect groups | V / I |
| 1E | c01c1ee4 | bank n/10 (< 10): rebuild the 10 patches of that bank (FUN_c020b988), then reply via c01c1e80 | V / ? |
| 1F | c01c1e04 | patch n < 100 and not PC mode: UI event (FF, ...) | V / ? |
| 20 | c01c1db0 | **parameter edit** `64 20 <msg6> <slot> <param> <value 5x7 in msg[9..13]>` -> UI event (slot, param, value). slot 0x64 (100) is the global/system target (special-cased in FUN_c01c3040) | V / agrees with zoom-explorer |
| 21 | c01c1d24 + c01c1d80 | enter remote mode, then status 00/01 from FUN_c01dc468 | V |
| 22 | c01c1cec | UI event (FF, 6, msg[6]) | V / ? |
| 23 | | status 00 | V |
| 24 25 | c01c2e30 | UI event (FF, 8, sub==24) | V / ? |
| 27 | c01c1c0c | rename/write patch name: slot msg[6..7] < 2, 10-char name from msg[8]; status 00 or 0E | V / I |
| 29 | c01c2d78 | status 00 + query editor owner | V |
| 2F | c021dd00 | dumps 0x0B03 bytes of a buffer to the host in 1 KB pieces (FUN_c021dc4c) | V / ? (likely screen bitmap) |
| 30 | c01c1b40 | reply `64 31 <100 x 32-byte patch names> F7` | V |
| 32 | c01c1a84 | needs PC mode: copy/swap patch u -> v (FUN_c022b400), digit-coded; status 00 | V / I |
| 33 | c01c1a50 | write settings byte msg[6] into C01AB3C8 record and reply it | V / ? |
| 3F | c0291dcc | FUN_c0233dec (no reply) | ? |
| 44 | c01c12ec | reply `64 45 <4 B from FUN_c022eb7c> <model id> F7` (boot version + model) | V |
| 46 | c0233ea0(1) | clears 4 bytes at C01AE2A8, sets C02968FC = 1; status 00 | V / ? |
| 47 48 | c01c146c c01c1430 | not PC mode -> UI event (FF, ...) | V / ? |
| 49 | c01c13f4 | value msg[6]: PC mode -> FUN_c01d686c(v), else UI event (FF, 7, v) | V / ? |
| others (03 06-09 10 12 15 1B-1D 26 28 2A-2E 31 34-3E 40 41 43 45) | c01c2f4c | no-op (clears a 16-byte scratch at C01AE0C8) | V |

64 20 00 64 xx (global settings): the parameter number xx is interpreted by the UI event
consumer, not the SysEx code; the list in REPORT s.5 (01 slot select, 02 tempo, 03 routing,
04 split, 07 insert, 08 replace, 09 move, 0C-0E tuning, 0F autosave, 10 tuner bypass, 14
contrast, 1E eco, 1F preselect, 6E delete) comes from zoom-explorer; it is consistent with the
event path found here but not re-verified field by field [I].

## Part B - Operating system map

### B1. Tasks (SYS/BIOS static Task objects, stride 0x5C from C02880D8) [V]
Objects are created INACTIVE (mode 4, priority -1) except MainApp (3), 1msTask (31) and Idle (0);
the others are activated by `Task_setPri` = FUN_c0219a40(handle, prio), mostly in FUN_c01e3b54
(MainApp start-up), with handles in B14 variables (resolved through the .cinit data).
Stacks are statically allocated in SDRAM at C00FAA00-C0113A00 (in the zero-filled area).

| Task | Object | Function | Priority (set where) | Stack | Role (notes file) |
|---|---|---|---|---|---|
| MainApp | C02880D8 | c01e4ee8 (start-up FUN_c0221d10, loop FUN_c01e4e4c) | 3 static; 21 during c0233dec, -1/3 around looper ops (FUN_c01f3e0c) | 0x4000 @ C00FAA00 | UI state machine, event dispatch (ui.md) |
| SendUSB_MIDI | C0288134 | c021daa0 | 16 (FUN_c021dd68) | 0x800 @ C00FEA00 | USB-MIDI transmit mailbox (system.md) |
| UsbMidi | C0288190 | c021dbb8 | 14 (FUN_c021dd68) | 0x4000 @ C00FF200 | USB-MIDI receive parser, runs SysEx handlers above |
| UpdateUI | C02881EC | c01f29e0 | 6 | 0x2000 @ C0103200 | display redraw (ui.md) |
| QFuncService | C0288248 | c0227da8 | 9 | 0x800 @ C0105200 | queued function/service calls [I] |
| 1msTask | C02882A4 | c02917a0 | 31 static (highest) | 0x800 @ C0105A00 | 1 ms tick: key scan FUN_c0290ac4 (ui.md) |
| TunerService | C0288300 | c0231900 | 4 | 0x800 @ C0106200 | pitch estimator, every 2 ticks (tuner.md) |
| SwitchNrmlSpdRead | C028835C | c02907c0 | 9 (FUN_c02261b8) | 0x800 @ C0106A00 | 16 ms: encoder steps -> events, power-source pins (ui.md) |
| RepeatEventHandler | C02883B8 | c0208780 | 9 | 0x800 @ C0107200 | 50 ms software timers: key repeat, ECO countdown |
| PopUpTimeCounter | C0288414 | c0216ec0 | 8 | 0x800 @ C0107A00 | popup timeouts [I] |
| RhythmService | C0288470 | c0236580 | 17 | 0x800 @ C0108200 | rhythm/beat clock (rhythm.md) |
| LooperUI | C02884CC | c01f45a0 | 16 | 0x800 @ C0108A00 | looper state machine (looper.md) |
| AD | C0288528 | c022e200 | 9 (FUN_c022e2a4) | 0x800 @ C0109200 | analogue sampling: battery/supply converter [I] (system.md) |
| PreLoad | C0288584 | c02246a4 | 2 | 0x4000 @ C0109A00 | background effect-file preloading into slots [I] |
| DataStore | C02885E0 | c0238be0 | 2 (FUN_c01ec4e4 / c01ecfa4) | 0x2000 @ C010DA00 | settings/patch flash writes via mailbox (system.md) |
| LooperAudioEv | C028863C | c0236500 | 20 | 0x800 @ C010FA00 | looper audio-event bits -> LooperUI events |
| AudioProcess | C0288698 | c0294384 | 25 (FUN_c0221d10, highest dynamic) | 0x3000 @ C0110200 | per-block effect chain (audio_engine.md 8b) |
| Idle | C02886F4 | c023a0a0 | 0 | 0x800 @ C0113200 | SYS/BIOS idle loop |

Correction to audio_engine.md 8b: the 0x3000-byte stack at C0110200 belongs to AudioProcess's own
object C0288698 (not C02886A0); LooperAudioEv's stack is 0x800 at C010FA00.

### B2. Software interrupts (Swi objects, 0x30 bytes each from C028A9F8) [V]
| Swi | Object | Function | Priority (mask) | Posted by | Role |
|---|---|---|---|---|---|
| g_Swi_AudioProcess | C028A9F8 | c0294a20 | 15 (0x8000) | EDMA completion callback c01ff9f8 (handle B14[327] = C029693C) | counts pending audio blocks, posts Event to AudioProcess task |
| g_Swi_UsbInterrupt | C028AA28 | c021b520 | 13 (0x2000) | USB driver ISR (handle C0296940; no direct B14 load found) [I] | USB event processing: FUN_c01ea9e4(7, ...) |
| g_Swi_EDMA | C028AA58 | c0291258 | 14 (0x4000) | Hwi_EDMA ISR c0291840 and c0220100 (handle C0296970) | EDMA3 completion dispatch: walks the per-channel callback table at *C0296418 and calls each completed channel's callback (e.g. c01ff9f8 for McASP) |
| (Clock Swi, unnamed) | C028AA88 | c0221700 | 13 (0x2000) | SYS/BIOS Clock tick | Clock_workFunc: reads the tick counters at C0296FE8, runs due Clock objects [I from structure] |

### B3. Hardware interrupts [V unless noted]
- Static event routing (table at C0296E24, written into INTMUX1-3 at 0x01800104 by FUN_c022f640):
  INT4 <- event 8 (EDMA3 CC0 completion interrupt 1); all other static entries unused (0xFF).
- Hwi dispatch table at C0296E4C (one handle per CPU interrupt 0-15): only INT4 is populated
  statically, with object C028B1B8 = **Hwi_EDMA**, function **c0291840** (posts g_Swi_EDMA).
- Timer64 device table (C028B218, entries {cpu int, event, base}): Timer64P0 TINT12 {14, 4,
  0x01C20000}, P0 TINT34 {4, 64}, Timer64P1 TINT12 {15, 40, 0x01C21000}, P1 TINT34 {5, 48}.
  The SYS/BIOS Clock uses **Timer64P1 TINT12 -> event 40 -> INT15**; its Hwi is created at
  start-up (Timer module), so it is not in the static table [V table, I which half].
- USB (Swi_UsbInterrupt) and any GPIO interrupt are created at run time through the generic
  Hwi instance init FUN_c02281e0 [I]; no other ISR was found in the static configuration. Keys
  and encoders are polled (1msTask, audio block), not interrupt-driven (ui.md).
- Clock tick: 1 ms [I] (task names, Task_sleep(ms) use throughout: 20/50/100/800 ms delays,
  16 ms encoder task, 50 ms timer task).

### B4. Synchronisation objects (names from the SYS/BIOS instance-name table) [V names, I roles]
- Events: g_Event_UpdateUI, _LooperAudioEv, _QFuncService, _MIDIDataReady, _RhythmService,
  _LooperUI, _AD, _PreLoad, _DataStore, _AudioProcess (C028AF0C is the AudioProcess event, posted
  by Swi_AudioProcess).
- Mailboxes: g_Mail_Event (UI key/encoder events, ui.md), g_MbxId_BleMsg (Bluetooth MIDI),
  g_MbxId_MidiUSBTx (SendUSB_MIDI), g_MbxId_MidiUSB (UsbMidi receive), g_Mail_Looper (LooperUI).
- Semaphores (binary/counting, used as mutexes or signals): EDMA, SyncTxSPI0/SyncRxSPI0 and
  SyncTxSPI1/SyncRxSPI1 (SPI DMA completion), LCDUpdate, FxEdit, USB_MidiTx, 1msTask (g_SemId),
  SendMIDI, RepeatEvent, PopUpTimer, MIDI, SetSPI, FFS (file system), FileSearch,
  E2PEmulation (settings store), PcAsync, SetI2C0/SyncI2C0, ZicBuf (icon buffer).
- Gates/heaps: g_GateMutex_SPI; g_HeapMemId_UsbMidi (a HeapMem for USB-MIDI buffers).
- The application mutex pattern seen everywhere is FUN_c0209de0(sem, -1) = Semaphore_pend
  (forever) / FUN_c02252e0(sem) = Semaphore_post on handles such as C029699C (SysEx/USB reply
  path), C0296974 (UI/data), C0296978 (audio engine state), C02969F4 (PC-mode switching) [V].

### B5. Start-up sequence [V unless noted]
1. Boot ROM runs the AIS stream (PLL, SDRAM, section loads) and jumps to **c_int00 = C02358E0**.
2. c_int00: SP = C027EE8C (boot stack), B14 = C0296420 (data page), then calls in order:
   - C022CD00 = xdc Startup_reset / auto-init: reset-function table C02757A0 (2 entries: C0236F00
     heap/memory-pool init, C0236D80), then the .cinit copy (records from C029A4C0) [I names];
   - C0238D60 -> **main = C0239AA0**, which calls *(C0297078) = C0238160 = BIOS_start (does not return);
   - C0239620 = exit (only if main returns).
   - Cache set-up FUN_c02382e0 with {L1P 4, L1D 3, L2 3} (via FUN_c0238920): L1P all cache, L1D
     16 KB cache + 16 KB SRAM at 0x11F00000, L2 128 KB cache (the 128 KB L2 SRAM half is unused).
3. BIOS_start: static Hwi routing (FUN_c022f640: INT4 <- EDMA), timer/clock start, scheduler.
   Ready at start: 1msTask (31), MainApp (3), Idle (0); all other tasks are INACTIVE.
4. MainApp c01e4ee8 -> **FUN_c0221d10** (application init): pins/GPIO (c02913b4, c0225d74), display
   (c022c540/c022c484), SPI (c0206948), boot/update flag (FUN_c02303b8; the post-update "Complete!"
   path loops forever), model data, settings store (FUN_c01ec4e4, DataStore priority 2), 800 ms
   delay, engine tables (FUN_c02378c0: coeff/state buffers c0231220, slot descriptors c02118c0,
   block mailboxes c022e5d8/c022e5a4, ...), **AudioProcess priority 25**, McASP/EDMA start
   (FUN_c01ff4e8), codec reset GPIO 48 high, key/encoder init, AD task priority 9.
5. MainApp loop FUN_c01e4e4c first calls **FUN_c01e3b54**: loads the current patch and builds the
   chain (FUN_c01e9434 / c01d6ae4), starts USB-MIDI (FUN_c021dd68: SendUSB_MIDI 16, UsbMidi 14),
   then Task_setPri: TunerService 4, QFuncService 9, RepeatEventHandler 9, PopUpTimeCounter 8,
   RhythmService 17, LooperUI 16, LooperAudioEv 20, PreLoad 2, UpdateUI 6 (SwitchNrmlSpdRead 9 via
   FUN_c02261b8). Then the UI event loop runs forever.

### B6. Memory map [V unless noted]
On-chip:
| Range | Use |
|---|---|
| 0x11800000-0x1183FFFF L2 (256 KB) | 128 KB cache; the SRAM half is not referenced by this image |
| 0x11E00000 L1P (32 KB) | all cache |
| 0x11F00000-0x11F013AF | 6 x 840-byte effect coefficient buffers (stride 0x348, table C028B8F8) |
| 0x11F01400-0x11F023BF | 6 x 672-byte effect state buffers (stride 0x2A0, table C028B910) |
| 0x11F023C0-0x11F026BF | McASP/EDMA ring buffers (4 x 256 B) |
| 0x11F029C0 / 0x11F02A40 | Q31 looper input (A; B at +0x40) / float effect bus |
| 0x11F02C00-0x11F02CA7 | 7 slot descriptors x 0x18 (FUN_c02118c0); slot 6 = looper |
| 0x11F02CA8 | effect ctx table (input, bus, services) |
| 0x11F02DA8 / 0x11F02E38 | block-synchronous staging buffers (destinations at 0x11F03278 / 0x11F03280) |
| 0x11F03180-0x11F03260 | task->audio "write at next block" mailboxes (FUN_c0229f40 float, FUN_c022ff00 word; direct write while C02758FC = 1, i.e. engine stopped) |
| 0x11F031F0 / 0x11F03210 | output filter coefficients / state |
| 0x11F0320C (+0x18D) | engine state cleared by "stop engine" (FUN_c0238b00: cmd 2D, 56) |
| 0x11F03298 / 0x11F0329C | pending-block counter / posted flag |
| 0x11F032B0-0x11F03FFF | initialised globals (.cinit, 3408 B): SPI device table 0x11F03E9C, global settings 0x11F03F4C, USB state 0x11F03FB4, kernel table 0x11F03FD8 |
| 0x01800000-0x0184FFFF | megamodule: INTMUX 0x01800104, cache config 0x01840000/20/40, MAR 0x01848000 |

SDRAM (EMIFB at 0xC0000000):
| Range | Use |
|---|---|
| C0000000-C01AE2C2 | zero-filled globals and buffers: effect-file staging C00B4000, task stacks C00FAA00-C0113A00, USB/DMA buffers C01AB000-C01AE200, looper pointers C01AE0F4-C01AE114 |
| C01AE278 (4 B) | linker placeholder used as the looper buffer base (B7) |
| C01AE2C8-C029A568 | firmware image: code C01AE2E0-C023A620; constants and strings C023A620-C0275900; data, tables, second and third code areas C028EE90-C029A568 (code2 C028EEA0-C0291E00, code3 C0291E00-C0294A80) |
| C0275900-C0287960 | zero-filled (includes the boot stack top C027EE8C) |
| C029A568-C02FFFFF | about 406 KB with no reference found (free) [I] |
| C0300000-C0377FFF | 6 x 80 KB effect-slot code regions (the bootloader runs here before MAIN) |
| C0378000-C0781980 | 6 x 705,600 B per-slot delay memory (region table C02758A8 entries 0-5) |
| C0782000-C0783400 | zero-filled |
| C8FB5000-C8FC8B84 | about 80 KB of .cinit-initialised data and buffers, referenced 321 times in code; only meaningful as a mirror of physical SDRAM: with 8 MB it lands at C07B5000-C07C8B84 in the otherwise unused top [I] |
No code builds any SDRAM address between C0783400 and C8FB5000 (higher constants are floats).

SDRAM size [I, strong]: SDCR 0x0001C620 = PAGESIZE 0 (256 columns), IBANK 2 (4 banks), CL 3,
NM 1 (16-bit bus); the refresh interval (SDRFC 0x78E) fits 4096 rows. The standard SDR part with
that geometry is 64 Mbit x16 = **8 MB**. The C8FB5000 window as an 8 MB mirror is consistent with it.

### B7. Looper memory: settled and open
- Correction to looper.md: the per-model limits come from FUN_c0223c30 (MONO-LP 0x1F000010 ->
  C029664C = 80000, C0296650 = 40000; STEREO-LP 0x1F000020 -> 40000 / 20000). Through FUN_c01f5c38
  this gives **mono: one 0x6BAA80 region (80 s of 16-bit samples) and no second region; stereo:
  two 0x1AEAA0 regions (20 s each, i.e. 20 s stereo)**, each after the 0x2B110 pre-roll ring [V].
- The base really is C01AE278 at run time: .cinit record {C029A3C9 -> C02758A8} writes the region
  table at boot with entry 6 = {C01AE278, C01AE27C, 4}, identical to the image bytes; nothing else
  writes C02758F0 or C01AE100, and the kernels form absolute addresses base + position [V].
- That cannot work as laid out: the mono layout (7,232,400 B) from C01AE278 runs into the firmware
  code at C01AE2E0 after 104 bytes, and an 8 MB SDRAM has no 7 MB free region (free: about 0.4 MB +
  0.5 MB). **Open [?]**: more than 8 MB with an unusual geometry (contradicted by SDCR), a
  redirection path not found, or a practical length far below the 80 s constants. G6.ZUF writes to
  the same C01AE278.
- Read-only test that would settle it: command 03 (raw DSP memory read, Part A) can read
  C01AE0F4-C01AE114 and C02758F0 while a loop is recorded, and compare C8FB5000 with C07B5000
  (identical bytes = 8 MB mirror). Nothing would be written.

## Part C - Write and dangerous commands [V from handlers]
| Class | Commands |
|---|---|
| Read-only | 03 (any DSP address), 05, 07, 09, 12, 33, 44, 46, 48, 55; 60 02/05/11/22/25-29/30; 64 02/05/0A/11/13/14/18/1A/2F/30/42/44 |
| RAM state only | 2D/2E (stop/restart engine), 28 (edit buffer), 50-53 (editor/PC modes), 56/57, 5A; 64 0B/0C/0D/0E/0F/16/17/1E/1F/20/21/22/24/25/46-49 (UI events, parameter edits, patch select) |
| Writes flash | 01 (update flag), 45 (store patch), 64 27/32 (patch name, patch copy), 64 19/33 [I], settings sub-commands of 64 20 00 64 xx via the settings store, 60 10 (format), 60 20 with create flag / 23 / 24 (file create, write, delete) |
| Dangerous | **2F** (writes any value into a live effect coefficient buffer: can crash the DSP), **60 20 "G6.ZUF" + 60 23** (copies data over RAM from C01AE278 upward, i.e. live code), **60 10** (formats the effect file system), **60 24** (deletes files, incl. FLST_SEQ.ZT2), **01** (arms update mode); 2D without 2E leaves audio stopped until restart |

## Coverage and remaining unknowns
Confirmed [V]: the dispatcher and every top-level handler; status and reply framing; 03 raw memory
read; 09/45/46 patch transfer formats; 28 edit-buffer load; 2F coefficient poke; 33 MIDI reply;
07/44 geometry; 48 target mask; 50-57 and 5A behaviour; 60 02/09 and the G6.ZUF path; the 64
sub-command table and its handlers; task objects (priority, stack, function), Swi objects, static
Hwi and the clock timer; start-up chain c_int00 -> main -> BIOS_start -> MainApp init; cache split;
on-chip buffer layout; SDRAM regions in use; looper per-model sizes and its run-time base value.
Inferred [I]: field names of the 64 0A settings snapshot; meaning of the 55 bitmap, 60 02 geometry
and 64 11/2F; 1 ms tick; run-time USB Hwi; 8 MB SDRAM and the C8FB5000 mirror; roles of
QFuncService, PreLoad and AD; the 64 20 00 64 xx list (decoded separately in system.md).
Unknown [?]: where the looper's 80 s buffer actually lives on an 8 MB part; intended use of
2D/2E/56/57 (service or test hooks); 64 04/3F semantics; the USB interrupt event number.
