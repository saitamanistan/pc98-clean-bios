; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Far-call gate for Clean-Room DISK-BASIC C extension at 1400:0000.
.8086
.model small

extrn disk_ext_service_ : near
extrn disk_rnd_service_ : near
extrn disk_kstr_service_ : near

CODE_GATE segment byte public 'CODE'
assume cs:CODE_GATE

; 1400:0000: 4-byte signature checked by ROM-BASIC ("M26D")
    db 'M', '2', '6', 'D'

; 1400:0004: jump slot for disk_ext_entry_ (BasicDiskIoRequest)
; (near jumps are forced so each slot is exactly 4 bytes and the
; slots stay on their fixed offsets +4/+8/+0Ch)
    jmp near ptr disk_ext_entry_
    nop

; 1400:0008: jump slot for rnd_ext_entry_ (BasicRndRequest)
    jmp near ptr rnd_ext_entry_
    nop

; 1400:000C: jump slot for kstr_ext_entry_ (BasicKanjiRequest)
    jmp near ptr kstr_ext_entry_
    nop

; 1400:0010: AKCNV$ punctuation table: 33 (one-byte char, JIS
; ten) pairs; the JIS row is always 21h.  Alphanumeric
; characters are computed (row 23h, ten = the char itself).
kstr_ank_punct:
    db 020h, 021h, 021h, 02Ah, 022h, 049h, 023h, 074h, 024h, 070h, 025h, 073h
    db 026h, 075h, 027h, 047h, 028h, 04Ah, 029h, 04Bh, 02Ah, 076h, 02Bh, 05Ch
    db 02Ch, 024h, 02Dh, 03Dh, 02Eh, 025h, 02Fh, 03Fh, 03Ah, 027h, 03Bh, 028h
    db 03Ch, 063h, 03Dh, 061h, 03Eh, 064h, 03Fh, 029h, 040h, 077h, 05Bh, 04Eh
    db 05Ch, 040h, 05Dh, 04Fh, 05Eh, 030h, 05Fh, 032h, 060h, 02Eh, 07Bh, 050h
    db 07Ch, 043h, 07Dh, 051h, 07Eh, 041h

; 1400:0052: katakana with row-21h forms: 8 (halfwidth char,
; JIS ten) pairs.
kstr_kana21:
    db 0A1h, 023h, 0A2h, 056h, 0A3h, 057h, 0A4h, 022h
    db 0A5h, 026h, 0B0h, 03Ch, 0DEh, 02Bh, 0DFh, 02Ch

; 1400:0062: AKCNV$ katakana table: the JIS tens of row 25h
; for the JIS X 0201 halfwidth katakana A6h-DDh except B0h
; (55 entries, in halfwidth-code order).
kstr_kana25:
    db 072h, 021h, 023h, 025h, 027h, 029h, 063h, 065h, 067h, 043h
    db 022h, 024h, 026h, 028h, 02Ah, 02Bh, 02Dh, 02Fh, 031h, 033h
    db 035h, 037h, 039h, 03Bh, 03Dh, 03Fh, 041h, 044h, 046h, 048h
    db 04Ah, 04Bh, 04Ch, 04Dh, 04Eh, 04Fh, 052h, 055h, 058h, 05Bh
    db 05Eh, 05Fh, 060h, 061h, 062h, 064h, 066h, 068h, 069h, 06Ah
    db 06Bh, 06Ch, 06Dh, 06Fh, 073h


disk_ext_entry_ proc far
    push ds
    push es
    push bx
    push cx
    push si
    push di
    push bp
    mov bx, ss
    mov ds, bx
    call disk_ext_service_
    pop bp
    pop di
    pop si
    pop cx
    pop bx
    pop es
    pop ds
    retf
disk_ext_entry_ endp

rnd_ext_entry_ proc far
    push ds
    push es
    push bx
    push cx
    push si
    push di
    push bp
    mov bx, ss
    mov ds, bx
    call disk_rnd_service_
    pop bp
    pop di
    pop si
    pop cx
    pop bx
    pop es
    pop ds
    retf
rnd_ext_entry_ endp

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
    call disk_kstr_service_
    pop bp
    pop di
    pop si
    pop cx
    pop bx
    pop es
    pop ds
    retf
kstr_ext_entry_ endp

CODE_GATE ends
end
