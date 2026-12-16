.8086
.model small

_TEXT segment word public 'CODE'
assume cs:_TEXT

; __U4M: dx:ax = dx:ax * cx:bx (preserves si, di)
public __U4M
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

_TEXT ends
end
