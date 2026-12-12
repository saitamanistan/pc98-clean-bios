; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
.8086
.model tiny

_TEXT segment byte public 'CODE'
assume cs:_TEXT

start:
    mov cs:save_sp_tmp, sp
    pushf
    pop cs:save_flags_tmp
    mov cs:save_ax, ax
    mov cs:save_bx, bx
    mov cs:save_cx, cx
    mov cs:save_dx, dx
    mov cs:save_si, si
    mov cs:save_di, di
    mov cs:save_bp, bp
    mov cs:save_ss, ss
    mov cs:save_ds, ds
    mov cs:save_es, es
    mov cs:save_cs, cs
    mov ax, cs:save_sp_tmp
    mov cs:save_sp, ax
    mov ax, cs:save_flags_tmp
    mov cs:save_flags, ax

    ; own stack, DS=0 for work-area reads
    xor ax, ax
    mov ss, ax
    mov sp, 8000h
    mov ds, ax

    ; result segment
    mov ax, 7000h
    mov es, ax

    ; copy the 13 saved words (AX..FLAGS, in result order)
    mov ax, cs
    mov ds, ax
    mov si, offset save_ax
    mov di, 2
    mov cx, 13
    rep movsw

    xor ax, ax
    mov ds, ax
    mov al, byte ptr ds:[0584h]
    mov byte ptr es:[1Ch], al
    mov al, byte ptr ds:[0500h]
    mov byte ptr es:[1Dh], al

    mov al, byte ptr cs:[1FEh]
    cmp al, 5Ah
    je L1
    mov al, 0
    jmp short L2
L1:
    mov al, 1
L2:
    mov byte ptr es:[1Fh], al

    mov al, byte ptr cs:[3FEh]
    cmp al, 0A5h
    je L3
    mov al, 0
    jmp short L4
L3:
    mov al, 1
L4:
    mov byte ptr es:[1Eh], al

    ; magic last
    mov word ptr es:[0], 0D00Dh
L5:
    cli
    hlt
    jmp short L5

    org 100h
save_ax        dw 0
save_bx        dw 0
save_cx        dw 0
save_dx        dw 0
save_si        dw 0
save_di        dw 0
save_bp        dw 0
save_sp        dw 0
save_ss        dw 0
save_ds        dw 0
save_es        dw 0
save_cs        dw 0
save_flags     dw 0
save_sp_tmp    dw 0
save_flags_tmp dw 0

_TEXT ends
end start
