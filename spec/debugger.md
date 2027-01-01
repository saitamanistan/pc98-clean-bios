# PC-98 debugger and MCP contract

Local to one machine. No file writes, ROM extraction, or outbound requests by the
debugger. Guest execution can still perform normal disk writes. Use disposable
media. Rebuild the C core and restart the GUI after installation.

* Stop 7 means Unicorn failed in run/continue/step. value is uc_err. Preserve
  existing breakpoint stops. The worker pauses on errors. Stop 8 is a requested
  FDC or IDE failure trap. Never stop Unicorn from a different thread.
* pc98_history returns the latest 1..4096 events oldest first, with sequence,
  timer ticks and CS:IP (16-bit view). Default rolling INT, IN, OUT, FDC,
  error history. Set detail=true for pre-instruction registers and CPU reads/writes,
  false to remove these hooks. clear=true discards history. History is volatile
  and bounded. Hook overhead can affect timing. Existing pc98_trace is independent.
* pc98_bios_log decodes INT entries and observed returns in detailed mode.
  pc98_io_log decodes port accesses. pc98_disk_log includes INT 1Bh and
  FDC read/write completion, unit, CHRN, status and contiguous DMA destination.
  pc98_last_writer and pc98_memory_origin take address (integer or hex).
  Resolve recent observed writes, including direct FDC/IDE DMA and real-mode MOVS
  chains. Missing history, unobserved host writes, paging, wrapped DMA and
  transformed data prevent proof of provenance. No inferred sector from a BIOS
  request alone. pc98_compare compares supplied reference events with observed
  or supplied events in order ignoring sequence and ticks, reporting first diff.
* pc98_find_loop identifies repeated execution suffixes (at least three
  repetitions). pc98_display_diagnose reports CRT, GDC, page mismatch and
  black output. pc98_diagnose combines stop, registers, counters, loop, display
  and recent events. Wait loops and blank frames are observations, not faults.
* pc98_run_until accepts until (OR of cpu_error, disk_error, memory_write
  with address, execute with address, stall with milliseconds), timeout_ms
  1..120000. Run on the worker. Return asynchronously, poll with op=status.
  Remove only temporary traps on completion, including timeout or manual pause.
  Stall is sampled stationary CS:IP (15 ms polling), not proof of hang. Preserve existing stops.
* pc98_checkpoint / pc98_restore use a paused, same-machine memory slot.
  pc98_reverse with op=step records a pre-step checkpoint, op=back restores
  one (eight levels). Restore invalidates stale execution history. Scope includes
  CPU context, low and extended RAM, PIC/PIT/DMA, GDC/VRAM, keyboard and buffered floppy
  state. No host file rollback. Reject incompatible media. Extended hardware,
  wall clock, sound and HDD side effects are not guaranteed deterministic.
  UNVERIFIED for protected mode, commercial software and real hardware.

## Back Console controls and diagnostics

Debug menu exposes the recorder, checkpoint, step/back and report views.
Detailed recording survives GUI cold reset when enabled, but history and slots
belong to the old machine. Display report includes both GDC enable bits, active
palette darkness and recent observed VRAM writes. Compare accepts event arrays
from another session or an external black-box observation. Without observed, compare uses a suffix as long as the reference. No external emulator control is implied.

Checkpoints include OPNA synthesis state via ymfm, chip timers, ADPCM RAM,
PCM86 FIFO and interrupt latches. Clear queued host samples on restore.
Reject changed audio configuration. Wall-clock timing and already delivered
audio cannot be rewound. Reject changed floppy bytes to preserve guest edits.

IDE events describe ATA command submission (PIO status may still have DRQ),
PIO sector completion or each bus-master DMA fragment with LBA, byte offset
and physical range. Disk traps include IDE errors. Checkpoints retain task
file and transfer state on unchanged media. An IDE write attempt or HDD swap
invalidates earlier checkpoints conservatively. SASI writes invalidate earlier slots as well. External file edits remain undetected.

An independent 4096-entry basic-block ring records linear execution addresses
even with detail off. History returns blocks, and find_loop falls back to
blocks when instruction detail is disabled. No instruction count or branch
opcode is inferred from a translated block. On resume, traps and timeout use
only the current run. Never restart a stopped CPU to collect its stop report.

Set pc98_history recording=false or uncheck Debug > Record Event History
to suspend both rings and remove detail hooks. Existing history remains until
clear or restore. Error stops and breakpoints stay active. Enabling detail
implicitly resumes recording. Use this control for timing comparisons.

## Example investigation

1. Call pc98_history with {"detail":true,"clear":true} just before the suspect
   operation. For long boot runs leave detail off until near the failure.
2. Call pc98_run_until with the following arguments.

```json
{
  "until": [
    {"event":"cpu_error"},
    {"event":"disk_error"},
    {"event":"stall","milliseconds":2000},
    {"event":"memory_write","address":"0xA1714"}
  ],
  "timeout_ms":30000
}
```

3. Poll pc98_run_until with {"op":"status"} until active is false. Use
   {"op":"cancel"} to pause early. An execute condition takes a linear address.
   A memory_write condition uses the existing Unicorn CPU write hook. DMA is
   separately recorded. Existing breakpoints can also end the run.
4. Inspect pc98_diagnose and pc98_memory_origin with {"address":"0xA1714"}.
   History values are integers. Code events include up to eight instruction bytes in bytes.
   The numeric value holds the first four bytes in little-endian order. Write values contain the low 32 bits. Return
   pairing uses the saved CS:IP and SS:SP. Treat it as a heuristic. Interrupt
   events come from the Unicorn interrupt callback, not all hardware IRQs.
   Separate calls sample different times while the guest runs.
5. While paused call pc98_checkpoint, then pc98_reverse with {"op":"step"}
   or {"op":"back"}. A back operation returns to a recorded step boundary,
   not an arbitrary point in continuous execution. pc98_restore reverts to
   the explicit checkpoint and clears the reverse stack. Each slot consumes
   roughly guest RAM plus graphics, sound and floppy data. Release slots by
   cold reset or closing the machine.
6. Capture the events array from a known-good run as reference. Supply
   reference and observed arrays to pc98_compare. Raw addresses and register
   values may differ between ROMs. Align the same logical operation before
   comparing. This tool neither reads ROM internals nor launches another VM.

## Agent discovery

MCP initialize.instructions points to pc98_diagnose and pc98_debug_guide.
The guide is read-only and needs no running guest. It reports whether the
loaded core supports the extended tools and offers symptom-specific paths.
Legacy cores omit the new core-dependent tools. The paired runner is independent. A writer
lookup reports current recording and detail flags. No match means unknown
within retained observations, even when both flags are true.

## Data dependencies, device replay and paired BIOS probes

* In detail mode record CPU data reads as well as writes. For a queried byte,
  follow observed source addresses through MOVS, loads, register moves,
  stores, LODS/STOS and common arithmetic/logic transformations. Match byte
  lanes and stop at overwritten or ambiguous sources. Report transformations
  as dependencies, never as proof of an exact copy. Identify writes to bytes
  previously executed and subsequent execution of the modified bytes within
  the retained window. Clip long paths and flag truncation. Enabling detail or resuming recording marks a boundary.
  Writer searches stop there. No promise of full dynamic taint tracking.
* Restore mouse, DIP, IRQ/PIT, beeper, keyboard control, GDC latches, printer,
  COM and cassette state, buffered FDC and SASI transfers. Rebase timers.
  Preserve host files. Reject stale disk checkpoints before changing the guest.
  Replay verification compares guest-visible observations after identical input.
* Run paired BIOS probes in disposable sessions of the existing Unicorn
  differential rig. Boot each ROM to readiness, issue identical real-mode
  requests with controlled registers and buffers, require a completion marker
  and compare returned registers, flags and public side effects. Report each
  mismatch, distinguish incomplete probes and missing local assets from
  equality. Do not expose ROM internals or change the active GUI machine.
  Supply local ROM locations only through configuration. MCP offers fixed
  probes and the local CLI also accepts explicit request parameters.

### Using the paired runner

Build the differential library with `make -C unicorn-harness/diff` in Linux
or WSL. Use the project virtual environment and build the clean banks under
`dist/banks`. Point `PC98_GENUINE_DIR` to the directory containing local
`bios.rom` and `itf.rom`, or use the ignored directory documented by the
[genuine rig](../bios/basic/tests/genuine_diff/README.md). No ROM is supplied.

From a source checkout call `pc98_bios_compare` with `{"suite":"keyboard"}`
or `{"suite":"display"}`. The HTTP thread runs a separate process with a
60-second timeout. Another simultaneous comparison returns busy. Windows
uses WSL and the project Linux virtual environment. For Windows set the
directory inside the checkout. The packaged GUI does not include the rig.
The CLI supports explicit calls in addition to the presets.

```sh
.venv/bin/python unicorn-harness/diff/bios_compare.py --suite keyboard
.venv/bin/python unicorn-harness/diff/bios_compare.py --int 0x18 --ax 0x040f
```

The CLI accepts INT 18h, 1Bh, 1Ch and 1Fh, plus AX, BX, CX, DX, BP, SI, DI.
Each case starts fresh sessions. The genuine leg uses the existing post-POST
fixture and the clean leg boots the banks. Both must reach the BASIC prompt.
The caller uses 2000:0000, SS:SP=3000:FE00, DS=ES=4000h and FLAGS=0202h.
The keyboard work area and a 256-byte caller buffer are initialized equally.
The rig provides no guest disk images. Hardware state outside the normalized
inputs can differ. Timing and initial display mode can affect results.

Only status=completed provides an equality verdict. The first_difference
index is zero-based. Compare returned general registers, DS/ES, flags,
changed text bytes and the caller buffer. Up to 64 OUTs are diagnostic only.
An undefined register difference is not sufficient to establish a defect.
Unavailable or incomplete legs never count as matches.

### Reading memory dependencies

In detail mode, `pc98_memory_origin` follows at most 64 recorded writes.
Each chain entry identifies the queried byte, its observed source when
available, and ordered operations such as XOR or a shift. Execution flags
refer to that byte in the retained instruction window. A true flag after
a write does not prove that no intervening write occurred. The decoder
handles 16-bit x86, register aliases, string copies, byte transformations
and selected immediate logical operations. Ambiguous inputs, unsupported
opcodes, instructions longer than eight bytes or a lost source end the path.
Reads record addresses and sizes without duplicating device reads.
