; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
bits 16
org 0

%macro out8 2
    mov al, %2
    out %1, al
%endmacro

%macro egc 2
    mov dx, %1
    mov ax, %2
    out dx, ax
%endmacro

%macro palette 4
    out8 0A8h, %1
    out8 0AAh, %2
    out8 0ACh, %3
    out8 0AEh, %4
%endmacro

%macro area 2
    out8 0A2h, 70h + %1 * 4
    out8 0A0h, (%2) & 255
    out8 0A0h, (%2) >> 8
    out8 0A0h, (100 << 4) & 255
    out8 0A0h, (100 << 4) >> 8
%endmacro

%ifdef BOOT_FDD
    jmp short boot
    nop
    db 'PC98DEMO'
    dw 1024                       ; Bytes per sector.
    db 1                          ; Sectors per cluster.
    dw 1                          ; Reserved sectors.
    db 2                          ; FAT copies (geometry BPB only).
    dw 192                        ; Root entries.
    dw 77 * 2 * 8                 ; Total sectors.
    db 0FEh                       ; 1.2 MiB PC-98 2HD media.
    dw 2                          ; Sectors per FAT.
    dw 8                          ; Sectors per track.
    dw 2                          ; Heads.
    dd 0                          ; Hidden sectors.
    dd 0                          ; 32-bit total sector count (unused).
boot:
    cli
    mov ax, 09000h
    mov ss, ax
    mov sp, 0FFFEh
    sti
    push cs
    pop es
    mov bp, payload                ; Read C0/H0/S2 into CS:0400.
    mov bx, ((payload_end - payload + 1023) / 1024) * 1024
    mov cx, 0300h
    mov dx, 0002h
    mov ax, 0D690h
    int 1Bh
    jc .disk_error
    jmp payload
.disk_error:
    cli
    hlt
    jmp .disk_error

    times 510 - ($ - $$) db 0
    dw 0AA55h
    times 1024 - ($ - $$) db 0
payload:
    mov ax, 0A02h                ; 40-column text mode.
    int 18h
    mov ax, 1200h                ; Hide the BIOS cursor.
    int 18h
    mov ax, 4200h                ; 400-line graphics GDC setup.
    mov cx, 0C000h
    int 18h
    call draw
.cycle:
    call wait_key
    call stop_graphics
    call wait_key
    call resume_graphics
    call wait_key
    call stop_text
    call wait_key
    mov ax, 0A02h
    int 18h
    out8 062h, 6Bh
    call animation_setup
    sti
.animate:
    call animated_frame
    mov ah, 1
    int 18h
    or bh, bh
    jz .animate
    call wait_key
    call draw
    jmp .cycle

wait_key:
    sti
    xor ax, ax
    int 18h
    ret
%else
; Four entry points at offsets 0, 3, 6 and 9 for the screenshot runner.
jmp near draw
jmp near stop_graphics
jmp near resume_graphics
jmp near stop_text
jmp near animation_preview
%endif

draw:
    cli
%ifndef BOOT_FDD
    mov ax, 09000h
    mov ss, ax
    mov sp, 0FFFEh
%endif
    cld
    out8 0A2h, 0Ch
    out8 0A4h, 0
    out8 0A6h, 0
    out8 068h, 05h
    out8 068h, 0Fh
    out8 062h, 6Bh
    out8 06Ah, 01h
    out8 06Ah, 83h
    out8 06Ah, 85h
    out8 0A2h, 47h
    out8 0A0h, 80
    area 0, 4000
    area 1, 0
    area 2, 12000
    area 3, 8000
    palette 0, 0, 0, 0
    palette 1, 4, 2, 10
    palette 2, 8, 12, 2
    palette 4, 9, 1, 5
    palette 8, 3, 9, 8
    palette 15, 15, 15, 15

    mov ax, 0A800h
    mov es, ax
    out8 06Ah, 07h
    out8 06Ah, 05h
    out8 07Ch, 80h
    egc 04A0h, 0FFF0h
    egc 04A2h, 4000h
    egc 04A8h, 0FFFFh
    egc 04A4h, 1000h
    egc 04ACh, 0
    egc 04AEh, 15
    egc 04A6h, 0
    xor di, di
    mov cx, 4000h
    rep stosw                      ; Clear all four planes through EGC.

    mov bx, 1
    mov si, 8                      ; x=64
.band:
    egc 04A4h, 1000h              ; Solid foreground.
    egc 04ACh, 0
    egc 04AEh, 15
    egc 04A6h, bx
    mov bp, 100
.fill_row:
    mov di, si
    mov cx, 32                    ; 512 dots.
    xor ax, ax
    rep stosw
    add si, 80
    dec bp
    jnz .fill_row
    shl bx, 1
    cmp bx, 16
    jne .band

    egc 04A6h, 15
    egc 04A4h, 0CCAh              ; Select foreground where CPU source has ones.
    egc 04ACh, 30h                ; Shift the stencil three dots to the right.
    egc 04AEh, 15
    mov di, 40                    ; Across the center of all four bands.
    mov cx, 400
.stencil:
    mov word [es:di], 0FFFFh
    mov word [es:di + 2], 0
    add di, 80
    loop .stencil
    out8 07Ch, 0
    out8 06Ah, 04h
    out8 06Ah, 06h

    mov si, title
    mov cx, title_end - title
    call caption
    out8 0A2h, 6Bh
%ifdef BOOT_FDD
    ret
%else
    hlt
%endif

; CS:SI caption, CX length, used in 40-column mode.
caption:
    mov bp, cx
    mov ax, 0A000h
    mov es, ax
    xor di, di
    xor ax, ax
    mov cx, 2000
    rep stosw
    mov di, 2000h
    mov cx, 2000
    rep stosw
    mov di, 320
.next:
    cs lodsb
    xor ah, ah
    mov [es:di], ax
    mov word [es:di + 2000h], 0E1h
    add di, 4
    dec bp
    jnz .next
    ret

stop_graphics:
    out8 0A2h, 0Ch
    out8 0A2h, 0Dh                ; Selecting VSYNC master keeps graphics blank.
%ifdef BOOT_FDD
    ret
%else
    hlt
%endif

resume_graphics:
%ifdef BOOT_FDD
    mov ax, 0A00h                 ; Reset text timing for 80 columns.
    int 18h
    out8 062h, 6Bh
%else
    out8 068h, 04h
%endif
    out8 0A2h, 6Bh
%ifdef BOOT_FDD
    ret
%else
    hlt
%endif

stop_text:
    out8 062h, 0Ch
%ifdef BOOT_FDD
    ret
%else
    hlt
%endif

; Draw into both VRAM pages. Slot 0 maps the whole 400-line screen.
animation_setup:
    out8 0A2h, 0Ch
    out8 0A2h, 70h
    out8 0A0h, 0
    out8 0A0h, 0
    out8 0A0h, 0
    out8 0A0h, 019h
    out8 0A2h, 74h
    xor al, al
    mov cx, 12
.pram:
    out 0A0h, al
    loop .pram

    xor bx, bx
.background:
    mov al, bl
    out 0A6h, al
    call activate_egc
    call solid_black
    xor ax, ax
    xor di, di
    mov cx, 4000h
    rep stosw
    call leave_egc
    call draw_diamond
    inc bl
    cmp bl, 2
    jb .background

    ; Store a 16-dot x 16-line striped tile past the last visible scanline.
    call activate_egc
    egc 04A2h, 4000h
    egc 04A4h, 1000h
    egc 04A6h, 4
    mov di, 7D00h
    mov cx, 16
    xor ax, ax
    rep stosw
    egc 04A2h, 2000h              ; Background color on alternating rows.
    egc 04AAh, 8
    mov di, 7D02h
    mov cx, 8
.stripes:
    mov word [es:di], 0
    add di, 4
    loop .stripes
    call leave_egc

    mov word [cs:tile_x], 16
    mov byte [cs:next_page], 0
    mov word [cs:old_x], 0
    mov word [cs:old_x + 2], 0
    mov si, animation_title
    mov cx, animation_title_end - animation_title
    call caption
    out8 068h, 05h
    out8 062h, 6Bh
    out8 0A2h, 6Bh
    ret

activate_egc:
    mov ax, 0A800h
    mov es, ax
    out8 06Ah, 07h
    out8 06Ah, 05h
    out8 07Ch, 80h
    out8 06Ah, 06h                ; Lock mode selection while using EGC.
    egc 04A0h, 0FFF0h
    egc 04A8h, 0FFFFh
    egc 04ACh, 0
    egc 04AEh, 15
    ret

solid_black:
    egc 04A2h, 4000h
    egc 04A4h, 1000h
    egc 04A6h, 0
    ret

leave_egc:
    out8 07Ch, 0
    out8 06Ah, 07h
    out8 06Ah, 04h
    out8 06Ah, 06h
    ret

; FIGS/FIGD draws four solid diagonal vectors on the blue plane.
draw_diamond:
    out8 07Ch, 0CEh              ; GRCG RMW, only blue plane enabled.
    mov al, 0FFh
    out 07Eh, al
    out 07Eh, al
    out 07Eh, al
    out 07Eh, al
    out8 0A2h, 78h
    out8 0A0h, 0FFh
    out8 0A0h, 0FFh
    out8 0A2h, 20h
    mov si, diamond
.line:
    out8 0A2h, 49h               ; CSRW.
    mov ax, [cs:si]
    out 0A0h, al
    mov al, ah
    out 0A0h, al
    mov al, [cs:si + 2]
    out 0A0h, al
    out8 0A2h, 4Ch               ; FIGS.
    mov al, [cs:si + 3]
    out 0A0h, al
    mov al, 48
    out 0A0h, al                 ; DC = 48 dots beyond the starting point.
    xor al, al
    out 0A0h, al
    mov al, 48
    out 0A0h, al                 ; D = 48, D2 = 0.
    xor al, al
    out 0A0h, al
    out 0A0h, al
    out 0A0h, al
    mov al, 96
    out 0A0h, al                 ; D1 = 96.
    xor al, al
    out 0A0h, al
    out 0A0h, al
    out 0A0h, al
    out8 0A2h, 6Ch               ; FIGD.
    add si, 4
    cmp si, diamond_end
    jb .line
    out8 07Ch, 0
    ret

%macro vertex 3
    dw 4000h + %2 * 40 + (%1 / 16)
    db (%1 & 15) << 4, 08h + %3
%endmacro
diamond:
    vertex 320, 120, 1
    vertex 368, 168, 6
    vertex 320, 216, 5
    vertex 272, 168, 2
diamond_end:

animated_frame:
    call draw_tile
    ; Wait for VSYNC to deassert, then for its next rising edge.
.wait_end:
    in al, 60h
    test al, 20h
    jnz .wait_end
.wait_start:
    in al, 60h
    test al, 20h
    jz .wait_start
    call publish_page
    ret

draw_tile:
    call activate_egc
    xor bx, bx
    mov bl, [cs:next_page]
    mov al, bl
    out 0A6h, al
    shl bx, 1
    mov di, [cs:old_x + bx]
    or di, di
    jz .copy
    call solid_black
    add di, 24800                 ; y=310, below the diamond.
    mov cx, 16
.erase:
    mov word [es:di], 0
    add di, 80
    loop .erase
.copy:
    mov di, [cs:tile_x]
    mov [cs:old_x + bx], di
    add di, 24800
    egc 04A2h, 00FFh
    egc 04A4h, 29F0h              ; VRAM source, shifted ROP copy.
    mov si, 7D00h
    mov cx, 16
.line:
    out8 0A6h, 1
    mov bp, [es:si]
    mov al, [cs:next_page]
    out 0A6h, al
    mov [es:di], bp
    add si, 2
    add di, 80
    loop .line
    call leave_egc
    add word [cs:tile_x], 2
    cmp word [cs:tile_x], 64
    jb .done
    mov word [cs:tile_x], 16
.done:
    ret

publish_page:
    mov al, [cs:next_page]
    out 0A4h, al
    xor byte [cs:next_page], 1
    ret

tile_x: dw 0
old_x: dw 0, 0
next_page: db 0
animation_title: db 'FIGD / EGC BLIT / VSYNC   SPACE: NEXT'
animation_title_end:

%ifndef BOOT_FDD
animation_preview:
    call animation_setup
    call draw_tile
    call publish_page
    hlt
%endif

%ifdef BOOT_FDD
title: db 'PC-98 GDC/EGC - SPACE: NEXT'
%else
title: db 'PC-98 GDC / EGC'
%endif
title_end:


%ifdef BOOT_FDD
payload_end:
    times 77 * 2 * 8 * 1024 - ($ - $$) db 0
%endif
