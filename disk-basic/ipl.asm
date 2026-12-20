; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Clean-Room DISK-BASIC 2HD IPL (C=0, H=0, R=1, 1024 bytes).
; Loaded by PC-98 BIOS at 1FC0:0000 with DL = boot device (90h = FDD0).
.8086
.model tiny

_TEXT segment byte public 'CODE'
assume cs:_TEXT, ds:_TEXT, es:_TEXT

start:
    jmp short ipl_main
    nop
    db 'IPL1'               ; PC-98 IPL signature at offset 3..6
    db 'CRDB'               ; Clean-Room DISK-BASIC marker

ipl_main:
    cli
    xor ax, ax
    mov ss, ax
    mov sp, 7C00h
    sti
    cld

    ; Ensure BIOS boot device is recorded and work-area segment 0060h is ready
    mov ds, ax
    mov byte ptr ds:[0584h], 90h

    ; Load resident.bin from C=0, H=0, R=2 (1 sector = 1024 bytes) to 1200:0000
    mov ax, 1200h
    mov es, ax
    xor bp, bp              ; ES:BP = 1200:0000 buffer
    mov ah, 06h             ; INT 1Bh AH=06h READ DATA (MFM)
    mov al, 90h             ; FDD0 2HD
    mov bx, 1024            ; byte count
    mov cx, 0000h           ; C=0, H=0 (CH=0, CL=0)
    mov dx, 0002h           ; DH=0 (head 0), DL=2 (sector 2)
    ; PC-98 INT 1Bh 2HD READ: CH=N(3=1024B), CL=C(0), DH=H(0), DL=R(2)
    mov cx, 0300h           ; CH=3 (1024 bytes/sector), CL=0 (cyl 0)
    int 1Bh
    jc short ipl_fail

    ; Initialize resident work area defaults at 0060:0504..050F
    mov ax, 0060h
    mov es, ax
    mov byte ptr es:[0504h], 02h    ; default files = 2
    mov byte ptr es:[0505h], 01h    ; drives = 1
    mov word ptr es:[0506h], 1F04h  ; 256B sector buffer offset
    mov word ptr es:[0508h], 1D60h  ; drive table offset
    mov word ptr es:[050Ah], 1E8Ch  ; FCB offset
    mov word ptr es:[050Ch], 1D74h  ; media/aux table offset
    mov word ptr es:[050Eh], 1D00h  ; media descriptor table offset

    ; Register Clean-Room INT C6h handler at 1200:0008 (after scan_segment header)
    xor ax, ax
    mov es, ax
    mov word ptr es:[0318h], 0008h  ; IVT[C6h] offset
    mov word ptr es:[031Ah], 1200h  ; IVT[C6h] segment

    ; Hand over to Clean-Room ROM BASIC cold start (9000h copy from E800:0000)
    ; Use E800:0003 (direct_go / disk BASIC mode: sets 0000:0500 bit 6)
    db 0EAh
    dw 0003h
    dw 0E800h

ipl_fail:
    ; Print simple 'E' via INT 18h / direct TVRAM and halt
    mov ax, 0A000h
    mov es, ax
    mov word ptr es:[0], 0045h      ; 'E'
halt_loop:
    hlt
    jmp short halt_loop

_TEXT ends
end start
