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

    ; Load resident.bin from C=0, H=0, R=2..5 (4 sectors = 4096 bytes) to 1200:0000
    mov ax, 1200h
    mov es, ax
    xor bp, bp              ; ES:BP = 1200:0000 buffer
    mov ah, 16h             ; INT 1Bh AH=16h READ DATA, seek-first (MFM)
    mov al, 90h             ; FDD0 2HD
    mov bx, 4096            ; 4 x 1024-byte sectors
    mov dx, 0002h           ; DH=0 (head 0), DL=2 (start sector 2)
    mov cx, 0300h           ; CH=3 (1024 bytes/sector), CL=0 (cyl 0)
    int 1Bh
    jc short ipl_fail

    ; Load ext1200.bin from C=1, H=1, R=1..4 (4 sectors = 4096 bytes)
    ; to 1200:1000 (inside the segment-1200 window, after the resident)
    mov ax, 1200h
    mov es, ax
    mov bp, 1000h           ; ES:BP = 1200:1000 buffer
    mov ah, 16h             ; INT 1Bh AH=16h READ DATA, seek-first (MFM)
    mov al, 90h             ; FDD0 2HD
    mov bx, 4096            ; 4 x 1024-byte sectors
    mov dx, 0101h           ; DH=1 (head 1), DL=1 (start sector 1)
    mov cx, 0301h           ; CH=3 (1024 bytes/sector), CL=1 (cyl 1)
    int 1Bh
    jc short ipl_fail

    ; Load disk_ext.bin from C=0, H=1, R=1..8 (8 sectors = 8192 bytes) to 1400:0000
    mov ax, 1400h
    mov es, ax
    xor bp, bp              ; ES:BP = 1400:0000 buffer
    mov ah, 16h             ; INT 1Bh AH=16h READ DATA, seek-first (MFM)
    mov al, 90h             ; FDD0 2HD
    mov bx, 8192            ; 8 x 1024-byte sectors
    mov dx, 0101h           ; DH=1 (head 1), DL=1 (start sector 1)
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

    ; Register Clean-Room INT C6h handler at 1200:000C (after the
    ; segment-1200 registration table in resident.asm)
    xor ax, ax
    mov es, ax
    mov word ptr es:[0318h], 000Ch  ; IVT[C6h] offset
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
