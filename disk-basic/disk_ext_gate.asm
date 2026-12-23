; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Far-call gate for Clean-Room DISK-BASIC C extension at 1400:0000.
.8086
.model small

extrn disk_ext_service_ : near
extrn disk_rnd_service_ : near

CODE_GATE segment byte public 'CODE'
assume cs:CODE_GATE

; 1400:0000: 4-byte signature checked by ROM-BASIC ("M26D")
    db 'M', '2', '6', 'D'

; 1400:0004: jump slot for disk_ext_entry_ (BasicDiskIoRequest)
; (near jumps are forced so each slot is exactly 4 bytes and the
; slots stay on their fixed offsets +4/+8)
    jmp near ptr disk_ext_entry_
    nop

; 1400:0008: jump slot for rnd_ext_entry_ (BasicRndRequest)
    jmp near ptr rnd_ext_entry_
    nop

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


CODE_GATE ends
end
