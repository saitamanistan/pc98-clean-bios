; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Sector read helper for the DISK-BASIC FEP engine (Issue #307).
; The dictionary adapter reads the .fepd file through the same
; INT 1Bh AH=56h single-sector service the resident file I/O uses
; (1024-byte sectors, head 0 for file data on this FDI layout).
;
; int fep_disk_read(uint16_t cyl, uint16_t head, uint16_t sec,
;                   uint16_t buf_seg, uint16_t buf_off)
;   Watcom register convention: AX=cyl, DX=head, BX=sec, CX=buf_seg,
;   buf_off on the stack.  The device byte comes from the active
;   drive cell 0060:152Bh exactly as the resident's get_dev does
;   (drive 1 -> 90h, drive 2 -> 91h).  Returns AX = 0 on success,
;   AX = -1 on a BIOS error.  Preserves DS/ES/SI/DI/BP.
.8086
.model small

public fep_disk_read_

_TEXT segment byte public 'DISKC'
assume cs:_TEXT

fep_disk_read_ proc near
    push bp
    mov bp, sp
    push ax                 ; saved cyl   [bp-2]
    push bx                 ; saved sec   [bp-4]
    push cx                 ; saved seg   [bp-6]
    push dx                 ; saved head  [bp-8]
    push si
    push di
    push ds
    push es
    mov ax, 0060h
    mov ds, ax
    mov al, byte ptr ds:[152Bh]
    add al, 8Fh             ; active drive -> device byte (90h/91h)
    mov es, word ptr [bp-6] ; buffer segment
    mov si, word ptr [bp+4] ; buffer offset (stack argument)
    mov cx, word ptr [bp-2] ; cylinder -> CL
    mov ch, 03h             ; sector size code: 1024 bytes
    mov dx, word ptr [bp-8] ; head -> DH (low byte)
    mov dh, dl
    mov dl, byte ptr [bp-4] ; sector -> DL
    mov bx, 1024            ; one sector
    mov ah, 56h             ; INT 1Bh read data
    push bp
    mov bp, si              ; ES:BP = buffer
    int 1Bh
    pop bp
    sbb ax, ax              ; 0 = ok, -1 = error
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop dx                  ; discard saved cyl (AX holds the result)
    pop bp
    ret 2                   ; Watcom register convention: the callee
                            ; cleans the stack argument (buf_off);
                            ; the C callers emit no cleanup.  A plain
                            ; ret here leaks 2 bytes per call and
                            ; shifts the caller's saved-register
                            ; pops, corrupting its return address.
fep_disk_read_ endp

; uint16_t fep_ss(void) -- the caller's stack segment, for
; FEP_FAR() (fep_types.h): the gate runs on the interpreter's
; stack, whose segment is not the core segment.
PUBLIC fep_ss_
fep_ss_ proc near
    mov ax, ss
    ret
fep_ss_ endp

_TEXT ends
end
