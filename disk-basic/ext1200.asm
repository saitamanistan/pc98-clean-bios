; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Clean-Room DISK-BASIC extension module for segment 1200h.
; Loaded at 1200:1000h by ipl.asm, inside the segment-1200 window
; alongside the resident INT C6h handler (resident.asm); no genuine
; ROM checks or lockouts.  This module is the growth room for future
; DISK-side service bodies that no longer fit the 1400h module.
;
; Registration: the segment-1200 registration table lives at the
; segment base in resident.asm's header and follows the genuine
; specimen's form (one table listing INT C6h and INT C7h).  Its C7h
; entry points at this module's int_c7_entry, so the cold start's
; scan_segment(1200h) installs IVT[C7h] from that table.  The local
; header below is retained so the M26X gate keeps its fixed offsets
; (signature +08h, slots +0Ch/+10h) from the module load base.
;
;   +00h  dw 0001h              ; 1 vector (local header, see above)
;   +02h  dw 0000h              ; reserved
;   +04h  dw 00C7h              ; INT C7h
;   +06h  dw offset int_c7_entry
;
; Far-call gate in the M26D style (signature + fixed-offset slots).
; Callers check the signature, then far-call a slot (offsets are
; relative to this module's load base, 1200:1000h):
;   +08h  db 'M26X'             ; module signature
;   +0Ch  slot 0: identify -> AX=0100h (version), DX=1200h (segment)
;   +10h  slot 1: reserved -> AX=0FFFFh (unimplemented)
;
; INT C7h selector contract (mirrors the resident INT C6h convention):
; entry DI = selector, status in AH (00h = success):
;   00h: Identify (returns AX=0100h version, DX=1200h segment)
;   else: AH=02h (unsupported selector)
.8086
.model tiny

_TEXT segment byte public 'CODE'
assume cs:_TEXT

; Local header (the segment table in resident.asm carries the live
; C7h registration; see the file header comment):
;   dw count, reserved, intno, handler_off
header:
    dw 0001h                ; 1 vector
    dw 0000h                ; reserved
    dw 00C7h                ; INT C7h
    dw offset int_c7_entry  ; handler offset

; load base +08h: 4-byte signature checked by far-call gate users ("M26X")
    db 'M', '2', '6', 'X'

; load base +0Ch: jump slot 0 for gate_identify_ (explicit near jmp + nop = 4 bytes)
    db 0E9h
    dw offset gate_identify_ - ($ + 2)
    nop

; load base +10h: jump slot 1 for gate_reserved_ (explicit near jmp + nop = 4 bytes)
    db 0E9h
    dw offset gate_reserved_ - ($ + 2)
    nop

gate_identify_ proc far
    mov ax, 0100h           ; version 1.0
    mov dx, 1200h           ; slot segment
    retf
gate_identify_ endp

gate_reserved_ proc far
    mov ax, 0FFFFh          ; unimplemented slot
    retf
gate_reserved_ endp

int_c7_entry:
    cmp di, 0000h
    je short c7_identify
    ; Unsupported selector: return AH=02h (syntax/unsupported)
    mov ah, 02h
    iret
c7_identify:
    mov ax, 0100h           ; version 1.0
    mov dx, 1200h           ; slot segment
    iret

_TEXT ends
end
