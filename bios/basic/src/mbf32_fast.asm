; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Resident 8086 assembly implementations of hot MBF32 primitives.
; Eliminates Bank 2 far-call / port 043Fh switching overhead while remaining
; bit-exact with bios/basic/src/mbf32.c.
;
; Watcom __watcall (-ms) ABI:
;   32-bit args: (dx:ax, cx:bx)
;   32-bit ret:  dx:ax
;   16-bit ret:  ax
;   Scratch:     ax, bx, cx, dx, es
;   Preserved:   si, di, bp, ds, ss
.8086
.model small

_TEXT segment word public 'CODE'
assume cs:_TEXT

; int mbf32_cmp(mbf32_t a, mbf32_t b)
public mbf32_cmp_
mbf32_cmp_:
    push    bx
    push    cx
    push    dx
    push    si
    or      dh, dh
    jnz     cmp_a_nz
    or      ch, ch
    jz      cmp_eq
    test    cl, 80h
    jnz     cmp_gt
cmp_lt:
    mov     ax, -1
    jmp     short cmp_done
cmp_a_nz:
    or      ch, ch
    jnz     cmp_both_nz
    test    dl, 80h
    jnz     cmp_lt
cmp_gt:
    mov     ax, 1
    jmp     short cmp_done
cmp_both_nz:
    mov     si, dx
    xor     si, cx
    test    si, 0080h
    jz      cmp_same_sign
    test    dl, 80h
    jnz     cmp_lt
    jmp     short cmp_gt
cmp_same_sign:
    mov     si, dx
    and     dl, 7Fh
    and     cl, 7Fh
    cmp     dx, cx
    jne     cmp_mag_done
    cmp     ax, bx
    je      cmp_eq
cmp_mag_done:
    sbb     ax, ax
    shl     ax, 1
    inc     ax
    test    si, 0080h
    jz      cmp_done
    neg     ax
    jmp     short cmp_done
cmp_eq:
    xor     ax, ax
cmp_done:
    pop     si
    pop     dx
    pop     cx
    pop     bx
    ret

; mbf32_t mbf32_from_i32(int32_t v)
public mbf32_from_i32_
mbf32_from_i32_:
    push    bx
    push    cx
    mov     cx, dx
    or      cx, ax
    jz      from_exit
    mov     cx, dx
    test    dh, 80h
    jz      from_pos
    neg     ax
    adc     dx, 0
    neg     dx
from_pos:
    mov     bl, 160
from_norm:
    test    dh, 80h
    jnz     from_norm_done
    shl     ax, 1
    rcl     dx, 1
    dec     bl
    jmp     short from_norm
from_norm_done:
    test    al, 80h
    jz      from_pack
    add     ah, 1
    adc     dx, 0
    jnc     from_pack
    rcr     dx, 1
    rcr     ax, 1
    inc     bl
from_pack:
    mov     al, ah
    mov     ah, dl
    mov     dl, dh
    and     dl, 7Fh
    test    ch, 80h
    jz      from_done
    or      dl, 80h
from_done:
    mov     dh, bl
from_exit:
    pop     cx
    pop     bx
    ret

; int32_t mbf32_to_i32(mbf32_t x)
public mbf32_to_i32_
mbf32_to_i32_:
    push    bx
    push    cx
    cmp     dh, 129
    jae     to_nz
    xor     dx, dx
    xor     ax, ax
    jmp     short to_exit
to_nz:
    mov     bl, dh
    sub     bl, 129
    cmp     bl, 31
    jb      to_in_range
    test    dl, 80h
    jnz     to_min
    mov     dx, 7FFFh
    mov     ax, 0FFFFh
    jmp     short to_exit
to_min:
    mov     dx, 8000h
    xor     ax, ax
    jmp     short to_exit
to_in_range:
    mov     ch, dl
    or      dl, 80h
    xor     dh, dh
    cmp     bl, 23
    ja      to_shl
    mov     cl, 23
    sub     cl, bl
    cmp     cl, 16
    jb      to_shr_loop
    mov     ax, dx
    xor     dx, dx
    sub     cl, 16
to_shr_loop:
    or      cl, cl
    jz      to_sign
    shr     dx, 1
    rcr     ax, 1
    dec     cl
    jmp     short to_shr_loop
to_shl:
    mov     cl, bl
    sub     cl, 23
to_shl_loop:
    or      cl, cl
    jz      to_sign
    shl     ax, 1
    rcl     dx, 1
    dec     cl
    jmp     short to_shl_loop
to_sign:
    test    ch, 80h
    jz      to_exit
    neg     ax
    adc     dx, 0
    neg     dx
to_exit:
    pop     cx
    pop     bx
    ret

_TEXT ends
end
