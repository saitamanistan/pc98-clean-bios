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
    or si, 3
    neg dx
    neg ax
    sbb dx, 0
i4d_a_pos:
    test cx, cx
    jns i4d_b_pos
    xor si, 1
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

; __builtin_clzl_: dx:ax -> ax (clz(0) = 32)
public __builtin_clzl_
__builtin_clzl_ proc near
    test dx, dx
    jnz clz_hi
    test ax, ax
    jz clz_zero
    mov dx, ax
    mov ax, 16
    jmp short clz_scan
clz_hi:
    xor ax, ax
clz_scan:
    shl dx, 1
    jc clz_done
    inc ax
    jmp short clz_scan
clz_done:
    ret
clz_zero:
    mov ax, 32
    ret
__builtin_clzl_ endp

; __U8LS: ax:bx:cx:dx <<= si (ax=bits 48..63, dx=bits 0..15; preserves di, bp)
public __U8LS
__U8LS proc near
    and si, 63
    jz u8ls_done
u8ls_loop:
    shl dx, 1
    rcl cx, 1
    rcl bx, 1
    rcl ax, 1
    dec si
    jnz u8ls_loop
u8ls_done:
    ret
__U8LS endp

; __U8RS: ax:bx:cx:dx >>= si (ax=bits 48..63, dx=bits 0..15; preserves di, bp)
public __U8RS
__U8RS proc near
    and si, 63
    jz u8rs_done
u8rs_loop:
    shr ax, 1
    rcr bx, 1
    rcr cx, 1
    rcr dx, 1
    dec si
    jnz u8rs_loop
u8rs_done:
    ret
__U8RS endp

; __U8M: ax:bx:cx:dx = [ds:si] * ax:bx:cx:dx (preserves di, bp)
public __U8M
__U8M proc near
    push di
    push bp
    sub sp, 16
    mov bp, sp
    ; [bp+0..7] = B (dx=0..15, cx=16..31, bx=32..47, ax=48..63), [bp+8..15] = R (0)
    mov [bp+0], dx
    mov [bp+2], cx
    mov [bp+4], bx
    mov [bp+6], ax
    xor ax, ax
    mov [bp+8], ax
    mov [bp+10], ax
    mov [bp+12], ax
    mov [bp+14], ax
    ; Outer loop: i = 0..6 step 2 (word index into A at [si+i])
    xor bx, bx
u8m_i:
    mov cx, [si+bx]     ; cx = A[i]
    test cx, cx
    jz u8m_next_i
    ; Inner loop: j = 0..(6-i) step 2 (word index into B at [bp+j])
    xor di, di
u8m_j:
    mov ax, bx
    add ax, di
    cmp ax, 8
    jae u8m_next_i
    push si
    mov si, ax          ; si = i + j
    mov ax, [bp+di]     ; ax = B[j]
    mul cx              ; dx:ax = A[i] * B[j]
    cmp si, 6
    je u8m_top
    add [bp+si+8], ax
    adc [bp+si+10], dx
    jnc u8m_done_term
    cmp si, 4
    jae u8m_done_term
    add word ptr [bp+si+12], 1
    jnc u8m_done_term
    test si, si
    jnz u8m_done_term
    inc word ptr [bp+14]
    jmp short u8m_done_term
u8m_top:
    add [bp+14], ax
u8m_done_term:
    pop si
    add di, 2
    jmp short u8m_j
u8m_next_i:
    add bx, 2
    cmp bx, 8
    jb u8m_i
    mov dx, [bp+8]
    mov cx, [bp+10]
    mov bx, [bp+12]
    mov ax, [bp+14]
    add sp, 16
    pop bp
    pop di
    ret
__U8M endp

_TEXT ends
end
