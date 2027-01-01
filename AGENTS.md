Read docs/agent/HANDOFF.md, MEMORY.md, ISSUES.md and TODO.md in that order, then docs/STATUS.md. Update the four notes with timestamps at milestones. Keep local disk images and secrets out of Git.

## Debugging PC-98 software

Read [the debugger guide](spec/debugger.md) before reproducing guest failures.
Check MCP tools/list and call pc98_debug_guide for the loaded core's capabilities.
Start with pc98_diagnose (or pc98_get_state on older builds). Capture the
stop, registers and history before resetting, clearing history or resuming.

- Hang or blank screen: check pc98_find_loop and pc98_display_diagnose.
  Verify interrupt and I/O activity before calling a wait loop a hang.
- Corruption: query pc98_last_writer and pc98_memory_origin. A missing event
  is inconclusive. Enable pc98_history with detail=true before reproduction.
  Follow chain[].source and transforms. Check previously_executed and
  executed_after for possible self-modification.
- Disk errors: correlate pc98_disk_log with pc98_bios_log and pc98_io_log.
- Reproduce on copied media. pc98_run_until resumes execution. Poll op=status.
  Restore the previous recording settings after timing-sensitive tests.
- Checkpoint while paused. pc98_reverse only undoes explicitly recorded steps.
  For paired BIOS calls, use pc98_bios_compare (keyboard/display) on a
  configured local checkout. Check status=completed and review differences.
  Use pc98_compare for aligned event arrays. Report unverified causes.
  Keep local reference ROMs and dumps private. Compare public outputs only.
