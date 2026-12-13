# FreeDOS(98) XMS contract (2026-12-13)

See tests/freedos-boot/README.md for the 15 MiB acceptance test.
On the 20220123 disk the loaded FDXMS286.SYS code executed OUT F2h
at 05AA:00A2 and INT 1Fh at 05AA:045C (AH=90h). Instruction bytes
matched offsets in the driver. INT 15h was not observed on this boot.
This observation does not specify other drivers or XMS block moves.
POST publishes 120 at 0401h and zero at 0594h for this configuration.
The XMS query must return 15296 KiB and reach FreeCom.
