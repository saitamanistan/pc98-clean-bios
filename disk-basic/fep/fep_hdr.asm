; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Header and entry wrappers for the DISK-BASIC FEP engine core
; (Issue #307).  The core image is loaded by the resident into the
; free holes of the segment-1000 window with DS = CS = 1000h; this
; header sits at offset 0 of that window.
;
;   +00h  dw 0FFFFh        ; not a registration table (count > 16,
;                          ; so scan_segment skips this segment)
;   +02h  db 'M26F'        ; core signature
;   +06h  slot: key entry  (near jmp to the far wrapper below)
;   +0Ah  slot: init entry (near jmp to the far wrapper below)
;
; The reserved-block gate (fepblk.asm) far-jumps to the two slots.
; Each wrapper fixes DS to the core segment (DS = CS) before calling
; the near C entry, and restores the caller's DS on return.
;
; Entry contract (Watcom register convention):
;   key entry:  AX = editor key code, DX = reserved-block segment
;               -> AX = 0FFFFh if the key was consumed, 0 if the
;                  editor should process the key as-is, otherwise
;                  the replacement key to process (a committed
;                  byte as 0100h|byte, or a deferred key)
;   init entry: DX = reserved-block segment -> AX = 1 on success

.8086
.model small

extrn fep_gate_key_ : near
extrn fep_gate_init_ : near

FEPHDR segment byte public 'HDRC'
assume cs:FEPHDR

    dw 0FFFFh
    db 'M', '2', '6', 'F'

    jmp near ptr key_wrap_
    nop
    jmp near ptr init_wrap_
    nop

key_wrap_ proc far
    push ds
    push cs
    pop ds
    call fep_gate_key_
    pop ds
    retf
key_wrap_ endp

init_wrap_ proc far
    push ds
    push cs
    pop ds
    mov ax, dx
    call fep_gate_init_
    pop ds
    retf
init_wrap_ endp

FEPHDR ends
end
