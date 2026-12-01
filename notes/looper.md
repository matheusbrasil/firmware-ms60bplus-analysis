# MS-60B+ looper (firmware 1.20) - reverse-engineering notes

Status: complete for control flow, parameters and footswitch mapping; audio kernel internals and memory placement partly open (section 9). Tags: [V] read from code/data, [I] inferred, [?] unknown.

## 1. The looper is a built-in "effect" [V]
- Two built-in effect IDs handled directly by the effect loader FUN_c01cb9cc (no .ZD2 file):
  - 0x1F000010 = MONO-LP, entry (Dll-style descriptor filler) c02389e0
  - 0x1F000020 = STEREO-LP, entry c0238a20
  - category name "LOOPER" / short "LPR" (c026f0b1 / c026f0b8); internal slot type code 0x1F (stored in c019fb68[slot]).
  - 0x1E000010 = the rhythm machine ("RHYTHM"/"RHY", type 0x1E, entry c0238a74).
- Each entry fills the standard 36-byte descriptor: 6 parameters, table c0268b30 (mono) / c0268c80 (stereo), image info c02693f8 / c0269528, descriptor +0x18 = c02154d8.
- Parameter tables (56-byte records, same layout as stock .ZD2):

| # | Name | Max | Default | Edit handler | Display fn |
|---|---|---|---|---|---|
| 0 | OnOff | 1 | 0 | c0223bc8 | - |
| 1 | MONO-LP / STEREO-LP | (type) | - | _init c0223cd4 (shared) | audio kernel: c01e3244 (mono) / c01e26a0 (stereo) |
| 2 | Time | 64 | 0 | c0223b48 | c023114c |
| 3 | Undo | 1 (OFF/ON) | 1 | c0223b20 | c0231100 |
| 4 | Stop | 2 | 0 | c0223ba8 | c02311a4 |
| 5 | VOL | 100 | 80 | c0223bd0 | - |

## 2. Status word [V]
16-bit looper status at 0xC0296644 (B14+0x224); previous copy at 0xC0296646, a second status (UI/rhythm-side copy) at 0xC0296648. Label function FUN_c02160c0:

| Status | Label |
|---|---|
| 0 | NO_DATA |
| 1 | PRECOUNT |
| 5 | REC |
| low 3 bits = 4 | STOP |
| low 3 bits = 6, bits 3-5 clear | PLAY |
| low 3 bits = 7, or bit 5 (0x20) | ODUB |
| bit 6 (0x40) | FINISH (stop mode: finish loop then stop) |
| bit 7 (0x80) | FADE OUT (stop mode) |
| 0x100 | waiting for sync (start armed, no label) |
Bit 1 (0x02) = "playing" flag set on play/start-from-stop; bit 3 (0x08) = undo available; bit 4 (0x10) = undo taken (redo available).

## 3. Audio kernel facts so far (c01e3244 mono) [V]
- First pipelined loop clamps the 2x16 float bus at 0x11F02A40 to [-1, +1] and converts to Q31 into 0x11F029C0 (A) / 0x11F02A00 (B).
- Mono looper input = (A>>1)+(B>>1) (average of both channels).
- Loop samples are stored with STH: 16-bit, the top half of a scaled Q31 value.

(continued below as the analysis proceeds)

## 4. Control: LooperUI task, mailbox events [V]
- Events are posted with FUN_c0238ba0(event) (mailbox handle _DAT_c02969d4); the LooperUI loop (FUN_c01f45d4/c01f4614/c01f4680, shared tail) pends on it (FUN_c01f3ba0, 0x17 = no message) and dispatches through the 22-entry table at c029517c.
- After each event the tail compares the status with its previous copy (0xC0296646) and, if changed, refreshes the screen/LED (FUN_c01f44cc, FUN_c020edd0).

| Event | Handler -> core | Posted by | Action |
|---|---|---|---|
| 0 | c01f4884 -> c01f4298 | c021b6a8 (center footswitch press on a looper slot) | main toggle (see state table) |
| 1 | c01f4680 -> c01f3fd8 | c021b86c (footswitch release path), c0215364, c01fd8b0 | while overdubbing (bit 5): set c0296654 = 1, FUN_c0222f68 |
| 2 | c01f4614 -> c01f3fc0 / c01f3e0c | c021b950 via FUN_c01d98a4, called from patch select FUN_c01d6ae4 and FUN_c01d69c8 | if STOPPED: stop + clear; else (flag FUN_c0215164) undo/redo |
| 3 | c01f45d4 -> c01f3c38(0,1,0) | c021b6a8 with its third argument set, only from FUN_c01efdc0 (a SysEx 64-group command, i.e. remote control) [I] | stop using the Stop mode |
| 6 | -> c01f4270 | c01fd764 | PRECOUNT(1) -> REC(5), FUN_c0223050 |
| 7 | -> c01f4230 | c01fd7c8, c01fd944 | armed(0x100) -> REC(5), FUN_c0223064 |
| 8 | -> c01f4210 + c01f4230 | c01fd800, c01fd944 | if REC: FUN_c01f5ad0 (sync end of recording) |
| 9 | -> c01f41cc | c01fd830, c01fd944 | STOP -> play again (bit 1), FUN_c0223074 |
| 10 | -> c01f418c | LooperAudioEv task c0236500, audio bit 1 | REC(5) -> PLAY(6), FUN_c01f5a54 (recording reached its length) |
| 11 | -> c01f4150 | LooperAudioEv task, audio bit 2 | FINISH reached the loop end: clear bits 6 and 1, stop |
| 12 | -> c01f4000(1) | c01fd440, c02154c0 | clear the loop (c01f58f0 / c0223110) |
| 13 | -> c01f4144 -> c0222f24 | LooperAudioEv task, audio bit 0 | audio-side notification (loop wrap / overdub pass) [I] |
| 14, 18, 20, 4, 5 | c01f48a0 (no-op wrapper) | 14: c01f5840, 18: Undo param edit c0223b20 | refresh only |
| 15, 17, 19 | -> c01f40b4 (+ wait c01f4124) | c02154e8, c01fd440/c01fd864/c01fd8b0 | forced stop (effect off, patch change...) |
| 16 | -> c01f3c38 | c02154cc | stop with Stop mode |
| 21 | -> c01f4058 | c02154cc | clear if needed |

## 5. State machine (event 0 = footswitch press) [V]
FUN_c01f4298; ignored while c0296506 is set or the looper is inactive (cRamc01ae1e7). DAT_c02965ec bit 0 selects rhythm-synced start [I: set when the rhythm machine is running / linked].

| From status | Event 0 action | New status |
|---|---|---|
| 0 NO_DATA, not synced | start recording, FUN_c0223050 | 5 REC |
| 0 NO_DATA, synced, FUN_c0213b84()==1 | start precount, msg 2 to c02969b8 | 1 PRECOUNT |
| 0 NO_DATA, synced, otherwise | arm, msg 4 to c02969b8 | 0x100 (armed, waits for the bar) |
| 5 REC, not synced | end recording -> play (FUN_c01f5ef4) | 6 PLAY |
| 5 REC, synced | ask sync to end at the bar (msg 8) | (event 8/10 later) |
| 6 PLAY | start overdub, FUN_c02230c8 | 0x27 = ODUB (bits 0,1,2,5) |
| 7 ODUB | end overdub, FUN_c02230e4 | 6 PLAY (bit 0 cleared) |
| 4 STOP, not synced | play from start, FUN_c0223088 | STOP|2 -> plays |
| 4 STOP, synced | wait for bar (c029664a=1), msg to c02969b8 | (event 9 later) |

Stop (events 3/16, FUN_c01f3c38) while PLAY/ODUB reads the Stop mode (FUN_c0215228 -> 0, 1, 2) and calls FUN_c0222fb8(mode):
- 0 STOP: clear bit 1 (stop now);
- 1 FINISH: set 0x40 (play to the loop end, then event 11 stops);
- 2 FADE OUT: set 0x80.
Stop while already stopped/finishing, or the REC case: FUN_c0222fb8(0,0) + c0223110 + c0215494 (stop + clear).

Undo/redo (event 2 while not stopped, FUN_c01f3e0c), only during PLAY/ODUB:
- status & 0x18 == 0x08 (undo available): FUN_c0223040, set 0x10 (redo available), clear bit 0/5;
- status & 0x18 == 0x18: FUN_c0222fa8 (redo), clear 0x10 (and bits 0, 5).
Event 2 when stopped: stop + clear the loop (FUN_c0222fb8, c0223110, c0215494, c01fd400).


## 6. Physical controls (home screen, key table c02951D4) [V unless noted]
- Footswitch press (code 0x00 -> c01da284 -> c01d9d94 -> c01d9cb8 -> FUN_c021b6a8(..., 0, 1)): on a looper slot posts event 0: REC -> PLAY -> ODUB -> PLAY cycle, STOP -> PLAY.
- Footswitch release (0x01 -> c01da2e0 -> c01da114 -> FUN_c021b86c): on a looper slot posts event 1, which only acts during overdub (sets c0296654, FUN_c0222f68), most likely closing the overdub pass for undo [I].
- Footswitch 1 s hold (0x18 -> FUN_c01d9b64): normally opens the tuner, but FUN_c021b8f0 returns 1 when the selected slot is a looper (FUN_c01f1a64), so on a looper slot the hold neither opens the tuner nor reaches the looper.
- Patch change (FUN_c01d6ae4 -> FUN_c01d98a4 -> c021b950): event 2 (stop + clear when stopped, otherwise the undo/redo branch).
- Effect off, patch reload, chain edits: events 15/16/17/19/21 via the looper effect helpers c02154cc/c02154e8 and the rhythm-side functions c01fd440-c01fd8b0.
- No other physical stop/clear gesture was found in these paths; compare with the manual's looper section [?].

## 7. Rhythm and tempo link [V/I]
- DAT_c02965ec bit 0 = looper synced to the rhythm machine [I]. When set, a start goes to PRECOUNT (status 1, when FUN_c0213b84()==1, likely the rhythm Count setting) or to "armed" 0x100 (start at the next bar), and ending a recording is requested at the bar (message 8 to the rhythm mailbox c02969b8).
- Events 6/7/8/9 come from the rhythm side (FUN_c01fd764, c01fd7c8, c01fd800, c01fd830, c01fd944): precount done -> REC; armed -> REC at the bar; end recording at the bar (FUN_c01f5ad0); resume play at the bar.
- Loop length (FUN_c01f58f0, FUN_c01f5ad0): Time = MANUAL or quarter-note x1..x64. With sync the length comes from the rhythm beat clock (FUN_c0212458/c0212820/c0212534); otherwise from BPM via FUN_c0234020(value*441, 10), i.e. samples per beat at 44.1 kHz [V code, I units].
- cRamc01ae1e7 is a rhythm-related busy flag that diverts start/stop to the rhythm code (FUN_c01fd414) [I].

## 8. Parameters [V]
| Param | Values (label table) | Effect |
|---|---|---|
| Time | MANUAL, quarter-note x1 ... x64 (c0266400, 10-byte entries; 0x19 is the note glyph) | MANUAL = free length; otherwise a fixed loop length in beats at the patch tempo |
| Undo | OFF, ON (c02756f8) | enables undo/redo (edit posts event 18 to refresh) |
| Stop | INSTANT, FINISH, FADE OUT (c0274820) | how a stop request ends playback (status bits none / 0x40 / 0x80) |
| VOL | 0-100, default 80 | playback level (edit c0223bd0 -> host set call) |

Init FUN_c0223cd4 (only while status = 0): FUN_c0223c30 sets the mode by effect ID (MONO-LP: mono, limits 40,000 / 80,000; STEREO-LP: stereo, 20,000 / 40,000); FUN_c01f5db4 resets the looper state (copies 0x6c bytes of defaults from c0271c9c to c01ad598, zeroes c01adfcc and c01ad9e8) and lays out memory (FUN_c01f5c38); then all parameter handlers are re-applied.
Minimum loop: ending a recording before 0x204CC bytes (66,150 samples, 1.5 s) extends it to 1.5 s (FUN_c01f5ef4) [V].

## 9. Audio side and memory [V/I/?]
- Kernels c01e3244 (MONO-LP) and c01e26a0 (STEREO-LP) are installed as the audio function of the looper's effect slot, so the looper sits at its position in the effect chain: it records what the effects before it output, and later effects process its playback [I from the slot mechanism; no separate per-block looper stage was found, so the unexplained runner stages 12/13 and c0292004/c0292780 are not the looper].
- Input conversion: the float bus is clamped to +/-1 and scaled by 2^31 to Q31 (0x11F029C0 for A, +0x40 for B). The mono looper uses (A>>1)+(B>>1).
- Storage format: 16-bit signed samples (STH/LDH, the top 16 bits of a Q31 product) [V]; mono stores one channel, stereo two [I].
- The kernel posts audio events through FUN_c0238b20 with bits 1, 2, 4; the LooperAudioEv task c0236500 (task table c0288664) turns them into mailbox events 13, 10, 11 [V].
- A 442-sample constant (0x1BA, about 10 ms) appears in the loop-boundary logic, likely the crossfade at loop points [I].
- Memory layout (FUN_c01f5c38, pointers c01ae0f4-c01ae114):
  - base = *(c02758f0) = entry 6 of the linker region table c02758a8. Entries 0-5 are the six 705,600-byte per-slot delay regions C0378000-C0781980; entry 6 is start C01AE278, end C01AE27C, size 4.
  - [base, base+0x2B110): 176,400-byte ring = 2.0 s mono pre-roll, used to back-date synced starts (FUN_c01f5ad0 subtracts from the ring position and wraps by 0x2B110) [I].
  - Then a loop region of 0x35D540 bytes (MONO-LP: 1,764,000 samples = 40.0 s) and, in mono only, a second region of the same size (undo copy) [V sizes, I purpose]. STEREO-LP: one region of 0x35D540 bytes = 20.0 s stereo, no second region.
  - Unreachable alternatives exist for other limits (0x1AEAA0 = 20 s mono, 0x6BAA80 = 40 s stereo), probably for other models.
- OPEN [?]: with the static base C01AE278 the mono layout (7,232,400 bytes) would overlap the firmware code and the delay regions in the inferred 8 MB SDRAM, and no code writes c02758f0 or c01ae100 at run time. Either the SDRAM is larger than inferred, the region table is rewritten through a path not found, or the buffer reuses memory in a way not understood. REPORT.md's guess that C0378000-C0781980 is the looper buffer is wrong: it is per-slot delay memory.
- The file-API special name "G6.ZUF" writes to C01AE278 + offset, the same address as the looper base: probably loop-audio import over USB [I].
- Persistence: no flash or file write was found in the looper code; loops live in RAM only [I].

## Coverage and remaining unknowns
Confirmed [V]: built-in effect IDs and entries; parameter tables and value labels; status encoding and labels; LooperUI event table, event posters and the state machine for start/record/play/overdub/stop modes/undo/redo/clear; LooperAudioEv task and its bit-to-event mapping; footswitch press/release/hold paths on the home screen; 16-bit storage; buffer sizes per mode; 1.5 s minimum loop; tempo-based loop length; the C0378000 region is slot delay memory, not the looper.
Inferred [I]: precount/arming semantics with the rhythm; pre-roll ring; second region = undo copy; 10 ms boundary fade; event 1 closes an overdub pass; event 3 = remote (SysEx) stop; loops are RAM-only; G6.ZUF = loop import; looper position = its chain slot.
Unknown [?]: the real run-time buffer address (section 9); the kernel arithmetic in detail (overdub mix, VOL scaling, FADE OUT duration); exact meaning of events 13 and 21; whether a physical stop/clear gesture exists beyond the paths found; the stereo kernel c01e26a0 line by line.
