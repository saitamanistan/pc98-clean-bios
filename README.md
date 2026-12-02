# pc98-basic-rom

A clean-room, minimal BASIC interpreter that runs from a ROM bank
on the PC-98 architecture, developed for the 32 KiB BASIC bank of
the [qemu-pc98 fork](https://github.com/saitamanistan/qemu-pc98).

## Goal

Boot through the BASIC handover and run small programs stored in
the tokenized (intermediate-code) format of the PC-9801 ROM BASIC
(N88-BASIC(86)). The first milestone is a compact subset —
PRINT, GOTO, FOR/NEXT, IF/THEN, LET, END, REM, numeric variables,
arithmetic and comparisons — enough for HELLO WORLD-class
programs and for the loader-style programs that bootable software
of the era used (load binary code, POKE parameters, CALL it).

## Method (clean room)

The specification is written from published manuals and from
analysing user program files — their token format and the
statements they actually use — never from the original
interpreter's code. Program specimens used for analysis are not
part of this repository and will not be committed; tests use
synthetic token streams written from the specification.

## Status

Specification phase: the token format, the in-memory program
layout, and the v1 language subset are being pinned down from
specimens. No interpreter code yet. This is a long-term,
step-by-step project.

## Build and test

See STATUS.md for the toolchain setup, the exact build/test
commands, and the current milestone state.
