.8086
.model small

_TEXT segment word public 'CODE'
assume cs:_TEXT

; __U4M / __I4M: dx:ax = dx:ax * cx:bx (preserves si, di)
public __U4M
public __I4M
__I4M:
__U4M proc near
    push si
    push di
    mov si, ax
    mov di, dx
    mul cx
    xchg ax, di
    mul bx
    add di, ax
    mov ax, si
    mul bx
    add dx, di
    pop di
    pop si
    ret
__U4M endp

; __U4D: dx:ax = dx:ax / cx:bx, cx:bx = remainder (preserves si, di, bp)
public __U4D
__U4D proc near
    push si
    push di
    push bp
    mov bp, cx
    xor si, si
    xor di, di
    mov cx, 32
u4d_loop:
    shl ax, 1
    rcl dx, 1
    rcl si, 1
    rcl di, 1
    cmp di, bp
    jb u4d_next
    ja u4d_sub
    cmp si, bx
    jb u4d_next
u4d_sub:
    sub si, bx
    sbb di, bp
    inc ax
u4d_next:
    loop u4d_loop
    mov cx, di
    mov bx, si
    pop bp
    pop di
    pop si
    ret
__U4D endp

; __I4D: signed dx:ax / cx:bx -> quotient dx:ax, remainder cx:bx
public __I4D
__I4D proc near
    push si
    xor si, si
    test dx, dx
    jns i4d_a_pos
    or si, 3        ; bit 0 = quot sign, bit 1 = rem sign
    neg dx
    neg ax
    sbb dx, 0
i4d_a_pos:
    test cx, cx
    jns i4d_b_pos
    xor si, 1       ; flip quot sign
    neg cx
    neg bx
    sbb cx, 0
i4d_b_pos:
    call __U4D
    test si, 1
    jz i4d_q_pos
    neg dx
    neg ax
    sbb dx, 0
i4d_q_pos:
    test si, 2
    jz i4d_r_pos
    neg cx
    neg bx
    sbb cx, 0
i4d_r_pos:
    pop si
    ret
__I4D endp

_TEXT ends
end
