# Working on this firmware with AI agents

Most of this analysis was done by a person working with AI coding agents (Claude Code, with subagents),
together with REA (a reverse-engineering MCP server), Ghidra and TI's tools. This guide covers what made that
work, what went wrong, and how to brief an agent so it is useful and safe.

## Give the agent the right starting context

Point the agent at these files, in this order, before it does anything:
1. `README.md` (this repository's map) and `docs/SAFE_PATH.md` (the rules).
2. `REPORT.md`: the master summary. Section 10 lists what is still unknown.
3. The one or two notes for the area you are working on (`docs/FEATURE_INDEX.md` tells you which), plus the
   matching `notes/names_*.tsv`.
4. For firmware changes: `docs/ADDING_FEATURES.md` and the phase notes of a similar change.

Ask it to restate the relevant facts with their confidence tags before planning. That catches misreadings early.

## Rules to give every agent

Copy these into the agent's instructions (for example a `CLAUDE.md` or `AGENTS.md` in your working folder):

```
- Pedal access is READ-ONLY unless I approve a specific write in this conversation. Writes include effect
  install/uninstall, file uploads, patch saves, settings changes and firmware updates. Ask before each one.
- Never send these SysEx commands: 2F, 60 10, 60 24, 60 20 "G6.ZUF" with 60 23, 01. Never write DSP memory.
- Do not run updater .exe files; I run them myself.
- Work offline on an image extracted from my own updater. Never download firmware from other sources.
- Tag every claim [V] (read in code, give the address), [D] (seen on the device), [I] (inferred) or [?].
  Do not present [I] as fact. Before you build on a claim from the notes, check it in the code.
- Firmware patches: keep the MAIN length; only use regions you have proven dead (no calls, branches, MVK/MVKH
  references or live data pointers into them); verify the old bytes before every write; never add a BOOT section.
- Do not publish or commit ZOOM's firmware, updaters, effects, IR files, decompiled code or extracted graphics.
```

## Workflows that worked

- **Offline first, device last.** The image is studied with REA, Ghidra and `dis6x`. The pedal is used only to
  confirm (read-only RAM watching over SysEx 03) or to test a finished build.
- **Small research waves.** Each subagent gets one area (UI, tuner, looper, SysEx...) and one output file (a note
  plus a names table). Run at most two at a time: each pass is expensive, and it is easier to check two results
  than six.
- **The main session merges, after checking.** Subagent findings were spot-checked in the code before going into
  `REPORT.md`. Subagents never edited the report themselves.
- **One source of truth.** Keep `REPORT.md` current and mark corrections there (section 11, and [CORRECTED] tags
  in notes). Agents start from the report, not from old chat history.
- **Predict, then check.** Before any install, the agent states the expected result (SHA-256, VERSION checksum,
  what the screen should show). A mismatch means stop.
- **Build scripts that refuse.** Every placement script asserts the old bytes and the region bounds. An agent's
  mistake then becomes a failed assertion instead of a bad image.

## Mistakes agents made here, and what caught them

| Mistake | How it was caught |
|---|---|
| Read a large SDRAM region as the looper buffer; it is the six per-slot delay regions. | Later analysis of the slot tables; `REPORT.md` RAM map, corrected. |
| Called SysEx 64 27 a patch rename; it is the on-pedal WAV-to-IR import. | Reading the handler while working on IRs (`REPORT.md` 14). |
| Assumed a dormant UI screen would just work (phase 6). | On the device: garbled graphics. The next attempt reused working code. |
| Claimed a container format docstring was wrong, from a parser that read one slot too many. | Rechecking the raw bytes before "fixing" the docstring. |
| Guessed an effect's DSP load (80); the measured mean was 92. | An on-pedal cycle probe (`notes/dsp_budget.md` method). |
| Early DSP family guess (OMAP-L138) and a placeholder load address. | AIS boot-ROM call pattern and the AIS header (`REPORT.md` 11). |

The pattern: verify against the code or the device before acting, and treat "this should work" as [I].

## Useful prompts

- "Read `REPORT.md` section 10 and `notes/ui.md`. Pick one open UI question, answer it from the code with
  addresses, and write the result as a new subsection with [V]/[I]/[?] tags. Do not contact the pedal."
- "Find all callers of c01d60e4 and every MVK/MVKH pair that builds an address in c01dc6c0-c01dc71f. Report
  whether the range is dead, with evidence for each reference."
- "Design a firmware patch for <feature>. Offline only. List every site, the old and new bytes, the dead region
  used and why it is dead, and the expected VERSION checksum. Do not build or install anything yet."

## Tools that pair well with agents

- **REA** ([morluto/rea](https://github.com/morluto/rea)): an MCP server giving the agent decompiler, xrefs,
  strings and procedure search over the image.
- **Ghidra** with the community [ghidra-c6000](https://github.com/geepot/ghidra-c6000) processor module. Use
  headless loading with `tools/ghidra/C6Ais.java` / `C6Import.java` (AIS sections and entry points).
- **TI C6000 code generation tools 8.5.0**: `dis6x` disassembles what Ghidra misses (data-loaded code sections);
  `cl6x`/`lnk6x` build patches.
- **The read-only pedal tools** in `tools/` (`docs/TOOLS.md`).
