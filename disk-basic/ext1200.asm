; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Clean-Room DISK-BASIC extension module for segment 1200h.
; Loaded at 1200:1000h by ipl.asm, inside the segment-1200 window
; alongside the resident INT C6h handler (resident.asm); no genuine
; ROM checks or lockouts.  This module is the growth room for
; DISK-side service bodies that no longer fit the 1400h module.
;
; Registration: the segment-1200 registration table lives at the
; segment base in resident.asm's header and follows the genuine
; specimen's form (one table listing INT C6h and INT C7h).  Its C7h
; entry points at this module's int_c7_entry, so the cold start's
; scan_segment(1200h) installs IVT[C7h] from that table.  The local
; header below is retained so the M26X gate keeps its fixed offsets
; (signature +08h, slots +0Ch/+10h/+14h) from the module load base.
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
;   +14h  slot 2: kanji string service (BasicKanjiRequest;
;          bodies in ext1200_kstr.c: JIS$/KNJ$/AKCNV$/KACNV$)
;
; The conversion tables for the kanji string service sit in this
; gate segment at the fixed offsets below, because the module
; runs with DS = the caller's stack segment and must not
; reference module-local data; ext1200_kstr.c reads them through
; far pointers into the module's own segment:
;   +18h  AKCNV$ punctuation table: 33 (one-byte char, JIS ten)
;         pairs; the JIS row is always 21h.  Alphanumeric
;         characters are computed (row 23h, ten = the char).
;   +5Ah  katakana with row-21h forms: 8 (halfwidth char,
;         JIS ten) pairs.
;   +6Ah  AKCNV$ katakana table: the JIS tens of row 25h for
;         the JIS X 0201 halfwidth katakana A6h-DDh except B0h
;         (55 entries, in halfwidth-code order).
;
; INT C7h selector contract (mirrors the resident INT C6h convention):
; entry DI = selector, status in AH (00h = success):
;   00h: Identify (returns AX=0100h version, DX=1200h segment)
;   else: AH=02h (unsupported selector)
.8086
.model small

extrn ext1200_kstr_service_ : near

CODE_GATE segment byte public 'CODE'
assume cs:CODE_GATE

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

; load base +14h: jump slot 2 for kstr_ext_entry_ (explicit near jmp + nop = 4 bytes)
    db 0E9h
    dw offset kstr_ext_entry_ - ($ + 2)
    nop

; load base +18h: AKCNV$ punctuation table (33 pairs)
kstr_ank_punct:
    db 020h, 021h, 021h, 02Ah, 022h, 049h, 023h, 074h, 024h, 070h, 025h, 073h
    db 026h, 075h, 027h, 047h, 028h, 04Ah, 029h, 04Bh, 02Ah, 076h, 02Bh, 05Ch
    db 02Ch, 024h, 02Dh, 03Dh, 02Eh, 025h, 02Fh, 03Fh, 03Ah, 027h, 03Bh, 028h
    db 03Ch, 063h, 03Dh, 061h, 03Eh, 064h, 03Fh, 029h, 040h, 077h, 05Bh, 04Eh
    db 05Ch, 040h, 05Dh, 04Fh, 05Eh, 030h, 05Fh, 032h, 060h, 02Eh, 07Bh, 050h
    db 07Ch, 043h, 07Dh, 051h, 07Eh, 041h

; load base +5Ah: katakana with row-21h forms (8 pairs)
kstr_kana21:
    db 0A1h, 023h, 0A2h, 056h, 0A3h, 057h, 0A4h, 022h
    db 0A5h, 026h, 0B0h, 03Ch, 0DEh, 02Bh, 0DFh, 02Ch

; load base +6Ah: AKCNV$ katakana table (55 tens)
kstr_kana25:
    db 072h, 021h, 023h, 025h, 027h, 029h, 063h, 065h, 067h, 043h
    db 022h, 024h, 026h, 028h, 02Ah, 02Bh, 02Dh, 02Fh, 031h, 033h
    db 035h, 037h, 039h, 03Bh, 03Dh, 03Fh, 041h, 044h, 046h, 048h
    db 04Ah, 04Bh, 04Ch, 04Dh, 04Eh, 04Fh, 052h, 055h, 058h, 05Bh
    db 05Eh, 05Fh, 060h, 061h, 062h, 064h, 066h, 068h, 069h, 06Ah
    db 06Bh, 06Ch, 06Dh, 06Fh, 073h

gate_identify_ proc far
    mov ax, 0100h           ; version 1.0
    mov dx, 1200h           ; slot segment
    retf
gate_identify_ endp

gate_reserved_ proc far
    mov ax, 0FFFFh          ; unimplemented slot
    retf
gate_reserved_ endp

kstr_ext_entry_ proc far
    push ds
    push es
    push bx
    push cx
    push si
    push di
    push bp
    mov bx, ss
    mov ds, bx
    call ext1200_kstr_service_
    pop bp
    pop di
    pop si
    pop cx
    pop bx
    pop es
    pop ds
    retf
kstr_ext_entry_ endp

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

CODE_GATE ends
end
