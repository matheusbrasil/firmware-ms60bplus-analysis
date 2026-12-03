# FLIPTOP (B15N_1U.ZD2): structure of ZOOM's B-15-style amp on the MS-60B+ 1.20

Static analysis of the extracted effect (`work/pedal/x/B15N_1U`: DATA.elf, DATA.dis, syms.txt, PRME.bin), 2026-12-03.
Tags: [V] read from code or tables, [I] inferred. This note gives structure only. ZOOM's coefficient values stay in
the private dump (`work/fliptop/dump_tables.py` prints them from the user's own copy) and are not used in FLIP66.

## 1. Identity and cost
- File B15N_1U.ZD2, kernel `Fx_BAMP_B15N` (.text 0xA58..0x28B0, about 7.8 KB of the 17 KB text), group BASS AMP [V].
- INFO: word0 = 0x80 (amp class: the firmware loads `B15N_1U.ZIR` into the slot buffer), dspload **103.56** [V].
- Static estimate (tools/dsp_est.py, dsp_budget_table.txt): 28,481 cycles per 16-frame call [V].

## 2. Parameters (PRME, edit handlers) [V]
Gain, VOL, Cabinet (pre-amp/cabinet mix, `Fx_CabMix_edit` + `Fx_Blend_edit`, 100-step dB-law blend table),
Ultra (Ultra Hi / Ultra Lo switch pair, `_ultra_edit`), Bright, Bass, MID, Treble, plus a SOLO footswitch picture.
Bass, Middle and Treble are 11-step tables (knob 0..10): per step a frequency, gain (dB) and Q for 1-pole shelves and
2-pole peaking sections, computed into biquads by host services at edit time (ctx+140/+144/+160 calls through
`__call_stub`) [V tables, I service roles].

## 3. Signal path (kernel loops, in order) [V structure, I roles]
1. Mono input: (A + B) * 0.5 (first SPLOOP).
2. Pre-emphasis: a fixed biquad (`B15N_DistPre_0_coe_tbl`) and a 2-pole section (`B15N_2pole_0_coe_tbl`) at 44.1 kHz.
3. Oversampled section, factor 4 (constant 4.0 in the kernel), 176.4 kHz: a 5th-order recursive low-pass
   (`B15N_OVS_COE_bn/an`, about -3 dB at 21 kHz at 176.4 kHz) as anti-image and anti-alias filter, the tone biquads
   (Bass/Middle/Treble/Ultra Hi tables are all named `*_OVS_*`, so the tone stack runs oversampled), and one
   asymmetric clipper with a 7-value parameter set, chosen by Ultra Hi on/off (`CLIP_1_ULTRA_HI_ON/off_tbl`).
   Gain-dependent attenuation table `B15N_Gain_DWN_ATT_dB_tbl` (11 steps).
4. Decimate, then the cabinet: `Fx_DynIR` / `Fx_DynIR_DataMix_core` / `_firProc` convolve the 3 x 512-float .ZIR
   (blend of three responses, `Fx_UpdateIR`) and `Fx_CabMix_edit` mixes amp and cabinet.
   The blend is level-dependent ("dynamic IR"), not a knob [V structure, I exact pair order]: `Fx_DynIR` takes the
   peak of each block going into the cabinet, maps it with four thresholds onto a position (quiet: response 1,
   middle: response 2, loud: response 3, linear crossfades between them), limits how fast the position moves, and
   recomputes the three weights (each with its own small gain, one-pole smoothed) into one 512-tap filter per block.
   Mode/submode words in `_Fx_DynIR_Coe_int` (copied to the slot) also allow a fixed response 1, 2 or 3; no edit
   handler changes them, so FLIPTOP always runs the dynamic mode. The Cabinet knob only sets the amp/cabinet mix.

## 4. What this means for a better model
- One clipper, no level-dependent bias, no separate power stage, no sag: the dynamic behaviour of a B-15 (preamp
  tube bias shift, push-pull power stage with its own compression) is not modelled [I].
- The whole tone stack runs at 4x, which costs cycles for no audible gain (tone filters are linear) [I].
- Cabinet convolution is inside the amp, part of its 103.56 load.

## 5. Replacement built from this: FLIP66, MBFLIP66.ZD2 (`ROOT\b15amp`, 2026-12-03)
Real-time port of the clean-room B15 model v2.4 (ampb15 project; audio-fitted values only, no plugin internals and
no FLIPTOP values). Two nonlinear stages with level-dependent bias (stage 1 x4, power stage x2 with two two-sided
shapers), tone and controls as fitted biquads at 44.1 kHz, no cabinet (pair with CUSTOMIR). See b15amp/README.md.
